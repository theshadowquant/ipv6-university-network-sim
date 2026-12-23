"""Cisco IOS-style CLI emulator for R1-Uni-Core, switches, and PC hosts."""

from __future__ import annotations

from typing import List, Optional

from .engine import PingResult, SimulationEngine, TracerouteResult
from .topology import Device, UniversityNetwork, format_ipv6_cisco, format_mac_cisco


class CiscoCLI:
    """Executes realistic Cisco IOS and PC IPv6 diagnostic commands."""

    def __init__(self, network: UniversityNetwork, engine: SimulationEngine) -> None:
        self.network = network
        self.engine = engine

    def get_prompt(self, device_name: str = "R1-Uni-Core") -> str:
        dev = self.network.get_device(device_name)
        if not dev:
            return "R1-Uni-Core#"
        if dev.role == "host":
            return f"{dev.name}>"
        return f"{dev.name}#"

    def execute(self, command: str, device_name: str = "R1-Uni-Core") -> dict:
        raw = command.strip()
        dev = self.network.get_device(device_name) or self.network.devices["R1-Uni-Core"]
        prompt = self.get_prompt(dev.name)

        if not raw:
            return {"device": dev.name, "prompt": prompt, "command": "", "output": "", "ok": True, "action": None}

        tokens = raw.split()
        low = " ".join(tokens).lower()

        if low in {"clear", "cls"}:
            return {"device": dev.name, "prompt": prompt, "command": raw, "output": "", "ok": True, "action": "clear"}

        if low in {"help", "?", "show ?"}:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": self._help_text(dev),
                "ok": True,
                "action": None,
            }

        if low in {"show ipv6 interface brief", "sh ipv6 int br", "sh ipv6 int brief"}:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": self._show_ipv6_interface_brief(dev),
                "ok": True,
                "action": None,
            }

        if low in {"show ipv6 route", "sh ipv6 route", "show ipv6 route summary"}:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": self._show_ipv6_route(dev),
                "ok": True,
                "action": None,
            }

        if low in {"show ipv6 neighbors", "show ipv6 neighbor", "sh ipv6 nei", "sh ipv6 neighbors"}:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": self._show_ipv6_neighbors(dev),
                "ok": True,
                "action": None,
            }

        if low in {"clear ipv6 neighbors", "clear ipv6 neighbor"}:
            self.network.clear_ndp_caches()
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": "IPv6 neighbor cache cleared on all devices.",
                "ok": True,
                "action": "refresh_state",
            }

        if low in {"show running-config", "sh run"}:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": self._show_running_config(dev),
                "ok": True,
                "action": None,
            }

        if low in {"show mac address-table", "show mac-address-table"}:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": self._show_mac_table(dev),
                "ok": True,
                "action": None,
            }

        if low in {"ipconfig", "ipconfig /all", "ifconfig", "ip -6 addr"}:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": self._pc_ipconfig(dev),
                "ok": True,
                "action": None,
            }

        if tokens[0].lower() == "ping":
            return self._handle_ping(dev, tokens, raw, prompt)

        if tokens[0].lower() in {"traceroute", "tracert", "traceroute6"}:
            return self._handle_traceroute(dev, tokens, raw, prompt)

        return {
            "device": dev.name,
            "prompt": prompt,
            "command": raw,
            "output": (
                f"% Invalid input detected at '^' marker.\n"
                f"Type 'help' to list supported commands on {dev.name}."
            ),
            "ok": False,
            "action": None,
        }

    def _help_text(self, dev: Device) -> str:
        if dev.role == "router":
            return (
                "Supported R1-Uni-Core EXEC commands:\n"
                "  show ipv6 interface brief   Display IPv6 interface status & addresses\n"
                "  show ipv6 route             Display IPv6 routing table\n"
                "  show ipv6 neighbors         Display IPv6 NDP neighbor cache\n"
                "  show running-config         Display active router configuration\n"
                "  ping <ipv6 | host>          Send 5 ICMPv6 Echo Requests\n"
                "  traceroute <ipv6 | host>    Trace IPv6 path to destination\n"
                "  clear ipv6 neighbors        Flush NDP cache (test cold NS/NA)\n"
                "  clear                       Clear terminal screen"
            )
        if dev.role == "switch":
            return (
                f"Supported {dev.name} EXEC commands:\n"
                "  show mac address-table      Display Layer-2 CAM table\n"
                "  show running-config         Display switch VLAN & port config\n"
                "  clear                       Clear terminal screen"
            )
        return (
            f"Supported {dev.name} commands:\n"
            "  ipconfig /all               Display host IPv6 & MAC settings\n"
            "  ping <ipv6 | host>          Send 4 ICMPv6 Echo Requests\n"
            "  traceroute <ipv6 | host>    Trace Layer-3 hops to destination\n"
            "  show ipv6 neighbors         Display local NDP neighbor cache\n"
            "  clear                       Clear terminal screen"
        )

    def _show_ipv6_interface_brief(self, dev: Device) -> str:
        if dev.role == "switch":
            return f"% Command '{dev.name}' is a Layer-2 switch; use 'show mac address-table' or switch CLI to R1-Uni-Core."
        lines: List[str] = []
        for iface in dev.interfaces.values():
            status = f"[{iface.admin_status}/{iface.protocol_status}]"
            lines.append(f"{iface.name:<28} {status}")
            if iface.link_local:
                lines.append(f"    {format_ipv6_cisco(iface.link_local)}")
            else:
                lines.append("    unassigned")
            if iface.ipv6_network:
                lines.append(f"    {format_ipv6_cisco(iface.ipv6_network.ip)}")
        return "\n".join(lines)

    def _show_ipv6_route(self, dev: Device) -> str:
        if dev.role == "switch":
            return f"% {dev.name} is a Layer-2 switch (no IPv6 routing table)."
        header = [
            f"IPv6 Routing Table - default - {len(dev.routing_table)} entries",
            "Codes: C - Connected, L - Local, S - Static, U - Per-user Static route",
            "       B - BGP, R - RIP, H - NHRP, I1 - ISIS L1, I2 - ISIS L2",
            "       O - OSPF Intra, OI - OSPF Inter, OE1 - OSPF ext 1, OE2 - OSPF ext 2",
        ]
        for route in dev.routing_table:
            prefix_str = format_ipv6_cisco(route.prefix)
            header.append(f"{route.code:<3} {prefix_str} [{route.administrative_distance}/{route.metric}]")
            if route.next_hop:
                header.append(f"     via {route.next_hop}, {route.interface}")
            else:
                header.append(f"     via {route.interface}, directly connected")
        return "\n".join(header)

    def _show_ipv6_neighbors(self, dev: Device) -> str:
        if dev.role == "switch":
            return f"% {dev.name} is a Layer-2 switch (no NDP cache)."
        lines = [f"{'IPv6 Address':<28} {'Age':>4}  {'Link-layer Addr':<16} {'State':<7} Interface"]
        if not dev.neighbor_cache:
            lines.append("(Neighbor cache is empty — send a ping to trigger ICMPv6 NDP NS/NA resolution)")
            return "\n".join(lines)
        for entry in sorted(dev.neighbor_cache.values(), key=lambda e: (e.interface, str(e.ipv6_address))):
            iface = dev.get_interface(entry.interface)
            short = iface.short_name if iface else entry.interface
            if short.startswith("G0/"):
                short = short.replace("G0/", "Gi0/")
            lines.append(
                f"{format_ipv6_cisco(entry.ipv6_address):<28} {entry.age:>4}  "
                f"{format_mac_cisco(entry.mac):<16} {entry.state:<7} {short}"
            )
        return "\n".join(lines)

    def _show_mac_table(self, dev: Device) -> str:
        if dev.role != "switch":
            return f"% Use a departmental switch (SW-CS, SW-Admin, SW-Library) to view a CAM table."
        subnet = self.network.subnets[dev.subnet_id]
        lines = [
            "          Mac Address Table",
            "-------------------------------------------",
            "Vlan    Mac Address       Type        Ports",
            "----    -----------       --------    -----",
        ]
        for mac, port in sorted(dev.mac_table.items(), key=lambda item: item[1]):
            lines.append(f"{subnet.vlan_id:>4}    {format_mac_cisco(mac):<17} DYNAMIC     {port}")
        lines.append(f"Total Mac Addresses for this criterion: {len(dev.mac_table)}")
        return "\n".join(lines)

    def _show_running_config(self, dev: Device) -> str:
        if dev.role == "router":
            lines = [
                "Building configuration...",
                "!",
                f"hostname {dev.name}",
                "!",
                "ipv6 unicast-routing",
                "!",
            ]
            for iface in dev.interfaces.values():
                lines.append(f"interface {iface.name}")
                lines.append(f" description {iface.description}")
                lines.append(" no ip address")
                if iface.ipv6_network:
                    lines.append(f" ipv6 address {format_ipv6_cisco(iface.ipv6_network)}")
                if iface.link_local:
                    lines.append(f" ipv6 address {format_ipv6_cisco(iface.link_local)} link-local")
                lines.append(" no shutdown")
                lines.append("!")
            lines.append("end")
            return "\n".join(lines)
        if dev.role == "switch":
            subnet = self.network.subnets[dev.subnet_id]
            lines = [
                "Building configuration...",
                "!",
                f"hostname {dev.name}",
                "!",
                f"vlan {subnet.vlan_id}",
                f" name {subnet.name.replace(' ', '_')}",
                "!",
            ]
            for iface in dev.interfaces.values():
                lines.append(f"interface {iface.name}")
                lines.append(f" description {iface.description}")
                lines.append(f" switchport access vlan {subnet.vlan_id}")
                lines.append(" switchport mode access")
                lines.append("!")
            lines.append("end")
            return "\n".join(lines)
        return self._pc_ipconfig(dev)

    def _pc_ipconfig(self, dev: Device) -> str:
        iface = dev.primary_interface
        if not iface or not iface.ipv6_network:
            return f"{dev.name}: No IPv6 configuration."
        return "\n".join(
            [
                f"Host Name . . . . . . . . . : {dev.name}",
                f"Ethernet adapter {iface.name}:",
                f"   Physical Address. . . . . : {iface.mac.upper().replace(':', '-')}",
                f"   IPv6 Address. . . . . . . : {format_ipv6_cisco(iface.ipv6_network.ip)}/{iface.ipv6_network.network.prefixlen}",
                f"   Link-local IPv6 Address . : {format_ipv6_cisco(iface.link_local)}",
                f"   Default Gateway . . . . . : {format_ipv6_cisco(dev.default_gateway_ll)}",
                f"                               {format_ipv6_cisco(dev.default_gateway)}",
                f"   Connected Switch Port . . : {iface.connected_to} ({iface.connected_port})",
            ]
        )

    def _handle_ping(self, dev: Device, tokens: List[str], raw: str, prompt: str) -> dict:
        if dev.role == "switch":
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": f"% {dev.name} is a Layer-2 switch. Run ping from R1-Uni-Core or a workstation PC.",
                "ok": False,
                "action": None,
            }
        # Accept `ping <dst>`, `ping -6 <dst>`, `ping ipv6 <dst>`, optionally `source <src>`
        args = [t for t in tokens[1:] if t.lower() not in {"-6", "ipv6"}]
        if not args:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": "Usage: ping <destination-ipv6 | host-name> [source <device>]",
                "ok": False,
                "action": None,
            }
        target = args[0]
        source_name = dev.name
        if "source" in [a.lower() for a in args]:
            idx = [a.lower() for a in args].index("source")
            if idx + 1 < len(args):
                source_name = args[idx + 1]
        count = 5 if dev.role == "router" else 4
        try:
            result = self.engine.ping(source_name, target, count=count)
        except ValueError as exc:
            return {"device": dev.name, "prompt": prompt, "command": raw, "output": f"% {exc}", "ok": False, "action": None}
        output = self.format_ping_output(result, style="ios" if dev.role == "router" else "pc")
        return {
            "device": dev.name,
            "prompt": prompt,
            "command": raw,
            "output": output,
            "ok": result.reachable,
            "action": "animate_ping",
            "ping": result.to_dict(),
        }

    def _handle_traceroute(self, dev: Device, tokens: List[str], raw: str, prompt: str) -> dict:
        args = [t for t in tokens[1:] if t.lower() not in {"-6", "ipv6"}]
        if not args:
            return {
                "device": dev.name,
                "prompt": prompt,
                "command": raw,
                "output": "Usage: traceroute <destination-ipv6 | host-name>",
                "ok": False,
                "action": None,
            }
        try:
            result = self.engine.traceroute(dev.name, args[0])
        except ValueError as exc:
            return {"device": dev.name, "prompt": prompt, "command": raw, "output": f"% {exc}", "ok": False, "action": None}
        return {
            "device": dev.name,
            "prompt": prompt,
            "command": raw,
            "output": self.format_traceroute_output(result),
            "ok": result.reached,
            "action": "animate_traceroute",
            "traceroute": result.to_dict(),
        }

    @staticmethod
    def format_ping_output(result: PingResult, style: str = "ios") -> str:
        if style == "ios":
            symbols = "!" * result.received + "." * result.lost
            header = (
                f"Type escape sequence to abort.\n"
                f"Sending {result.count}, 100-byte ICMP Echos to {result.destination_ip}, timeout is 2 seconds:\n"
                f"{symbols}"
            )
            pct = int(round((result.received / result.count) * 100)) if result.count else 0
            if result.received > 0:
                return (
                    f"{header}\n"
                    f"Success rate is {pct} percent ({result.received}/{result.count}), "
                    f"round-trip min/avg/max = {result.min_rtt_ms:.2f}/{result.avg_rtt_ms:.2f}/{result.max_rtt_ms:.2f} ms"
                )
            return f"{header}\nSuccess rate is 0 percent (0/{result.count})"

        lines = [f"Pinging {result.destination_ip} ({result.destination}) with 32 bytes of data:"]
        for pkt in result.packets:
            if pkt["status"] == "reply":
                lines.append(
                    f"Reply from {pkt['from']}: bytes={pkt['bytes']} time={pkt['rtt_ms']:.2f}ms HopLimit={pkt['hop_limit']}"
                )
            else:
                lines.append("Request timed out.")
        lines.append("")
        lines.append(f"Ping statistics for {result.destination_ip}:")
        lines.append(
            f"    Packets: Sent = {result.count}, Received = {result.received}, "
            f"Lost = {result.lost} ({result.loss_percent:.0f}% loss),"
        )
        if result.received > 0:
            lines.append("Approximate round trip times in milli-seconds:")
            lines.append(
                f"    Minimum = {result.min_rtt_ms:.2f}ms, Maximum = {result.max_rtt_ms:.2f}ms, "
                f"Average = {result.avg_rtt_ms:.2f}ms"
            )
        return "\n".join(lines)

    @staticmethod
    def format_traceroute_output(result: TracerouteResult) -> str:
        lines = [
            f"Tracing the route to {result.destination_ip} ({result.destination})",
            "Hop Limit = 64",
            "",
        ]
        for hop in result.hops:
            if hop.rtts_ms:
                rtts = "  ".join(f"{r:.2f} ms" for r in hop.rtts_ms)
                lines.append(f"  {hop.ttl}  {hop.ip:<24} ({hop.node})  {rtts}")
                lines.append(f"     [{hop.icmp_response}]")
            else:
                lines.append(f"  {hop.ttl}  *  *  *  {hop.icmp_response}")
        if result.reached:
            lines.append("")
            lines.append("Trace complete.")
        return "\n".join(lines)
