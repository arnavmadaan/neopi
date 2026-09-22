<div align="center">

# 🎒 DEPOT

### *The internet, in a backpack.*

**A Raspberry Pi in your bag becomes the Wi-Fi network, the web server,
the database and the router — so a group of phones can chat in real time
with *zero* internet, *zero* cell coverage, and *zero* trace.**

![status](https://img.shields.io/badge/status-live%20on%20Raspberry%20Pi%201-brightgreen)
![no internet required](https://img.shields.io/badge/internet-required%3F%20no.-black)
![Python](https://img.shields.io/badge/python-3-3670A0?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/flask-SSE%20realtime-000000?logo=flask)
![SQLite](https://img.shields.io/badge/SQLite-chat%20history-003B57?logo=sqlite&logoColor=white)
![license](https://img.shields.io/badge/license-MIT-blue)

</div>

---

## ⚡ The pitch

No internet. No Wi-Fi router. No mobile data. Maybe a disaster, maybe a
dead zone, maybe just a road trip through nowhere.

DEPOT turns a $10 Raspberry Pi 1 into an **autonomous micro-network**:

1. The Pi **broadcasts its own Wi-Fi** hotspot — `depot`
2. Any phone joins it, opens a browser to one address — no app install
3. Everyone chats in **real time** — messages appear instantly on every screen
4. History is **saved forever** in an on-board database — survives reboots

```
        📵     Z O N E   O F   N O   I N T E R N E T     📵

   [ Phone A ]  ──────┐                 ┌──────  [ Phone B ]
                      │   Wi-Fi: depot  │
                      ▼                 ▼
              ┌────────────────────────────────┐
              │        🎒  R A S P B E R R Y   │
              │            P I  ( "netpie" )   │
              │  ┌──────────────────────────┐  │
              │  │ hostapd → the Wi-Fi tower│  │
              │  │ dnsmasq → hands out IPs  │  │
              │  │ Flask   → serves the UI  │  │
              │  │ SQLite  → remembers it all│ │
              │  └──────────────────────────┘  │
              └────────────────────────────────┘
```

Everything boots itself. Plug the Pi into a battery bank, close the lid,
walk away. The network comes up **every time, with nothing connected to it**.

---

## 🧩 How the magic happens

| Layer | Component | What it does |
|---|---|---|
| 📡 Radio | `hostapd` | Flips the Pi's Wi-Fi chip into "I *am* the network" mode. SSID `depot`, 2.4 GHz — compatible with literally every phone |
| 🎟️ DHCP | `dnsmasq` | Auto-assigns addresses to every phone that joins (`10.42.0.50–100`) |
| 🌐 Web | Flask (Python) | Serves the chat page at `http://10.42.0.1` — port 80 as a non-root user via `CAP_NET_BIND_SERVICE` |
| 📨 Realtime | Server-Sent Events | One permanently-open connection per phone; every message broadcast to all clients the instant it's sent |
| 💾 Storage | SQLite | Single-file chat log on the SD card. Zero-config, zero-server, crash-safe |
| 🔁 Resilience | systemd | Three services (`hostapd-depot`, `dnsmasq-depot`, `depot`) that auto-start, auto-restart, and keep the Pi's IP hardcoded so **the network self-constructs at boot with no cable, no laptop, no internet** |

### Why SSE and not WebSockets?

> We tried WebSockets first (`flask-sock`). On Pi 1 hardware it **silently
> failed** to fan out messages to multiple clients — proven with an automated
> 2-client test. SSE + threaded Flask is rock-solid on the Pi. Classic
> embedded-debugging lesson: benchmark on the actual hardware.

### Chat that refuses to forget

The browser tags every message with an ID and stores the last one seen in
`localStorage`. Reconnect? Reboot? Power cut? The server replays *only the
messages you're missing, exactly once* — no duplicates, no gaps.

---

## 🛠️ Deploy in one line

Code lives on the laptop, deploys over SSH to the Pi:

```bash
bash deploy.sh          # push server + UI, restart service
bash deploy.sh html     # push UI only
bash deploy.sh clear    # wipe chat history
bash deploy.sh logs     # tail server logs
```

```mermaid
flowchart LR
    L[💻 Laptop] -- scp over SSH --> P[🥧 netpie<br/>192.168.137.x]
    subgraph P[🥧 netpie]
        H[hostapd] --> D[dnsmasq] --> F[Flask :80] --> S[(SQLite)]
    end
    P1[📱] & P2[📱] & P3[📱] -- join 'depot' --> H
    F -- SSE push --> P1 & P2 & P3
```

---

## 🔑 The addresses

| Situation | Open this |
|---|---|
| 📱 Phone connected to the **`depot`** Wi-Fi | **`http://10.42.0.1`** ← this is the one in the field |
| 💻 Laptop during development (Pi cabled via ICS) | `http://192.168.137.142` |

Wi-Fi: **`depot`** / password: **`depot321`**

---

## 🥧 Why the Pi 1 makes this cool

It's a **14-year-old, single-core, 512 MB board** — and it's running a
real-time multi-client broadcast server, DHCP, DNS and a wireless access
point simultaneously. Every design decision (SSE over WebSockets, threaded
queues over async, SQLite over a DB server) was made *because* the hardware
is underpowered. That constraint is the whole point.

## 📄 In this repo

```
neopi/
├── server.py             # Flask chat server (SSE + SQLite)
├── index.html            # Chat web UI
├── hostapd.conf          # Wi-Fi AP config (SSID: depot)
├── dnsmasq-depot.conf    # DHCP server config
├── systemd/              # 3 auto-boot service definitions
├── deploy.sh             # One-command deploy helper
├── depot-guide.html      # Illustrated walkthrough
├── DEPOT Project Guide.pdf
└── neopi_proj_IP_issues.md   # Full network-debugging saga (APIPA, ICS, mDNS…)
```

<div align="center">

**No network. No problem.**

⭐ *Built for places the internet can't reach.*

</div>
