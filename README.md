# IPv6 University Network Simulation & Interactive Visualizer

A complete, self-contained **Computer Networks lab simulation and interactive web visualizer** demonstrating IPv6 subnetting and inter-subnet communication across a university campus network (`2001:DB8:ACAD::/48`).

Zero third-party packages required — built with **Python's standard library** (`ipaddress`, `http.server`, `unittest`) and a crisp, dark-mode **HTML/CSS/SVG/JS** single-page dashboard designed for sharp lab report screenshots.

---

## Quick Start (One Command)

```bash
python app.py
```

This launches the local web server on `http://127.0.0.1:8080` and automatically opens the interactive visualizer in your browser.

### Additional Modes

```bash
# Run automated cross-subnet & intra-subnet connectivity verification
python app.py --verify

# Launch interactive Cisco IOS-style CLI directly in your terminal
python app.py --cli

# Generate a standalone printable HTML lab report (lab_report.html)
python app.py --export-report

# Run the full Python unittest suite
python -m unittest discover -s tests -v
```

> **Tip:** Even without Python installed, you can open [`static/index.html`](static/index.html) directly in any browser — it detects whether the Python API is running and automatically activates a matching standalone JS simulation engine so the topology, ping animations, CLI terminal, addressing plan, and verification matrix work offline.

---

## IPv6 Addressing Plan (`2001:DB8:ACAD::/48`)

The `/48` campus allocation is subnetted into three `/64` departmental networks connected to Core Router **`R1-Uni-Core`**:

| Department | Subnet Prefix | Router Interface | Gateway (Global) | Link-Local | Switch | Hosts |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CS Dept** | `2001:DB8:ACAD:1::/64` | `G0/0` (`GigabitEthernet0/0`) | `2001:DB8:ACAD:1::1` | `FE80::1` | `SW-CS` | `CS-PC1` (`::10`), `CS-PC2` (`::11`) |
| **Admin** | `2001:DB8:ACAD:2::/64` | `G0/1` (`GigabitEthernet0/1`) | `2001:DB8:ACAD:2::1` | `FE80::1` | `SW-Admin` | `Admin-PC1` (`::10`), `Admin-PC2` (`::11`) |
| **Library** | `2001:DB8:ACAD:3::/64` | `G0/2` (`GigabitEthernet0/2`) | `2001:DB8:ACAD:3::1` | `FE80::1` | `SW-Library` | `Lib-PC1` (`::10`), `Lib-PC2` (`::11`) |

* **Host Link-Local Addresses:** Derived automatically using modified **EUI-64** from each workstation's 48-bit MAC address.
* **Router Interfaces:** Explicitly configured with `FE80::1` per link, matching standard Cisco lab topology conventions.

---

## Features for Lab Reports

1. **Interactive SVG Topology & Live Packet Animation**
   - Displays `R1-Uni-Core`, `SW-CS`, `SW-Admin`, `SW-Library`, all 6 PCs, interface labels (`G0/0`–`G0/2`, `Gi0/1`, `Fa0/1`–`Fa0/2`), and subnet zone cards.
   - Animates **ICMPv6 Echo Request (Type 128)** and **Echo Reply (Type 129)** packets hop-by-hop with live **Hop Limit** badges (`64 → 63` across the router, `64` for intra-subnet L2 switching).
   - Includes a **Screenshot Mode** toggle for clean, high-contrast captures in Word or Google Docs.
2. **Hop-by-Hop Packet Inspector**
   - Shows L2 Header MAC rewrites (`0x86DD` IPv6 EtherType), L3 IPv6 headers (`Next Header: 58`), Hop Limit decrement, matched routing table entry (Longest Prefix Match), and per-hop timing.
   - Click **Clear NDP** to observe cold-cache **ICMPv6 Neighbor Solicitation (135) / Neighbor Advertisement (136)** discovery before Echo Request transmission.
3. **Built-in Cisco IOS-Style CLI Terminal**
   - Supports `show ipv6 interface brief`, `show ipv6 route`, `show ipv6 neighbors`, `show running-config`, `show mac address-table` (on switches), `ping <destination-ipv6>`, `traceroute <destination-ipv6>`, `clear ipv6 neighbors`, and `ipconfig /all` (on PCs).
   - Includes command history (`↑`/`↓`), `Tab` autocomplete, quick-command chips, and device switching.
4. **Addressing Plan Table & Verification Matrix**
   - Visual `/48 → /64` subnet allocation strip, complete host/MAC/link-local table with one-click **Copy Markdown** and **Copy CSV**, and an automated verification matrix checking all cross-subnet and intra-subnet paths (`0% packet loss`).

---

## Project Structure

```text
ipv6-university-network-sim/
├── app.py                   # Stdlib HTTP API server, CLI launcher, --verify & --export-report
├── README.md                # Setup, addressing plan & usage documentation
├── simulator/
│   ├── __init__.py
│   ├── topology.py          # UniversityNetwork model using Python ipaddress & EUI-64
│   ├── engine.py            # L2/L3 forwarding, NDP NS/NA, Ping, Traceroute, LPM lookup
│   └── cli.py               # Cisco IOS & PC CLI emulator
├── tests/
│   └── test_simulation.py   # Automated unittest suite
└── static/
    ├── index.html           # Single-page interactive visualizer UI
    ├── styles.css           # High-contrast dark-mode lab dashboard styling
    └── app.js               # SVG topology, animation engine, CLI console & offline fallback
```
