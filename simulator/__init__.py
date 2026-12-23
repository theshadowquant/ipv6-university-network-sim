"""IPv6 University Network Simulation Engine package."""

from .topology import (
    Device,
    Interface,
    NeighborEntry,
    RouteEntry,
    SubnetInfo,
    UniversityNetwork,
    format_ipv6_cisco,
    mac_to_eui64_link_local,
)
from .engine import (
    HopRecord,
    PacketTrace,
    PingResult,
    SimulationEngine,
    TracerouteHop,
    TracerouteResult,
)
from .cli import CiscoCLI

__all__ = [
    "CiscoCLI",
    "Device",
    "HopRecord",
    "Interface",
    "NeighborEntry",
    "PacketTrace",
    "PingResult",
    "RouteEntry",
    "SimulationEngine",
    "SubnetInfo",
    "TracerouteHop",
    "TracerouteResult",
    "UniversityNetwork",
    "format_ipv6_cisco",
    "mac_to_eui64_link_local",
]
