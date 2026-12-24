from typing import Any

import pytest

from foundationctl.graph import STAGES, GraphError, Stage, StageGraph, Status, graph_for, roots_for
from foundationctl.models import CustomerFoundation

DONE = Status.SUCCEEDED


def through(number: int) -> dict[str, Status]:
    return {stage.name: DONE for stage in STAGES if stage.number <= number}


def test_full_order() -> None:
    assert StageGraph().waves == (
        ("discovery",),
        ("bootstrap",),
        ("hierarchy",),
        ("org-policy",),
        ("projects",),
        ("iam",),
        ("audit-kms", "finops"),
        ("networking", "security"),
        ("monitoring", "gke"),
        ("backup",),
        ("verification",),
        ("compliance",),
    )


def test_policies_come_before_projects() -> None:
    assert "projects" in StageGraph().downstream("org-policy")


def test_gke_disabled(customer: dict[str, Any]) -> None:
    customer["spec"]["gke"] = {"enabled": False}
    config = CustomerFoundation.model_validate(customer)
    graph = graph_for(config)
    assert not {"gke", "backup"} & graph.stages.keys()
    assert "verification" in graph.stages
    assert not {"gke/prod", "gke/nonprod", "backup"} & roots_for(config).keys()


def test_only_listed_clusters_have_a_root(customer: dict[str, Any]) -> None:
    """Otherwise backup would wait for a cluster that is never built."""
    roots = roots_for(CustomerFoundation.model_validate(customer))
    assert "gke/prod" in roots
    assert "gke/nonprod" not in roots
    assert "networking/nonprod" in roots


def test_backup_cannot_run_without_gke() -> None:
    with pytest.raises(GraphError, match="backup needs gke"):
        StageGraph(disabled=["gke"])


def test_mandatory_stage_cannot_be_disabled() -> None:
    with pytest.raises(GraphError, match="mandatory"):
        StageGraph(disabled=["org-policy"])


@pytest.mark.parametrize(
    ("stages", "message"),
    [
        ([Stage(1, "a", None, ("b",)), Stage(2, "b", None, ("a",))], "cycle among: a, b"),
        ([Stage(1, "a", None, ("a",))], "cycle among: a"),
        ([Stage(1, "a", None, ("ghost",))], "unknown stage ghost"),
        ([Stage(1, "a", None), Stage(2, "a", None)], "unique"),
    ],
)
def test_invalid_graphs(stages: list[Stage], message: str) -> None:
    with pytest.raises(GraphError, match=message):
        StageGraph(stages)


def test_unknown_disabled_stage() -> None:
    with pytest.raises(GraphError, match="unknown stages: ghost"):
        StageGraph(disabled=["ghost"])


def test_ready_starts_independent_stages_together() -> None:
    graph = StageGraph()
    assert graph.ready({}) == ("discovery",)
    assert graph.ready(through(5)) == ("audit-kms", "finops")
    assert graph.ready(through(6)) == ("networking", "security", "finops")


def test_ready_never_shares_an_identity() -> None:
    stages = [Stage(1, "a", "same"), Stage(2, "b", "same"), Stage(3, "c", "other")]
    graph = StageGraph(stages)
    assert graph.ready({}) == ("a", "c")
    assert graph.ready({"a": Status.RUNNING}) == ("c",)
    assert graph.ready({"a": DONE}) == ("b", "c")


def test_failed_optional_stage_blocks_verification() -> None:
    """Switched off counts as satisfied. Failed does not."""
    statuses = through(10) | {"gke": Status.FAILED}
    assert StageGraph().ready(statuses) == ()
    assert StageGraph().blocked(statuses) == ("backup", "verification", "compliance")


def test_failure_leaves_independent_stages_alone() -> None:
    statuses = through(6) | {"networking": Status.FAILED}
    assert StageGraph().ready(statuses) == ("security", "finops")


def test_unknown_status_is_rejected() -> None:
    with pytest.raises(GraphError, match="ghost"):
        StageGraph().ready({"ghost": DONE})
