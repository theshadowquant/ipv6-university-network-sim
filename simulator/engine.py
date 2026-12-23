"""Packet forwarding, NDP resolution, ICMPv6 Ping, and Traceroute engine."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from typing import List, Optional

from .topology import (
    Device,
    Interface,
    NeighborEntry,
    RouteEntry,
    UniversityNetwork,
    format_ipv6_cisco,
    format_mac_cisco,
)


DEFAULT_HOP_LIMIT = 64


@dataclass
class HopRecord:
    hop_number: int
    direction: str  # 'request' | 'reply' | 'ndp'
    node: str
    role: str
    ingress_interface: Optional[str]
    egress_interface: Optional[str]
    action: str
    detail: str
    l2_src_mac: str
    l2_dst_mac: str
    ethertype: str
    l3_src_ip: str
    l3_dst_ip: str
    next_header: str
    hop_limit_in: int
    hop_limit_out: int
    icmp_type: int
    icmp_label: str
    icmp_code: int
    matched_route: Optional[str] = None
    link_from: Optional[str] = None
    link_to: Optional[str] = None
    rtt_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "hop_number": self.hop_number,
            "direction": self.direction,
            "node": self.node,
            "role": self.role,
            "ingress_interface": self.ingress_interface,
            "egress_interface": self.egress_interface,
            "action": self.action,
            "detail": self.detail,
            "l2": {
                "src_mac": self.l2_src_mac.upper(),
                "src_mac_cisco": format_mac_cisco(self.l2_src_mac),
                "dst_mac": self.l2_dst_mac.upper(),
                "dst_mac_cisco": format_mac_cisco(self.l2_dst_mac),
                "ethertype": self.ethertype,
            },
            "l3": {
                "version": 6,
                "src_ip": self.l3_src_ip,
                "dst_ip": self.l3_dst_ip,
                "next_header": self.next_header,
                "hop_limit_in": self.hop_limit_in,
                "hop_limit_out": self.hop_limit_out,
                "hop_limit_decremented": self.hop_limit_out < self.hop_limit_in,
            },
            "icmpv6": {
                "type": self.icmp_type,
                "label": self.icmp_label,
                "code": self.icmp_code,
            },
            "matched_route": self.matched_route,
            "link_from": self.link_from,
            "link_to": self.link_to,
            "rtt_ms": round(self.rtt_ms, 2),
        }


@dataclass
class PacketTrace:
    source_name: str
    destination_name: Optional[str]
    source_ip: str
    destination_ip: str
    is_cross_subnet: bool
    reachable: bool
    status_reason: str
    hops: List[HopRecord] = field(default_factory=list)
    request_path: List[str] = field(default_factory=list)
    reply_path: List[str] = field(default_factory=list)
    ndp_events: List[dict] = field(default_factory=list)
    router_hop_limit_in: Optional[int] = None
    router_hop_limit_out: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "source_name": self.source_name,
            "destination_name": self.destination_name,
            "source_ip": self.source_ip,
            "destination_ip": self.destination_ip,
            "is_cross_subnet": self.is_cross_subnet,
            "reachable": self.reachable,
            "status_reason": self.status_reason,
            "request_path": list(self.request_path),
            "reply_path": list(self.reply_path),
            "ndp_events": list(self.ndp_events),
            "router_hop_limit_in": self.router_hop_limit_in,
            "router_hop_limit_out": self.router_hop_limit_out,
            "hops": [h.to_dict() for h in self.hops],
        }


@dataclass
class PingResult:
    source: str
    source_ip: str
    destination: str
    destination_ip: str
    count: int
    received: int
    lost: int
    loss_percent: float
    min_rtt_ms: float
    avg_rtt_ms: float
    max_rtt_ms: float
    rtts_ms: List[float]
    reply_hop_limit: Optional[int]
    is_cross_subnet: bool
    reachable: bool
    status_reason: str
    trace: PacketTrace
    packets: List[dict] = field(default_factory=list)
    icmp_id: int = 0x1A2B

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "source_ip": self.source_ip,
            "destination": self.destination,
            "destination_ip": self.destination_ip,
            "count": self.count,
            "received": self.received,
            "lost": self.lost,
            "loss_percent": round(self.loss_percent, 1),
            "min_rtt_ms": round(self.min_rtt_ms, 2),
            "avg_rtt_ms": round(self.avg_rtt_ms, 2),
            "max_rtt_ms": round(self.max_rtt_ms, 2),
            "rtts_ms": [round(r, 2) for r in self.rtts_ms],
            "reply_hop_limit": self.reply_hop_limit,
            "is_cross_subnet": self.is_cross_subnet,
            "reachable": self.reachable,
            "status_reason": self.status_reason,
            "icmp_id": f"0x{self.icmp_id:04X}",
            "packets": self.packets,
            "trace": self.trace.to_dict(),
        }


@dataclass
class TracerouteHop:
    ttl: int
    node: str
    ip: str
    interface: str
    rtts_ms: List[float]
    icmp_response: str
    status: str  # 'hop' | 'reached' | 'timeout'

    def to_dict(self) -> dict:
        return {
            "ttl": self.ttl,
            "node": self.node,
            "ip": self.ip,
            "interface": self.interface,
            "rtts_ms": [round(r, 2) for r in self.rtts_ms],
            "icmp_response": self.icmp_response,
            "status": self.status,
        }


@dataclass
class TracerouteResult:
    source: str
    source_ip: str
    destination: str
    destination_ip: str
    is_cross_subnet: bool
    reached: bool
    hops: List[TracerouteHop]
    trace: PacketTrace

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "source_ip": self.source_ip,
            "destination": self.destination,
            "destination_ip": self.destination_ip,
            "is_cross_subnet": self.is_cross_subnet,
            "reached": self.reached,
            "hops": [h.to_dict() for h in self.hops],
            "trace": self.trace.to_dict(),
        }


class SimulationEngine:
    """Executes deterministic IPv6 forwarding simulations over a UniversityNetwork."""

    def __init__(self, network: UniversityNetwork) -> None:
        self.network = network
        self._seq_seed = 0

    def _resolve_source(self, source: str, dst_ip: Optional[ipaddress.IPv6Address] = None) -> tuple[Device, Interface]:
        dev = self.network.get_device(source)
        if dev is None:
            raise ValueError(f"Unknown source device: {source!r}")
        if dev.role == "switch":
            raise ValueError(f"Switch {dev.name} is Layer-2 only and cannot originate L3 IPv6 pings.")
        if dev.role == "router":
            if dst_ip is not None:
                route = self.network.lookup_route(dev, dst_ip)
                if route:
                    iface = dev.get_interface(route.interface)
                    if iface and iface.ipv6_network:
                        return dev, iface
            iface = dev.primary_interface
            if iface is None or iface.ipv6_network is None:
                raise ValueError(f"Router {dev.name} has no IPv6 interface configured.")
            return dev, iface
        iface = dev.primary_interface
        if iface is None or iface.ipv6_network is None:
            raise ValueError(f"Host {dev.name} has no IPv6 address configured.")
        return dev, iface

    def _resolve_destination(self, destination: str) -> tuple[Optional[Device], Optional[Interface], ipaddress.IPv6Address]:
        dev = self.network.get_device(destination)
        if dev is not None:
            if dev.role == "host" and dev.primary_interface and dev.primary_interface.ipv6_network:
                return dev, dev.primary_interface, dev.primary_interface.ipv6_network.ip
            if dev.role == "router" and dev.primary_interface and dev.primary_interface.ipv6_network:
                return dev, dev.primary_interface, dev.primary_interface.ipv6_network.ip
            raise ValueError(f"Device {dev.name} does not have an IPv6 target address.")
        try:
            dst_ip = ipaddress.IPv6Address(destination.strip())
        except ipaddress.AddressValueError as exc:
            raise ValueError(f"Invalid IPv6 destination or host name: {destination!r}") from exc
        owner_dev, owner_iface = self.network.find_device_by_ip(str(dst_ip))
        return owner_dev, owner_iface, dst_ip

    def _ensure_ndp(
        self,
        sender: Device,
        sender_iface: Interface,
        target_ip: ipaddress.IPv6Address,
        target_device: Device,
        target_iface: Interface,
        ndp_events: List[dict],
    ) -> str:
        """Resolve L2 MAC via NDP Neighbor Solicitation/Advertisement if not cached."""
        key = format_ipv6_cisco(target_ip)
        entry = sender.neighbor_cache.get(key)
        if entry:
            entry.state = "REACH"
            entry.age = 0
            return entry.mac

        # Perform simulated ICMPv6 NS (135) / NA (136) exchange.
        solicited_node_prefix = ipaddress.IPv6Network("ff02::1:ff00:0/104")
        tail_24 = int(target_ip) & 0xFFFFFF
        solicited_node_ip = ipaddress.IPv6Address(int(solicited_node_prefix.network_address) | tail_24)
        mcast_mac = f"33:33:FF:{(tail_24 >> 16) & 0xFF:02X}:{(tail_24 >> 8) & 0xFF:02X}:{tail_24 & 0xFF:02X}"

        sender.neighbor_cache[key] = NeighborEntry(
            ipv6_address=target_ip,
            mac=target_iface.mac,
            interface=sender_iface.name,
            state="REACH",
            age=0,
        )
        # Target also learns sender in its neighbor cache.
        if sender_iface.ipv6_network:
            s_key = format_ipv6_cisco(sender_iface.ipv6_network.ip)
            target_device.neighbor_cache[s_key] = NeighborEntry(
                ipv6_address=sender_iface.ipv6_network.ip,
                mac=sender_iface.mac,
                interface=target_iface.name,
                state="REACH",
                age=0,
            )

        ndp_events.append(
            {
                "type": "NS/NA",
                "requester": sender.name,
                "target": target_device.name,
                "target_ip": key,
                "solicited_node": format_ipv6_cisco(solicited_node_ip),
                "multicast_mac": mcast_mac,
                "resolved_mac": target_iface.mac.upper(),
                "interface": sender_iface.short_name,
                "summary": (
                    f"{sender.name} sent ICMPv6 Neighbor Solicitation (Type 135) for {key} "
                    f"to {format_ipv6_cisco(solicited_node_ip)}; {target_device.name} replied "
                    f"with Neighbor Advertisement (Type 136) [{target_iface.mac.upper()}]."
                ),
            }
        )
        return target_iface.mac

    def _compute_rtt_profile(self, is_cross_subnet: bool, is_router_source: bool, count: int) -> List[float]:
        """Deterministic, realistic lab LAN RTTs (sub-ms for L2, ~1.1-2.4 ms through router)."""
        self._seq_seed = (self._seq_seed + 1) % 100
        jitter_pattern = [0.0, 0.14, 0.08, 0.21, 0.05, 0.17, 0.11, 0.19, 0.06, 0.13]
        if is_router_source:
            base = 0.72
        elif is_cross_subnet:
            base = 1.42
        else:
            base = 0.44
        return [
            round(base + jitter_pattern[(i + self._seq_seed) % len(jitter_pattern)], 2)
            for i in range(count)
        ]

    def trace_packet(self, source: str, destination: str, hop_limit: int = DEFAULT_HOP_LIMIT) -> PacketTrace:
        """Build a full L2/L3 hop-by-hop trace for an ICMPv6 Echo Request & Reply."""
        dst_dev, dst_iface, dst_ip = self._resolve_destination(destination)
        src_dev, src_iface = self._resolve_source(source, dst_ip)
        src_ip = src_iface.ipv6_network.ip
        src_ip_str = format_ipv6_cisco(src_ip)
        dst_ip_str = format_ipv6_cisco(dst_ip)
        ndp_events: List[dict] = []
        hops: List[HopRecord] = []

        # Case 1: Self-ping (loopback/own address).
        if src_dev == dst_dev and src_ip == dst_ip:
            hops.append(
                HopRecord(
                    hop_number=1,
                    direction="request",
                    node=src_dev.name,
                    role=src_dev.role,
                    ingress_interface=src_iface.short_name,
                    egress_interface=src_iface.short_name,
                    action="Local Loopback",
                    detail=f"Destination {dst_ip_str} is assigned to local interface {src_iface.short_name}.",
                    l2_src_mac=src_iface.mac,
                    l2_dst_mac=src_iface.mac,
                    ethertype="0x86DD",
                    l3_src_ip=src_ip_str,
                    l3_dst_ip=dst_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hop_limit,
                    hop_limit_out=hop_limit,
                    icmp_type=128,
                    icmp_label="Echo Request",
                    icmp_code=0,
                    matched_route=f"L {dst_ip_str}/128 -> {src_iface.short_name}",
                    rtt_ms=0.05,
                )
            )
            return PacketTrace(
                source_name=src_dev.name,
                destination_name=dst_dev.name,
                source_ip=src_ip_str,
                destination_ip=dst_ip_str,
                is_cross_subnet=False,
                reachable=True,
                status_reason="Local interface loopback reply",
                hops=hops,
                request_path=[src_dev.name],
                reply_path=[src_dev.name],
                ndp_events=ndp_events,
                router_hop_limit_in=None,
                router_hop_limit_out=None,
            )

        # Case 2: Source is the Core Router R1-Uni-Core.
        if src_dev.role == "router":
            route = self.network.lookup_route(src_dev, dst_ip)
            if not route or not dst_dev or not dst_iface:
                hops.append(
                    HopRecord(
                        hop_number=1,
                        direction="request",
                        node=src_dev.name,
                        role="router",
                        ingress_interface=None,
                        egress_interface=None,
                        action="Drop (No Route)",
                        detail=f"No route in {src_dev.name} IPv6 routing table matches {dst_ip_str}.",
                        l2_src_mac=src_iface.mac,
                        l2_dst_mac="00:00:00:00:00:00",
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        matched_route="None",
                    )
                )
                return PacketTrace(
                    source_name=src_dev.name,
                    destination_name=None,
                    source_ip=src_ip_str,
                    destination_ip=dst_ip_str,
                    is_cross_subnet=False,
                    reachable=False,
                    status_reason=f"Destination unreachable: no route to {dst_ip_str}",
                    hops=hops,
                    request_path=[src_dev.name],
                    reply_path=[],
                    ndp_events=ndp_events,
                )

            egress = src_dev.get_interface(route.interface)
            sw_name = egress.connected_to
            dst_mac = self._ensure_ndp(src_dev, egress, dst_ip, dst_dev, dst_iface, ndp_events)
            route_str = f"{route.code} {format_ipv6_cisco(route.prefix)} -> {egress.short_name}"
            req_path = [src_dev.name, sw_name, dst_dev.name]
            rep_path = [dst_dev.name, sw_name, src_dev.name]

            hops.extend(
                [
                    HopRecord(
                        hop_number=1,
                        direction="request",
                        node=src_dev.name,
                        role="router",
                        ingress_interface=None,
                        egress_interface=egress.short_name,
                        action="Originate",
                        detail=f"Router originates ICMPv6 Echo Request via {egress.short_name}.",
                        l2_src_mac=egress.mac,
                        l2_dst_mac=dst_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        matched_route=route_str,
                        link_from=src_dev.name,
                        link_to=sw_name,
                        rtt_ms=0.08,
                    ),
                    HopRecord(
                        hop_number=2,
                        direction="request",
                        node=sw_name,
                        role="switch",
                        ingress_interface="Gi0/1",
                        egress_interface=dst_iface.connected_port,
                        action="L2 Switch",
                        detail=f"Forwarded Layer-2 frame toward {dst_dev.name} ({dst_mac.upper()}).",
                        l2_src_mac=egress.mac,
                        l2_dst_mac=dst_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        link_from=sw_name,
                        link_to=dst_dev.name,
                        rtt_ms=0.31,
                    ),
                    HopRecord(
                        hop_number=3,
                        direction="request",
                        node=dst_dev.name,
                        role=dst_dev.role,
                        ingress_interface=dst_iface.short_name,
                        egress_interface=None,
                        action="Deliver",
                        detail=f"{dst_dev.name} received Echo Request and prepares Echo Reply.",
                        l2_src_mac=egress.mac,
                        l2_dst_mac=dst_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        rtt_ms=0.45,
                    ),
                    HopRecord(
                        hop_number=4,
                        direction="reply",
                        node=dst_dev.name,
                        role=dst_dev.role,
                        ingress_interface=None,
                        egress_interface=dst_iface.short_name,
                        action="Reply",
                        detail=f"{dst_dev.name} transmits ICMPv6 Echo Reply to {src_dev.name}.",
                        l2_src_mac=dst_mac,
                        l2_dst_mac=egress.mac,
                        ethertype="0x86DD",
                        l3_src_ip=dst_ip_str,
                        l3_dst_ip=src_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=DEFAULT_HOP_LIMIT,
                        hop_limit_out=DEFAULT_HOP_LIMIT,
                        icmp_type=129,
                        icmp_label="Echo Reply",
                        icmp_code=0,
                        link_from=dst_dev.name,
                        link_to=sw_name,
                        rtt_ms=0.58,
                    ),
                    HopRecord(
                        hop_number=5,
                        direction="reply",
                        node=sw_name,
                        role="switch",
                        ingress_interface=dst_iface.connected_port,
                        egress_interface="Gi0/1",
                        action="L2 Switch",
                        detail=f"Switched reply frame up to {src_dev.name} Gi0/1.",
                        l2_src_mac=dst_mac,
                        l2_dst_mac=egress.mac,
                        ethertype="0x86DD",
                        l3_src_ip=dst_ip_str,
                        l3_dst_ip=src_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=DEFAULT_HOP_LIMIT,
                        hop_limit_out=DEFAULT_HOP_LIMIT,
                        icmp_type=129,
                        icmp_label="Echo Reply",
                        icmp_code=0,
                        link_from=sw_name,
                        link_to=src_dev.name,
                        rtt_ms=0.72,
                    ),
                    HopRecord(
                        hop_number=6,
                        direction="reply",
                        node=src_dev.name,
                        role="router",
                        ingress_interface=egress.short_name,
                        egress_interface=None,
                        action="Received Reply",
                        detail=f"{src_dev.name} received Echo Reply from {dst_ip_str}.",
                        l2_src_mac=dst_mac,
                        l2_dst_mac=egress.mac,
                        ethertype="0x86DD",
                        l3_src_ip=dst_ip_str,
                        l3_dst_ip=src_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=DEFAULT_HOP_LIMIT,
                        hop_limit_out=DEFAULT_HOP_LIMIT,
                        icmp_type=129,
                        icmp_label="Echo Reply",
                        icmp_code=0,
                        rtt_ms=0.84,
                    ),
                ]
            )
            return PacketTrace(
                source_name=src_dev.name,
                destination_name=dst_dev.name,
                source_ip=src_ip_str,
                destination_ip=dst_ip_str,
                is_cross_subnet=False,
                reachable=True,
                status_reason="Direct router-to-host ICMPv6 reachability verified",
                hops=hops,
                request_path=req_path,
                reply_path=rep_path,
                ndp_events=ndp_events,
            )

        # Case 3: Host-to-Host or Host-to-Gateway / Host-to-Unreachable IPv6.
        src_net = src_iface.ipv6_network.network
        src_switch = src_iface.connected_to
        same_subnet = dst_ip in src_net
        router = self.network.devices["R1-Uni-Core"]

        # 3a. Intra-subnet L2 switched path (bypasses R1-Uni-Core unless dst is gateway itself).
        if same_subnet:
            if dst_dev is None or dst_iface is None:
                hops.append(
                    HopRecord(
                        hop_number=1,
                        direction="request",
                        node=src_dev.name,
                        role="host",
                        ingress_interface=None,
                        egress_interface=src_iface.short_name,
                        action="NDP Unresolved",
                        detail=f"No host responded to ICMPv6 Neighbor Solicitation for {dst_ip_str} on {format_ipv6_cisco(src_net)}.",
                        l2_src_mac=src_iface.mac,
                        l2_dst_mac="33:33:FF:00:00:00",
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=135,
                        icmp_label="Neighbor Solicitation",
                        icmp_code=0,
                    )
                )
                return PacketTrace(
                    source_name=src_dev.name,
                    destination_name=None,
                    source_ip=src_ip_str,
                    destination_ip=dst_ip_str,
                    is_cross_subnet=False,
                    reachable=False,
                    status_reason=f"Host unreachable: NDP timeout for {dst_ip_str} on local subnet",
                    hops=hops,
                    request_path=[src_dev.name, src_switch],
                    reply_path=[],
                    ndp_events=ndp_events,
                )

            dst_mac = self._ensure_ndp(src_dev, src_iface, dst_ip, dst_dev, dst_iface, ndp_events)
            sw_egress = "Gi0/1" if dst_dev.role == "router" else dst_iface.connected_port
            req_path = [src_dev.name, src_switch, dst_dev.name]
            rep_path = [dst_dev.name, src_switch, src_dev.name]

            hops.extend(
                [
                    HopRecord(
                        hop_number=1,
                        direction="request",
                        node=src_dev.name,
                        role="host",
                        ingress_interface=None,
                        egress_interface="Eth0",
                        action="Originate (On-Link)",
                        detail=(
                            f"Destination {dst_ip_str} is on-link ({format_ipv6_cisco(src_net)}). "
                            f"Frame addressed directly to {dst_dev.name} MAC (bypasses router)."
                        ),
                        l2_src_mac=src_iface.mac,
                        l2_dst_mac=dst_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        matched_route=f"C {format_ipv6_cisco(src_net)} -> Eth0 (on-link)",
                        link_from=src_dev.name,
                        link_to=src_switch,
                        rtt_ms=0.09,
                    ),
                    HopRecord(
                        hop_number=2,
                        direction="request",
                        node=src_switch,
                        role="switch",
                        ingress_interface=src_iface.connected_port,
                        egress_interface=sw_egress,
                        action="L2 Switch",
                        detail=(
                            f"CAM lookup matched {format_mac_cisco(dst_mac)} on {sw_egress}. "
                            "Layer-3 Hop Limit untouched."
                        ),
                        l2_src_mac=src_iface.mac,
                        l2_dst_mac=dst_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        link_from=src_switch,
                        link_to=dst_dev.name,
                        rtt_ms=0.22,
                    ),
                    HopRecord(
                        hop_number=3,
                        direction="request",
                        node=dst_dev.name,
                        role=dst_dev.role,
                        ingress_interface=dst_iface.short_name,
                        egress_interface=None,
                        action="Deliver",
                        detail=f"{dst_dev.name} accepted Echo Request (Hop Limit still {hop_limit}).",
                        l2_src_mac=src_iface.mac,
                        l2_dst_mac=dst_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        rtt_ms=0.31,
                    ),
                    HopRecord(
                        hop_number=4,
                        direction="reply",
                        node=dst_dev.name,
                        role=dst_dev.role,
                        ingress_interface=None,
                        egress_interface=dst_iface.short_name,
                        action="Reply (On-Link)",
                        detail=f"{dst_dev.name} sends ICMPv6 Echo Reply directly to {src_dev.name}.",
                        l2_src_mac=dst_mac,
                        l2_dst_mac=src_iface.mac,
                        ethertype="0x86DD",
                        l3_src_ip=dst_ip_str,
                        l3_dst_ip=src_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=DEFAULT_HOP_LIMIT,
                        hop_limit_out=DEFAULT_HOP_LIMIT,
                        icmp_type=129,
                        icmp_label="Echo Reply",
                        icmp_code=0,
                        link_from=dst_dev.name,
                        link_to=src_switch,
                        rtt_ms=0.39,
                    ),
                    HopRecord(
                        hop_number=5,
                        direction="reply",
                        node=src_switch,
                        role="switch",
                        ingress_interface=sw_egress,
                        egress_interface=src_iface.connected_port,
                        action="L2 Switch",
                        detail=f"CAM lookup matched {format_mac_cisco(src_iface.mac)} on {src_iface.connected_port}.",
                        l2_src_mac=dst_mac,
                        l2_dst_mac=src_iface.mac,
                        ethertype="0x86DD",
                        l3_src_ip=dst_ip_str,
                        l3_dst_ip=src_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=DEFAULT_HOP_LIMIT,
                        hop_limit_out=DEFAULT_HOP_LIMIT,
                        icmp_type=129,
                        icmp_label="Echo Reply",
                        icmp_code=0,
                        link_from=src_switch,
                        link_to=src_dev.name,
                        rtt_ms=0.47,
                    ),
                    HopRecord(
                        hop_number=6,
                        direction="reply",
                        node=src_dev.name,
                        role="host",
                        ingress_interface="Eth0",
                        egress_interface=None,
                        action="Received Reply",
                        detail=f"Intra-subnet Echo Reply received with 0 router hops (Hop Limit {DEFAULT_HOP_LIMIT}).",
                        l2_src_mac=dst_mac,
                        l2_dst_mac=src_iface.mac,
                        ethertype="0x86DD",
                        l3_src_ip=dst_ip_str,
                        l3_dst_ip=src_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=DEFAULT_HOP_LIMIT,
                        hop_limit_out=DEFAULT_HOP_LIMIT,
                        icmp_type=129,
                        icmp_label="Echo Reply",
                        icmp_code=0,
                        rtt_ms=0.52,
                    ),
                ]
            )
            return PacketTrace(
                source_name=src_dev.name,
                destination_name=dst_dev.name,
                source_ip=src_ip_str,
                destination_ip=dst_ip_str,
                is_cross_subnet=False,
                reachable=True,
                status_reason="Intra-subnet Layer-2 switching succeeded (router bypassed)",
                hops=hops,
                request_path=req_path,
                reply_path=rep_path,
                ndp_events=ndp_events,
            )

        # 3b. Cross-subnet L3 routed path through R1-Uni-Core.
        src_subnet = self.network.subnets[src_dev.subnet_id]
        r_ingress = router.interfaces[src_subnet.router_interface]
        gw_mac = self._ensure_ndp(src_dev, src_iface, src_subnet.gateway_link_local, router, r_ingress, ndp_events)
        route: Optional[RouteEntry] = self.network.lookup_route(router, dst_ip)

        if route is None:
            hops.extend(
                [
                    HopRecord(
                        hop_number=1,
                        direction="request",
                        node=src_dev.name,
                        role="host",
                        ingress_interface=None,
                        egress_interface="Eth0",
                        action="Originate (Off-Link)",
                        detail=f"{dst_ip_str} is outside {format_ipv6_cisco(src_net)}; forwarding to default gateway FE80::1.",
                        l2_src_mac=src_iface.mac,
                        l2_dst_mac=gw_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        matched_route="S ::/0 -> FE80::1",
                        link_from=src_dev.name,
                        link_to=src_switch,
                        rtt_ms=0.12,
                    ),
                    HopRecord(
                        hop_number=2,
                        direction="request",
                        node=src_switch,
                        role="switch",
                        ingress_interface=src_iface.connected_port,
                        egress_interface="Gi0/1",
                        action="L2 Switch",
                        detail=f"Switched frame toward default gateway {router.name} ({r_ingress.short_name}).",
                        l2_src_mac=src_iface.mac,
                        l2_dst_mac=gw_mac,
                        ethertype="0x86DD",
                        l3_src_ip=src_ip_str,
                        l3_dst_ip=dst_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=128,
                        icmp_label="Echo Request",
                        icmp_code=0,
                        link_from=src_switch,
                        link_to=router.name,
                        rtt_ms=0.34,
                    ),
                    HopRecord(
                        hop_number=3,
                        direction="request",
                        node=router.name,
                        role="router",
                        ingress_interface=r_ingress.short_name,
                        egress_interface=None,
                        action="Drop (No Route)",
                        detail=f"No route in {router.name} table matches {dst_ip_str}. Sent ICMPv6 Destination Unreachable (Type 1, Code 0).",
                        l2_src_mac=r_ingress.mac,
                        l2_dst_mac=src_iface.mac,
                        ethertype="0x86DD",
                        l3_src_ip=format_ipv6_cisco(src_subnet.gateway_global),
                        l3_dst_ip=src_ip_str,
                        next_header="58 (ICMPv6)",
                        hop_limit_in=hop_limit,
                        hop_limit_out=hop_limit,
                        icmp_type=1,
                        icmp_label="Destination Unreachable (No route)",
                        icmp_code=0,
                        matched_route="None",
                        rtt_ms=0.58,
                    ),
                ]
            )
            return PacketTrace(
                source_name=src_dev.name,
                destination_name=None,
                source_ip=src_ip_str,
                destination_ip=dst_ip_str,
                is_cross_subnet=True,
                reachable=False,
                status_reason=f"Destination unreachable: no route to {dst_ip_str} on {router.name}",
                hops=hops,
                request_path=[src_dev.name, src_switch, router.name],
                reply_path=[],
                ndp_events=ndp_events,
            )

        r_egress = router.get_interface(route.interface)
        dst_switch = r_egress.connected_to
        if dst_dev is None or dst_iface is None:
            hops.append(
                HopRecord(
                    hop_number=1,
                    direction="request",
                    node=router.name,
                    role="router",
                    ingress_interface=r_ingress.short_name,
                    egress_interface=r_egress.short_name,
                    action="NDP Unresolved",
                    detail=f"Matched {format_ipv6_cisco(route.prefix)}, but no host responded to NDP for {dst_ip_str}.",
                    l2_src_mac=r_egress.mac,
                    l2_dst_mac="33:33:FF:00:00:00",
                    ethertype="0x86DD",
                    l3_src_ip=src_ip_str,
                    l3_dst_ip=dst_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hop_limit,
                    hop_limit_out=hop_limit - 1,
                    icmp_type=3,
                    icmp_label="Destination Unreachable (Address unreachable)",
                    icmp_code=3,
                    matched_route=f"{route.code} {format_ipv6_cisco(route.prefix)} -> {r_egress.short_name}",
                )
            )
            return PacketTrace(
                source_name=src_dev.name,
                destination_name=None,
                source_ip=src_ip_str,
                destination_ip=dst_ip_str,
                is_cross_subnet=True,
                reachable=False,
                status_reason=f"Address unreachable: NDP timeout for {dst_ip_str}",
                hops=hops,
                request_path=[src_dev.name, src_switch, router.name, dst_switch],
                reply_path=[],
                ndp_events=ndp_events,
            )

        # Ensure Hop Limit allows traversal.
        hl_after_req_router = hop_limit - 1
        if hl_after_req_router <= 0:
            hops.append(
                HopRecord(
                    hop_number=1,
                    direction="request",
                    node=router.name,
                    role="router",
                    ingress_interface=r_ingress.short_name,
                    egress_interface=None,
                    action="Time Exceeded",
                    detail=f"Hop Limit reached 0 at {router.name}. ICMPv6 Time Exceeded (Type 3, Code 0) returned.",
                    l2_src_mac=r_ingress.mac,
                    l2_dst_mac=src_iface.mac,
                    ethertype="0x86DD",
                    l3_src_ip=format_ipv6_cisco(src_subnet.gateway_global),
                    l3_dst_ip=src_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hop_limit,
                    hop_limit_out=0,
                    icmp_type=3,
                    icmp_label="Time Exceeded",
                    icmp_code=0,
                    matched_route=f"{route.code} {format_ipv6_cisco(route.prefix)} -> {r_egress.short_name}",
                )
            )
            return PacketTrace(
                source_name=src_dev.name,
                destination_name=dst_dev.name,
                source_ip=src_ip_str,
                destination_ip=dst_ip_str,
                is_cross_subnet=True,
                reachable=False,
                status_reason="Hop limit exceeded at R1-Uni-Core",
                hops=hops,
                request_path=[src_dev.name, src_switch, router.name],
                reply_path=[],
                ndp_events=ndp_events,
            )

        # Resolve destination MAC on egress subnet via NDP.
        dst_mac = self._ensure_ndp(router, r_egress, dst_ip, dst_dev, dst_iface, ndp_events)
        src_mac_back = self._ensure_ndp(router, r_ingress, src_ip, src_dev, src_iface, ndp_events)
        dst_route_str = f"{route.code} {format_ipv6_cisco(route.prefix)} -> {r_egress.short_name}"
        src_route_str = f"C {format_ipv6_cisco(src_net)} -> {r_ingress.short_name}"

        req_path = [src_dev.name, src_switch, router.name, dst_switch, dst_dev.name]
        rep_path = [dst_dev.name, dst_switch, router.name, src_switch, src_dev.name]

        # Reply hop limit after returning through R1-Uni-Core.
        hl_reply_out = DEFAULT_HOP_LIMIT - 1

        hops.extend(
            [
                HopRecord(
                    hop_number=1,
                    direction="request",
                    node=src_dev.name,
                    role="host",
                    ingress_interface=None,
                    egress_interface="Eth0",
                    action="Originate (Off-Link)",
                    detail=(
                        f"Destination {dst_ip_str} is in another /64 subnet. "
                        f"Encapsulated to default gateway {router.name} ({format_ipv6_cisco(src_subnet.gateway_link_local)})."
                    ),
                    l2_src_mac=src_iface.mac,
                    l2_dst_mac=gw_mac,
                    ethertype="0x86DD",
                    l3_src_ip=src_ip_str,
                    l3_dst_ip=dst_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hop_limit,
                    hop_limit_out=hop_limit,
                    icmp_type=128,
                    icmp_label="Echo Request",
                    icmp_code=0,
                    matched_route="S ::/0 -> FE80::1",
                    link_from=src_dev.name,
                    link_to=src_switch,
                    rtt_ms=0.11,
                ),
                HopRecord(
                    hop_number=2,
                    direction="request",
                    node=src_switch,
                    role="switch",
                    ingress_interface=src_iface.connected_port,
                    egress_interface="Gi0/1",
                    action="L2 Switch",
                    detail=f"CAM lookup forwarded frame to router uplink Gi0/1 ({format_mac_cisco(gw_mac)}).",
                    l2_src_mac=src_iface.mac,
                    l2_dst_mac=gw_mac,
                    ethertype="0x86DD",
                    l3_src_ip=src_ip_str,
                    l3_dst_ip=dst_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hop_limit,
                    hop_limit_out=hop_limit,
                    icmp_type=128,
                    icmp_label="Echo Request",
                    icmp_code=0,
                    link_from=src_switch,
                    link_to=router.name,
                    rtt_ms=0.28,
                ),
                HopRecord(
                    hop_number=3,
                    direction="request",
                    node=router.name,
                    role="router",
                    ingress_interface=r_ingress.short_name,
                    egress_interface=r_egress.short_name,
                    action="L3 Route (LPM)",
                    detail=(
                        f"Matched {dst_route_str}. Decremented Hop Limit {hop_limit} → {hl_after_req_router} "
                        f"and rewrote L2 MAC header ({format_mac_cisco(r_egress.mac)} → {format_mac_cisco(dst_mac)})."
                    ),
                    l2_src_mac=r_egress.mac,
                    l2_dst_mac=dst_mac,
                    ethertype="0x86DD",
                    l3_src_ip=src_ip_str,
                    l3_dst_ip=dst_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hop_limit,
                    hop_limit_out=hl_after_req_router,
                    icmp_type=128,
                    icmp_label="Echo Request",
                    icmp_code=0,
                    matched_route=dst_route_str,
                    link_from=router.name,
                    link_to=dst_switch,
                    rtt_ms=0.49,
                ),
                HopRecord(
                    hop_number=4,
                    direction="request",
                    node=dst_switch,
                    role="switch",
                    ingress_interface="Gi0/1",
                    egress_interface=dst_iface.connected_port,
                    action="L2 Switch",
                    detail=f"CAM lookup delivered frame to {dst_dev.name} on {dst_iface.connected_port}.",
                    l2_src_mac=r_egress.mac,
                    l2_dst_mac=dst_mac,
                    ethertype="0x86DD",
                    l3_src_ip=src_ip_str,
                    l3_dst_ip=dst_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hl_after_req_router,
                    hop_limit_out=hl_after_req_router,
                    icmp_type=128,
                    icmp_label="Echo Request",
                    icmp_code=0,
                    link_from=dst_switch,
                    link_to=dst_dev.name,
                    rtt_ms=0.66,
                ),
                HopRecord(
                    hop_number=5,
                    direction="request",
                    node=dst_dev.name,
                    role="host",
                    ingress_interface="Eth0",
                    egress_interface=None,
                    action="Deliver",
                    detail=f"{dst_dev.name} received Echo Request with Hop Limit {hl_after_req_router}.",
                    l2_src_mac=r_egress.mac,
                    l2_dst_mac=dst_mac,
                    ethertype="0x86DD",
                    l3_src_ip=src_ip_str,
                    l3_dst_ip=dst_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hl_after_req_router,
                    hop_limit_out=hl_after_req_router,
                    icmp_type=128,
                    icmp_label="Echo Request",
                    icmp_code=0,
                    rtt_ms=0.77,
                ),
                HopRecord(
                    hop_number=6,
                    direction="reply",
                    node=dst_dev.name,
                    role="host",
                    ingress_interface=None,
                    egress_interface="Eth0",
                    action="Reply (Off-Link)",
                    detail=f"{dst_dev.name} sends ICMPv6 Echo Reply toward gateway {r_egress.short_name} (FE80::1).",
                    l2_src_mac=dst_mac,
                    l2_dst_mac=r_egress.mac,
                    ethertype="0x86DD",
                    l3_src_ip=dst_ip_str,
                    l3_dst_ip=src_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=DEFAULT_HOP_LIMIT,
                    hop_limit_out=DEFAULT_HOP_LIMIT,
                    icmp_type=129,
                    icmp_label="Echo Reply",
                    icmp_code=0,
                    matched_route="S ::/0 -> FE80::1",
                    link_from=dst_dev.name,
                    link_to=dst_switch,
                    rtt_ms=0.88,
                ),
                HopRecord(
                    hop_number=7,
                    direction="reply",
                    node=dst_switch,
                    role="switch",
                    ingress_interface=dst_iface.connected_port,
                    egress_interface="Gi0/1",
                    action="L2 Switch",
                    detail=f"Switched Echo Reply up to {router.name} {r_egress.short_name}.",
                    l2_src_mac=dst_mac,
                    l2_dst_mac=r_egress.mac,
                    ethertype="0x86DD",
                    l3_src_ip=dst_ip_str,
                    l3_dst_ip=src_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=DEFAULT_HOP_LIMIT,
                    hop_limit_out=DEFAULT_HOP_LIMIT,
                    icmp_type=129,
                    icmp_label="Echo Reply",
                    icmp_code=0,
                    link_from=dst_switch,
                    link_to=router.name,
                    rtt_ms=1.04,
                ),
                HopRecord(
                    hop_number=8,
                    direction="reply",
                    node=router.name,
                    role="router",
                    ingress_interface=r_egress.short_name,
                    egress_interface=r_ingress.short_name,
                    action="L3 Route (LPM)",
                    detail=(
                        f"Matched {src_route_str}. Decremented Hop Limit {DEFAULT_HOP_LIMIT} → {hl_reply_out} "
                        f"and rewrote L2 MAC header ({format_mac_cisco(r_ingress.mac)} → {format_mac_cisco(src_mac_back)})."
                    ),
                    l2_src_mac=r_ingress.mac,
                    l2_dst_mac=src_mac_back,
                    ethertype="0x86DD",
                    l3_src_ip=dst_ip_str,
                    l3_dst_ip=src_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=DEFAULT_HOP_LIMIT,
                    hop_limit_out=hl_reply_out,
                    icmp_type=129,
                    icmp_label="Echo Reply",
                    icmp_code=0,
                    matched_route=src_route_str,
                    link_from=router.name,
                    link_to=src_switch,
                    rtt_ms=1.22,
                ),
                HopRecord(
                    hop_number=9,
                    direction="reply",
                    node=src_switch,
                    role="switch",
                    ingress_interface="Gi0/1",
                    egress_interface=src_iface.connected_port,
                    action="L2 Switch",
                    detail=f"CAM lookup delivered Echo Reply to {src_dev.name} on {src_iface.connected_port}.",
                    l2_src_mac=r_ingress.mac,
                    l2_dst_mac=src_mac_back,
                    ethertype="0x86DD",
                    l3_src_ip=dst_ip_str,
                    l3_dst_ip=src_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hl_reply_out,
                    hop_limit_out=hl_reply_out,
                    icmp_type=129,
                    icmp_label="Echo Reply",
                    icmp_code=0,
                    link_from=src_switch,
                    link_to=src_dev.name,
                    rtt_ms=1.36,
                ),
                HopRecord(
                    hop_number=10,
                    direction="reply",
                    node=src_dev.name,
                    role="host",
                    ingress_interface="Eth0",
                    egress_interface=None,
                    action="Received Reply",
                    detail=f"Cross-subnet Echo Reply received with Hop Limit {hl_reply_out} (decremented by {router.name}).",
                    l2_src_mac=r_ingress.mac,
                    l2_dst_mac=src_mac_back,
                    ethertype="0x86DD",
                    l3_src_ip=dst_ip_str,
                    l3_dst_ip=src_ip_str,
                    next_header="58 (ICMPv6)",
                    hop_limit_in=hl_reply_out,
                    hop_limit_out=hl_reply_out,
                    icmp_type=129,
                    icmp_label="Echo Reply",
                    icmp_code=0,
                    rtt_ms=1.48,
                ),
            ]
        )

        return PacketTrace(
            source_name=src_dev.name,
            destination_name=dst_dev.name,
            source_ip=src_ip_str,
            destination_ip=dst_ip_str,
            is_cross_subnet=True,
            reachable=True,
            status_reason=(
                f"Cross-subnet routing succeeded via {router.name} "
                f"({r_ingress.short_name} → {r_egress.short_name})"
            ),
            hops=hops,
            request_path=req_path,
            reply_path=rep_path,
            ndp_events=ndp_events,
            router_hop_limit_in=hop_limit,
            router_hop_limit_out=hl_after_req_router,
        )

    def ping(self, source: str, destination: str, count: int = 4) -> PingResult:
        """Simulate an ICMPv6 Echo Request/Reply ping exchange."""
        count = max(1, min(int(count), 20))
        trace = self.trace_packet(source, destination)
        src_dev = self.network.get_device(source)
        is_router_src = bool(src_dev and src_dev.role == "router")

        if trace.reachable:
            rtts = self._compute_rtt_profile(trace.is_cross_subnet, is_router_src, count)
            reply_hl = DEFAULT_HOP_LIMIT - 1 if trace.is_cross_subnet else DEFAULT_HOP_LIMIT
            packets = [
                {
                    "seq": i + 1,
                    "bytes": 64,
                    "from": trace.destination_ip,
                    "hop_limit": reply_hl,
                    "rtt_ms": rtt,
                    "status": "reply",
                }
                for i, rtt in enumerate(rtts)
            ]
            return PingResult(
                source=trace.source_name,
                source_ip=trace.source_ip,
                destination=trace.destination_name or trace.destination_ip,
                destination_ip=trace.destination_ip,
                count=count,
                received=count,
                lost=0,
                loss_percent=0.0,
                min_rtt_ms=min(rtts),
                avg_rtt_ms=sum(rtts) / len(rtts),
                max_rtt_ms=max(rtts),
                rtts_ms=rtts,
                reply_hop_limit=reply_hl,
                is_cross_subnet=trace.is_cross_subnet,
                reachable=True,
                status_reason=trace.status_reason,
                trace=trace,
                packets=packets,
            )

        packets = [
            {
                "seq": i + 1,
                "bytes": 0,
                "from": trace.destination_ip,
                "hop_limit": None,
                "rtt_ms": None,
                "status": "timeout",
            }
            for i in range(count)
        ]
        return PingResult(
            source=trace.source_name,
            source_ip=trace.source_ip,
            destination=trace.destination_name or trace.destination_ip,
            destination_ip=trace.destination_ip,
            count=count,
            received=0,
            lost=count,
            loss_percent=100.0,
            min_rtt_ms=0.0,
            avg_rtt_ms=0.0,
            max_rtt_ms=0.0,
            rtts_ms=[],
            reply_hop_limit=None,
            is_cross_subnet=trace.is_cross_subnet,
            reachable=False,
            status_reason=trace.status_reason,
            trace=trace,
            packets=packets,
        )

    def traceroute(self, source: str, destination: str) -> TracerouteResult:
        """Simulate an IPv6 traceroute showing every Layer-3 hop."""
        trace = self.trace_packet(source, destination)
        src_dev = self.network.get_device(source)
        hops: List[TracerouteHop] = []

        if trace.is_cross_subnet and src_dev and src_dev.role == "host":
            src_subnet = self.network.subnets[src_dev.subnet_id]
            gw_ip = format_ipv6_cisco(src_subnet.gateway_global)
            hops.append(
                TracerouteHop(
                    ttl=1,
                    node="R1-Uni-Core",
                    ip=gw_ip,
                    interface=src_subnet.router_interface_short,
                    rtts_ms=[0.48, 0.51, 0.44],
                    icmp_response="ICMPv6 Time Exceeded (Type 3, Code 0)",
                    status="hop",
                )
            )
            if trace.reachable:
                hops.append(
                    TracerouteHop(
                        ttl=2,
                        node=trace.destination_name or trace.destination_ip,
                        ip=trace.destination_ip,
                        interface="Eth0",
                        rtts_ms=[1.42, 1.56, 1.38],
                        icmp_response="ICMPv6 Echo Reply (Type 129, Code 0)",
                        status="reached",
                    )
                )
            else:
                hops.append(
                    TracerouteHop(
                        ttl=2,
                        node="*",
                        ip="*",
                        interface="-",
                        rtts_ms=[],
                        icmp_response="ICMPv6 Destination Unreachable (Type 1, Code 0)",
                        status="timeout",
                    )
                )
        else:
            if trace.reachable:
                hops.append(
                    TracerouteHop(
                        ttl=1,
                        node=trace.destination_name or trace.destination_ip,
                        ip=trace.destination_ip,
                        interface="Eth0",
                        rtts_ms=[0.42, 0.46, 0.39],
                        icmp_response="ICMPv6 Echo Reply (Type 129, Code 0)",
                        status="reached",
                    )
                )
            else:
                hops.append(
                    TracerouteHop(
                        ttl=1,
                        node="*",
                        ip="*",
                        interface="-",
                        rtts_ms=[],
                        icmp_response="Request timed out (NDP unresolved)",
                        status="timeout",
                    )
                )

        return TracerouteResult(
            source=trace.source_name,
            source_ip=trace.source_ip,
            destination=trace.destination_name or trace.destination_ip,
            destination_ip=trace.destination_ip,
            is_cross_subnet=trace.is_cross_subnet,
            reached=trace.reachable,
            hops=hops,
            trace=trace,
        )
