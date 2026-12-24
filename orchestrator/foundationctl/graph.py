"""Stage ordering. The rules are described in docs/architecture/03-dependency-graph.md."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from foundationctl.models import CustomerFoundation


class GraphError(ValueError):
    """The stage definitions or the selection of stages are invalid."""


class Status(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class Stage:
    number: int
    name: str
    identity: str | None
    needs: tuple[str, ...] = ()
    # Dependencies that must be switched on, not merely satisfied by being off.
    needs_enabled: tuple[str, ...] = ()
    optional: bool = False


STAGES: tuple[Stage, ...] = (
    Stage(0, "discovery", None),
    Stage(1, "bootstrap", None, ("discovery",)),
    Stage(2, "hierarchy", "organization", ("bootstrap",)),
    Stage(3, "org-policy", "orgpolicy", ("hierarchy",)),
    Stage(4, "projects", "organization", ("org-policy",)),
    Stage(5, "iam", "iam", ("projects",)),
    Stage(6, "audit-kms", "security", ("iam",)),
    Stage(7, "networking", "networking", ("audit-kms",)),
    Stage(8, "security", "security", ("audit-kms",)),
    Stage(9, "monitoring", "observability", ("audit-kms", "security")),
    Stage(10, "finops", "finops", ("projects", "iam")),
    Stage(11, "gke", "gke", ("networking", "security"), optional=True),
    Stage(12, "backup", "backup", ("gke",), needs_enabled=("gke",), optional=True),
    Stage(
        13,
        "verification",
        "verifier",
        ("networking", "security", "monitoring", "finops", "gke", "backup"),
    ),
    Stage(14, "compliance", "verifier", ("verification",)),
)

# Terraform root to the stage it belongs to. bootstrap/main.tf holds the same list.
ROOTS = {
    "hierarchy": "hierarchy",
    "org-policy": "org-policy",
    "projects": "projects",
    "iam": "iam",
    "audit-kms": "audit-kms",
    "networking/prod": "networking",
    "networking/nonprod": "networking",
    "security": "security",
    "monitoring": "monitoring",
    "finops": "finops",
    "gke/prod": "gke",
    "gke/nonprod": "gke",
    "backup": "backup",
}


class StageGraph:
    def __init__(self, stages: Iterable[Stage] = STAGES, disabled: Iterable[str] = ()) -> None:
        definitions = tuple(stages)
        self._all = {stage.name: stage for stage in definitions}
        if len(self._all) != len(definitions):
            raise GraphError("stage names must be unique")
        off = set(disabled)
        if unknown := off - self._all.keys():
            raise GraphError(f"unknown stages: {', '.join(sorted(unknown))}")
        for name in sorted(off):
            if not self._all[name].optional:
                raise GraphError(f"{name} is mandatory and cannot be disabled")
        for stage in definitions:
            for need in (*stage.needs, *stage.needs_enabled):
                if need not in self._all:
                    raise GraphError(f"{stage.name} needs unknown stage {need}")
            if stage.name not in off and (missing := off & set(stage.needs_enabled)):
                raise GraphError(f"{stage.name} needs {', '.join(sorted(missing))} to be enabled")
        self.stages = {name: stage for name, stage in self._all.items() if name not in off}
        self._needs = {
            name: {need for need in (*stage.needs, *stage.needs_enabled) if need in self.stages}
            for name, stage in self.stages.items()
        }
        self.waves = self._resolve()

    def _sorted(self, names: Iterable[str]) -> tuple[str, ...]:
        return tuple(sorted(names, key=lambda name: (self.stages[name].number, name)))

    def _resolve(self) -> tuple[tuple[str, ...], ...]:
        remaining = {name: set(needs) for name, needs in self._needs.items()}
        waves: list[tuple[str, ...]] = []
        while remaining:
            free = [name for name, needs in remaining.items() if not needs]
            if not free:
                raise GraphError(f"dependency cycle among: {', '.join(sorted(remaining))}")
            waves.append(self._sorted(free))
            for name in free:
                del remaining[name]
            for needs in remaining.values():
                needs.difference_update(free)
        return tuple(waves)

    def _check(self, names: Iterable[str]) -> None:
        if unknown := set(names) - self.stages.keys():
            raise GraphError(f"unknown or disabled stages: {', '.join(sorted(unknown))}")

    def ready(self, statuses: Mapping[str, Status]) -> tuple[str, ...]:
        """Stages that may start now, never two with the same identity at once."""
        self._check(statuses)
        busy = {
            self.stages[name].identity
            for name, value in statuses.items()
            if value is Status.RUNNING
        }
        chosen: list[str] = []
        for name in self._sorted(self.stages):
            if statuses.get(name, Status.PENDING) is not Status.PENDING:
                continue
            if any(statuses.get(need) is not Status.SUCCEEDED for need in self._needs[name]):
                continue
            identity = self.stages[name].identity
            if identity is not None and identity in busy:
                continue
            busy.add(identity)
            chosen.append(name)
        return tuple(chosen)

    def downstream(self, name: str) -> tuple[str, ...]:
        """Every stage that depends on this one, directly or not."""
        self._check([name])
        found: set[str] = set()
        frontier = {name}
        while frontier:
            frontier = {s for s, needs in self._needs.items() if needs & frontier} - found
            found |= frontier
        return self._sorted(found)

    def upstream(self, name: str) -> tuple[str, ...]:
        """Every stage this one depends on, directly or not."""
        self._check([name])
        return self._sorted(s for s in self.stages if name in self.downstream(s))

    def blocked(self, statuses: Mapping[str, Status]) -> tuple[str, ...]:
        """Stages that cannot run because something before them failed."""
        self._check(statuses)
        failed = [name for name, value in statuses.items() if value is Status.FAILED]
        return self._sorted({later for name in failed for later in self.downstream(name)})


def graph_for(config: CustomerFoundation) -> StageGraph:
    """GKE is the only workload version 1 can back up, so backup follows it."""
    return StageGraph(disabled=() if config.spec.gke.enabled else ("gke", "backup"))


def roots_for(config: CustomerFoundation) -> dict[str, str]:
    """The roots this customer uses. A cluster exists only for the environments listed."""
    stages = graph_for(config).stages
    clusters = {f"gke/{environment}" for environment in config.spec.gke.environments}
    return {
        root: stage
        for root, stage in ROOTS.items()
        if stage in stages and (stage != "gke" or root in clusters)
    }
