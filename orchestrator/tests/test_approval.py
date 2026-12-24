from typing import Any

import pytest

from foundationctl.approval import ApprovalError, confirm

COMMIT = "a" * 40


def review(login: str, environment: str = "apply-iam", state: str = "approved") -> dict[str, Any]:
    return {
        "state": state,
        "user": {"login": login},
        "environments": [{"name": environment}],
        "comment": "",
    }


def pull(login: str = "author", commit: str = COMMIT, merged: str | None = "t") -> dict[str, Any]:
    return {"number": 7, "user": {"login": login}, "merge_commit_sha": commit, "merged_at": merged}


def written(author: str | None = "helper", committer: str | None = "web-flow") -> dict[str, Any]:
    def person(login: str | None) -> dict[str, str] | None:
        return {"login": login} if login else None

    return {"sha": "c" * 40, "author": person(author), "committer": person(committer)}


def check(
    history: Any,
    pulls: Any = None,
    customer: bool = False,
    commits: Any = None,
    merger: str | None = "merger",
) -> list[str]:
    def fetch(path: str) -> Any:
        if path.endswith("/approvals"):
            return history
        if "/pulls/7/commits" in path:
            return [written()] if commits is None else commits
        if path.endswith("/pulls/7"):
            return {"merged_by": {"login": merger} if merger else None}
        return [pull()] if pulls is None else pulls

    return confirm(
        fetch,
        repository="o/r",
        run_id="1",
        commit=COMMIT,
        actors={"Starter"},
        environment="apply-iam",
        customer_required=customer,
    )


def test_independent_reviewer_is_accepted() -> None:
    assert check([review("Reviewer")]) == ["reviewer"]


@pytest.mark.parametrize(
    "history",
    [
        [],  # what an environment without reviewers leaves behind
        [review("reviewer", "apply-gke")],
        [review("author")],
        [review("STARTER")],
        [review("reviewer", state="rejected")],
        [review("reviewer"), review("other", state="rejected")],
        [review("reviewer", state="pending")],
        [{"unexpected": True}],
        {"message": "Not Found"},
        None,
    ],
)
def test_everything_else_is_refused(history: Any) -> None:
    with pytest.raises(ApprovalError):
        check(history)


@pytest.mark.parametrize("pulls", [[], [pull(merged=None)], [pull(commit="b" * 40)]])
def test_change_must_come_from_a_merged_pull_request(pulls: Any) -> None:
    with pytest.raises(ApprovalError, match="pull request"):
        check([review("reviewer")], pulls)


def test_customer_approval_needs_a_second_person() -> None:
    ours = review("reviewer")
    assert check([ours, review("client", "customer-approval")], customer=True) == [
        "client",
        "reviewer",
    ]
    for history in ([ours], [ours, review("reviewer", "customer-approval")]):
        with pytest.raises(ApprovalError, match="customer"):
            check(history, customer=True)


@pytest.mark.parametrize(
    ("commits", "who"),
    [
        ([written("reviewer")], "a commit author"),
        ([written("helper", "reviewer")], "a committer"),
        ([written(), written("Reviewer")], "an author of a later commit"),
    ],
)
def test_anyone_who_wrote_a_commit_cannot_approve(commits: Any, who: str) -> None:
    with pytest.raises(ApprovalError, match="nobody independent"):
        check([review("reviewer")], commits=commits)
    assert who


def test_person_who_merged_cannot_approve() -> None:
    with pytest.raises(ApprovalError, match="nobody independent"):
        check([review("merger")])


@pytest.mark.parametrize(
    ("commits", "merger"),
    [([written(None)], "merger"), ([written("helper", None)], "merger"), ([written()], None)],
)
def test_unknown_people_fail_closed(commits: Any, merger: str | None) -> None:
    with pytest.raises(ApprovalError, match="not a known GitHub user"):
        check([review("reviewer")], commits=commits, merger=merger)


def test_too_many_commits_fail_closed() -> None:
    with pytest.raises(ApprovalError, match="too many commits"):
        check([review("reviewer")], commits=[written()] * 100)
