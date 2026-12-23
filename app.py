#!/usr/bin/env python3
"""One-command launcher for the IPv6 University Network Simulator & Visualizer.

Usage:
    python app.py                   # Start web UI on http://127.0.0.1:8080 and open browser
    python app.py --port 9000       # Custom port
    python app.py --no-browser      # Start server without auto-opening browser
    python app.py --verify          # Run automated cross-subnet ping verification & exit
    python app.py --cli             # Launch interactive Cisco-style CLI in terminal
    python app.py --export-report   # Generate standalone lab_report.html snapshot
"""

from __future__ import annotations

import argparse
import html
import json
import mimetypes
import sys
import threading
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from simulator import CiscoCLI, SimulationEngine, UniversityNetwork

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


class NetworkState:
    """Thread-safe holder for the live simulation state."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.network = UniversityNetwork(seed_neighbors=True)
        self.engine = SimulationEngine(self.network)
        self.cli = CiscoCLI(self.network, self.engine)

    def reset_ndp(self, seed: bool = True) -> dict:
        with self.lock:
            if seed:
                self.network.seed_ndp_caches()
            else:
                self.network.clear_ndp_caches()
            return self.network.to_dict()


def make_handler(state: NetworkState):
    class SimulatorHTTPHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # Keep server console crisp and quiet except startup/errors.
            return

        def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
            data = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw) if raw.strip() else {}

        def _serve_static(self, rel_path: str) -> None:
            if rel_path in {"", "/"}:
                target = STATIC_DIR / "index.html"
            else:
                clean = rel_path.lstrip("/")
                candidate = (STATIC_DIR / clean).resolve()
                if not str(candidate).startswith(str(STATIC_DIR.resolve())):
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                target = candidate

            if not target.exists() or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return

            content_type, _ = mimetypes.guess_type(str(target))
            if not content_type:
                content_type = "application/octet-stream"
            if content_type.startswith("text/") or content_type == "application/javascript":
                content_type += "; charset=utf-8"

            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/topology":
                with state.lock:
                    self._send_json(state.network.to_dict())
                return
            if parsed.path == "/api/health":
                self._send_json({"status": "ok", "backend": "python-stdlib"})
                return
            if parsed.path == "/api/report":
                with state.lock:
                    report_html = build_lab_report_html(state.network, state.engine, state.cli)
                data = report_html.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._serve_static(parsed.path)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                body = self._read_json_body()
            except json.JSONDecodeError:
                self._send_json({"error": "Invalid JSON request body."}, HTTPStatus.BAD_REQUEST)
                return

            try:
                if parsed.path == "/api/ping":
                    source = str(body.get("source", "CS-PC1"))
                    destination = str(body.get("destination", "Admin-PC1"))
                    count = int(body.get("count", 4))
                    with state.lock:
                        result = state.engine.ping(source, destination, count=count)
                        payload = result.to_dict()
                        payload["topology"] = state.network.to_dict()
                    self._send_json(payload)
                    return

                if parsed.path == "/api/traceroute":
                    source = str(body.get("source", "CS-PC1"))
                    destination = str(body.get("destination", "Admin-PC1"))
                    with state.lock:
                        result = state.engine.traceroute(source, destination)
                        payload = result.to_dict()
                        payload["topology"] = state.network.to_dict()
                    self._send_json(payload)
                    return

                if parsed.path == "/api/cli":
                    command = str(body.get("command", ""))
                    device = str(body.get("device", "R1-Uni-Core"))
                    with state.lock:
                        response = state.cli.execute(command, device_name=device)
                        response["topology"] = state.network.to_dict()
                    self._send_json(response)
                    return

                if parsed.path == "/api/ndp/clear":
                    topo = state.reset_ndp(seed=False)
                    self._send_json({"status": "cleared", "topology": topo})
                    return

                if parsed.path == "/api/ndp/seed":
                    topo = state.reset_ndp(seed=True)
                    self._send_json({"status": "seeded", "topology": topo})
                    return

                if parsed.path == "/api/verify":
                    with state.lock:
                        checks = run_verification_matrix(state.engine)
                    self._send_json({"checks": checks})
                    return

            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            self.send_error(HTTPStatus.NOT_FOUND)

    return SimulatorHTTPHandler


def run_verification_matrix(engine: SimulationEngine) -> list[dict]:
    """Run required intra-subnet and cross-subnet connectivity checks."""
    pairs = [
        ("CS -> Admin", "CS-PC1", "Admin-PC1"),
        ("CS -> Library", "CS-PC1", "Lib-PC1"),
        ("Admin -> Library", "Admin-PC1", "Lib-PC1"),
        ("Library -> CS", "Lib-PC2", "CS-PC2"),
        ("Intra-CS", "CS-PC1", "CS-PC2"),
        ("Intra-Admin", "Admin-PC1", "Admin-PC2"),
        ("Intra-Library", "Lib-PC1", "Lib-PC2"),
    ]
    results = []
    for label, src, dst in pairs:
        res = engine.ping(src, dst, count=4)
        results.append(
            {
                "label": label,
                "source": src,
                "destination": dst,
                "source_ip": res.source_ip,
                "destination_ip": res.destination_ip,
                "cross_subnet": res.is_cross_subnet,
                "sent": res.count,
                "received": res.received,
                "loss_percent": round(res.loss_percent, 1),
                "avg_rtt_ms": round(res.avg_rtt_ms, 2),
                "reply_hop_limit": res.reply_hop_limit,
                "passed": res.received == res.count and res.loss_percent == 0.0,
            }
        )
    return results


def build_lab_report_html(
    network: UniversityNetwork, engine: SimulationEngine, cli: CiscoCLI
) -> str:
    """Build a crisp self-contained HTML lab report snapshot."""
    plan = network.get_addressing_plan()
    verifications = run_verification_matrix(engine)
    cli_blocks = [
        ("show ipv6 interface brief", cli.execute("show ipv6 interface brief")["output"]),
        ("show ipv6 route", cli.execute("show ipv6 route")["output"]),
        ("show ipv6 neighbors", cli.execute("show ipv6 neighbors")["output"]),
        ("ping 2001:DB8:ACAD:2::10", cli.execute("ping 2001:DB8:ACAD:2::10")["output"]),
    ]

    addr_rows = []
    for subnet in plan:
        addr_rows.append(
            f"""
            <tr>
              <td><span class="dot" style="background:{subnet['color']}"></span><strong>{html.escape(subnet['name'])}</strong><br><small>{html.escape(subnet['department'])}</small></td>
              <td><code>{html.escape(subnet['prefix'])}</code></td>
              <td><code>{html.escape(subnet['router_interface_short'])}</code><br><small>{html.escape(subnet['switch_name'])}</small></td>
              <td><code>{html.escape(subnet['gateway_global'])}</code><br><small>LL: <code>{html.escape(subnet['gateway_link_local'])}</code></small></td>
              <td>{"<br>".join(f"<strong>{html.escape(h['name'])}</strong>: <code>{html.escape(h['ipv6_address'])}</code>" for h in subnet['hosts'])}</td>
            </tr>
            """
        )

    verify_rows = []
    for v in verifications:
        badge = "PASS" if v["passed"] else "FAIL"
        path_type = "L3 Routed" if v["cross_subnet"] else "L2 Switched"
        verify_rows.append(
            f"""
            <tr>
              <td><strong>{html.escape(v['label'])}</strong></td>
              <td>{html.escape(v['source'])} → {html.escape(v['destination'])}</td>
              <td>{path_type}</td>
              <td>{v['received']}/{v['sent']} ({v['loss_percent']:.0f}% loss)</td>
              <td>{v['reply_hop_limit']}</td>
              <td>{v['avg_rtt_ms']:.2f} ms</td>
              <td><span class="pill">{badge}</span></td>
            </tr>
            """
        )

    cli_html = "\n".join(
        f"""
        <div class="cli-card">
          <div class="cli-title">R1-Uni-Core# {html.escape(cmd)}</div>
          <pre>{html.escape(out)}</pre>
        </div>
        """
        for cmd, out in cli_blocks
    )

    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>IPv6 University Network Lab Report</title>
<style>
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #0b1120; color: #e2e8f0; margin: 0; padding: 32px; line-height: 1.5; }}
  .container {{ max-width: 1040px; margin: 0 auto; }}
  h1 {{ margin: 0 0 6px; font-size: 26px; color: #f8fafc; }}
  h2 {{ margin: 28px 0 12px; font-size: 18px; color: #38bdf8; border-bottom: 1px solid #263248; padding-bottom: 6px; }}
  .meta {{ color: #94a3b8; font-size: 13px; margin-bottom: 24px; }}
  table {{ width: 100%; border-collapse: collapse; background: #111827; border: 1px solid #263248; border-radius: 8px; overflow: hidden; }}
  th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #1e293b; font-size: 13px; vertical-align: top; }}
  th {{ background: #182234; color: #94a3b8; text-transform: uppercase; font-size: 11px; letter-spacing: 0.06em; }}
  code {{ font-family: 'JetBrains Mono', 'Cascadia Code', Consolas, monospace; color: #e2e8f0; background: #1e293b; padding: 1px 5px; border-radius: 4px; font-size: 12px; }}
  .dot {{ display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; }}
  .pill {{ display: inline-block; padding: 2px 8px; border-radius: 999px; background: rgba(52,211,153,0.16); color: #34d399; font-weight: 700; font-size: 11px; }}
  .cli-card {{ background: #090d16; border: 1px solid #263248; border-radius: 8px; margin-bottom: 14px; overflow: hidden; }}
  .cli-title {{ background: #182234; padding: 7px 12px; font-family: Consolas, monospace; font-size: 12px; color: #34d399; }}
  pre {{ margin: 0; padding: 12px; font-family: 'JetBrains Mono', 'Cascadia Code', Consolas, monospace; font-size: 12px; color: #cbd5e1; overflow-x: auto; white-space: pre-wrap; }}
  small {{ color: #94a3b8; }}
  @media print {{ body {{ background: #ffffff; color: #0f172a; }} table, .cli-card {{ background: #fff; border-color: #cbd5e1; }} th {{ background: #f1f5f9; color: #334155; }} pre {{ color: #0f172a; }} code {{ background: #f1f5f9; color: #0f172a; }} }}
</style>
</head>
<body>
<div class="container">
  <h1>IPv6 University Network Design &amp; Inter-Subnet Routing Report</h1>
  <div class="meta">Core Router: <code>R1-Uni-Core</code> &bull; Allocation: <code>2001:DB8:ACAD::/48</code> &bull; Generated: {generated}</div>
  <h2>1. IPv6 Addressing Plan</h2>
  <table>
    <thead><tr><th>Subnet / Dept</th><th>IPv6 Prefix</th><th>Router Port / Switch</th><th>Default Gateway</th><th>Assigned Hosts</th></tr></thead>
    <tbody>{''.join(addr_rows)}</tbody>
  </table>
  <h2>2. Connectivity Verification Matrix</h2>
  <table>
    <thead><tr><th>Test Case</th><th>Path</th><th>Forwarding</th><th>Packets</th><th>Reply HL</th><th>Avg RTT</th><th>Result</th></tr></thead>
    <tbody>{''.join(verify_rows)}</tbody>
  </table>
  <h2>3. R1-Uni-Core Cisco IOS CLI Verification</h2>
  {cli_html}
</div>
</body>
</html>
"""


def run_interactive_cli(state: NetworkState) -> None:
    print("IPv6 University Network Simulator — Interactive Cisco-style CLI")
    print("Type 'help' for commands, 'device <name>' to switch device, 'exit' to quit.\n")
    device = "R1-Uni-Core"
    while True:
        try:
            prompt = state.cli.get_prompt(device)
            cmd = input(f"{prompt} ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting CLI.")
            break
        if cmd.lower() in {"exit", "quit"}:
            break
        if cmd.lower().startswith("device "):
            target = cmd.split(maxsplit=1)[1].strip()
            dev = state.network.get_device(target)
            if dev:
                device = dev.name
                print(f"Switched console to {device}.")
            else:
                print(f"Unknown device: {target}")
            continue
        res = state.cli.execute(cmd, device_name=device)
        if res["output"]:
            print(res["output"])


def main() -> int:
    parser = argparse.ArgumentParser(description="IPv6 University Network Simulation & Visualizer")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="HTTP port (default: 8080)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    parser.add_argument("--verify", action="store_true", help="Run cross-subnet ping verification and exit")
    parser.add_argument("--cli", action="store_true", help="Start interactive Cisco-style CLI mode")
    parser.add_argument(
        "--export-report",
        nargs="?",
        const="lab_report.html",
        help="Export standalone HTML lab report (default: lab_report.html)",
    )
    args = parser.parse_args()

    state = NetworkState()

    if args.verify:
        checks = run_verification_matrix(state.engine)
        all_passed = True
        print("IPv6 University Network Connectivity Verification (2001:DB8:ACAD::/48)")
        print("-" * 74)
        for c in checks:
            status = "PASS" if c["passed"] else "FAIL"
            mode = "L3 Routed  " if c["cross_subnet"] else "L2 Switched"
            print(
                f"[{status}] {c['label']:<15} {c['source']} -> {c['destination']:<10} "
                f"| {mode} | {c['received']}/{c['sent']} ({c['loss_percent']:.0f}% loss) "
                f"| HL={c['reply_hop_limit']} | avg={c['avg_rtt_ms']:.2f} ms"
            )
            all_passed = all_passed and c["passed"]
        return 0 if all_passed else 1

    if args.export_report:
        out_path = Path(args.export_report)
        if not out_path.is_absolute():
            out_path = BASE_DIR / out_path
        out_path.write_text(
            build_lab_report_html(state.network, state.engine, state.cli), encoding="utf-8"
        )
        print(f"Exported standalone lab report to: {out_path}")
        return 0

    if args.cli:
        run_interactive_cli(state)
        return 0

    url = f"http://{args.host}:{args.port}/"
    server = ThreadingHTTPServer((args.host, args.port), make_handler(state))
    print("=" * 68)
    print("  IPv6 University Network Simulation & Interactive Visualizer")
    print("=" * 68)
    print(f"  Prefix   : 2001:DB8:ACAD::/48  (3 x /64 departmental subnets)")
    print(f"  Router   : R1-Uni-Core (G0/0 CS | G0/1 Admin | G0/2 Library)")
    print(f"  Web UI   : {url}")
    print("  Press Ctrl+C to stop.")
    print("=" * 68)

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
