"""Proof that a run was approved.

GitHub creates a missing environment on first use, without any reviewers. A missing or
misconfigured environment would therefore let an apply start unapproved, so the apply job
checks the run's own approval history before it asks for cloud credentials.
"""

from collections.abc import Callable
from typing import Any

CUSTOMER_ENVIRONMENT = "customer-approval"

Fetch = Callable[[str], Any]


class ApprovalError(Exception):
    """The run is not approved, or approval could not be confirmed."""


def _approvers(history: Any, environment: str) -> set[str]:
    """Logins that approved this environment. Any rejection cancels the approvals."""
    found: set[str] = set()
    for review in history:
        if environment not in {item["name"] for item in review["environments"]}:
            continue
        if review["state"] != "approved":
            raise ApprovalError(f"{environment} has a review in state {review['state']}")
        found.add(review["user"]["login"].lower())
    return found


# GitHub's own account, which commits merges and web edits on behalf of a person.
GITHUB_COMMITTER = "web-flow"
# GitHub lists at most 250 commits of a pull request.
MOST_COMMITS = 250


def _login(person: Any, what: str) -> str:
    if not person or not person.get("login"):
        # A commit by an address that belongs to no GitHub account could be anybody,
        # the approver included, so it cannot be told apart.
        raise ApprovalError(f"the {what} is not a known GitHub user")
    return str(person["login"]).lower()


def _commits(fetch: Fetch, repository: str, number: int) -> list[Any]:
    found: list[Any] = []
    for page in range(1, MOST_COMMITS // 100 + 2):
        batch = fetch(f"/repos/{repository}/pulls/{number}/commits?per_page=100&page={page}")
        found += batch
        if len(batch) < 100:
            return found
    raise ApprovalError(f"pull request {number} has too many commits to check who wrote them")


def _authors(fetch: Fetch, repository: str, pulls: Any, commit: str) -> set[str]:
    """Everyone who wrote, committed, opened or merged the change."""
    merged = [p for p in pulls if p["merged_at"] and p["merge_commit_sha"] == commit]
    if not merged:
        raise ApprovalError("this commit was not merged through a pull request")
    found: set[str] = set()
    for pull in merged:
        found.add(_login(pull["user"], "author of the pull request"))
        detail = fetch(f"/repos/{repository}/pulls/{pull['number']}")
        found.add(_login(detail["merged_by"], "person who merged"))
        for item in _commits(fetch, repository, pull["number"]):
            found.add(_login(item["author"], f"author of commit {item['sha'][:12]}"))
            committer = _login(item["committer"], f"committer of commit {item['sha'][:12]}")
            if committer != GITHUB_COMMITTER:
                found.add(committer)
    return found


def confirm(
    fetch: Fetch,
    *,
    repository: str,
    run_id: str,
    commit: str,
    actors: set[str],
    environment: str,
    customer_required: bool,
) -> list[str]:
    """Return who approved, or raise. Nobody who wrote, merged or started the change counts."""
    try:
        history = fetch(f"/repos/{repository}/actions/runs/{run_id}/approvals")
        pulls = fetch(f"/repos/{repository}/commits/{commit}/pulls")
        involved = {actor.lower() for actor in actors} | _authors(fetch, repository, pulls, commit)
        reviewers = _approvers(history, environment) - involved
        if not reviewers:
            raise ApprovalError(f"nobody independent approved {environment}")
        if customer_required:
            customers = _approvers(history, CUSTOMER_ENVIRONMENT) - involved
            # Two different people are needed, even if one person can approve both.
            if not customers or len(customers | reviewers) < 2:
                raise ApprovalError("a separate customer approval is required")
            reviewers |= customers
    except (KeyError, TypeError, AttributeError):
        raise ApprovalError("GitHub returned an unexpected approval format") from None
    return sorted(reviewers)
