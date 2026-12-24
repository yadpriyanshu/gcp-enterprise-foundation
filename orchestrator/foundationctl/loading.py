"""Strict YAML loading and JSON Schema checks."""

import json
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from foundationctl.issues import Issue

FRAMEWORK_ROOT = Path(__file__).resolve().parents[2]
MAX_FILE_BYTES = 1_000_000


class LoadError(Exception):
    """The file cannot be read as a single YAML mapping."""


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys, which YAML would silently overwrite."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise LoadError(f"duplicate key {key!r} on line {key_node.start_mark.line + 1}")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)

    def compose_node(self, parent: yaml.Node | None, index: Any) -> yaml.Node:
        # Anchors make review harder and allow exponential expansion.
        if self.check_event(yaml.AliasEvent):
            raise LoadError("YAML aliases are not allowed")
        return super().compose_node(parent, index)


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise LoadError(f"{path} is larger than {MAX_FILE_BYTES} bytes")
        with path.open(encoding="utf-8") as handle:
            data = yaml.load(handle, Loader=_StrictLoader)  # noqa: S506 - subclass of SafeLoader
    except (OSError, UnicodeDecodeError) as error:
        raise LoadError(f"cannot read {path}: {error}") from error
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        where = f" near line {mark.line + 1}" if mark else ""
        # The parser's own message can quote file content, so it is not repeated.
        raise LoadError(f"{path} is not valid YAML{where}") from None
    if not isinstance(data, dict):
        raise LoadError(f"{path} must contain one YAML mapping")
    return data


def load_schema(name: str) -> dict[str, Any]:
    text = (FRAMEWORK_ROOT / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8")
    schema: dict[str, Any] = json.loads(text)
    return schema


def _describe(error: ValidationError) -> str:
    """Explain the failure without echoing the value, which could be a secret."""
    rule: Any = error.validator_value
    schema: Any = error.schema
    instance: Any = error.instance
    match error.validator:
        case "additionalProperties":
            known = schema.get("properties", {})
            extra = sorted(str(key) for key in instance if key not in known)
            return f"unknown field: {', '.join(extra)}"
        case "required":
            missing = [key for key in rule if key not in instance]
            return f"missing field: {', '.join(missing)}"
        case "enum":
            return f"must be one of: {', '.join(map(str, rule))}"
        case _:
            return f"must satisfy {error.validator}: {rule}"


def schema_issues(name: str, data: dict[str, Any]) -> list[Issue]:
    validator = Draft202012Validator(load_schema(name))
    found = {
        Issue("SCHEMA", ".".join(map(str, error.absolute_path)), _describe(error))
        for error in validator.iter_errors(data)
    }
    return sorted(found)
