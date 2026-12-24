import json
from pathlib import Path

import pytest

from foundationctl.cli import main
from foundationctl.loading import FRAMEWORK_ROOT, LoadError, load_yaml

EXAMPLE = str(FRAMEWORK_ROOT / "examples" / "customers" / "customer-a.yaml")


def test_validate_says_live_checks_were_not_run(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["customer", "validate", EXAMPLE]) == 0
    assert "Live GCP checks were not run" in capsys.readouterr().out


def test_order_as_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["deploy", "order", EXAMPLE, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["waves"][0] == ["discovery"]


def test_invalid_configuration(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("kind: CustomerFoundation\n")
    assert main(["customer", "validate", str(path), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["valid"] is False


def test_invalid_exceptions_fail_a_valid_customer(tmp_path: Path) -> None:
    path = tmp_path / "exceptions.yaml"
    path.write_text("exceptions: [{}]\n")
    assert main(["customer", "validate", EXAMPLE, "--exceptions", str(path)]) == 1


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("a: 1\na: 2\n", "duplicate key"),
        ("a: &x 1\nb: *x\n", "aliases"),
        ("- 1\n", "mapping"),
        ("", "mapping"),
        ("a: [1\n", "not valid YAML"),
        ("a: !!python/object/apply:os.system ['true']\n", "not valid YAML"),
    ],
)
def test_unsafe_yaml(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "file.yaml"
    path.write_text(content)
    with pytest.raises(LoadError, match=message):
        load_yaml(path)
    assert main(["customer", "validate", str(path)]) == 2


def test_missing_file() -> None:
    assert main(["customer", "validate", "does-not-exist.yaml"]) == 2
