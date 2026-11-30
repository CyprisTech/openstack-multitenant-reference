"""lz status: the resources of a state by family, without a call to the cloud."""

import unittest

from landing_zone.commands import families, plural, wrap


class FamiliesTest(unittest.TestCase):
    def test_the_families_with_their_objects_in_parentheses(self):
        state = (["module.edge.openstack_compute_instance_v2.this[\"edge-1\"]", "openstack_compute_instance_v2.bastion",
                  "openstack_compute_servergroup_v2.edge", "openstack_lb_loadbalancer_v2.edge",
                  "openstack_lb_listener_v2.https", "openstack_lb_pool_v2.https", "openstack_lb_member_v2.m[0]",
                  "openstack_networking_network_v2.edge", "openstack_networking_port_v2.a", "openstack_networking_port_v2.b",
                  "openstack_networking_router_v2.edge", "openstack_networking_router_route_v2.r",
                  "openstack_networking_floatingip_v2.edge", "openstack_networking_floatingip_associate_v2.edge",
                  "openstack_networking_rbac_policy_v2.share", "data.openstack_networking_network_v2.public",
                  "module.m.data.openstack_images_image_v2.ubuntu", "terraform_data.checks", "random_password.p"])  # fmt: skip
        self.assertEqual(families(state), [
            "2 instances (1 server group)", "1 load balancer (1 listener)", "1 network (2 ports)",
            "1 router (1 route)", "1 floating IP", "1 rbac policy"])  # fmt: skip

    def test_objects_without_their_family_are_named_after_it(self):
        self.assertEqual(families(["openstack_networking_router_interface_v2.a"] * 2), ["2 router interfaces"])

    def test_plurals(self):
        self.assertEqual([plural(1, "instance"), plural(3, "policy"), plural(2, "floating IP")],
                         ["1 instance", "3 policies", "2 floating IPs"])  # fmt: skip

    def test_a_long_line_goes_on_under_its_first_part(self):
        lines = wrap("shop  ", ["a" * 60, "b" * 50, "c"], width=100)
        self.assertEqual(lines, ["shop  " + "a" * 60, "      " + "b" * 50 + " · c"])


if __name__ == "__main__":
    unittest.main()
