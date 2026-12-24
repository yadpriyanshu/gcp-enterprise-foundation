from datetime import date
from typing import Any

import pytest
from pydantic import BaseModel

from foundationctl.loading import FRAMEWORK_ROOT, load_schema, load_yaml
from foundationctl.models import CustomerFoundation, SecurityExceptions
from foundationctl.validation import load_controls, validate_customer, validate_exceptions

TODAY = date(2027, 2, 1)


def put(data: dict[str, Any], path: str, value: Any) -> None:
    *parents, last = path.split(".")
    for key in parents:
        data = data[key]
    data[last] = value


def codes(data: dict[str, Any]) -> set[str]:
    return {issue.code for issue in validate_customer(data)[1]}


def test_example_is_valid(customer: dict[str, Any]) -> None:
    config, issues = validate_customer(customer)
    assert issues == []
    assert config is not None


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("metadata.customer_id", "Customer_A"),
        ("metadata.customer_id", "a"),
        ("metadata.customer_id", "ends-with-"),
        ("spec.organization.organization_id", 123456789012),
        ("spec.organization.billing_account_id", "wrong"),
        ("spec.regions.allowed", []),
        ("spec.network.profile", "hub_spoke"),
        ("spec.finops.budget_amount", 0),
        ("spec.finops.budget_amount", True),
        ("spec.finops.currency", "rupees"),
        ("spec.finops.alert_emails", [f"a{n}@example.com" for n in range(6)]),
        ("spec.backup.retention_days", 1),
        ("spec.monitoring.alert_emails", []),
        ("spec.monitoring.alert_emails", ["not-an-address"]),
        ("spec.access", {"groups": {}, "break_glass_accounts": ["*"]}),
    ],
)
def test_schema_rejects(customer: dict[str, Any], path: str, value: Any) -> None:
    put(customer, path, value)
    assert codes(customer) == {"SCHEMA"}


@pytest.mark.parametrize(
    "path",
    [
        "spec.security.organization_policies",
        "spec.security.cloud_kms",
        "spec.security.security_command_center",
        "spec.network.private_google_access",
        "spec.gke.private_nodes",
        "spec.gke.workload_identity",
        "spec.identity",
    ],
)
def test_mandatory_controls_cannot_be_configured(customer: dict[str, Any], path: str) -> None:
    """The configuration half of SEC-02."""
    put(customer, path, False)
    _, issues = validate_customer(customer)
    assert [issue.code for issue in issues] == ["SCHEMA"]
    assert path.rsplit(".", 1)[1] in issues[0].message


def test_missing_section_is_named(customer: dict[str, Any]) -> None:
    del customer["spec"]["network"]
    _, issues = validate_customer(customer)
    assert "network" in issues[0].message


def test_enabled_gke_needs_location(customer: dict[str, Any]) -> None:
    del customer["spec"]["gke"]["location"]
    assert codes(customer) == {"SCHEMA"}


@pytest.mark.parametrize(
    ("path", "value", "code"),
    [
        # NET-01: overlap between environments, inside one, and with external networks.
        ("spec.network.environments.nonprod.cidrs", ["10.0.128.0/20"], "CIDR_OVERLAP"),
        ("spec.network.environments.prod.cidrs", ["10.0.0.0/16", "10.0.1.0/24"], "CIDR_OVERLAP"),
        ("spec.network.connected_external_cidrs", ["10.0.0.0/8"], "CIDR_OVERLAP"),
        ("spec.network.environments.prod.cidrs", ["10.0.0.1/16"], "CIDR_INVALID"),
        ("spec.network.environments.prod.cidrs", ["10.0.0.0/40"], "CIDR_INVALID"),
        ("spec.network.environments.prod.cidrs", ["8.8.8.0/24"], "CIDR_PUBLIC"),
        ("spec.regions.primary", "us-central1", "REGION"),
        ("spec.gke.location", "us-central1", "REGION"),
        ("spec.regions.allowed", ["asia-south1"], "REGION"),
        ("spec.regions.primary", "asia-south2", "REGION"),
        ("spec.finops.export_location", "asia-south2", "REGION"),
        ("spec.finops.export_location", "us-central1", "REGION"),
        ("spec.finops.alert_thresholds", [1.0, 0.5], "BUDGET"),
        ("spec.finops.alert_thresholds", [0.5, 0.5], "BUDGET"),
        ("metadata.framework_version", "0.2.0", "VERSION"),
        ("metadata.framework_version", "1.0.0", "VERSION"),
    ],
)
def test_meaning_is_checked(customer: dict[str, Any], path: str, value: Any, code: str) -> None:
    put(customer, path, value)
    assert codes(customer) == {code}


def test_cost_data_can_go_to_another_region(customer: dict[str, Any]) -> None:
    put(customer, "spec.regions.primary", "asia-south2")
    put(customer, "spec.gke.location", "asia-south2")
    put(customer, "spec.finops.export_location", "asia-south1")
    put(customer, "spec.backup.location", "asia-south1")
    assert codes(customer) == set()


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("spec.gke.node_pools.general.min_nodes", 0),
        ("spec.gke.node_pools.general.min_nodes", 10),
        # 128 nodes fit the pod range, and three more are needed during an upgrade.
        ("spec.gke.node_pools.general.max_nodes", 126),
        ("spec.network.environments.prod.subnets.gke.range", "10.0.16.0/28"),
        ("spec.network.environments.prod.subnets.gke.region", "asia-south2"),
        ("spec.network.environments.prod.subnets.gke.secondary_ranges", {"pods": "10.0.128.0/17"}),
        ("spec.network.environments.prod.subnets", {"app": {"range": "10.0.0.0/20"}}),
    ],
)
def test_cluster_must_fit_its_network(customer: dict[str, Any], path: str, value: Any) -> None:
    put(customer, path, value)
    assert codes(customer) == {"GKE"}


def test_largest_cluster_that_fits(customer: dict[str, Any]) -> None:
    put(customer, "spec.gke.node_pools.general.max_nodes", 125)
    assert codes(customer) == set()


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("admin_access", "public"),
        ("environments", ["test"]),
        ("node_pools", {}),
        ("maintenance_window", {"days": ["SA"], "start_time": "18:00", "hours": 3}),
        ("allowed_images", ["**"]),
        ("allowed_images", ["docker.io/**/x"]),
        ("private_nodes", False),
    ],
)
def test_cluster_settings_have_limits(customer: dict[str, Any], setting: str, value: Any) -> None:
    put(customer, f"spec.gke.{setting}", value)
    assert codes(customer) == {"SCHEMA"}


def test_adjacent_ranges_do_not_overlap(customer: dict[str, Any]) -> None:
    customer["spec"]["network"]["environments"]["prod"]["cidrs"] = ["10.0.0.0/17", "10.0.128.0/17"]
    assert codes(customer) == set()


@pytest.mark.parametrize("profile", ["BUSINESS", "CRITICAL"])
def test_higher_profiles_need_cross_region(customer: dict[str, Any], profile: str) -> None:
    customer["spec"]["backup"] = {"profile": profile, "cross_region": False, "retention_days": 7}
    assert codes(customer) == {"BACKUP"}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, set()),
        ({"retention_days": 360}, set()),
        ({"profile": "BUSINESS", "retention_days": 60}, set()),
        ({"profile": "BUSINESS", "retention_days": 61}, {"BACKUP"}),
        ({"profile": "CRITICAL", "retention_days": 16}, {"BACKUP"}),
        ({"delete_lock_days": 31}, {"BACKUP"}),
        ({"delete_lock_days": 91}, {"SCHEMA"}),
        ({"retention_days": 361}, {"SCHEMA"}),
        ({"location": "asia-south1"}, {"REGION"}),
        ({"location": "us-central1"}, {"REGION"}),
        ({"cross_region": False}, {"REGION"}),
    ],
)
def test_backup_settings(
    customer: dict[str, Any], change: dict[str, Any], expected: set[str]
) -> None:
    customer["spec"]["backup"] |= change
    assert codes(customer) == expected


def test_cross_region_backup_needs_a_place(customer: dict[str, Any]) -> None:
    del customer["spec"]["backup"]["location"]
    assert codes(customer) == {"REGION"}


@pytest.mark.parametrize(
    "secret",
    ["ghp_" + "a" * 36, "AIza" + "b" * 35, "-----BEGIN PRIVATE KEY-----", "password: hunter2"],
    ids=["github", "google", "private-key", "password"],
)
def test_credentials_are_reported_but_never_echoed(customer: dict[str, Any], secret: str) -> None:
    customer["metadata"]["customer_name"] = secret
    _, issues = validate_customer(customer)
    assert "CREDENTIAL" in {issue.code for issue in issues}
    assert all(secret not in str(issue) for issue in issues)


def test_schema_errors_do_not_echo_values(customer: dict[str, Any]) -> None:
    customer["spec"]["organization"]["billing_account_id"] = "sensitive-value"
    assert all("sensitive-value" not in str(issue) for issue in validate_customer(customer)[1])


def exception_codes(*items: dict[str, Any]) -> set[str]:
    return {issue.code for issue in validate_exceptions({"exceptions": list(items)}, TODAY)}


def test_valid_exception(exception: dict[str, Any]) -> None:
    assert exception_codes(exception) == set()


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("scope", "organizations/123456789012", "SCHEMA"),
        ("scope", "projects/*", "SCHEMA"),
        ("justification", "", "SCHEMA"),
        ("expires_on", "2027-13-01", "MODEL"),
        ("control", "made.up", "EXCEPTION_CONTROL"),
        ("control", "iam.disableServiceAccountKeyCreation", "EXCEPTION_FORBIDDEN"),
        ("control", "foundation.auditLogRouting", "EXCEPTION_FORBIDDEN"),
        ("approved_by", "Customer-Web-Team", "EXCEPTION_APPROVAL"),
        ("expires_on", "2027-02-01", "EXCEPTION_EXPIRED"),
        ("expires_on", "2027-04-11", "EXCEPTION_DATE"),
        ("approved_on", "2027-02-02", "EXCEPTION_DATE"),
    ],
)
def test_bad_exception(exception: dict[str, Any], field: str, value: str, code: str) -> None:
    assert exception_codes(exception | {field: value}) == {code}


def test_duplicate_exception_id(exception: dict[str, Any]) -> None:
    assert exception_codes(exception, exception) == {"EXCEPTION_DUPLICATE"}


def test_controls_that_can_never_be_excepted() -> None:
    controls = load_controls()
    for name in (
        "iam.disableServiceAccountKeyCreation",
        "foundation.statePublicAccess",
        "foundation.auditLogRouting",
        "foundation.federationIdentityConditions",
    ):
        assert controls[name] is False


def _assert_same_fields(
    schema: dict[str, Any], node: dict[str, Any], model: type[BaseModel]
) -> None:
    if "$ref" in node:
        node = schema["$defs"][node["$ref"].rsplit("/", 1)[1]]
    assert node["additionalProperties"] is False
    assert set(node["properties"]) == set(model.model_fields), model.__name__
    required = {name for name, field in model.model_fields.items() if field.is_required()}
    assert required <= set(node.get("required", [])), model.__name__
    for name, field in model.model_fields.items():
        if isinstance(field.annotation, type) and issubclass(field.annotation, BaseModel):
            _assert_same_fields(schema, node["properties"][name], field.annotation)


def test_schema_and_models_agree() -> None:
    schema = load_schema("customer")
    _assert_same_fields(schema, schema, CustomerFoundation)
    schema = load_schema("exceptions")
    assert set(schema["properties"]) == set(SecurityExceptions.model_fields)


@pytest.mark.parametrize(
    "hierarchy",
    [
        {"display_names": {"security": "Bootstrap"}},
        {"display_names": {"security": "networking"}},
        {"additional_folders": {"security": {"display_name": "Other"}}},
        {"additional_folders": {"extra": {"display_name": "PRODUCTION"}}},
        {
            "additional_folders": {
                "one": {"display_name": "Payments", "parent": "production"},
                "two": {"display_name": "payments", "parent": "production"},
            }
        },
    ],
)
def test_folder_conflicts(customer: dict[str, Any], hierarchy: dict[str, Any]) -> None:
    put(customer, "spec.hierarchy", hierarchy)
    assert codes(customer) == {"FOLDER"}


@pytest.mark.parametrize(
    "hierarchy",
    [
        {"display_names": {"bootstrap": "Mine"}},
        {"display_names": {"security": "R&D"}},
        {"additional_folders": {"extra": {"display_name": "Extra", "parent": "bootstrap"}}},
        {"additional_folders": {"extra": {"display_name": "Extra", "parent": "other"}}},
    ],
)
def test_folder_schema(customer: dict[str, Any], hierarchy: dict[str, Any]) -> None:
    put(customer, "spec.hierarchy", hierarchy)
    assert codes(customer) == {"SCHEMA"}


def test_same_folder_name_under_different_parents(customer: dict[str, Any]) -> None:
    folders = {
        "prod-payments": {"display_name": "Payments", "parent": "production"},
        "dev-payments": {"display_name": "Payments", "parent": "nonproduction"},
    }
    put(customer, "spec.hierarchy", {"additional_folders": folders})
    assert codes(customer) == set()


def test_one_exception_per_control_and_scope(exception: dict[str, Any]) -> None:
    other = exception | {"id": "EXC-0002"}
    assert exception_codes(exception, other) == {"EXCEPTION_DUPLICATE"}


def test_every_constraint_has_a_known_rule() -> None:
    controls = load_yaml(FRAMEWORK_ROOT / "baselines" / "controls.yaml")["controls"]
    rules = {"enforce", "deny_all", "allow", "allowed_regions", "own_directory", "gke_deployer"}
    enforced = [control for control in controls.values() if "constraint" in control]
    assert {control["rule"] for control in enforced} == rules
    assert len({control["constraint"] for control in enforced}) == len(enforced)


@pytest.mark.parametrize(
    ("key", "change"),
    [
        ("shop", {"folder": "missing"}),
        ("kms", {}),
        ("fin", {}),
        ("stat", {}),
        ("sslproxy", {}),
        ("a-rather-long-key", {}),
    ],
)
def test_project_rules(customer: dict[str, Any], key: str, change: dict[str, Any]) -> None:
    project = {
        "display_name": "Web shop",
        "folder": "production",
        "environment": "prod",
        "application": "shop",
    }
    customer["spec"]["projects"]["additional"] = {"web": project}
    assert codes(customer) == set()
    customer["spec"]["projects"]["additional"] = {key: project | change}
    assert codes(customer) == {"PROJECT"}


@pytest.mark.parametrize(
    "group", ["Auditors@example.com", "auditors", "allUsers", "user:a@example.com"]
)
def test_groups_must_be_email_addresses(customer: dict[str, Any], group: str) -> None:
    customer["spec"]["access"] = {"groups": {"auditors": "auditors@example.com"}}
    assert codes(customer) == set()
    customer["spec"]["access"] = {"groups": {"auditors": group}}
    assert codes(customer) == {"SCHEMA"}


@pytest.mark.parametrize("days", [364, 3651, "400"])
def test_audit_log_retention_is_limited(customer: dict[str, Any], days: Any) -> None:
    customer["spec"]["audit_logs"] = {"retention_days": 365}
    assert codes(customer) == set()
    customer["spec"]["audit_logs"] = {"retention_days": days}
    assert codes(customer) == {"SCHEMA"}


def subnets(customer: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = customer["spec"]["network"]["environments"]["prod"]["subnets"]
    return found


@pytest.mark.parametrize(
    ("subnet", "code"),
    [
        ({"range": "10.0.64.0/20"}, None),
        ({"range": "10.1.64.0/20"}, "SUBNET"),
        ({"range": "10.0.0.0/24"}, "CIDR_OVERLAP"),
        ({"range": "10.0.64.0/20", "secondary_ranges": {"pods": "10.0.64.0/24"}}, "CIDR_OVERLAP"),
        ({"range": "10.0.64.0/30"}, "SUBNET"),
        ({"range": "10.0.64.1/20"}, "CIDR_INVALID"),
        ({"range": "10.0.64.0/20", "region": "us-central1"}, "REGION"),
    ],
)
def test_subnets(customer: dict[str, Any], subnet: dict[str, Any], code: str | None) -> None:
    subnets(customer)["extra"] = subnet
    assert codes(customer) == ({code} if code else set())


def test_subnet_avoids_container_range(customer: dict[str, Any]) -> None:
    prod = customer["spec"]["network"]["environments"]["prod"]
    customer["spec"]["gke"] = {"enabled": False}
    prod |= {"cidrs": ["172.16.0.0/12"], "subnets": {"app": {"range": "172.17.4.0/22"}}}
    assert codes(customer) == {"SUBNET"}


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({}, None),
        ({"from": ["0.0.0.0/0"]}, "FIREWALL"),
        ({"direction": "egress", "to": ["0.0.0.0/0"]}, None),
        # The internet only on named ports, so no rule opens every way out.
        ({"direction": "egress", "to": ["0.0.0.0/0"], "ports": ["0-65535"]}, "FIREWALL"),
        ({"direction": "egress", "to": ["0.0.0.0/0"], "protocol": "icmp", "ports": []}, "FIREWALL"),
        ({"target_service_accounts": ["web-app@customer-a-shop-x1.iam.gserviceaccount.com"]}, None),
        ({"target_service_accounts": ["someone@example.com"]}, "SCHEMA"),
        ({"ports": []}, "FIREWALL"),
        ({"protocol": "icmp"}, "FIREWALL"),
        ({"priority": 1500}, "FIREWALL"),
        ({"priority": 60000}, "SCHEMA"),
        ({"description": "x"}, "SCHEMA"),
    ],
)
def test_firewall_rules(customer: dict[str, Any], change: dict[str, Any], code: str | None) -> None:
    rule = {
        "description": "Office network to the app.",
        "direction": "ingress",
        "priority": 1000,
        "from": ["192.168.0.0/24"],
        "to": ["10.0.0.0/20"],
        "protocol": "tcp",
        "ports": ["443"],
    }
    rules = {"first": rule | {"priority": 1500}, "second": rule | change}
    customer["spec"]["network"]["environments"]["prod"]["firewall_rules"] = rules
    assert codes(customer) == ({code} if code else set())


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({}, None),
        ({"subnets": ["missing"]}, "PROJECT"),
        ({"environment": "nonprod"}, "PROJECT"),
        ({"folder": "nonproduction"}, "PROJECT"),
        ({"folder": "team"}, None),
        ({"apis": []}, "PROJECT"),
    ],
)
def test_shared_subnets(customer: dict[str, Any], change: dict[str, Any], code: str | None) -> None:
    folder = {"display_name": "Team", "parent": "production"}
    customer["spec"]["hierarchy"] = {"additional_folders": {"team": folder}}
    project = {
        "display_name": "Web shop",
        "folder": "production",
        "environment": "prod",
        "application": "shop",
        "apis": ["compute.googleapis.com"],
        "subnets": ["app"],
    }
    customer["spec"]["projects"]["additional"] = {"shop": project | change}
    assert codes(customer) == ({code} if code else set())


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"vpc_service_controls": True}, "UNAVAILABLE"),
        ({"scc_tier": "none"}, None),
        ({"secrets": {"payment": {"readers": [{"project": "shop", "account": "shop-app"}]}}}, None),
        (
            {"secrets": {"payment": {"readers": [{"project": "x", "account": "shop-app"}]}}},
            "ACCESS",
        ),
        ({"secrets": {"payment": {"value": "x"}}}, "SCHEMA"),
        (
            {
                "image_repositories": {
                    "apps": {"writers": [{"project": "kms", "account": "builder"}]}
                }
            },
            "ACCESS",
        ),
        ({"image_repositories": {"apps": {"readers": ["allUsers"]}}}, "SCHEMA"),
    ],
)
def test_security_services(
    customer: dict[str, Any], change: dict[str, Any], code: str | None
) -> None:
    project = {
        "display_name": "Web shop",
        "folder": "production",
        "environment": "prod",
        "application": "shop",
    }
    customer["spec"]["projects"]["additional"] = {"shop": project}
    customer["spec"]["security"] |= change
    assert codes(customer) == ({code} if code else set())


ADOPTED = {
    "display_name": "Old shop",
    "folder": "production",
    "environment": "prod",
    "application": "shop",
    "existing_project_id": "legacy-shop-123",
}


@pytest.mark.parametrize(
    ("additional", "code"),
    [
        ({"old": ADOPTED}, None),
        ({"old": ADOPTED, "copy": ADOPTED}, "ADOPTION"),
        ({"old": ADOPTED | {"existing_project_id": "customer-a-kms-x1"}}, "ADOPTION"),
        ({"old": ADOPTED | {"subnets": ["app"]}}, "PROJECT"),
    ],
)
def test_existing_projects_are_adopted_once(
    customer: dict[str, Any], additional: dict[str, Any], code: str | None
) -> None:
    customer["spec"]["projects"]["additional"] = additional
    assert codes(customer) == ({code} if code else set())


def test_existing_folders_are_adopted_once(customer: dict[str, Any]) -> None:
    put(customer, "spec.hierarchy", {"existing_folder_ids": {"production": "123456789"}})
    assert codes(customer) == set()
    extra = {"extra": {"display_name": "Extra", "existing_folder_id": "123456789"}}
    put(customer, "spec.hierarchy.additional_folders", extra)
    assert codes(customer) == {"ADOPTION"}


@pytest.mark.parametrize(
    ("change", "code"),
    [
        # A list exception adds named values. It never allows everything.
        ({"control": "compute.vmExternalIpAccess"}, "EXCEPTION_VALUES"),
        (
            {
                "control": "compute.vmExternalIpAccess",
                "allowed_values": [
                    "projects/example-public-site/zones/asia-south1-a/instances/web"
                ],
            },
            None,
        ),
        ({"control": "compute.vmExternalIpAccess", "allowed_values": ["*"]}, "SCHEMA"),
        ({"allowed_values": ["anything"]}, "EXCEPTION_VALUES"),
        # Deleting a protected resource is allowed only for the resources named.
        ({"control": "foundation.destructiveChange"}, "EXCEPTION_VALUES"),
        (
            {
                "control": "foundation.destructiveChange",
                "addresses": ['module.nat.google_compute_router_nat.this["asia-south1"]'],
            },
            None,
        ),
        ({"addresses": ["google_project.x"]}, "EXCEPTION_VALUES"),
    ],
)
def test_exception_values(
    exception: dict[str, Any], change: dict[str, Any], code: str | None
) -> None:
    assert exception_codes(exception | change) == ({code} if code else set())
