import shutil
from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from fake_gcp import FakeGcp
from harness import Harness

from foundationctl.loading import FRAMEWORK_ROOT, load_yaml


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Start the slowest tests first. The provider waits between project and access changes."""
    items.sort(
        key=lambda item: (
            item.path.name
            not in (
                "test_projects.py",
                "test_iam.py",
                "test_networking.py",
                "test_security.py",
                "test_monitoring.py",
                "test_finops.py",
                "test_audit_kms.py",
                "test_gke.py",
                "test_backup.py",
                "test_drift.py",
            )
        )
    )


EXAMPLE = FRAMEWORK_ROOT / "examples" / "customers" / "customer-a.yaml"
_DATA = load_yaml(EXAMPLE)


@pytest.fixture
def customer() -> dict[str, Any]:
    return deepcopy(_DATA)


@pytest.fixture
def exception() -> dict[str, Any]:
    return {
        "id": "EXC-0001",
        "control": "storage.publicAccessPrevention",
        "scope": "projects/example-public-site",
        "justification": "Public website assets",
        "owner": "customer-web-team",
        "approved_by": "security-reviewer",
        "approval_reference": "PR-42",
        "approved_on": "2027-01-10",
        "expires_on": "2027-04-10",
    }


@pytest.fixture
def gcs() -> Iterator[FakeGcp]:
    fake = FakeGcp()
    yield fake
    fake.close()


@pytest.fixture
def h(tmp_path: Path, gcs: FakeGcp) -> Harness:
    """The pipeline with throwaway roots that contain no resources."""
    roots = tmp_path / "roots"
    shutil.copytree(FRAMEWORK_ROOT / "tests/fixtures/roots", roots)
    return Harness(tmp_path, gcs, roots)


@pytest.fixture
def real(tmp_path: Path, gcs: FakeGcp) -> Harness:
    """The pipeline with the framework's own roots."""
    return Harness(tmp_path, gcs, FRAMEWORK_ROOT / "roots")
