"""Automated unit & integration tests for the IPv6 University Network Simulator."""

from __future__ import annotations

import ipaddress
import unittest

from simulator import CiscoCLI, SimulationEngine, UniversityNetwork


class TestUniversityIPv6Simulation(unittest.TestCase):
    def setUp(self) -> None:
        self.net = UniversityNetwork(seed_neighbors=True)
        self.engine = SimulationEngine(self.net)
        self.cli = CiscoCLI(self.net, self.engine)

    def test_prefix_and_subnet_hierarchy(self) -> None:
        parent = ipaddress.IPv6Network("2001:db8:acad::/48")
        expected = {
            "cs": ("2001:db8:acad:1::/64", "2001:db8:acad:1::1", "GigabitEthernet0/0", "SW-CS"),
            "admin": ("2001:db8:acad:2::/64", "2001:db8:acad:2::1", "GigabitEthernet0/1", "SW-Admin"),
            "library": ("2001:db8:acad:3::/64", "2001:db8:acad:3::1", "GigabitEthernet0/2", "SW-Library"),
        }
        self.assertEqual(set(self.net.subnets.keys()), set(expected.keys()))
        for sid, (prefix_s, gw_s, iface_name, sw_name) in expected.items():
            sub = self.net.subnets[sid]
            self.assertTrue(sub.prefix.subnet_of(parent))
            self.assertEqual(sub.prefix, ipaddress.IPv6Network(prefix_s))
            self.assertEqual(sub.gateway_global, ipaddress.IPv6Address(gw_s))
            self.assertEqual(sub.gateway_link_local, ipaddress.IPv6Address("fe80::1"))
            self.assertEqual(sub.router_interface, iface_name)
            self.assertEqual(sub.switch_name, sw_name)

    def test_host_ip_assignments(self) -> None:
        hosts = {
            "CS-PC1": "2001:db8:acad:1::10",
            "CS-PC2": "2001:db8:acad:1::11",
            "Admin-PC1": "2001:db8:acad:2::10",
            "Admin-PC2": "2001:db8:acad:2::11",
            "Lib-PC1": "2001:db8:acad:3::10",
            "Lib-PC2": "2001:db8:acad:3::11",
        }
        for name, expected_ip in hosts.items():
            dev = self.net.get_device(name)
            self.assertIsNotNone(dev)
            self.assertEqual(dev.primary_ipv6, ipaddress.IPv6Address(expected_ip))
            self.assertEqual(dev.default_gateway_ll, ipaddress.IPv6Address("fe80::1"))

    def test_cross_subnet_pings_zero_loss_and_hop_limit_decrement(self) -> None:
        pairs = [
            ("CS-PC1", "Admin-PC1"),
            ("CS-PC1", "Lib-PC1"),
            ("Admin-PC1", "Lib-PC1"),
            ("Lib-PC2", "CS-PC2"),
            ("Admin-PC2", "CS-PC1"),
        ]
        for src, dst in pairs:
            res = self.engine.ping(src, dst, count=4)
            self.assertTrue(res.reachable, f"{src} -> {dst} should be reachable")
            self.assertTrue(res.is_cross_subnet)
            self.assertEqual(res.received, 4)
            self.assertEqual(res.lost, 0)
            self.assertEqual(res.loss_percent, 0.0)
            self.assertEqual(res.reply_hop_limit, 63)
            self.assertIn("R1-Uni-Core", res.trace.request_path)
            self.assertIn("R1-Uni-Core", res.trace.reply_path)

    def test_intra_subnet_ping_bypasses_router(self) -> None:
        res = self.engine.ping("CS-PC1", "CS-PC2", count=4)
        self.assertTrue(res.reachable)
        self.assertFalse(res.is_cross_subnet)
        self.assertEqual(res.loss_percent, 0.0)
        self.assertEqual(res.reply_hop_limit, 64)
        self.assertNotIn("R1-Uni-Core", res.trace.request_path)
        self.assertEqual(res.trace.request_path, ["CS-PC1", "SW-CS", "CS-PC2"])

    def test_cold_ndp_cache_triggers_ns_na_discovery(self) -> None:
        self.net.clear_ndp_caches()
        self.assertEqual(len(self.net.devices["R1-Uni-Core"].neighbor_cache), 0)
        res = self.engine.ping("CS-PC1", "Admin-PC1", count=4)
        self.assertTrue(res.reachable)
        self.assertGreaterEqual(len(res.trace.ndp_events), 2)
        self.assertGreater(len(self.net.devices["R1-Uni-Core"].neighbor_cache), 0)

    def test_unreachable_external_ipv6_fails_cleanly(self) -> None:
        res = self.engine.ping("CS-PC1", "2001:DB8:DEAD:BEEF::1", count=4)
        self.assertFalse(res.reachable)
        self.assertEqual(res.received, 0)
        self.assertEqual(res.lost, 4)
        self.assertEqual(res.loss_percent, 100.0)

    def test_traceroute_cross_subnet(self) -> None:
        tr = self.engine.traceroute("CS-PC1", "Lib-PC1")
        self.assertTrue(tr.reached)
        self.assertEqual(len(tr.hops), 2)
        self.assertEqual(tr.hops[0].node, "R1-Uni-Core")
        self.assertEqual(tr.hops[0].ip, "2001:DB8:ACAD:1::1")
        self.assertEqual(tr.hops[1].node, "Lib-PC1")
        self.assertEqual(tr.hops[1].ip, "2001:DB8:ACAD:3::10")

    def test_cisco_cli_commands(self) -> None:
        int_brief = self.cli.execute("show ipv6 interface brief")["output"]
        self.assertIn("GigabitEthernet0/0", int_brief)
        self.assertIn("2001:DB8:ACAD:1::1", int_brief)
        self.assertIn("2001:DB8:ACAD:2::1", int_brief)
        self.assertIn("2001:DB8:ACAD:3::1", int_brief)
        self.assertIn("FE80::1", int_brief)

        routes = self.cli.execute("show ipv6 route")["output"]
        self.assertIn("2001:DB8:ACAD:1::/64", routes)
        self.assertIn("2001:DB8:ACAD:2::/64", routes)
        self.assertIn("2001:DB8:ACAD:3::/64", routes)

        nei = self.cli.execute("show ipv6 neighbors")["output"]
        self.assertIn("2001:DB8:ACAD:1::10", nei)
        self.assertIn("REACH", nei)

        ping_out = self.cli.execute("ping 2001:DB8:ACAD:2::10")["output"]
        self.assertIn("!!!!!", ping_out)
        self.assertIn("Success rate is 100 percent (5/5)", ping_out)


if __name__ == "__main__":
    unittest.main()
