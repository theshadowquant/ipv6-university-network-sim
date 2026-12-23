"""Topology model and IPv6 addressing plan for the University Network.

Uses Python's standard library ``ipaddress`` module to validate and manipulate
the ``2001:DB8:ACAD::/48`` allocation and its three ``/64`` departmental subnets.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from typing import Dict, List, Optional


UNIVERSITY_PREFIX_STR = "2001:DB8:ACAD::/48"


def format_ipv6_cisco(addr: ipaddress.IPv6Address | ipaddress.IPv6Network | str) -> str:
    """Format an IPv6 address or prefix using Cisco IOS uppercase style."""
    if isinstance(addr, str):
        if "/" in addr:
            return str(ipaddress.IPv6Network(addr, strict=False)).upper()
        return str(ipaddress.IPv6Address(addr)).upper()
    return str(addr).upper()


def format_mac_cisco(mac: str) -> str:
    """Convert ``AA:BB:CC:DD:EE:FF`` to Cisco dotted format ``aabb.ccdd.eeff``."""
    raw = mac.replace(":", "").replace("-", "").replace(".", "").lower()
    if len(raw) != 12:
        raise ValueError(f"Invalid MAC address: {mac!r}")
    return f"{raw[0:4]}.{raw[4:8]}.{raw[8:12]}"


def mac_to_eui64_link_local(mac: str) -> ipaddress.IPv6Address:
    """Derive a modified EUI-64 IPv6 link-local address from a 48-bit MAC."""
    raw = mac.replace(":", "").replace("-", "").replace(".", "").lower()
    if len(raw) != 12:
        raise ValueError(f"Invalid MAC address: {mac!r}")
    octets = bytearray(bytes.fromhex(raw))
    # Flip the Universal/Local (7th) bit of the first octet.
    octets[0] ^= 0x02
    eui64 = bytes(octets[:3]) + b"\xff\xfe" + bytes(octets[3:])
    ll_bytes = bytes.fromhex("fe80000000000000") + eui64
    return ipaddress.IPv6Address(ll_bytes)


@dataclass
class Interface:
    name: str
    short_name: str
    mac: str
    ipv6_network: Optional[ipaddress.IPv6Interface] = None
    link_local: Optional[ipaddress.IPv6Address] = None
    connected_to: Optional[str] = None
    connected_port: Optional[str] = None
    description: str = ""
    admin_status: str = "up"
    protocol_status: str = "up"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "short_name": self.short_name,
            "mac": self.mac.upper(),
            "mac_cisco": format_mac_cisco(self.mac),
            "ipv6_address": format_ipv6_cisco(self.ipv6_network.ip) if self.ipv6_network else None,
            "ipv6_prefix": format_ipv6_cisco(self.ipv6_network.network) if self.ipv6_network else None,
            "prefix_length": self.ipv6_network.network.prefixlen if self.ipv6_network else None,
            "link_local": format_ipv6_cisco(self.link_local) if self.link_local else None,
            "connected_to": self.connected_to,
            "connected_port": self.connected_port,
            "description": self.description,
            "admin_status": self.admin_status,
            "protocol_status": self.protocol_status,
        }


@dataclass
class RouteEntry:
    code: str  # 'C' = Connected, 'L' = Local, 'S' = Static
    prefix: ipaddress.IPv6Network
    interface: str
    next_hop: Optional[str] = None
    administrative_distance: int = 0
    metric: int = 0

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "prefix": format_ipv6_cisco(self.prefix),
            "interface": self.interface,
            "next_hop": self.next_hop or "directly connected",
            "distance": self.administrative_distance,
            "metric": self.metric,
        }


@dataclass
class NeighborEntry:
    ipv6_address: ipaddress.IPv6Address
    mac: str
    interface: str
    state: str = "REACH"
    age: int = 0

    def to_dict(self) -> dict:
        return {
            "ipv6_address": format_ipv6_cisco(self.ipv6_address),
            "mac": self.mac.upper(),
            "mac_cisco": format_mac_cisco(self.mac),
            "interface": self.interface,
            "state": self.state,
            "age": self.age,
        }


@dataclass
class SubnetInfo:
    subnet_id: str
    name: str
    department: str
    prefix: ipaddress.IPv6Network
    router_interface: str
    router_interface_short: str
    gateway_global: ipaddress.IPv6Address
    gateway_link_local: ipaddress.IPv6Address
    switch_name: str
    color: str
    vlan_id: int
    host_names: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.subnet_id,
            "name": self.name,
            "department": self.department,
            "prefix": format_ipv6_cisco(self.prefix),
            "network_address": format_ipv6_cisco(self.prefix.network_address),
            "prefix_length": self.prefix.prefixlen,
            "total_addresses": "2^64 (18,446,744,073,709,551,616)",
            "router_interface": self.router_interface,
            "router_interface_short": self.router_interface_short,
            "gateway_global": format_ipv6_cisco(self.gateway_global),
            "gateway_link_local": format_ipv6_cisco(self.gateway_link_local),
            "switch_name": self.switch_name,
            "color": self.color,
            "vlan_id": self.vlan_id,
            "host_names": list(self.host_names),
        }


@dataclass
class Device:
    name: str
    role: str  # 'router' | 'switch' | 'host'
    subnet_id: Optional[str] = None
    default_gateway: Optional[ipaddress.IPv6Address] = None
    default_gateway_ll: Optional[ipaddress.IPv6Address] = None
    interfaces: Dict[str, Interface] = field(default_factory=dict)
    routing_table: List[RouteEntry] = field(default_factory=list)
    neighbor_cache: Dict[str, NeighborEntry] = field(default_factory=dict)
    mac_table: Dict[str, str] = field(default_factory=dict)  # mac -> port name (for switches)
    model: str = ""
    os_version: str = ""

    @property
    def primary_interface(self) -> Optional[Interface]:
        if not self.interfaces:
            return None
        return next(iter(self.interfaces.values()))

    @property
    def primary_ipv6(self) -> Optional[ipaddress.IPv6Address]:
        iface = self.primary_interface
        if iface and iface.ipv6_network:
            return iface.ipv6_network.ip
        return None

    def get_interface(self, name_or_short: str) -> Optional[Interface]:
        key = name_or_short.strip().lower()
        for iface in self.interfaces.values():
            if iface.name.lower() == key or iface.short_name.lower() == key:
                return iface
        return None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "role": self.role,
            "subnet_id": self.subnet_id,
            "model": self.model,
            "os_version": self.os_version,
            "primary_ipv6": format_ipv6_cisco(self.primary_ipv6) if self.primary_ipv6 else None,
            "default_gateway": format_ipv6_cisco(self.default_gateway) if self.default_gateway else None,
            "default_gateway_ll": format_ipv6_cisco(self.default_gateway_ll) if self.default_gateway_ll else None,
            "interfaces": [iface.to_dict() for iface in self.interfaces.values()],
            "routing_table": [r.to_dict() for r in self.routing_table],
            "neighbor_cache": [n.to_dict() for n in self.neighbor_cache.values()],
            "mac_table": [
                {"mac": mac.upper(), "mac_cisco": format_mac_cisco(mac), "port": port}
                for mac, port in sorted(self.mac_table.items(), key=lambda item: item[1])
            ],
        }


class UniversityNetwork:
    """Complete IPv6 University Network topology built with ``ipaddress``."""

    def __init__(self, seed_neighbors: bool = True) -> None:
        self.university_prefix = ipaddress.IPv6Network(UNIVERSITY_PREFIX_STR, strict=True)
        self.subnets: Dict[str, SubnetInfo] = {}
        self.devices: Dict[str, Device] = {}
        self.links: List[dict] = []
        self._build_topology()
        if seed_neighbors:
            self.seed_ndp_caches()

    def _build_topology(self) -> None:
        # Derive the three /64 subnets directly from 2001:DB8:ACAD::/48 using ipaddress.
        cs_net = ipaddress.IPv6Network(
            f"{self.university_prefix.network_address + (1 << 64)}/64", strict=True
        )
        admin_net = ipaddress.IPv6Network(
            f"{self.university_prefix.network_address + (2 << 64)}/64", strict=True
        )
        lib_net = ipaddress.IPv6Network(
            f"{self.university_prefix.network_address + (3 << 64)}/64", strict=True
        )

        # Sanity verification that every /64 is strictly inside the /48 allocation.
        for net in (cs_net, admin_net, lib_net):
            if not net.subnet_of(self.university_prefix):
                raise ValueError(f"Subnet {net} is not within {self.university_prefix}")

        subnet_specs = [
            {
                "id": "cs",
                "name": "CS Dept",
                "department": "Computer Science Department",
                "network": cs_net,
                "router_iface": "GigabitEthernet0/0",
                "router_iface_short": "G0/0",
                "router_mac": "00:1B:44:11:00:01",
                "switch": "SW-CS",
                "switch_base_mac": "00:1E:13:10:00",
                "color": "#38BDF8",
                "vlan_id": 10,
                "hosts": [
                    ("CS-PC1", "::10", "00:50:79:66:68:10"),
                    ("CS-PC2", "::11", "00:50:79:66:68:11"),
                ],
            },
            {
                "id": "admin",
                "name": "Admin",
                "department": "Administration Office",
                "network": admin_net,
                "router_iface": "GigabitEthernet0/1",
                "router_iface_short": "G0/1",
                "router_mac": "00:1B:44:11:00:02",
                "switch": "SW-Admin",
                "switch_base_mac": "00:1E:13:20:00",
                "color": "#FBBF24",
                "vlan_id": 20,
                "hosts": [
                    ("Admin-PC1", "::10", "00:50:79:66:68:20"),
                    ("Admin-PC2", "::11", "00:50:79:66:68:21"),
                ],
            },
            {
                "id": "library",
                "name": "Library",
                "department": "University Central Library",
                "network": lib_net,
                "router_iface": "GigabitEthernet0/2",
                "router_iface_short": "G0/2",
                "router_mac": "00:1B:44:11:00:03",
                "switch": "SW-Library",
                "switch_base_mac": "00:1E:13:30:00",
                "color": "#A78BFA",
                "vlan_id": 30,
                "hosts": [
                    ("Lib-PC1", "::10", "00:50:79:66:68:30"),
                    ("Lib-PC2", "::11", "00:50:79:66:68:31"),
                ],
            },
        ]

        # Core Router: R1-Uni-Core
        router = Device(
            name="R1-Uni-Core",
            role="router",
            model="Cisco ISR 4331",
            os_version="IOS XE 17.6.4",
        )
        self.devices[router.name] = router

        for spec in subnet_specs:
            net: ipaddress.IPv6Network = spec["network"]
            gw_ip = net.network_address + 1
            gw_ll = ipaddress.IPv6Address("fe80::1")
            gw_iface = ipaddress.IPv6Interface(f"{gw_ip}/{net.prefixlen}")

            subnet_info = SubnetInfo(
                subnet_id=spec["id"],
                name=spec["name"],
                department=spec["department"],
                prefix=net,
                router_interface=spec["router_iface"],
                router_interface_short=spec["router_iface_short"],
                gateway_global=gw_ip,
                gateway_link_local=gw_ll,
                switch_name=spec["switch"],
                color=spec["color"],
                vlan_id=spec["vlan_id"],
                host_names=[h[0] for h in spec["hosts"]],
            )
            self.subnets[spec["id"]] = subnet_info

            # Router interface connected to switch trunk/uplink.
            r_iface = Interface(
                name=spec["router_iface"],
                short_name=spec["router_iface_short"],
                mac=spec["router_mac"],
                ipv6_network=gw_iface,
                link_local=gw_ll,
                connected_to=spec["switch"],
                connected_port="GigabitEthernet0/1",
                description=f"Gateway for {spec['department']} ({format_ipv6_cisco(net)})",
            )
            router.interfaces[r_iface.name] = r_iface

            # Connected (/64) and Local (/128) routes on R1-Uni-Core.
            router.routing_table.append(
                RouteEntry(code="C", prefix=net, interface=r_iface.name)
            )
            router.routing_table.append(
                RouteEntry(
                    code="L",
                    prefix=ipaddress.IPv6Network(f"{gw_ip}/128", strict=True),
                    interface=r_iface.name,
                )
            )

            # Departmental Layer-2 switch.
            switch = Device(
                name=spec["switch"],
                role="switch",
                subnet_id=spec["id"],
                model="Cisco Catalyst 2960-X",
                os_version="IOS 15.2(7)E",
            )
            sw_uplink = Interface(
                name="GigabitEthernet0/1",
                short_name="Gi0/1",
                mac=f"{spec['switch_base_mac']}:01",
                connected_to=router.name,
                connected_port=r_iface.short_name,
                description=f"Uplink to {router.name} {r_iface.short_name}",
            )
            switch.interfaces[sw_uplink.name] = sw_uplink
            switch.mac_table[r_iface.mac.upper()] = "Gi0/1"
            self.devices[switch.name] = switch

            self.links.append(
                {
                    "id": f"{router.name}__{switch.name}",
                    "from": router.name,
                    "from_port": r_iface.short_name,
                    "to": switch.name,
                    "to_port": "Gi0/1",
                    "subnet_id": spec["id"],
                    "link_type": "router-switch",
                    "speed": "1 Gbps",
                }
            )

            # Departmental PCs connected to the switch.
            for idx, (host_name, host_suffix, host_mac) in enumerate(spec["hosts"], start=1):
                offset = int(host_suffix.lstrip(":"), 16)
                host_ip = net.network_address + offset
                host_iface_obj = ipaddress.IPv6Interface(f"{host_ip}/{net.prefixlen}")
                host_ll = mac_to_eui64_link_local(host_mac)
                sw_port_name = f"FastEthernet0/{idx}"
                sw_port_short = f"Fa0/{idx}"

                sw_access = Interface(
                    name=sw_port_name,
                    short_name=sw_port_short,
                    mac=f"{spec['switch_base_mac']}:{idx + 1:02X}",
                    connected_to=host_name,
                    connected_port="Eth0",
                    description=f"Access port to {host_name}",
                )
                switch.interfaces[sw_access.name] = sw_access
                switch.mac_table[host_mac.upper()] = sw_port_short

                pc = Device(
                    name=host_name,
                    role="host",
                    subnet_id=spec["id"],
                    default_gateway=gw_ip,
                    default_gateway_ll=gw_ll,
                    model="Lab Workstation PC",
                    os_version="IPv6 Stack (RFC 8200)",
                )
                pc_iface = Interface(
                    name="Eth0",
                    short_name="Eth0",
                    mac=host_mac,
                    ipv6_network=host_iface_obj,
                    link_local=host_ll,
                    connected_to=switch.name,
                    connected_port=sw_port_short,
                    description=f"{spec['name']} workstation",
                )
                pc.interfaces[pc_iface.name] = pc_iface
                # Host routes: connected subnet + default route via FE80::1.
                pc.routing_table.append(
                    RouteEntry(code="C", prefix=net, interface="Eth0")
                )
                pc.routing_table.append(
                    RouteEntry(
                        code="S",
                        prefix=ipaddress.IPv6Network("::/0"),
                        interface="Eth0",
                        next_hop=format_ipv6_cisco(gw_ll),
                        administrative_distance=1,
                    )
                )
                self.devices[pc.name] = pc

                self.links.append(
                    {
                        "id": f"{switch.name}__{host_name}",
                        "from": switch.name,
                        "from_port": sw_port_short,
                        "to": host_name,
                        "to_port": "Eth0",
                        "subnet_id": spec["id"],
                        "link_type": "switch-host",
                        "speed": "100 Mbps",
                    }
                )

        # Router multicast local route entry (matches Cisco IOS `show ipv6 route`).
        router.routing_table.append(
            RouteEntry(
                code="L",
                prefix=ipaddress.IPv6Network("FF00::/8", strict=True),
                interface="Null0",
            )
        )
        # Keep routes sorted cleanly by prefix length descending within subnets like IOS.
        router.routing_table.sort(
            key=lambda r: (
                1 if r.prefix.prefixlen == 8 else 0,
                int(r.prefix.network_address),
                r.prefix.prefixlen,
            )
        )

    def seed_ndp_caches(self) -> None:
        """Populate initial NDP neighbor entries so CLI outputs look realistic immediately."""
        router = self.devices["R1-Uni-Core"]
        router.neighbor_cache.clear()
        age_cursor = 1
        for subnet in self.subnets.values():
            r_iface = router.interfaces[subnet.router_interface]
            for host_name in subnet.host_names:
                pc = self.devices[host_name]
                pc_iface = pc.primary_interface
                if not pc_iface or not pc_iface.ipv6_network:
                    continue
                ip_str = format_ipv6_cisco(pc_iface.ipv6_network.ip)
                router.neighbor_cache[ip_str] = NeighborEntry(
                    ipv6_address=pc_iface.ipv6_network.ip,
                    mac=pc_iface.mac,
                    interface=r_iface.name,
                    state="REACH",
                    age=age_cursor,
                )
                age_cursor += 2
                # Seed host's view of default gateway (both global and link-local).
                pc.neighbor_cache.clear()
                gw_str = format_ipv6_cisco(subnet.gateway_global)
                gw_ll_str = format_ipv6_cisco(subnet.gateway_link_local)
                pc.neighbor_cache[gw_str] = NeighborEntry(
                    ipv6_address=subnet.gateway_global,
                    mac=r_iface.mac,
                    interface="Eth0",
                    state="REACH",
                    age=1,
                )
                pc.neighbor_cache[gw_ll_str] = NeighborEntry(
                    ipv6_address=subnet.gateway_link_local,
                    mac=r_iface.mac,
                    interface="Eth0",
                    state="REACH",
                    age=1,
                )

    def clear_ndp_caches(self) -> None:
        """Clear NDP neighbor caches on router and all hosts."""
        for dev in self.devices.values():
            dev.neighbor_cache.clear()

    def get_device(self, name: str) -> Optional[Device]:
        key = name.strip().lower()
        for dev in self.devices.values():
            if dev.name.lower() == key:
                return dev
        return None

    def find_device_by_ip(self, ip_str: str) -> tuple[Optional[Device], Optional[Interface]]:
        """Find the device and interface owning a given global or link-local IPv6 address."""
        try:
            target = ipaddress.IPv6Address(ip_str.strip())
        except ipaddress.AddressValueError:
            return None, None
        for dev in self.devices.values():
            for iface in dev.interfaces.values():
                if iface.ipv6_network and iface.ipv6_network.ip == target:
                    return dev, iface
        return None, None

    def lookup_route(self, device: Device, dst_ip: ipaddress.IPv6Address) -> Optional[RouteEntry]:
        """Perform Longest Prefix Match (LPM) in ``device.routing_table``."""
        matches = [
            route
            for route in device.routing_table
            if dst_ip in route.prefix and route.interface != "Null0"
        ]
        if not matches:
            return None
        matches.sort(key=lambda r: (r.prefix.prefixlen, -r.administrative_distance), reverse=True)
        return matches[0]

    def get_hosts(self) -> List[Device]:
        return [d for d in self.devices.values() if d.role == "host"]

    def get_addressing_plan(self) -> List[dict]:
        """Return structured addressing plan rows ready for UI tables and reports."""
        rows: List[dict] = []
        for subnet in self.subnets.values():
            hosts = []
            for hname in subnet.host_names:
                pc = self.devices[hname]
                iface = pc.primary_interface
                hosts.append(
                    {
                        "name": pc.name,
                        "ipv6_address": format_ipv6_cisco(iface.ipv6_network.ip),
                        "prefix_length": iface.ipv6_network.network.prefixlen,
                        "short_host_id": f"::{int(iface.ipv6_network.ip) & 0xFFFF:X}",
                        "link_local": format_ipv6_cisco(iface.link_local),
                        "mac": iface.mac.upper(),
                        "mac_cisco": format_mac_cisco(iface.mac),
                        "gateway": format_ipv6_cisco(subnet.gateway_global),
                        "gateway_link_local": format_ipv6_cisco(subnet.gateway_link_local),
                        "switch": subnet.switch_name,
                        "switch_port": iface.connected_port,
                    }
                )
            rows.append(
                {
                    **subnet.to_dict(),
                    "router_mac": self.devices["R1-Uni-Core"]
                    .interfaces[subnet.router_interface]
                    .mac.upper(),
                    "hosts": hosts,
                }
            )
        return rows

    def to_dict(self) -> dict:
        return {
            "university_prefix": format_ipv6_cisco(self.university_prefix),
            "subnet_prefix_length": 64,
            "available_subnets_in_48": 1 << (64 - 48),
            "assigned_subnets": len(self.subnets),
            "subnets": [s.to_dict() for s in self.subnets.values()],
            "devices": {name: dev.to_dict() for name, dev in self.devices.items()},
            "links": list(self.links),
            "addressing_plan": self.get_addressing_plan(),
        }
