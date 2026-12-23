/* IPv6 University Network Simulation & Interactive Visualizer Frontend
 * Connects to Python stdlib backend (/api/*) with automatic standalone JS fallback.
 */
(function () {
  "use strict";

  // ---------------------------------------------------------------------------
  // Layout coordinates for the SVG Topology (viewBox 0 0 920 495)
  // ---------------------------------------------------------------------------
  const NODE_POS = {
    "R1-Uni-Core": { x: 460, y: 82 },
    "SW-CS": { x: 162, y: 280 },
    "SW-Admin": { x: 460, y: 280 },
    "SW-Library": { x: 758, y: 280 },
    "CS-PC1": { x: 96, y: 414 },
    "CS-PC2": { x: 228, y: 414 },
    "Admin-PC1": { x: 394, y: 414 },
    "Admin-PC2": { x: 526, y: 414 },
    "Lib-PC1": { x: 692, y: 414 },
    "Lib-PC2": { x: 824, y: 414 },
  };

  const SUBNET_ZONES = [
    { id: "cs", title: "CS Dept", prefix: "2001:DB8:ACAD:1::/64", gw: "GW ::1 / FE80::1", x: 32, y: 206, w: 260, h: 272, color: "#38BDF8" },
    { id: "admin", title: "Admin", prefix: "2001:DB8:ACAD:2::/64", gw: "GW ::1 / FE80::1", x: 330, y: 206, w: 260, h: 272, color: "#FBBF24" },
    { id: "library", title: "Library", prefix: "2001:DB8:ACAD:3::/64", gw: "GW ::1 / FE80::1", x: 628, y: 206, w: 260, h: 272, color: "#A78BFA" },
  ];

  const CLI_DEVICES = [
    "R1-Uni-Core",
    "SW-CS",
    "SW-Admin",
    "SW-Library",
    "CS-PC1",
    "CS-PC2",
    "Admin-PC1",
    "Admin-PC2",
    "Lib-PC1",
    "Lib-PC2",
  ];

  const AUTOCOMPLETE_CMDS = [
    "show ipv6 interface brief",
    "show ipv6 route",
    "show ipv6 neighbors",
    "show running-config",
    "show mac address-table",
    "clear ipv6 neighbors",
    "ping 2001:DB8:ACAD:1::10",
    "ping 2001:DB8:ACAD:2::10",
    "ping 2001:DB8:ACAD:3::10",
    "traceroute 2001:DB8:ACAD:2::10",
    "traceroute 2001:DB8:ACAD:3::10",
    "ipconfig /all",
    "help",
    "clear",
  ];

  // ---------------------------------------------------------------------------
  // Standalone IPv6 mirror engine (used only if Python backend is unreachable)
  // ---------------------------------------------------------------------------
  const StandaloneEngine = (function () {
    function macCisco(mac) {
      const hex = mac.replace(/[^a-fA-F0-9]/g, "").toLowerCase();
      return `${hex.slice(0, 4)}.${hex.slice(4, 8)}.${hex.slice(8, 12)}`;
    }

    function expandIPv6(addr) {
      let s = addr.trim().toLowerCase();
      if (!s) return null;
      if (s.includes(":::")) return null;
      const parts = s.split("::");
      if (parts.length > 2) return null;
      const left = parts[0] ? parts[0].split(":") : [];
      const right = parts.length === 2 && parts[1] ? parts[1].split(":") : [];
      if (parts.length === 1 && left.length !== 8) return null;
      const missing = 8 - left.length - right.length;
      if (missing < 0) return null;
      const groups = parts.length === 2 ? [...left, ...Array(missing).fill("0"), ...right] : left;
      if (groups.length !== 8) return null;
      const nums = [];
      for (const g of groups) {
        if (!/^[0-9a-f]{1,4}$/.test(g)) return null;
        nums.push(parseInt(g, 16));
      }
      return nums;
    }

    function formatIPv6Cisco(groups) {
      // RFC 5952 uppercase compression.
      const hex = groups.map((n) => n.toString(16).toUpperCase());
      let bestStart = -1;
      let bestLen = 0;
      let curStart = -1;
      let curLen = 0;
      for (let i = 0; i < 8; i++) {
        if (groups[i] === 0) {
          if (curStart === -1) curStart = i;
          curLen++;
          if (curLen > bestLen) {
            bestStart = curStart;
            bestLen = curLen;
          }
        } else {
          curStart = -1;
          curLen = 0;
        }
      }
      if (bestLen < 2) return hex.join(":");
      const left = hex.slice(0, bestStart).join(":");
      const right = hex.slice(bestStart + bestLen).join(":");
      return `${left}::${right}`;
    }

    function normalizeIPv6(addr) {
      const g = expandIPv6(addr);
      return g ? formatIPv6Cisco(g) : null;
    }

    function inSlash64(addr, netPrefix) {
      const a = expandIPv6(addr);
      const n = expandIPv6(netPrefix);
      if (!a || !n) return false;
      return a[0] === n[0] && a[1] === n[1] && a[2] === n[2] && a[3] === n[3];
    }

    function macToEui64(mac) {
      const raw = mac.replace(/[^a-fA-F0-9]/g, "");
      const b = [];
      for (let i = 0; i < 12; i += 2) b.push(parseInt(raw.slice(i, i + 2), 16));
      b[0] ^= 0x02;
      const g = [
        0xfe80, 0, 0, 0,
        (b[0] << 8) | b[1],
        (b[2] << 8) | 0xff,
        0xfe00 | b[3],
        (b[4] << 8) | b[5],
      ];
      return formatIPv6Cisco(g);
    }

    function createNetwork() {
      const specs = [
        { id: "cs", name: "CS Dept", department: "Computer Science Department", prefix: "2001:DB8:ACAD:1::/64", net: "2001:DB8:ACAD:1::", gw: "2001:DB8:ACAD:1::1", rIface: "GigabitEthernet0/0", rShort: "G0/0", rMac: "00:1B:44:11:00:01", sw: "SW-CS", swBase: "00:1E:13:10:00", color: "#38BDF8", vlan: 10, hosts: [["CS-PC1", "::10", "00:50:79:66:68:10"], ["CS-PC2", "::11", "00:50:79:66:68:11"]] },
        { id: "admin", name: "Admin", department: "Administration Office", prefix: "2001:DB8:ACAD:2::/64", net: "2001:DB8:ACAD:2::", gw: "2001:DB8:ACAD:2::1", rIface: "GigabitEthernet0/1", rShort: "G0/1", rMac: "00:1B:44:11:00:02", sw: "SW-Admin", swBase: "00:1E:13:20:00", color: "#FBBF24", vlan: 20, hosts: [["Admin-PC1", "::10", "00:50:79:66:68:20"], ["Admin-PC2", "::11", "00:50:79:66:68:21"]] },
        { id: "library", name: "Library", department: "University Central Library", prefix: "2001:DB8:ACAD:3::/64", net: "2001:DB8:ACAD:3::", gw: "2001:DB8:ACAD:3::1", rIface: "GigabitEthernet0/2", rShort: "G0/2", rMac: "00:1B:44:11:00:03", sw: "SW-Library", swBase: "00:1E:13:30:00", color: "#A78BFA", vlan: 30, hosts: [["Lib-PC1", "::10", "00:50:79:66:68:30"], ["Lib-PC2", "::11", "00:50:79:66:68:31"]] },
      ];

      const devices = {};
      const links = [];
      const subnets = [];
      const addressing_plan = [];
      const router = {
        name: "R1-Uni-Core", role: "router", subnet_id: null, model: "Cisco ISR 4331", os_version: "IOS XE 17.6.4",
        primary_ipv6: "2001:DB8:ACAD:1::1", default_gateway: null, default_gateway_ll: null,
        interfaces: [], routing_table: [], neighbor_cache: [], mac_table: [],
      };
      devices[router.name] = router;

      for (const s of specs) {
        subnets.push({
          id: s.id, name: s.name, department: s.department, prefix: s.prefix,
          network_address: s.net, prefix_length: 64,
          router_interface: s.rIface, router_interface_short: s.rShort,
          gateway_global: s.gw, gateway_link_local: "FE80::1",
          switch_name: s.sw, color: s.color, vlan_id: s.vlan,
          host_names: s.hosts.map((h) => h[0]),
        });
        router.interfaces.push({
          name: s.rIface, short_name: s.rShort, mac: s.rMac, mac_cisco: macCisco(s.rMac),
          ipv6_address: s.gw, ipv6_prefix: s.prefix, prefix_length: 64, link_local: "FE80::1",
          connected_to: s.sw, connected_port: "GigabitEthernet0/1",
          description: `Gateway for ${s.department} (${s.prefix})`, admin_status: "up", protocol_status: "up",
        });
        router.routing_table.push({ code: "C", prefix: s.prefix, interface: s.rIface, next_hop: "directly connected", distance: 0, metric: 0 });
        router.routing_table.push({ code: "L", prefix: `${s.gw}/128`, interface: s.rIface, next_hop: "directly connected", distance: 0, metric: 0 });

        const sw = {
          name: s.sw, role: "switch", subnet_id: s.id, model: "Cisco Catalyst 2960-X", os_version: "IOS 15.2(7)E",
          primary_ipv6: null, default_gateway: null, default_gateway_ll: null,
          interfaces: [{ name: "GigabitEthernet0/1", short_name: "Gi0/1", mac: `${s.swBase}:01`, mac_cisco: macCisco(`${s.swBase}:01`), connected_to: "R1-Uni-Core", connected_port: s.rShort, description: `Uplink to R1-Uni-Core ${s.rShort}`, admin_status: "up", protocol_status: "up" }],
          routing_table: [], neighbor_cache: [],
          mac_table: [{ mac: s.rMac, mac_cisco: macCisco(s.rMac), port: "Gi0/1" }],
        };
        devices[s.sw] = sw;
        links.push({ id: `R1-Uni-Core__${s.sw}`, from: "R1-Uni-Core", from_port: s.rShort, to: s.sw, to_port: "Gi0/1", subnet_id: s.id, link_type: "router-switch", speed: "1 Gbps" });

        const planHosts = [];
        s.hosts.forEach(([hName, suffix, mac], idx) => {
          const portNum = idx + 1;
          const ip = `${s.net}${suffix.slice(2)}`;
          const ll = macToEui64(mac);
          const swPort = `Fa0/${portNum}`;
          sw.interfaces.push({ name: `FastEthernet0/${portNum}`, short_name: swPort, mac: `${s.swBase}:0${portNum + 1}`, mac_cisco: macCisco(`${s.swBase}:0${portNum + 1}`), connected_to: hName, connected_port: "Eth0", description: `Access port to ${hName}`, admin_status: "up", protocol_status: "up" });
          sw.mac_table.push({ mac, mac_cisco: macCisco(mac), port: swPort });
          devices[hName] = {
            name: hName, role: "host", subnet_id: s.id, model: "Lab Workstation PC", os_version: "IPv6 Stack (RFC 8200)",
            primary_ipv6: ip, default_gateway: s.gw, default_gateway_ll: "FE80::1",
            interfaces: [{ name: "Eth0", short_name: "Eth0", mac, mac_cisco: macCisco(mac), ipv6_address: ip, ipv6_prefix: s.prefix, prefix_length: 64, link_local: ll, connected_to: s.sw, connected_port: swPort, description: `${s.name} workstation`, admin_status: "up", protocol_status: "up" }],
            routing_table: [
              { code: "C", prefix: s.prefix, interface: "Eth0", next_hop: "directly connected", distance: 0, metric: 0 },
              { code: "S", prefix: "::/0", interface: "Eth0", next_hop: "FE80::1", distance: 1, metric: 0 },
            ],
            neighbor_cache: [], mac_table: [],
          };
          links.push({ id: `${s.sw}__${hName}`, from: s.sw, from_port: swPort, to: hName, to_port: "Eth0", subnet_id: s.id, link_type: "switch-host", speed: "100 Mbps" });
          planHosts.push({ name: hName, ipv6_address: ip, prefix_length: 64, short_host_id: suffix, link_local: ll, mac, mac_cisco: macCisco(mac), gateway: s.gw, gateway_link_local: "FE80::1", switch: s.sw, switch_port: swPort });
        });

        addressing_plan.push({
          ...subnets[subnets.length - 1],
          router_mac: s.rMac,
          hosts: planHosts,
        });
      }
      router.routing_table.push({ code: "L", prefix: "FF00::/8", interface: "Null0", next_hop: "directly connected", distance: 0, metric: 0 });
      const topo = {
        university_prefix: "2001:DB8:ACAD::/48",
        subnet_prefix_length: 64,
        available_subnets_in_48: 65536,
        assigned_subnets: 3,
        subnets,
        devices,
        links,
        addressing_plan,
      };
      seedNdp(topo);
      return topo;
    }

    function seedNdp(topo) {
      const router = topo.devices["R1-Uni-Core"];
      router.neighbor_cache = [];
      let age = 1;
      for (const s of topo.subnets) {
        const rIface = router.interfaces.find((i) => i.name === s.router_interface);
        for (const hName of s.host_names) {
          const pc = topo.devices[hName];
          const pIface = pc.interfaces[0];
          router.neighbor_cache.push({ ipv6_address: pIface.ipv6_address, mac: pIface.mac, mac_cisco: pIface.mac_cisco, interface: rIface.name, state: "REACH", age });
          age += 2;
          pc.neighbor_cache = [
            { ipv6_address: s.gateway_global, mac: rIface.mac, mac_cisco: rIface.mac_cisco, interface: "Eth0", state: "REACH", age: 1 },
            { ipv6_address: "FE80::1", mac: rIface.mac, mac_cisco: rIface.mac_cisco, interface: "Eth0", state: "REACH", age: 1 },
          ];
        }
      }
    }

    function clearNdp(topo) {
      Object.values(topo.devices).forEach((d) => (d.neighbor_cache = []));
    }

    function findByIp(topo, ipNorm) {
      for (const d of Object.values(topo.devices)) {
        for (const iface of d.interfaces) {
          if (iface.ipv6_address === ipNorm) return { dev: d, iface };
        }
      }
      return { dev: null, iface: null };
    }

    function ensureNdp(sender, senderIface, targetIp, targetDev, targetIface, events) {
      const existing = sender.neighbor_cache.find((n) => n.ipv6_address === targetIp);
      if (existing) return existing.mac;
      sender.neighbor_cache.push({ ipv6_address: targetIp, mac: targetIface.mac, mac_cisco: targetIface.mac_cisco, interface: senderIface.name, state: "REACH", age: 0 });
      if (senderIface.ipv6_address && !targetDev.neighbor_cache.find((n) => n.ipv6_address === senderIface.ipv6_address)) {
        targetDev.neighbor_cache.push({ ipv6_address: senderIface.ipv6_address, mac: senderIface.mac, mac_cisco: senderIface.mac_cisco, interface: targetIface.name, state: "REACH", age: 0 });
      }
      events.push({
        type: "NS/NA",
        summary: `${sender.name} sent ICMPv6 Neighbor Solicitation (Type 135) for ${targetIp}; ${targetDev.name} replied with Neighbor Advertisement (Type 136) [${targetIface.mac}].`,
      });
      return targetIface.mac;
    }

    function mkHop(h) {
      return {
        hop_number: h.n,
        direction: h.dir,
        node: h.node,
        role: h.role,
        ingress_interface: h.inIface || null,
        egress_interface: h.outIface || null,
        action: h.action,
        detail: h.detail,
        l2: { src_mac: h.smac, src_mac_cisco: macCisco(h.smac), dst_mac: h.dmac, dst_mac_cisco: macCisco(h.dmac), ethertype: "0x86DD" },
        l3: { version: 6, src_ip: h.sip, dst_ip: h.dip, next_header: "58 (ICMPv6)", hop_limit_in: h.hlIn, hop_limit_out: h.hlOut, hop_limit_decremented: h.hlOut < h.hlIn },
        icmpv6: { type: h.it, label: h.il, code: h.ic || 0 },
        matched_route: h.route || null,
        link_from: h.lf || null,
        link_to: h.lt || null,
        rtt_ms: h.rtt || 0,
      };
    }

    let seed = 0;
    function rttProfile(cross, count) {
      seed = (seed + 1) % 10;
      const jit = [0, 0.14, 0.08, 0.21, 0.05, 0.17, 0.11, 0.19, 0.06, 0.13];
      const base = cross ? 1.42 : 0.44;
      return Array.from({ length: count }, (_, i) => +(base + jit[(i + seed) % jit.length]).toFixed(2));
    }

    function ping(topo, source, destination, count = 4) {
      const srcDev = topo.devices[source];
      if (!srcDev || srcDev.role === "switch") throw new Error(`Invalid source device: ${source}`);
      let dstDev = topo.devices[destination] || null;
      let dstIface = null;
      let dstIp = null;
      if (dstDev) {
        dstIface = dstDev.interfaces[0];
        dstIp = dstIface.ipv6_address;
      } else {
        dstIp = normalizeIPv6(destination);
        if (!dstIp) throw new Error(`Invalid IPv6 destination or host name: ${destination}`);
        const found = findByIp(topo, dstIp);
        dstDev = found.dev;
        dstIface = found.iface;
      }

      const router = topo.devices["R1-Uni-Core"];
      const srcIface = srcDev.role === "router"
        ? (router.interfaces.find((i) => inSlash64(dstIp, i.ipv6_address)) || router.interfaces[0])
        : srcDev.interfaces[0];
      const srcIp = srcIface.ipv6_address;
      const ndpEvents = [];

      const sameSubnet = inSlash64(dstIp, srcIface.ipv6_address);
      const isCross = srcDev.role === "host" && !sameSubnet;
      const srcSub = srcDev.subnet_id ? topo.subnets.find((s) => s.id === srcDev.subnet_id) : null;
      const dstSub = dstDev && dstDev.subnet_id ? topo.subnets.find((s) => s.id === dstDev.subnet_id) : null;

      let reachable = Boolean(dstDev && dstIface);
      let hops = [];
      let reqPath = [];
      let repPath = [];
      let reason = "";

      if (reachable && srcDev.role === "host" && sameSubnet) {
        const dmac = ensureNdp(srcDev, srcIface, dstIp, dstDev, dstIface, ndpEvents);
        const sw = srcIface.connected_to;
        const swEg = dstDev.role === "router" ? "Gi0/1" : dstIface.connected_port;
        reqPath = [srcDev.name, sw, dstDev.name];
        repPath = [dstDev.name, sw, srcDev.name];
        reason = "Intra-subnet Layer-2 switching succeeded (router bypassed)";
        hops = [
          mkHop({ n: 1, dir: "request", node: srcDev.name, role: "host", outIface: "Eth0", action: "Originate (On-Link)", detail: `On-link destination in ${srcSub.prefix}. Bypasses router.`, smac: srcIface.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", route: `C ${srcSub.prefix} -> Eth0`, lf: srcDev.name, lt: sw, rtt: 0.09 }),
          mkHop({ n: 2, dir: "request", node: sw, role: "switch", inIface: srcIface.connected_port, outIface: swEg, action: "L2 Switch", detail: `CAM match for ${macCisco(dmac)} on ${swEg}.`, smac: srcIface.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", lf: sw, lt: dstDev.name, rtt: 0.22 }),
          mkHop({ n: 3, dir: "request", node: dstDev.name, role: dstDev.role, inIface: dstIface.short_name, action: "Deliver", detail: `Received Echo Request (Hop Limit 64).`, smac: srcIface.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", rtt: 0.31 }),
          mkHop({ n: 4, dir: "reply", node: dstDev.name, role: dstDev.role, outIface: dstIface.short_name, action: "Reply (On-Link)", detail: `Sending Echo Reply directly to ${srcDev.name}.`, smac: dmac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", lf: dstDev.name, lt: sw, rtt: 0.39 }),
          mkHop({ n: 5, dir: "reply", node: sw, role: "switch", inIface: swEg, outIface: srcIface.connected_port, action: "L2 Switch", detail: `CAM match for ${macCisco(srcIface.mac)}.`, smac: dmac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", lf: sw, lt: srcDev.name, rtt: 0.47 }),
          mkHop({ n: 6, dir: "reply", node: srcDev.name, role: "host", inIface: "Eth0", action: "Received Reply", detail: `Intra-subnet reply received (0 router hops).`, smac: dmac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", rtt: 0.52 }),
        ];
      } else if (reachable && srcDev.role === "router") {
        const sw = srcIface.connected_to;
        const dmac = ensureNdp(router, srcIface, dstIp, dstDev, dstIface, ndpEvents);
        reqPath = [router.name, sw, dstDev.name];
        repPath = [dstDev.name, sw, router.name];
        reason = "Direct router-to-host ICMPv6 reachability verified";
        hops = [
          mkHop({ n: 1, dir: "request", node: router.name, role: "router", outIface: srcIface.short_name, action: "Originate", detail: `Router originates Echo Request via ${srcIface.short_name}.`, smac: srcIface.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", route: `C ${srcIface.ipv6_prefix} -> ${srcIface.short_name}`, lf: router.name, lt: sw, rtt: 0.08 }),
          mkHop({ n: 2, dir: "request", node: sw, role: "switch", inIface: "Gi0/1", outIface: dstIface.connected_port, action: "L2 Switch", detail: `Forwarded to ${dstDev.name}.`, smac: srcIface.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", lf: sw, lt: dstDev.name, rtt: 0.31 }),
          mkHop({ n: 3, dir: "request", node: dstDev.name, role: "host", inIface: "Eth0", action: "Deliver", detail: `Echo Request delivered.`, smac: srcIface.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", rtt: 0.45 }),
          mkHop({ n: 4, dir: "reply", node: dstDev.name, role: "host", outIface: "Eth0", action: "Reply", detail: `Echo Reply sent to ${router.name}.`, smac: dmac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", lf: dstDev.name, lt: sw, rtt: 0.58 }),
          mkHop({ n: 5, dir: "reply", node: sw, role: "switch", inIface: dstIface.connected_port, outIface: "Gi0/1", action: "L2 Switch", detail: `Switched reply to ${router.name}.`, smac: dmac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", lf: sw, lt: router.name, rtt: 0.72 }),
          mkHop({ n: 6, dir: "reply", node: router.name, role: "router", inIface: srcIface.short_name, action: "Received Reply", detail: `Router received reply.`, smac: dmac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", rtt: 0.84 }),
        ];
      } else if (reachable && isCross && dstSub) {
        const rIn = router.interfaces.find((i) => i.name === srcSub.router_interface);
        const rOut = router.interfaces.find((i) => i.name === dstSub.router_interface);
        const gwMac = ensureNdp(srcDev, srcIface, "FE80::1", router, rIn, ndpEvents);
        const dmac = ensureNdp(router, rOut, dstIp, dstDev, dstIface, ndpEvents);
        ensureNdp(router, rIn, srcIp, srcDev, srcIface, ndpEvents);
        reqPath = [srcDev.name, srcSub.switch_name, router.name, dstSub.switch_name, dstDev.name];
        repPath = [dstDev.name, dstSub.switch_name, router.name, srcSub.switch_name, srcDev.name];
        reason = `Cross-subnet routing succeeded via R1-Uni-Core (${rIn.short_name} → ${rOut.short_name})`;
        hops = [
          mkHop({ n: 1, dir: "request", node: srcDev.name, role: "host", outIface: "Eth0", action: "Originate (Off-Link)", detail: `Off-link destination; sent to default gateway FE80::1.`, smac: srcIface.mac, dmac: gwMac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", route: "S ::/0 -> FE80::1", lf: srcDev.name, lt: srcSub.switch_name, rtt: 0.11 }),
          mkHop({ n: 2, dir: "request", node: srcSub.switch_name, role: "switch", inIface: srcIface.connected_port, outIface: "Gi0/1", action: "L2 Switch", detail: `Forwarded to R1-Uni-Core ${rIn.short_name}.`, smac: srcIface.mac, dmac: gwMac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 128, il: "Echo Request", lf: srcSub.switch_name, lt: router.name, rtt: 0.28 }),
          mkHop({ n: 3, dir: "request", node: router.name, role: "router", inIface: rIn.short_name, outIface: rOut.short_name, action: "L3 Route (LPM)", detail: `Matched C ${dstSub.prefix}. Hop Limit 64 → 63; L2 MAC rewritten.`, smac: rOut.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 63, it: 128, il: "Echo Request", route: `C ${dstSub.prefix} -> ${rOut.short_name}`, lf: router.name, lt: dstSub.switch_name, rtt: 0.49 }),
          mkHop({ n: 4, dir: "request", node: dstSub.switch_name, role: "switch", inIface: "Gi0/1", outIface: dstIface.connected_port, action: "L2 Switch", detail: `Delivered to ${dstDev.name} on ${dstIface.connected_port}.`, smac: rOut.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 63, hlOut: 63, it: 128, il: "Echo Request", lf: dstSub.switch_name, lt: dstDev.name, rtt: 0.66 }),
          mkHop({ n: 5, dir: "request", node: dstDev.name, role: "host", inIface: "Eth0", action: "Deliver", detail: `Echo Request received with Hop Limit 63.`, smac: rOut.mac, dmac, sip: srcIp, dip: dstIp, hlIn: 63, hlOut: 63, it: 128, il: "Echo Request", rtt: 0.77 }),
          mkHop({ n: 6, dir: "reply", node: dstDev.name, role: "host", outIface: "Eth0", action: "Reply (Off-Link)", detail: `Echo Reply sent to gateway ${rOut.short_name} (FE80::1).`, smac: dmac, dmac: rOut.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", route: "S ::/0 -> FE80::1", lf: dstDev.name, lt: dstSub.switch_name, rtt: 0.88 }),
          mkHop({ n: 7, dir: "reply", node: dstSub.switch_name, role: "switch", inIface: dstIface.connected_port, outIface: "Gi0/1", action: "L2 Switch", detail: `Switched reply to R1-Uni-Core ${rOut.short_name}.`, smac: dmac, dmac: rOut.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 64, it: 129, il: "Echo Reply", lf: dstSub.switch_name, lt: router.name, rtt: 1.04 }),
          mkHop({ n: 8, dir: "reply", node: router.name, role: "router", inIface: rOut.short_name, outIface: rIn.short_name, action: "L3 Route (LPM)", detail: `Matched C ${srcSub.prefix}. Hop Limit 64 → 63; L2 MAC rewritten.`, smac: rIn.mac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 64, hlOut: 63, it: 129, il: "Echo Reply", route: `C ${srcSub.prefix} -> ${rIn.short_name}`, lf: router.name, lt: srcSub.switch_name, rtt: 1.22 }),
          mkHop({ n: 9, dir: "reply", node: srcSub.switch_name, role: "switch", inIface: "Gi0/1", outIface: srcIface.connected_port, action: "L2 Switch", detail: `Delivered reply to ${srcDev.name}.`, smac: rIn.mac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 63, hlOut: 63, it: 129, il: "Echo Reply", lf: srcSub.switch_name, lt: srcDev.name, rtt: 1.36 }),
          mkHop({ n: 10, dir: "reply", node: srcDev.name, role: "host", inIface: "Eth0", action: "Received Reply", detail: `Cross-subnet reply received (Hop Limit 63).`, smac: rIn.mac, dmac: srcIface.mac, sip: dstIp, dip: srcIp, hlIn: 63, hlOut: 63, it: 129, il: "Echo Reply", rtt: 1.48 }),
        ];
      } else {
        reachable = false;
        reason = `Destination unreachable: no route to ${dstIp} on R1-Uni-Core`;
        reqPath = [srcDev.name, srcSub ? srcSub.switch_name : router.name, router.name].filter((v, i, a) => a.indexOf(v) === i);
        hops = [
          mkHop({ n: 1, dir: "request", node: srcDev.name, role: srcDev.role, outIface: srcIface.short_name, action: "Drop (No Route)", detail: reason, smac: srcIface.mac, dmac: "00:00:00:00:00:00", sip: srcIp, dip: dstIp, hlIn: 64, hlOut: 64, it: 1, il: "Destination Unreachable", route: "None" }),
        ];
      }

      const rtts = reachable ? rttProfile(isCross, count) : [];
      const replyHl = reachable ? (isCross ? 63 : 64) : null;
      return {
        source: srcDev.name,
        source_ip: srcIp,
        destination: dstDev ? dstDev.name : dstIp,
        destination_ip: dstIp,
        count,
        received: reachable ? count : 0,
        lost: reachable ? 0 : count,
        loss_percent: reachable ? 0 : 100,
        min_rtt_ms: rtts.length ? Math.min(...rtts) : 0,
        avg_rtt_ms: rtts.length ? +(rtts.reduce((a, b) => a + b, 0) / rtts.length).toFixed(2) : 0,
        max_rtt_ms: rtts.length ? Math.max(...rtts) : 0,
        rtts_ms: rtts,
        reply_hop_limit: replyHl,
        is_cross_subnet: isCross,
        reachable,
        status_reason: reason,
        packets: Array.from({ length: count }, (_, i) => ({
          seq: i + 1, bytes: reachable ? 64 : 0, from: dstIp, hop_limit: replyHl,
          rtt_ms: reachable ? rtts[i] : null, status: reachable ? "reply" : "timeout",
        })),
        trace: { source_name: srcDev.name, destination_name: dstDev ? dstDev.name : null, source_ip: srcIp, destination_ip: dstIp, is_cross_subnet: isCross, reachable, status_reason: reason, request_path: reqPath, reply_path: repPath, ndp_events: ndpEvents, hops },
        topology: topo,
      };
    }

    function traceroute(topo, source, destination) {
      const p = ping(topo, source, destination, 3);
      const srcDev = topo.devices[source];
      const hops = [];
      if (p.is_cross_subnet && srcDev.role === "host") {
        const s = topo.subnets.find((x) => x.id === srcDev.subnet_id);
        hops.push({ ttl: 1, node: "R1-Uni-Core", ip: s.gateway_global, interface: s.router_interface_short, rtts_ms: [0.48, 0.51, 0.44], icmp_response: "ICMPv6 Time Exceeded (Type 3, Code 0)", status: "hop" });
        if (p.reachable) {
          hops.push({ ttl: 2, node: p.destination, ip: p.destination_ip, interface: "Eth0", rtts_ms: [1.42, 1.56, 1.38], icmp_response: "ICMPv6 Echo Reply (Type 129, Code 0)", status: "reached" });
        } else {
          hops.push({ ttl: 2, node: "*", ip: "*", interface: "-", rtts_ms: [], icmp_response: "ICMPv6 Destination Unreachable (Type 1, Code 0)", status: "timeout" });
        }
      } else if (p.reachable) {
        hops.push({ ttl: 1, node: p.destination, ip: p.destination_ip, interface: "Eth0", rtts_ms: [0.42, 0.46, 0.39], icmp_response: "ICMPv6 Echo Reply (Type 129, Code 0)", status: "reached" });
      } else {
        hops.push({ ttl: 1, node: "*", ip: "*", interface: "-", rtts_ms: [], icmp_response: "Request timed out", status: "timeout" });
      }
      return { source: p.source, source_ip: p.source_ip, destination: p.destination, destination_ip: p.destination_ip, is_cross_subnet: p.is_cross_subnet, reached: p.reachable, hops, trace: p.trace, topology: topo };
    }

    function cli(topo, command, deviceName) {
      const dev = topo.devices[deviceName] || topo.devices["R1-Uni-Core"];
      const prompt = dev.role === "host" ? `${dev.name}>` : `${dev.name}#`;
      const raw = (command || "").trim();
      const low = raw.toLowerCase();
      if (!raw) return { device: dev.name, prompt, command: "", output: "", ok: true, action: null, topology: topo };
      if (low === "clear") return { device: dev.name, prompt, command: raw, output: "", ok: true, action: "clear", topology: topo };
      if (low === "help" || low === "?") {
        return { device: dev.name, prompt, command: raw, ok: true, action: null, topology: topo, output: "Commands: show ipv6 interface brief | show ipv6 route | show ipv6 neighbors | show running-config | show mac address-table | ping <ipv6|host> | traceroute <ipv6|host> | clear ipv6 neighbors | ipconfig /all | clear" };
      }
      if (low === "show ipv6 interface brief" || low === "sh ipv6 int br") {
        if (dev.role === "switch") return { device: dev.name, prompt, command: raw, output: `% ${dev.name} is a Layer-2 switch.`, ok: true, action: null, topology: topo };
        const out = dev.interfaces.map((i) => `${i.name.padEnd(28)} [${i.admin_status}/${i.protocol_status}]\n    ${i.link_local}\n    ${i.ipv6_address}`).join("\n");
        return { device: dev.name, prompt, command: raw, output: out, ok: true, action: null, topology: topo };
      }
      if (low === "show ipv6 route" || low === "sh ipv6 route") {
        if (dev.role === "switch") return { device: dev.name, prompt, command: raw, output: `% ${dev.name} is a Layer-2 switch.`, ok: true, action: null, topology: topo };
        const lines = [`IPv6 Routing Table - default - ${dev.routing_table.length} entries`, "Codes: C - Connected, L - Local, S - Static, U - Per-user Static route"];
        for (const r of dev.routing_table) {
          lines.push(`${r.code.padEnd(3)} ${r.prefix} [${r.distance}/${r.metric}]`);
          lines.push(r.next_hop === "directly connected" ? `     via ${r.interface}, directly connected` : `     via ${r.next_hop}, ${r.interface}`);
        }
        return { device: dev.name, prompt, command: raw, output: lines.join("\n"), ok: true, action: null, topology: topo };
      }
      if (low === "show ipv6 neighbors" || low === "sh ipv6 nei") {
        if (dev.role === "switch") return { device: dev.name, prompt, command: raw, output: `% ${dev.name} is a Layer-2 switch.`, ok: true, action: null, topology: topo };
        const lines = [`${"IPv6 Address".padEnd(28)} ${"Age".padStart(4)}  ${"Link-layer Addr".padEnd(16)} ${"State".padEnd(7)} Interface`];
        if (!dev.neighbor_cache.length) lines.push("(Neighbor cache is empty — send a ping to trigger NDP)");
        for (const n of dev.neighbor_cache) {
          lines.push(`${n.ipv6_address.padEnd(28)} ${String(n.age).padStart(4)}  ${n.mac_cisco.padEnd(16)} ${n.state.padEnd(7)} ${n.interface.replace("GigabitEthernet", "Gi")}`);
        }
        return { device: dev.name, prompt, command: raw, output: lines.join("\n"), ok: true, action: null, topology: topo };
      }
      if (low === "clear ipv6 neighbors") {
        clearNdp(topo);
        return { device: dev.name, prompt, command: raw, output: "IPv6 neighbor cache cleared on all devices.", ok: true, action: "refresh_state", topology: topo };
      }
      if (low === "show mac address-table") {
        if (dev.role !== "switch") return { device: dev.name, prompt, command: raw, output: "% Switch command only.", ok: false, action: null, topology: topo };
        const s = topo.subnets.find((x) => x.id === dev.subnet_id);
        const lines = ["Vlan    Mac Address       Type        Ports", "----    -----------       --------    -----"];
        dev.mac_table.forEach((m) => lines.push(`${String(s.vlan_id).padStart(4)}    ${m.mac_cisco.padEnd(17)} DYNAMIC     ${m.port}`));
        return { device: dev.name, prompt, command: raw, output: lines.join("\n"), ok: true, action: null, topology: topo };
      }
      if (low === "show running-config" || low === "sh run") {
        if (dev.role === "router") {
          const lines = ["hostname R1-Uni-Core", "!", "ipv6 unicast-routing", "!"];
          dev.interfaces.forEach((i) => lines.push(`interface ${i.name}`, ` ipv6 address ${i.ipv6_address}/64`, ` ipv6 address ${i.link_local} link-local`, " no shutdown", "!"));
          lines.push("end");
          return { device: dev.name, prompt, command: raw, output: lines.join("\n"), ok: true, action: null, topology: topo };
        }
        return { device: dev.name, prompt, command: raw, output: `hostname ${dev.name}\n!`, ok: true, action: null, topology: topo };
      }
      if (low === "ipconfig" || low === "ipconfig /all") {
        const i = dev.interfaces[0];
        return { device: dev.name, prompt, command: raw, output: `Host Name : ${dev.name}\nIPv6      : ${i.ipv6_address || "N/A"}\nLinkLocal : ${i.link_local || "N/A"}\nMAC       : ${i.mac}\nGateway   : ${dev.default_gateway_ll || "N/A"} (${dev.default_gateway || "N/A"})`, ok: true, action: null, topology: topo };
      }
      const tokens = raw.split(/\s+/);
      if (tokens[0].toLowerCase() === "ping") {
        const target = tokens.slice(1).find((t) => !["-6", "ipv6"].includes(t.toLowerCase()));
        if (!target) return { device: dev.name, prompt, command: raw, output: "Usage: ping <ipv6|host>", ok: false, action: null, topology: topo };
        try {
          const r = ping(topo, dev.name, target, dev.role === "router" ? 5 : 4);
          const sym = "!".repeat(r.received) + ".".repeat(r.lost);
          const pct = Math.round((r.received / r.count) * 100);
          const out = `Type escape sequence to abort.\nSending ${r.count}, 100-byte ICMP Echos to ${r.destination_ip}, timeout is 2 seconds:\n${sym}\nSuccess rate is ${pct} percent (${r.received}/${r.count})${r.received ? `, round-trip min/avg/max = ${r.min_rtt_ms.toFixed(2)}/${r.avg_rtt_ms.toFixed(2)}/${r.max_rtt_ms.toFixed(2)} ms` : ""}`;
          return { device: dev.name, prompt, command: raw, output: out, ok: r.reachable, action: "animate_ping", ping: r, topology: topo };
        } catch (e) {
          return { device: dev.name, prompt, command: raw, output: `% ${e.message}`, ok: false, action: null, topology: topo };
        }
      }
      if (["traceroute", "tracert"].includes(tokens[0].toLowerCase())) {
        const target = tokens.slice(1).find((t) => !["-6", "ipv6"].includes(t.toLowerCase()));
        if (!target) return { device: dev.name, prompt, command: raw, output: "Usage: traceroute <ipv6|host>", ok: false, action: null, topology: topo };
        try {
          const r = traceroute(topo, dev.name, target);
          const lines = [`Tracing the route to ${r.destination_ip} (${r.destination})`];
          r.hops.forEach((h) => lines.push(h.rtts_ms.length ? `  ${h.ttl}  ${h.ip} (${h.node})  ${h.rtts_ms.map((x) => `${x.toFixed(2)} ms`).join("  ")}` : `  ${h.ttl}  * * * ${h.icmp_response}`));
          return { device: dev.name, prompt, command: raw, output: lines.join("\n"), ok: r.reached, action: "animate_traceroute", traceroute: r, topology: topo };
        } catch (e) {
          return { device: dev.name, prompt, command: raw, output: `% ${e.message}`, ok: false, action: null, topology: topo };
        }
      }
      return { device: dev.name, prompt, command: raw, output: `% Invalid input. Type 'help' for commands.`, ok: false, action: null, topology: topo };
    }

    return { createNetwork, seedNdp, clearNdp, ping, traceroute, cli };
  })();

  // ---------------------------------------------------------------------------
  // Application State
  // ---------------------------------------------------------------------------
  const state = {
    useBackend: false,
    topology: null,
    lastTrace: null,
    lastResult: null,
    activeCliDevice: "R1-Uni-Core",
    cliHistory: [],
    cliHistoryIdx: -1,
    animToken: 0,
    nextClickAssign: "src",
    activeHopIndex: -1,
  };

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------
  const $ = (id) => document.getElementById(id);

  function escHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function svgEl(tag, attrs = {}) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, String(v)));
    return el;
  }

  let toastTimer = null;
  function showToast(msg) {
    const t = $("toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 2400);
  }

  async function apiGet(path) {
    const res = await fetch(path, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async function apiPost(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  function updateBackendBadge() {
    const el = $("backendStatus");
    if (state.useBackend) {
      el.classList.remove("fallback");
      el.innerHTML = `<span class="status-dot"></span> Python API Live`;
    } else {
      el.classList.add("fallback");
      el.innerHTML = `<span class="status-dot"></span> Standalone JS Engine`;
    }
  }

  // ---------------------------------------------------------------------------
  // Initialization
  // ---------------------------------------------------------------------------
  async function init() {
    bindEvents();
    try {
      const health = await apiGet("/api/health");
      if (health && health.status === "ok") {
        state.useBackend = true;
        state.topology = await apiGet("/api/topology");
      }
    } catch (_) {
      state.useBackend = false;
      state.topology = StandaloneEngine.createNetwork();
    }

    updateBackendBadge();
    populateEndpointSelects();
    buildCliDeviceBar();
    renderTopology();
    renderAddressingPlan();
    updateNdpBadge();
    await seedCliWelcome();
    await runVerificationChecks(true);

    // Trigger an initial crisp CS -> Admin animation trace on load so screenshots look rich immediately
    executePing("CS-PC1", "Admin-PC1", 4, false);
  }

  function bindEvents() {
    // Tabs
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    // Presets
    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("srcSelect").value = btn.dataset.src;
        $("dstSelect").value = btn.dataset.dst;
        $("customIpWrap").hidden = true;
        updateEndpointHints();
        executePing(btn.dataset.src, btn.dataset.dst, Number($("pingCount").value), true);
      });
    });

    $("srcSelect").addEventListener("change", updateEndpointHints);
    $("dstSelect").addEventListener("change", () => {
      $("customIpWrap").hidden = $("dstSelect").value !== "__custom__";
      updateEndpointHints();
    });

    $("swapBtn").addEventListener("click", () => {
      if ($("dstSelect").value === "__custom__") return;
      const a = $("srcSelect").value;
      $("srcSelect").value = $("dstSelect").value;
      $("dstSelect").value = a;
      updateEndpointHints();
    });

    $("pingBtn").addEventListener("click", () => {
      const src = $("srcSelect").value;
      const dst = getSelectedDestination();
      if (!dst) {
        showToast("Enter a destination IPv6 address.");
        return;
      }
      executePing(src, dst, Number($("pingCount").value), true);
    });

    $("traceBtn").addEventListener("click", () => {
      const src = $("srcSelect").value;
      const dst = getSelectedDestination();
      if (!dst) {
        showToast("Enter a destination IPv6 address.");
        return;
      }
      executeTraceroute(src, dst);
    });

    $("replayBtn").addEventListener("click", () => {
      if (state.lastTrace) {
        animateTrace(state.lastTrace);
      }
    });

    $("toggleNdpBtn").addEventListener("click", async () => {
      const router = state.topology.devices["R1-Uni-Core"];
      const isEmpty = router.neighbor_cache.length === 0;
      if (state.useBackend) {
        const res = await apiPost(isEmpty ? "/api/ndp/seed" : "/api/ndp/clear", {});
        state.topology = res.topology;
      } else {
        if (isEmpty) StandaloneEngine.seedNdp(state.topology);
        else StandaloneEngine.clearNdp(state.topology);
      }
      updateNdpBadge();
      showToast(isEmpty ? "NDP cache repopulated." : "NDP cache cleared — next ping triggers NS/NA!");
    });

    $("openInCliBtn").addEventListener("click", () => {
      switchTab("cli");
      const dst = getSelectedDestination();
      if (dst && !dst.includes(":")) {
        const d = state.topology.devices[dst];
        if (d && d.primary_ipv6) {
          runCliCommand(`ping ${d.primary_ipv6}`);
          return;
        }
      }
      $("terminalInput").focus();
    });

    // CLI Quick Commands
    document.querySelectorAll(".cmd-chip").forEach((chip) => {
      chip.addEventListener("click", () => runCliCommand(chip.dataset.cmd));
    });

    $("clearTermBtn").addEventListener("click", () => {
      $("terminalOutput").innerHTML = "";
    });

    $("terminalForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const input = $("terminalInput");
      const cmd = input.value;
      input.value = "";
      runCliCommand(cmd);
    });

    $("terminalInput").addEventListener("keydown", (e) => {
      if (e.key === "ArrowUp") {
        if (state.cliHistory.length === 0) return;
        e.preventDefault();
        state.cliHistoryIdx = Math.min(state.cliHistoryIdx + 1, state.cliHistory.length - 1);
        e.target.value = state.cliHistory[state.cliHistory.length - 1 - state.cliHistoryIdx];
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        state.cliHistoryIdx = Math.max(state.cliHistoryIdx - 1, -1);
        e.target.value = state.cliHistoryIdx === -1 ? "" : state.cliHistory[state.cliHistory.length - 1 - state.cliHistoryIdx];
      } else if (e.key === "Tab") {
        e.preventDefault();
        const val = e.target.value.trim().toLowerCase();
        if (!val) return;
        const match = AUTOCOMPLETE_CMDS.find((c) => c.toLowerCase().startsWith(val));
        if (match) e.target.value = match;
      }
    });

    // Screenshot / Report Mode
    $("reportModeBtn").addEventListener("click", () => {
      document.body.classList.toggle("report-mode");
      const active = document.body.classList.contains("report-mode");
      $("reportModeBtn").textContent = active ? "Exit Screenshot Mode" : "Screenshot Mode";
    });

    $("exportReportBtn").addEventListener("click", () => {
      if (state.useBackend) {
        window.open("/api/report", "_blank");
      } else {
        window.print();
      }
    });

    // Addressing Plan copy buttons
    $("copyMdBtn").addEventListener("click", copyAddressingMarkdown);
    $("copyCsvBtn").addEventListener("click", copyAddressingCsv);

    // Verification tab
    $("runVerifyBtn").addEventListener("click", () => runVerificationChecks(false));
  }

  function switchTab(tabId) {
    document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabId}`));
    if (tabId === "cli") {
      setTimeout(() => $("terminalInput").focus(), 40);
    }
  }

  function getSelectedDestination() {
    const val = $("dstSelect").value;
    if (val === "__custom__") return $("customIpInput").value.trim();
    return val;
  }

  function populateEndpointSelects() {
    const endpoints = ["CS-PC1", "CS-PC2", "Admin-PC1", "Admin-PC2", "Lib-PC1", "Lib-PC2", "R1-Uni-Core"];
    const srcSel = $("srcSelect");
    const dstSel = $("dstSelect");
    srcSel.innerHTML = "";
    dstSel.innerHTML = "";
    for (const name of endpoints) {
      const dev = state.topology.devices[name];
      const label = name === "R1-Uni-Core" ? `${name} (Router)` : name;
      srcSel.add(new Option(label, name));
      dstSel.add(new Option(label, name));
      if (dev && dev.subnet_id) {
        srcSel.options[srcSel.options.length - 1].title = dev.primary_ipv6;
      }
    }
    dstSel.add(new Option("Custom IPv6…", "__custom__"));
    srcSel.value = "CS-PC1";
    dstSel.value = "Admin-PC1";
    updateEndpointHints();
  }

  function updateEndpointHints() {
    const s = state.topology.devices[$("srcSelect").value];
    $("srcIpHint").textContent = s ? s.primary_ipv6 : "—";
    const dv = $("dstSelect").value;
    if (dv === "__custom__") {
      $("dstIpHint").textContent = "Enter arbitrary IPv6 to test unreachable";
    } else {
      const d = state.topology.devices[dv];
      $("dstIpHint").textContent = d ? d.primary_ipv6 : "—";
    }
  }

  function updateNdpBadge() {
    const count = state.topology.devices["R1-Uni-Core"].neighbor_cache.length;
    const badge = $("ndpBadge");
    badge.textContent = `NDP: ${count} ${count === 1 ? "entry" : "entries"}`;
    badge.classList.toggle("empty", count === 0);
    $("toggleNdpBtn").textContent = count === 0 ? "Seed NDP" : "Clear NDP";
  }

  // ---------------------------------------------------------------------------
  // SVG Topology Renderer
  // ---------------------------------------------------------------------------
  function renderTopology() {
    const layerZones = $("layerZones");
    const layerLinks = $("layerLinks");
    const layerNodes = $("layerNodes");
    const layerLabels = $("layerLabels");
    layerZones.innerHTML = "";
    layerLinks.innerHTML = "";
    layerNodes.innerHTML = "";
    layerLabels.innerHTML = "";

    // 1. Subnet Zones
    for (const z of SUBNET_ZONES) {
      const g = svgEl("g");
      g.appendChild(svgEl("rect", {
        x: z.x, y: z.y, width: z.w, height: z.h, rx: 14,
        fill: z.color, "fill-opacity": "0.055",
        stroke: z.color, "stroke-opacity": "0.42", "stroke-width": "1.5",
        "stroke-dasharray": "6 5",
      }));
      const title = svgEl("text", {
        x: z.x + 14, y: z.y + 22, fill: z.color,
        "font-size": "12", "font-weight": "700", "font-family": "var(--sans)",
      });
      title.textContent = z.title.toUpperCase();
      g.appendChild(title);

      const prefix = svgEl("text", {
        x: z.x + z.w - 14, y: z.y + 22, fill: "#cbd5e1",
        "text-anchor": "end", "font-size": "10.5", "font-family": "var(--mono)",
      });
      prefix.textContent = z.prefix;
      g.appendChild(prefix);

      const gw = svgEl("text", {
        x: z.x + z.w / 2, y: z.y + z.h - 10, fill: "#94a3b8",
        "text-anchor": "middle", "font-size": "10.2", "font-family": "var(--mono)",
      });
      gw.textContent = z.gw;
      g.appendChild(gw);
      layerZones.appendChild(g);
    }

    // Top Core Prefix Badge
    const coreBadge = svgEl("g");
    coreBadge.appendChild(svgEl("rect", {
      x: 342, y: 12, width: 236, height: 22, rx: 11,
      fill: "rgba(52, 211, 153, 0.1)", stroke: "rgba(52, 211, 153, 0.35)", "stroke-width": "1",
    }));
    const coreText = svgEl("text", {
      x: 460, y: 27, fill: "#34d399", "text-anchor": "middle",
      "font-size": "10.8", "font-weight": "700", "font-family": "var(--mono)",
    });
    coreText.textContent = "UNIVERSITY CORE • 2001:DB8:ACAD::/48";
    coreBadge.appendChild(coreText);
    layerZones.appendChild(coreBadge);

    // 2. Physical Links & Interface Labels
    const subnetColors = { cs: "#38BDF8", admin: "#FBBF24", library: "#A78BFA" };
    for (const link of state.topology.links) {
      const a = NODE_POS[link.from];
      const b = NODE_POS[link.to];
      const col = subnetColors[link.subnet_id] || "#64748b";
      layerLinks.appendChild(svgEl("line", {
        x1: a.x, y1: a.y, x2: b.x, y2: b.y,
        stroke: col, "stroke-opacity": link.link_type === "router-switch" ? "0.62" : "0.45",
        "stroke-width": link.link_type === "router-switch" ? "3" : "2.2",
        "data-link": link.id,
      }));

      // Green Link-Up status dots near ends
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const len = Math.hypot(dx, dy);
      const t1 = (link.link_type === "router-switch" ? 44 : 29) / len;
      const t2 = 1 - (link.link_type === "router-switch" ? 28 : 32) / len;
      layerLinks.appendChild(svgEl("circle", { cx: a.x + dx * t1, cy: a.y + dy * t1, r: 3, fill: "#34d399" }));
      layerLinks.appendChild(svgEl("circle", { cx: a.x + dx * t2, cy: a.y + dy * t2, r: 3, fill: "#34d399" }));

      // Interface label chips (positioned cleanly to avoid node & zone label overlap)
      if (link.link_type === "router-switch") {
        const isCenter = link.to === "SW-Admin";
        const tRouter = isCenter ? 0.50 : 0.45;
        const tSwitch = 0.83;
        drawTag(layerLabels, a.x + dx * tRouter, a.y + dy * tRouter, `${link.from_port} (::1)`, col, 68);
        drawTag(layerLabels, a.x + dx * tSwitch, a.y + dy * tSwitch, link.to_port, "#94a3b8", 40);
      } else {
        const lx = a.x + dx * 0.52;
        const ly = a.y + dy * 0.52;
        drawTag(layerLabels, lx, ly, link.from_port, "#94a3b8", 42);
      }
    }

    // 3. Nodes (Router, Switches, PCs)
    drawRouterNode(layerNodes, "R1-Uni-Core", NODE_POS["R1-Uni-Core"]);
    for (const swName of ["SW-CS", "SW-Admin", "SW-Library"]) {
      const sw = state.topology.devices[swName];
      drawSwitchNode(layerNodes, swName, NODE_POS[swName], subnetColors[sw.subnet_id]);
    }
    for (const pcName of ["CS-PC1", "CS-PC2", "Admin-PC1", "Admin-PC2", "Lib-PC1", "Lib-PC2"]) {
      const pc = state.topology.devices[pcName];
      drawHostNode(layerNodes, pc, NODE_POS[pcName], subnetColors[pc.subnet_id]);
    }
  }

  function drawTag(parent, x, y, text, color, width) {
    const g = svgEl("g");
    g.appendChild(svgEl("rect", {
      x: x - width / 2, y: y - 9, width, height: 17, rx: 5,
      fill: "#0b1222", stroke: "#263653", "stroke-width": "0.9",
    }));
    const t = svgEl("text", {
      x, y: y + 3, fill: color, "text-anchor": "middle",
      "font-size": "9.8", "font-weight": "700", "font-family": "var(--mono)",
    });
    t.textContent = text;
    g.appendChild(t);
    parent.appendChild(g);
  }

  function drawRouterNode(parent, name, pos) {
    const g = svgEl("g", { class: "topo-node", "data-node": name });
    // Pulse ring (shown while L3 routing)
    g.appendChild(svgEl("circle", {
      id: "routerPulseRing", cx: pos.x, cy: pos.y, r: 34,
      fill: "none", stroke: "#34d399", "stroke-width": "2.5", opacity: "0",
    }));
    // Outer cylinder/disc
    g.appendChild(svgEl("circle", {
      class: "node-hit", cx: pos.x, cy: pos.y, r: 34,
      fill: "#0f2728", stroke: "#34d399", "stroke-width": "2.4",
    }));
    // Cisco-style crossing routing arrows inside router icon
    g.appendChild(svgEl("path", {
      d: `M ${pos.x - 16} ${pos.y - 6} h 14 m -4 -4 l 4 4 l -4 4 M ${pos.x + 16} ${pos.y + 6} h -14 m 4 -4 l -4 4 l 4 4`,
      fill: "none", stroke: "#34d399", "stroke-width": "2.3", "stroke-linecap": "round", "stroke-linejoin": "round",
    }));
    g.appendChild(svgEl("path", {
      d: `M ${pos.x} ${pos.y - 18} v 9 m -3 -3 l 3 3 l 3 -3 M ${pos.x} ${pos.y + 18} v -9 m -3 3 l 3 -3 l 3 3`,
      fill: "none", stroke: "#a7f3d0", "stroke-width": "1.8", "stroke-linecap": "round", "stroke-linejoin": "round",
    }));
    // Label pill below router
    const label = svgEl("text", {
      x: pos.x, y: pos.y + 52, fill: "#f8fafc", "text-anchor": "middle",
      "font-size": "12.5", "font-weight": "700", "font-family": "var(--mono)",
    });
    label.textContent = name;
    g.appendChild(label);
    const sub = svgEl("text", {
      x: pos.x, y: pos.y + 66, fill: "#94a3b8", "text-anchor": "middle",
      "font-size": "9.8", "font-family": "var(--mono)",
    });
    sub.textContent = "Core Router • FE80::1";
    g.appendChild(sub);

    g.addEventListener("click", () => onNodeClick(name));
    parent.appendChild(g);
  }

  function drawSwitchNode(parent, name, pos, color) {
    const g = svgEl("g", { class: "topo-node", "data-node": name });
    g.appendChild(svgEl("rect", {
      class: "node-hit", x: pos.x - 42, y: pos.y - 20, width: 84, height: 40, rx: 8,
      fill: "#111c33", stroke: color, "stroke-width": "2",
    }));
    // Switch crossed arrows
    g.appendChild(svgEl("path", {
      d: `M ${pos.x - 18} ${pos.y - 6} h 22 l -4 -3 M ${pos.x + 18} ${pos.y + 6} h -22 l 4 3`,
      fill: "none", stroke: color, "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round",
    }));
    // Mini port LEDs
    for (let i = 0; i < 4; i++) {
      g.appendChild(svgEl("rect", {
        x: pos.x - 28 + i * 16, y: pos.y + 12, width: 8, height: 3, rx: 1,
        fill: i < 3 ? "#34d399" : "#334155",
      }));
    }
    const label = svgEl("text", {
      x: pos.x, y: pos.y + 36, fill: "#f1f5f9", "text-anchor": "middle",
      "font-size": "11.5", "font-weight": "700", "font-family": "var(--mono)",
    });
    label.textContent = name;
    g.appendChild(label);
    g.addEventListener("click", () => onNodeClick(name));
    parent.appendChild(g);
  }

  function drawHostNode(parent, pc, pos, color) {
    const g = svgEl("g", { class: "topo-node", "data-node": pc.name });
    // Monitor frame
    g.appendChild(svgEl("rect", {
      class: "node-hit", x: pos.x - 28, y: pos.y - 24, width: 56, height: 36, rx: 6,
      fill: "#0f172a", stroke: color, "stroke-width": "1.8",
    }));
    // Inner screen
    g.appendChild(svgEl("rect", {
      x: pos.x - 22, y: pos.y - 18, width: 44, height: 24, rx: 3,
      fill: "#0a1628",
    }));
    // Stand
    g.appendChild(svgEl("path", {
      d: `M ${pos.x - 8} ${pos.y + 12} h 16 M ${pos.x} ${pos.y + 12} v 6 M ${pos.x - 14} ${pos.y + 18} h 28`,
      stroke: "#64748b", "stroke-width": "2.2", "stroke-linecap": "round",
    }));
    // IPv6 host suffix inside monitor screen
    const shortId = "::" + pc.primary_ipv6.split("::").pop();
    const scrText = svgEl("text", {
      x: pos.x, y: pos.y - 2, fill: color, "text-anchor": "middle",
      "font-size": "10.5", "font-weight": "700", "font-family": "var(--mono)",
    });
    scrText.textContent = shortId;
    g.appendChild(scrText);

    // Hostname below
    const label = svgEl("text", {
      x: pos.x, y: pos.y + 34, fill: "#f8fafc", "text-anchor": "middle",
      "font-size": "11", "font-weight": "700", "font-family": "var(--mono)",
    });
    label.textContent = pc.name;
    g.appendChild(label);

    g.addEventListener("click", () => onNodeClick(pc.name));
    parent.appendChild(g);
  }

  function onNodeClick(name) {
    const dev = state.topology.devices[name];
    if (!dev || dev.role === "switch") {
      switchTab("cli");
      selectCliDevice(name);
      return;
    }
    if (state.nextClickAssign === "src") {
      $("srcSelect").value = name;
      state.nextClickAssign = "dst";
      showToast(`Source set to ${name}. Click another PC for Destination.`);
    } else {
      $("dstSelect").value = name;
      $("customIpWrap").hidden = true;
      state.nextClickAssign = "src";
      showToast(`Destination set to ${name}. Click Send Ping!`);
    }
    updateEndpointHints();
  }

  // ---------------------------------------------------------------------------
  // Ping / Traceroute Execution & Animation
  // ---------------------------------------------------------------------------
  async function executePing(src, dst, count, animate = true) {
    try {
      let res;
      if (state.useBackend) {
        res = await apiPost("/api/ping", { source: src, destination: dst, count });
      } else {
        res = StandaloneEngine.ping(state.topology, src, dst, count);
      }
      if (res.topology) state.topology = res.topology;
      state.lastResult = res;
      state.lastTrace = res.trace;
      $("replayBtn").disabled = false;
      updateNdpBadge();
      renderPingSummary(res);
      renderHopInspector(res.trace);
      if (animate) {
        animateTrace(res.trace);
      } else {
        drawStaticActivePath(res.trace);
        setHud(
          res.reachable ? "rep" : "err",
          res.reachable
            ? `${res.source} ↔ ${res.destination} • ${res.received}/${res.count} replies (${res.loss_percent.toFixed(0)}% loss) • ${res.is_cross_subnet ? "L3 Routed HL 64→63" : "L2 Switched HL 64"}`
            : res.status_reason
        );
      }
    } catch (err) {
      showToast(err.message);
      setHud("err", err.message);
    }
  }

  async function executeTraceroute(src, dst) {
    try {
      let res;
      if (state.useBackend) {
        res = await apiPost("/api/traceroute", { source: src, destination: dst });
      } else {
        res = StandaloneEngine.traceroute(state.topology, src, dst);
      }
      if (res.topology) state.topology = res.topology;
      state.lastTrace = res.trace;
      $("replayBtn").disabled = false;
      updateNdpBadge();

      $("consoleTitle").textContent = `Traceroute: ${res.source} → ${res.destination}`;
      const lines = [`Tracing the route to ${res.destination_ip} (${res.destination})`, "Hop Limit = 64", ""];
      for (const h of res.hops) {
        if (h.rtts_ms.length) {
          lines.push(`  ${h.ttl}  ${h.ip} (${h.node})  ${h.rtts_ms.map((r) => `${r.toFixed(2)} ms`).join("  ")}`);
          lines.push(`     [${h.icmp_response}]`);
        } else {
          lines.push(`  ${h.ttl}  *  *  *  ${h.icmp_response}`);
        }
      }
      if (res.reached) lines.push("", "Trace complete.");
      $("miniConsoleOutput").textContent = lines.join("\n");

      $("kpiLoss").textContent = res.reached ? "0%" : "100%";
      $("kpiLoss").className = `kpi-value ${res.reached ? "ok" : "err"}`;
      $("kpiRtt").textContent = res.reached && res.hops.length ? `${res.hops[res.hops.length - 1].rtts_ms[0].toFixed(2)} ms` : "—";
      $("kpiMode").textContent = res.is_cross_subnet ? "L3 Routed" : "L2 Switched";
      $("kpiMode").className = `kpi-value kpi-sm ${res.is_cross_subnet ? "warn" : "cs"}`;
      $("kpiHl").textContent = res.reached ? (res.is_cross_subnet ? "63" : "64") : "—";

      renderHopInspector(res.trace);
      animateTrace(res.trace);
    } catch (err) {
      showToast(err.message);
    }
  }

  function renderPingSummary(res) {
    $("kpiLoss").textContent = `${res.loss_percent.toFixed(0)}%`;
    $("kpiLoss").className = `kpi-value ${res.loss_percent === 0 ? "ok" : "err"}`;
    $("kpiRtt").textContent = res.received > 0 ? `${res.avg_rtt_ms.toFixed(2)} ms` : "—";
    $("kpiMode").textContent = res.is_cross_subnet ? "L3 Routed" : "L2 Switched";
    $("kpiMode").className = `kpi-value kpi-sm ${res.is_cross_subnet ? "warn" : "cs"}`;
    $("kpiHl").textContent = res.reply_hop_limit !== null ? String(res.reply_hop_limit) : "—";

    $("consoleTitle").textContent = `ICMPv6 Ping: ${res.source} → ${res.destination}`;
    const lines = [`Pinging ${res.destination_ip} from ${res.source_ip}:`];
    for (const pkt of res.packets) {
      if (pkt.status === "reply") {
        lines.push(`Reply seq=${pkt.seq}: bytes=${pkt.bytes} time=${pkt.rtt_ms.toFixed(2)}ms HopLimit=${pkt.hop_limit}`);
      } else {
        lines.push(`Request seq=${pkt.seq}: timed out (${res.status_reason})`);
      }
    }
    lines.push(
      `--- ${res.destination} stats: Sent=${res.count}, Recv=${res.received}, Loss=${res.loss_percent.toFixed(0)}%` +
      (res.received ? ` | min/avg/max=${res.min_rtt_ms.toFixed(2)}/${res.avg_rtt_ms.toFixed(2)}/${res.max_rtt_ms.toFixed(2)} ms` : "")
    );
    $("miniConsoleOutput").textContent = lines.join("\n");
  }

  function renderHopInspector(trace) {
    const tbody = $("hopTableBody");
    const meta = $("inspectorMeta");
    const banner = $("ndpEventBanner");
    $("inspectorSubtitle").textContent = `${trace.source_name} (${trace.source_ip}) ↔ ${trace.destination_name || trace.destination_ip} (${trace.destination_ip}) — ${trace.status_reason}`;

    meta.innerHTML = `
      <span class="badge ${trace.reachable ? "badge-pass" : "badge-err"}">${trace.reachable ? "0% LOSS" : "UNREACHABLE"}</span>
      <span class="badge ${trace.is_cross_subnet ? "badge-route" : "badge-l2"}">${trace.is_cross_subnet ? "L3 ROUTED VIA R1-UNI-CORE" : "L2 SWITCHED (ON-LINK)"}</span>
    `;

    if (trace.ndp_events && trace.ndp_events.length > 0) {
      banner.hidden = false;
      banner.innerHTML = `<strong>NDP Discovery Executed (Cold Cache):</strong><br>` +
        trace.ndp_events.map((e) => `• ${escHtml(e.summary)}`).join("<br>");
    } else {
      banner.hidden = true;
    }

    tbody.innerHTML = "";
    trace.hops.forEach((h, idx) => {
      const tr = document.createElement("tr");
      if (h.role === "router") tr.classList.add("router-hop");
      const dirClass = h.direction === "reply" ? "badge-rep" : (h.icmpv6.type === 1 || h.icmpv6.type === 3 ? "badge-err" : "badge-req");
      const dirLabel = h.direction === "reply" ? "REPLY" : "REQ";
      const portText = [h.ingress_interface, h.egress_interface].filter(Boolean).join(" → ") || "local";
      const hlHtml = h.l3.hop_limit_decremented
        ? `<span class="hl-change">${h.l3.hop_limit_in} → ${h.l3.hop_limit_out}</span>`
        : `<span class="hl-same">${h.l3.hop_limit_out}</span>`;
      const actionClass = h.action.includes("Route") ? "badge-route" : (h.action.includes("Drop") ? "badge-err" : (h.direction === "reply" ? "badge-rep" : "badge-req"));

      tr.innerHTML = `
        <td class="mono"><strong>${h.hop_number}</strong></td>
        <td><span class="badge ${dirClass}">${dirLabel}</span></td>
        <td><strong>${escHtml(h.node)}</strong><span class="sub-detail mono">${escHtml(portText)}</span></td>
        <td><span class="badge ${actionClass}">${escHtml(h.action)}</span><span class="sub-detail">${escHtml(h.detail)}</span></td>
        <td>
          <div class="mac-line">${escHtml(h.l2.src_mac_cisco)}</div>
          <div class="mac-line" style="color:var(--text-muted)">→ ${escHtml(h.l2.dst_mac_cisco)}</div>
          <span class="sub-detail mono">EtherType ${escHtml(h.l2.ethertype)}</span>
        </td>
        <td>
          <div class="ip-line">${escHtml(h.l3.src_ip)}</div>
          <div class="ip-line" style="color:var(--text-muted)">→ ${escHtml(h.l3.dst_ip)}</div>
          <span class="sub-detail mono">NH: ${escHtml(h.l3.next_header)}</span>
        </td>
        <td>${hlHtml}</td>
        <td>
          <span class="mono" style="font-size:11.5px">Type ${h.icmpv6.type} (${escHtml(h.icmpv6.label)})</span>
          ${h.matched_route ? `<span class="sub-detail mono" style="color:var(--cs)">${escHtml(h.matched_route)}</span>` : ""}
        </td>
        <td class="mono">${h.rtt_ms.toFixed(2)} ms</td>
      `;
      tr.addEventListener("click", () => highlightHopRow(idx, trace));
      tbody.appendChild(tr);
    });
  }

  function highlightHopRow(idx, trace) {
    const rows = document.querySelectorAll("#hopTableBody tr");
    rows.forEach((r, i) => {
      r.classList.remove("active-hop", "is-reply");
      if (i === idx) {
        r.classList.add("active-hop");
        if (trace.hops[i].direction === "reply") r.classList.add("is-reply");
      }
    });
    const hop = trace.hops[idx];
    if (!hop) return;
    setHud(
      hop.direction === "reply" ? "rep" : (hop.action.includes("Drop") ? "err" : "req"),
      `Hop ${hop.hop_number}/${trace.hops.length} • ${hop.node} • ${hop.action} • Hop Limit ${hop.l3.hop_limit_in}${hop.l3.hop_limit_decremented ? "→" + hop.l3.hop_limit_out : ""}`
    );
  }

  function drawStaticActivePath(trace) {
    const active = $("layerActivePath");
    const pkts = $("layerPackets");
    active.innerHTML = "";
    pkts.innerHTML = "";
    const pts = trace.request_path.map((n) => NODE_POS[n]).filter(Boolean);
    if (pts.length >= 2) {
      const d = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
      active.appendChild(svgEl("path", {
        d, fill: "none", stroke: trace.reachable ? "#38BDF8" : "#F87171",
        "stroke-width": "5", "stroke-linecap": "round", "stroke-linejoin": "round",
        opacity: "0.28",
      }));
      active.appendChild(svgEl("path", {
        d, fill: "none", stroke: trace.reachable ? "#38BDF8" : "#F87171",
        "stroke-width": "2.4", "stroke-linecap": "round", "stroke-linejoin": "round",
        class: "active-flow-line",
      }));
    }
  }

  function setHud(kind, htmlMsg) {
    const hud = $("stageStatus");
    hud.innerHTML = `<span class="hud-indicator ${kind}"></span><span>${htmlMsg}</span>`;
  }

  async function animateTrace(trace) {
    const myToken = ++state.animToken;
    const active = $("layerActivePath");
    const pkts = $("layerPackets");
    const pulse = $("routerPulseRing");
    active.innerHTML = "";
    pkts.innerHTML = "";
    if (pulse) pulse.setAttribute("opacity", "0");

    const speedMap = { slow: 980, normal: 560, fast: 280 };
    const segMs = speedMap[$("animSpeed").value] || 560;

    // Build ordered animation segments from hops that traverse links
    const segments = trace.hops
      .map((h, idx) => ({ hop: h, idx }))
      .filter((item) => item.hop.link_from && item.hop.link_to && NODE_POS[item.hop.link_from] && NODE_POS[item.hop.link_to]);

    drawStaticActivePath(trace);

    if (segments.length === 0) {
      highlightHopRow(0, trace);
      return;
    }

    for (const seg of segments) {
      if (state.animToken !== myToken) return;
      const h = seg.hop;
      const isRep = h.direction === "reply";
      const color = isRep ? "#34D399" : "#38BDF8";
      const filter = isRep ? "url(#glowGreen)" : "url(#glowCyan)";
      const a = NODE_POS[h.link_from];
      const b = NODE_POS[h.link_to];

      highlightHopRow(seg.idx, trace);

      if (h.role === "router" && pulse) {
        pulse.setAttribute("opacity", "1");
        pulse.classList.add("router-pulse");
      } else if (pulse) {
        pulse.setAttribute("opacity", "0");
        pulse.classList.remove("router-pulse");
      }

      // Highlight active segment line
      active.innerHTML = "";
      const pathPts = (isRep ? trace.reply_path : trace.request_path).map((n) => NODE_POS[n]).filter(Boolean);
      if (pathPts.length >= 2) {
        const d = pathPts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
        active.appendChild(svgEl("path", {
          d, fill: "none", stroke: color, "stroke-width": "5", "stroke-linecap": "round", "stroke-linejoin": "round", opacity: "0.24",
        }));
        active.appendChild(svgEl("path", {
          d, fill: "none", stroke: color, "stroke-width": "2.4", "stroke-linecap": "round", "stroke-linejoin": "round", class: "active-flow-line",
        }));
      }

      // Create animated glowing packet pill
      pkts.innerHTML = "";
      const pill = svgEl("g", { filter });
      const labelTxt = `${isRep ? "ECHO REP" : "ECHO REQ"} HL:${h.l3.hop_limit_out}`;
      pill.appendChild(svgEl("rect", {
        x: -56, y: -12, width: 112, height: 24, rx: 12,
        fill: "#071120", stroke: color, "stroke-width": "2",
      }));
      const txt = svgEl("text", {
        x: 0, y: 4, fill: color, "text-anchor": "middle",
        "font-size": "9.8", "font-weight": "700", "font-family": "var(--mono)",
      });
      txt.textContent = labelTxt;
      pill.appendChild(txt);
      pkts.appendChild(pill);

      await animateSegment(pill, a, b, segMs, myToken);
      if (state.animToken !== myToken) return;
    }

    if (pulse) {
      pulse.setAttribute("opacity", "0");
      pulse.classList.remove("router-pulse");
    }
    pkts.innerHTML = "";
    drawStaticActivePath(trace);
    const lastIdx = trace.hops.length - 1;
    highlightHopRow(lastIdx, trace);
    setHud(
      trace.reachable ? "rep" : "err",
      trace.reachable
        ? `Complete • ${trace.source_name} ↔ ${trace.destination_name} • 0% packet loss • ${trace.is_cross_subnet ? "Hop Limit 64 → 63 via R1-Uni-Core" : "L2 Switched (Hop Limit 64)"}`
        : trace.status_reason
    );
  }

  function animateSegment(el, from, to, durationMs, token) {
    return new Promise((resolve) => {
      const start = performance.now();
      function frame(now) {
        if (state.animToken !== token) return resolve();
        const t = Math.min(1, (now - start) / durationMs);
        // Smooth easeInOutQuad
        const e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
        const x = from.x + (to.x - from.x) * e;
        const y = from.y + (to.y - from.y) * e;
        el.setAttribute("transform", `translate(${x.toFixed(1)}, ${y.toFixed(1)})`);
        if (t < 1) requestAnimationFrame(frame);
        else resolve();
      }
      requestAnimationFrame(frame);
    });
  }

  // ---------------------------------------------------------------------------
  // Cisco IOS-Style CLI Terminal
  // ---------------------------------------------------------------------------
  function buildCliDeviceBar() {
    const bar = $("cliDeviceBar");
    bar.innerHTML = "";
    for (const name of CLI_DEVICES) {
      const btn = document.createElement("button");
      btn.className = "dev-pill" + (name === state.activeCliDevice ? " active" : "");
      btn.textContent = name;
      btn.addEventListener("click", () => selectCliDevice(name));
      bar.appendChild(btn);
    }
  }

  function selectCliDevice(name) {
    if (!state.topology.devices[name]) return;
    state.activeCliDevice = name;
    const dev = state.topology.devices[name];
    $("terminalPrompt").textContent = dev.role === "host" ? `${dev.name}>` : `${dev.name}#`;
    $("terminalTitle").textContent = `${dev.name} — Console (${dev.model || dev.role}, ${dev.os_version || ""})`;
    document.querySelectorAll(".dev-pill").forEach((b) => b.classList.toggle("active", b.textContent === name));
    $("terminalInput").focus();
  }

  async function seedCliWelcome() {
    $("terminalOutput").innerHTML = "";
    const banner = document.createElement("div");
    banner.className = "term-entry";
    banner.innerHTML = `<pre class="term-result t-dim">Cisco IOS XE Software, Version 17.6.4 — University Core Lab Simulator\nCore Router: R1-Uni-Core  |  Allocation: 2001:DB8:ACAD::/48\n</pre>`;
    $("terminalOutput").appendChild(banner);
    // Pre-populate show ipv6 interface brief so the CLI tab looks informative on first click
    await runCliCommand("show ipv6 interface brief", true);
  }

  async function runCliCommand(command, silent = false) {
    const raw = (command || "").trim();
    if (!raw) return;
    if (!silent) {
      state.cliHistory.push(raw);
      state.cliHistoryIdx = -1;
    }

    let res;
    try {
      if (state.useBackend) {
        res = await apiPost("/api/cli", { command: raw, device: state.activeCliDevice });
      } else {
        res = StandaloneEngine.cli(state.topology, raw, state.activeCliDevice);
      }
    } catch (err) {
      res = { prompt: $("terminalPrompt").textContent, command: raw, output: `% ${err.message}`, ok: false, action: null };
    }

    if (res.topology) {
      state.topology = res.topology;
      updateNdpBadge();
    }

    if (res.action === "clear") {
      $("terminalOutput").innerHTML = "";
      return;
    }

    const out = $("terminalOutput");
    const entry = document.createElement("div");
    entry.className = "term-entry";
    entry.innerHTML = `
      <div class="term-cmd-line"><span class="term-cmd-prompt">${escHtml(res.prompt)}</span>${escHtml(res.command)}</div>
      <pre class="term-result ${res.ok ? "" : "err"}">${colorizeCli(res.output)}</pre>
    `;
    out.appendChild(entry);
    out.scrollTop = out.scrollHeight;

    if (res.action === "animate_ping" && res.ping) {
      state.lastResult = res.ping;
      state.lastTrace = res.ping.trace;
      $("replayBtn").disabled = false;
      renderPingSummary(res.ping);
      renderHopInspector(res.ping.trace);
      drawStaticActivePath(res.ping.trace);
    } else if (res.action === "animate_traceroute" && res.traceroute) {
      state.lastTrace = res.traceroute.trace;
      $("replayBtn").disabled = false;
      renderHopInspector(res.traceroute.trace);
      drawStaticActivePath(res.traceroute.trace);
    }
  }

  function colorizeCli(text) {
    let s = escHtml(text);
    // Highlight statuses, IPv6 prefixes, and IOS ping markers cleanly
    s = s.replace(/\[up\/up\]/g, `<span class="t-up">[up/up]</span>`);
    s = s.replace(/\b(2001:DB8:[0-9A-F:]+(?:\/\d+)?|FE80::[0-9A-F:]+|FF00::\/8)\b/g, `<span class="t-ip">$1</span>`);
    s = s.replace(/\b(REACH|STALE)\b/g, `<span class="t-warn">$1</span>`);
    s = s.replace(/(Success rate is 100 percent[^<\n]*)/g, `<span class="t-ok">$1</span>`);
    s = s.replace(/(Success rate is 0 percent[^<\n]*)/g, `<span class="t-err">$1</span>`);
    s = s.replace(/^(!!+)$/gm, `<span class="t-ok">$1</span>`);
    s = s.replace(/^(\.\.+)$/gm, `<span class="t-err">$1</span>`);
    return s;
  }

  // ---------------------------------------------------------------------------
  // Addressing Plan Table & Export Helpers
  // ---------------------------------------------------------------------------
  function renderAddressingPlan() {
    const plan = state.topology.addressing_plan;
    const subBody = $("subnetPlanBody");
    subBody.innerHTML = "";
    for (const s of plan) {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><span class="subnet-dot" style="background:${s.color}"></span><strong>${escHtml(s.name)}</strong><span class="sub-detail">${escHtml(s.department)}</span></td>
        <td class="mono"><strong>${escHtml(s.prefix)}</strong></td>
        <td class="mono">VLAN ${s.vlan_id}</td>
        <td class="mono">${escHtml(s.router_interface)} <span class="sub-detail">(${escHtml(s.router_interface_short)})</span></td>
        <td class="mono">${escHtml(s.gateway_global)}</td>
        <td class="mono">${escHtml(s.gateway_link_local)}</td>
        <td class="mono">${escHtml(s.switch_name)}</td>
        <td class="mono">${s.hosts.map((h) => `${escHtml(h.name)} (${escHtml(h.short_host_id)})`).join("<br>")}</td>
      `;
      subBody.appendChild(tr);
    }

    const devBody = $("devicePlanBody");
    devBody.innerHTML = "";
    const router = state.topology.devices["R1-Uni-Core"];
    for (const iface of router.interfaces) {
      const sub = state.topology.subnets.find((x) => x.router_interface === iface.name);
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="mono"><strong>R1-Uni-Core</strong></td>
        <td><span class="badge badge-pass">Router</span></td>
        <td><span class="subnet-dot" style="background:${sub.color}"></span>${escHtml(sub.name)}</td>
        <td class="mono">${escHtml(iface.short_name)}</td>
        <td class="mono"><strong>${escHtml(iface.ipv6_address)}/64</strong></td>
        <td class="mono">${escHtml(iface.link_local)}</td>
        <td class="mono">${escHtml(iface.mac)}</td>
        <td class="mono" style="color:var(--text-subtle)">N/A (Gateway)</td>
      `;
      devBody.appendChild(tr);
    }
    for (const s of plan) {
      for (const h of s.hosts) {
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td class="mono"><strong>${escHtml(h.name)}</strong></td>
          <td><span class="badge badge-req">Host PC</span></td>
          <td><span class="subnet-dot" style="background:${s.color}"></span>${escHtml(s.name)}</td>
          <td class="mono">Eth0 (${escHtml(s.switch_name)} ${escHtml(h.switch_port)})</td>
          <td class="mono"><strong>${escHtml(h.ipv6_address)}/64</strong></td>
          <td class="mono">${escHtml(h.link_local)}</td>
          <td class="mono">${escHtml(h.mac)}</td>
          <td class="mono">${escHtml(h.gateway_link_local)} <span class="sub-detail">${escHtml(h.gateway)}</span></td>
        `;
        devBody.appendChild(tr);
      }
    }
  }

  function copyAddressingMarkdown() {
    const lines = [
      "| Subnet | Prefix | Router Interface | Gateway (Global) | Link-Local | Hosts |",
      "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ];
    for (const s of state.topology.addressing_plan) {
      const hosts = s.hosts.map((h) => `${h.name} (\`${h.ipv6_address}\`)`).join(", ");
      lines.push(`| ${s.name} | \`${s.prefix}\` | \`${s.router_interface_short}\` | \`${s.gateway_global}\` | \`${s.gateway_link_local}\` | ${hosts} |`);
    }
    navigator.clipboard.writeText(lines.join("\n")).then(() => showToast("Copied Markdown addressing table!"));
  }

  function copyAddressingCsv() {
    const lines = ["Department,Prefix,RouterInterface,GatewayGlobal,GatewayLinkLocal,Switch,HostName,HostIPv6,HostLinkLocal,HostMAC"];
    for (const s of state.topology.addressing_plan) {
      for (const h of s.hosts) {
        lines.push(`${s.name},${s.prefix},${s.router_interface_short},${s.gateway_global},${s.gateway_link_local},${s.switch_name},${h.name},${h.ipv6_address},${h.link_local},${h.mac}`);
      }
    }
    navigator.clipboard.writeText(lines.join("\n")).then(() => showToast("Copied CSV addressing table!"));
  }

  // ---------------------------------------------------------------------------
  // Verification Matrix
  // ---------------------------------------------------------------------------
  async function runVerificationChecks(silent = false) {
    let checks;
    if (state.useBackend) {
      const res = await apiPost("/api/verify", {});
      checks = res.checks;
    } else {
      const pairs = [
        ["CS -> Admin", "CS-PC1", "Admin-PC1"],
        ["CS -> Library", "CS-PC1", "Lib-PC1"],
        ["Admin -> Library", "Admin-PC1", "Lib-PC1"],
        ["Library -> CS", "Lib-PC2", "CS-PC2"],
        ["Intra-CS", "CS-PC1", "CS-PC2"],
        ["Intra-Admin", "Admin-PC1", "Admin-PC2"],
        ["Intra-Library", "Lib-PC1", "Lib-PC2"],
      ];
      checks = pairs.map(([label, src, dst]) => {
        const r = StandaloneEngine.ping(state.topology, src, dst, 4);
        return {
          label, source: src, destination: dst, source_ip: r.source_ip, destination_ip: r.destination_ip,
          cross_subnet: r.is_cross_subnet, sent: r.count, received: r.received,
          loss_percent: r.loss_percent, avg_rtt_ms: r.avg_rtt_ms, reply_hop_limit: r.reply_hop_limit,
          passed: r.received === r.count && r.loss_percent === 0,
        };
      });
    }

    const passed = checks.filter((c) => c.passed).length;
    const cross = checks.filter((c) => c.cross_subnet);
    const maxCrossLoss = cross.length ? Math.max(...cross.map((c) => c.loss_percent)) : 0;
    const avgCrossRtt = cross.length ? cross.reduce((a, b) => a + b.avg_rtt_ms, 0) / cross.length : 0;

    $("vsStatus").textContent = passed === checks.length ? "ALL PASS" : "CHECK FAILED";
    $("vsStatus").className = `vs-val ${passed === checks.length ? "ok" : ""}`;
    $("vsPassed").textContent = `${passed} / ${checks.length}`;
    $("vsPassed").className = `vs-val ${passed === checks.length ? "ok" : ""}`;
    $("vsLoss").textContent = `${maxCrossLoss.toFixed(0)}%`;
    $("vsLoss").className = `vs-val ${maxCrossLoss === 0 ? "ok" : ""}`;
    $("vsRtt").textContent = `${avgCrossRtt.toFixed(2)} ms`;

    const tbody = $("verifyBody");
    tbody.innerHTML = "";
    for (const c of checks) {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${escHtml(c.label)}</strong></td>
        <td class="mono">${escHtml(c.source)} → ${escHtml(c.destination)}</td>
        <td class="mono">${escHtml(c.source_ip)}</td>
        <td class="mono">${escHtml(c.destination_ip)}</td>
        <td><span class="badge ${c.cross_subnet ? "badge-route" : "badge-l2"}">${c.cross_subnet ? "L3 Routed" : "L2 Switched"}</span></td>
        <td class="mono">${c.received}/${c.sent} (${c.loss_percent.toFixed(0)}% loss)</td>
        <td class="mono">${c.reply_hop_limit}</td>
        <td class="mono">${c.avg_rtt_ms.toFixed(2)} ms</td>
        <td><span class="badge ${c.passed ? "badge-pass" : "badge-err"}">${c.passed ? "PASS" : "FAIL"}</span></td>
        <td><button class="btn btn-tiny btn-secondary" data-src="${escHtml(c.source)}" data-dst="${escHtml(c.destination)}">Animate</button></td>
      `;
      tr.querySelector("button").addEventListener("click", (e) => {
        const s = e.currentTarget.dataset.src;
        const d = e.currentTarget.dataset.dst;
        $("srcSelect").value = s;
        $("dstSelect").value = d;
        $("customIpWrap").hidden = true;
        updateEndpointHints();
        switchTab("overview");
        executePing(s, d, 4, true);
      });
      tbody.appendChild(tr);
    }

    if (!silent) {
      showToast(`Verification complete: ${passed}/${checks.length} passed with ${maxCrossLoss.toFixed(0)}% cross-subnet loss!`);
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
