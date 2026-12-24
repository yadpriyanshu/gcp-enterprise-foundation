package foundation.shared_vpc_test

import data.foundation.shared_vpc
import data.lib.testing as t

ids(rc) := result if {
	result := t.ids(shared_vpc.deny) with input as t.plan([rc])
		with data.metadata as {"customer_id": "customer-a"}
		with data.spec as {"projects": {"id_suffix": "x1", "additional": {"shop": {"environment": "prod", "subnets": ["app"]}, "other": {}}}, "gke": {"enabled": true, "environments": ["prod"]}}
}

subnet(change) := t.rc("google_compute_subnetwork", object.union({"private_ip_google_access": true, "log_config": [{"flow_sampling": 0.5}]}, change))

test_subnet if {
	ids(subnet({})) == set()
	ids(subnet({"private_ip_google_access": false})) == {"NET-SUBNET"}
	ids(subnet({"log_config": []})) == {"NET-SUBNET"}
	ids(subnet({"log_config": [{"flow_sampling": 0}]})) == {"NET-SUBNET"}
}

test_zone if {
	ids(t.rc("google_dns_managed_zone", {"visibility": "private"})) == set()
	ids(t.rc("google_dns_managed_zone", {"visibility": "public"})) == {"NET-DNS-PUBLIC"}
	ids(t.rc_unknown("google_dns_managed_zone", {}, {"visibility": true})) == {"NET-DNS-PUBLIC"}
}

attach(host, service) := t.rc("google_compute_shared_vpc_service_project", {"host_project": host, "service_project": service})

test_attachment if {
	ids(attach("customer-a-netp-x1", "customer-a-shop-x1")) == set()
	ids(attach("customer-a-netn-x1", "customer-a-shop-x1")) == {"NET-SHARING"}
	ids(attach("customer-a-netp-x1", "customer-a-other-x1")) == {"NET-SHARING"}
	ids(attach("customer-a-netp-x1", "customer-b-shop-x1")) == {"NET-SHARING"}
	ids(attach("customer-a-kms-x1", "customer-a-shop-x1")) == {"NET-SHARING"}
}

test_host if {
	ids(t.rc("google_compute_shared_vpc_host_project", {"project": "customer-a-netn-x1"})) == set()
	ids(t.rc("google_compute_shared_vpc_host_project", {"project": "customer-a-shop-x1"})) == {"NET-SHARING"}
}

grant(role, member) := t.rc("google_compute_subnetwork_iam_member", {"project": "customer-a-netp-x1", "role": role, "member": member})

test_subnet_access if {
	google := "serviceAccount:123@cloudservices.gserviceaccount.com"
	ids(grant("roles/compute.networkUser", google)) == set()
	ids(grant("roles/compute.networkAdmin", google)) == {"NET-SHARING"}
	ids(grant("roles/compute.networkUser", "user:a@example.com")) == {"NET-SHARING"}
	ids(grant("roles/compute.networkUser", "serviceAccount:123@cloudservices.gserviceaccount.com.evil.example")) == {"NET-SHARING"}
}

test_cluster_attachment if {
	ids(attach("customer-a-netp-x1", "customer-a-gkep-x1")) == set()
	ids(attach("customer-a-netn-x1", "customer-a-gkep-x1")) == {"NET-SHARING"}
	ids(attach("customer-a-netn-x1", "customer-a-gken-x1")) == {"NET-SHARING"}
}

use(subnet) := object.union(
	grant("roles/compute.networkUser", "serviceAccount:service-1@container-engine-robot.iam.gserviceaccount.com"),
	{"change": {"after": {"subnetwork": subnet}}},
)

test_cluster_agent if {
	ids(use("gke")) == set()
	ids(use("projects/customer-a-netp-x1/regions/asia-south1/subnetworks/gke")) == set()
	ids(use("app")) == {"NET-SHARING"}
}
