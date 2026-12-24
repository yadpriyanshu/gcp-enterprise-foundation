"""Command line entry point. Only commands that work are exposed."""

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from foundationctl import __version__, scan, settings, sources, verify
from foundationctl.approval import ApprovalError, confirm
from foundationctl.compliance import Inventory
from foundationctl.drift import drift_result
from foundationctl.gcs import CloudError, Storage
from foundationctl.github import GitHub, GitHubError, keep_issue
from foundationctl.graph import graph_for, roots_for
from foundationctl.issues import Issue
from foundationctl.loading import FRAMEWORK_ROOT, LoadError, load_yaml
from foundationctl.metrics import Metrics
from foundationctl.models import CustomerFoundation
from foundationctl.pipeline import Pipeline, PipelineError, Run, load_target, summary
from foundationctl.register import RegisterError, Registration, Request, framework_commit
from foundationctl.registry import change_issues, load_registry
from foundationctl.terraform import TerraformError
from foundationctl.validation import validate_customer, validate_exceptions

OK, INVALID, UNREADABLE = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="foundationctl", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    areas = parser.add_subparsers(dest="area", required=True)

    customer = areas.add_parser("customer").add_subparsers(dest="action", required=True)
    validate = customer.add_parser("validate", help="check configuration without contacting GCP")
    validate.add_argument("config", type=Path)
    validate.add_argument("--exceptions", type=Path)
    validate.add_argument("--json", action="store_true")

    register = customer.add_parser("register", help="prepare a customer's GitHub repository")
    register.add_argument("config", type=Path)
    register.add_argument("--owner", required=True, help="GitHub organization")
    register.add_argument("--contact", action="append", required=True, help="support email")
    register.add_argument("--apply", action="store_true", help="make the changes")

    registry = areas.add_parser("registry").add_subparsers(dest="action", required=True)
    entries = registry.add_parser("validate", help="check the list of customers")
    entries.add_argument("folder", type=Path)
    entries.add_argument("--previous", type=Path, help="the same folder before the change")
    compare = registry.add_parser("check", help="compare GitHub settings with the baseline")
    compare.add_argument("folder", type=Path)
    compare.add_argument("--customer", help="only this one")

    deploy = areas.add_parser("deploy").add_subparsers(dest="action", required=True)
    order = deploy.add_parser("order", help="show the stage order for a configuration")
    order.add_argument("config", type=Path)
    order.add_argument("--json", action="store_true")

    pipeline = areas.add_parser("pipeline", help="used by the reusable workflows").add_subparsers(
        dest="action", required=True
    )
    for action, text in {
        "context": "check configuration and name the identities to use",
        "plan": "create, check and store a plan",
        "approval": "confirm that the run was approved",
        "sources": "reject Terraform that could run outside review, before signing in",
        "apply": "apply the reviewed plan",
    }.items():
        command = pipeline.add_parser(action, help=text)
        command.add_argument("folder", type=Path)
        command.add_argument("root")

    scans = areas.add_parser("scan", help="used by the scan workflow; changes nothing")
    steps = scans.add_subparsers(dest="action", required=True)
    context = steps.add_parser("context", help="list the roots and name the identity to use")
    context.add_argument("folder", type=Path)
    context.add_argument("root", nargs="?", default="")
    drift = steps.add_parser("drift", help="compare one root with Google Cloud")
    drift.add_argument("folder", type=Path)
    drift.add_argument("root")
    drift.add_argument("result", type=Path)
    report = steps.add_parser("report", help="check the live organization and report everything")
    report.add_argument("folder", type=Path)
    report.add_argument("results", type=Path)
    verified = steps.add_parser("verify", help="prove that the deployed foundation works")
    verified.add_argument("folder", type=Path)
    return parser


def _emit(name: str, value: str) -> None:
    """Set a GitHub step output."""
    if "\n" in value or "\r" in value:
        raise PipelineError(f"output {name} must be a single line")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as handle:
        handle.write(f"{name}={value}\n")


def _run() -> Run:
    env = os.environ
    # A repeated attempt would reuse the first attempt's approval and records.
    if env["GITHUB_RUN_ATTEMPT"] != "1":
        raise PipelineError("re-running is not allowed; start a new run")
    if env["GITHUB_REF"] != "refs/heads/main":
        raise PipelineError("this runs only from main")
    return Run(
        run_id=env["GITHUB_RUN_ID"],
        commit=env["GITHUB_SHA"],
        framework_commit=env["FRAMEWORK_COMMIT"],
        actor=env["GITHUB_ACTOR"],
    )


def _scan(args: argparse.Namespace) -> None:
    env, run = os.environ, _run()
    if args.action == "context" and not args.root and not (args.folder / "pipeline.yaml").exists():
        # A new repository. If the file disappears later, no scan is recorded, which raises an
        # alert after a day.
        _emit("roots", "[]")
        _emit("targets", "[]")
        print("bootstrap has not finished: there is no pipeline.yaml, so nothing is scanned")
        return
    target = load_target(args.folder, getattr(args, "root", ""), scan=True)
    if args.action == "context":
        roots = roots_for(target.config)
        _emit("roots", json.dumps(list(roots)))
        # Each drift job signs in through the plan environment of its own function, so a
        # matrix entry names both. The environment is chosen before the job starts.
        stages = graph_for(target.config).stages
        targets = [
            {"root": root, "function": stages[stage].identity} for root, stage in roots.items()
        ]
        _emit("targets", json.dumps(targets))
        _emit("provider", target.provider)
        _emit("account", target.account("plan") if args.root else target.email("tf-verifier"))
        return
    token = env["GOOGLE_ACCESS_TOKEN"]
    if args.action == "drift":
        try:
            with tempfile.TemporaryDirectory(dir=env.get("RUNNER_TEMP")) as work:
                result = Pipeline(target, run, Storage(token), Path(work)).drift()
        except (PipelineError, CloudError, TerraformError) as error:
            failed = drift_result(args.root, "FAILED") | {"error": str(error)[:2000]}
            args.result.write_text(json.dumps(failed), encoding="utf-8")
            raise
        args.result.write_text(json.dumps(result), encoding="utf-8")
        print(f"{args.root}: {result['status']}")
        return

    now = datetime.now(UTC)
    storage = Storage(token)
    if args.action == "verify":
        items = verify.Verification(target, storage, Metrics(token), run).checks(now)
        record = verify.build(target, run, items, now)
        verify.store(target, storage, record)
        with Path(env["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as handle:
            handle.write(verify.summary(record))
        if record["outcome"] != "verified":
            raise PipelineError(f"the verification is {record['outcome']}; see the summary")
        print("the foundation is verified")
        return
    organization = f"organizations/{target.config.spec.organization.organization_id}"
    found = scan.live(target, storage, Inventory(token, organization), now)
    record = scan.build(target, run, args.results, found, now)
    # The record comes first. Alerts depend on it, and nothing after it may prevent it.
    scan.store(target, storage, record)
    text = scan.summary(target, record)
    with Path(env["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as handle:
        handle.write(text)
    github = GitHub(env["GITHUB_TOKEN"], env["GITHUB_API_URL"])
    done = f"Scan {record['scan_id']} was clean." if record["outcome"] == "clean" else None
    keep_issue(github, env["GITHUB_REPOSITORY"], scan.TITLE, text, done=done)
    if record["outcome"] != "clean":
        raise PipelineError(f"the scan is {record['outcome']}; see the summary")
    print("the scan is clean")


def _pipeline(args: argparse.Namespace) -> None:
    env, run = os.environ, _run()
    target = load_target(args.folder, args.root)
    customer_required = target.config.spec.approvals.customer_approver_required

    if args.action == "context":
        _emit("function", target.function)
        _emit("provider", target.provider)
        _emit("plan_account", target.account("plan"))
        _emit("apply_account", target.account("apply"))
        _emit("customer_approval", str(customer_required).lower())
        _emit("token_lifetime", f"{target.apply_token_seconds}s")
        return
    if args.action == "sources":
        folder = FRAMEWORK_ROOT / "roots" / args.root
        if not (folder / "main.tf").is_file():
            raise PipelineError(f"{args.root} is not available in framework {__version__}")
        sources.check(folder)
        print(f"{args.root}: uses only reviewed sources")
        return
    if args.action == "approval":
        approvers = confirm(
            GitHub(env["GITHUB_TOKEN"], env["GITHUB_API_URL"]),
            repository=env["GITHUB_REPOSITORY"],
            run_id=run.run_id,
            commit=run.commit,
            actors={run.actor, env["GITHUB_TRIGGERING_ACTOR"]},
            environment=f"apply-{target.function}",
            customer_required=customer_required,
        )
        _emit("approved_by", ",".join(approvers))
        print(f"approved by {', '.join(approvers)}")
        return

    with tempfile.TemporaryDirectory(dir=env.get("RUNNER_TEMP")) as work:
        pipeline = Pipeline(target, run, Storage(env["GOOGLE_ACCESS_TOKEN"]), Path(work))
        if args.action == "plan":
            result = pipeline.plan()
            with Path(env["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as handle:
                handle.write(summary(result))
            _emit("needs_apply", str(result["needs_apply"]).lower())
            _emit("manifest_sha256", result["manifest_sha256"])
        else:
            pipeline.apply(env["MANIFEST_SHA256"], [a for a in env["APPROVED_BY"].split(",") if a])
            print(f"{args.root}: applied and verified")


def _register(args: argparse.Namespace) -> None:
    github = GitHub(os.environ["GH_TOKEN"])
    request = Request(args.config, args.owner, tuple(args.contact), framework_commit())
    registration = Registration(github, request)
    if not args.apply:
        found = registration.prepare()
        what = "finish or repair" if found else "create"
        print(f"Everything needed exists. With --apply this would {what} {registration.name}.")
        return
    done, result = registration.run()
    print("\n".join(done))
    print(settings.summary({registration.customer: result}, []))
    print("Next: remove your own direct access to the repository, which GitHub gave its creator.")
    if result.findings or result.problems:
        raise RegisterError("the settings are not all confirmed; see above")


def _registry(args: argparse.Namespace) -> None:
    entries, issues = load_registry(args.folder)
    if args.action == "validate":
        if args.previous:
            before, _ = load_registry(args.previous)
            issues += change_issues(before, entries)
        if issues:
            raise RegisterError("\n".join(map(str, issues)))
        print(f"{len(entries)} customers are valid")
        return

    if args.customer:
        if args.customer not in entries:
            raise RegisterError(f"{args.customer} is not in the registry, or its entry is invalid")
        entries, issues = {args.customer: entries[args.customer]}, []
    github, env = GitHub(os.environ["GH_TOKEN"]), os.environ
    results = {
        key: settings.Settings(github, entry).check()
        for key, entry in entries.items()
        if entry["state"] != "DECOMMISSIONED"
    }
    if not args.customer:
        owners = {entry["repository"].partition("/")[0] for entry in entries.values()}
        for owner in sorted(owners):
            results[f"{owner} (organization)"] = settings.Owner(github, owner).check()
    text = settings.summary(results, [str(issue) for issue in issues])
    good = not issues and not any(r.findings or r.problems for r in results.values())
    if "GITHUB_STEP_SUMMARY" in env:
        with Path(env["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as handle:
            handle.write(text)
        job = GitHub(env["GITHUB_TOKEN"], env["GITHUB_API_URL"])
        done = "All settings match again." if good else None
        keep_issue(job, env["GITHUB_REPOSITORY"], settings.TITLE, text, done=done)
    else:
        print(text)
    if not good:
        raise RegisterError("some settings differ or could not be checked; see the summary")
    print("all settings match")


def _check(args: argparse.Namespace) -> tuple[CustomerFoundation | None, list[Issue]]:
    config, issues = validate_customer(load_yaml(args.config))
    if getattr(args, "exceptions", None):
        issues += validate_exceptions(load_yaml(args.exceptions), datetime.now(UTC).date())
    return config, issues


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    command = {"pipeline": _pipeline, "scan": _scan, "registry": _registry}.get(args.area)
    if args.action == "register":
        command = _register
    if command:
        try:
            command(args)
        except KeyError as error:
            print(f"error: missing setting {error}", file=sys.stderr)
            return UNREADABLE
        except (
            ApprovalError,
            CloudError,
            GitHubError,
            LoadError,
            PipelineError,
            RegisterError,
            sources.SourceError,
            TerraformError,
        ) as error:
            print(f"error: {error}", file=sys.stderr)
            return INVALID
        return OK
    try:
        config, issues = _check(args)
    except LoadError as error:
        print(f"error: {error}", file=sys.stderr)
        return UNREADABLE

    if issues or config is None:
        if args.json:
            print(json.dumps({"valid": False, "issues": [i.as_dict() for i in issues]}, indent=2))
        else:
            for issue in issues:
                print(issue, file=sys.stderr)
        return INVALID

    if args.action == "order":
        waves = graph_for(config).waves
        if args.json:
            print(json.dumps({"waves": waves}, indent=2))
        else:
            for index, wave in enumerate(waves, start=1):
                print(f"{index:>2}. {', '.join(wave)}")
    elif args.json:
        print(json.dumps({"valid": True, "issues": []}, indent=2))
    else:
        print(
            f"{config.metadata.customer_id}: offline checks passed. Live GCP checks were not run."
        )
    return OK


if __name__ == "__main__":
    sys.exit(main())
