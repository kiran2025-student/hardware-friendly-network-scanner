# Hardware-Friendly Network Scanner

A lightweight Python web application for discovering and identifying devices on a local Wi-Fi/LAN network. It is designed for students, embedded developers, and hardware engineers working with Raspberry Pi boards, ESP32/ESP8266 modules, Arduino boards, and other network-connected devices.

The scanner combines an IPv4 `/24` ping sweep with the operating system's ARP table, then enriches discovered devices with hostname lookups, vendor hints, and ping-based link-quality estimates. A browser dashboard makes the results easier to inspect, filter, label, and use during embedded-system development and debugging.

![Hardware-Friendly Network Scanner](assets/network-scanner-banner.jpg)

> **Authorized use only:** Scan only networks you own or have explicit permission to assess. The scanner sends ICMP echo requests to addresses on the local subnet.

## Project overview

| Item | Details |
|---|---|
| Language | Python 3.8+ |
| Interface | Local web dashboard (HTML, CSS, JavaScript) |
| Backend | Python standard library |
| Default URL | `http://localhost:8000` |
| Discovery scope | Scanner host's local IPv4 `/24` subnet |
| Optional dependency | `zeroconf` for mDNS service advertisement |

## Features

- **Local network discovery:** Concurrent ping sweep across the local `/24` subnet, followed by ARP-table parsing.
- **Device details:** Displays IP address, MAC address, reverse-resolved hostname, and best-effort vendor/type hints.
- **Embedded hardware hints:** Includes MAC-prefix hints for selected Raspberry Pi, Espressif (ESP32/ESP8266), and Arduino devices.
- **Hardware-only filter:** Filters the dashboard to devices identified or manually marked as hardware.
- **Custom device labels:** Saves readable names and hardware flags by MAC address in `device_labels.json`.
- **Link-quality estimate:** Uses ping latency and packet loss when per-client RSSI is unavailable.
- **RSSI in a supported setup:** On Linux, true station RSSI can be read when the scanner computer is acting as the Wi-Fi access point/hotspot and the driver exposes station information.
- **Quick actions:** Copy a device IP address or a ready-to-use SSH command.
- **Automatic refresh:** Optionally repeats the scan every 30 seconds.
- **LAN dashboard access:** Optionally allows other devices on the same network to open the dashboard, with optional HTTP Basic password protection.
- **Optional mDNS name:** With `zeroconf` installed, advertises a friendly `.local` hostname.

## How it works

1. **Determine the local address:** Identify the IPv4 address of the computer running the scanner.
2. **Build the scan range:** Use the first three octets to form a local `/24` range (for example, `192.168.1.0/24`).
3. **Ping sweep:** Send one ping request to each host address from `.1` through `.254`, using a thread pool for concurrent probes.
4. **Read the ARP table:** Parse the operating system's `arp -a` output and retain entries belonging to the detected subnet. Add the scanner computer itself if it is missing from the ARP results.
5. **Enrich device records:** Attempt reverse DNS hostname lookup, map known MAC prefixes to vendor hints, and measure ping latency and packet loss.
6. **Present results:** Display the discovered devices in the browser dashboard, with filtering, labeling, hardware marking, and copy actions.

```text
Local computer
     |
     v
Determine local IPv4 address
     |
     v
Build local /24 scan range
     |
     v
Concurrent ICMP ping sweep
     |
     v
Read and filter ARP table
     |
     v
Hostname + vendor + link-quality enrichment
     |
     v
Browser dashboard and device management
```

## Device information

| Field | Meaning |
|---|---|
| IP address | IPv4 address observed on the local subnet |
| MAC address | Hardware address obtained from the ARP table, where available |
| Hostname | Reverse DNS result, when available |
| Vendor / type | Best-effort guess based on a built-in MAC-prefix list |
| Device label | User-defined name saved against the MAC address |
| Hardware flag | Suggested from vendor/hostname hints or set manually |
| Signal / link quality | True station RSSI in the supported Linux AP setup; otherwise a ping-based estimate |
| SSH action | Copies an SSH command using the configured username and device IP |

## Requirements

- Python 3.8 or later.
- A computer connected to the local network to be inspected.
- The system `ping` and `arp` commands.
- A modern web browser.

The core application uses Python's standard library; no third-party Python packages are required for local use.

Optional mDNS support:

```bash
python -m pip install zeroconf
```

## Installation and local use

```bash
git clone https://github.com/kiran2025-student/hardware-friendly-network-scanner.git
cd hardware-friendly-network-scanner
python main.py
```

Open `http://localhost:8000` in a browser. The first scan may take several seconds because the application probes the subnet and performs additional lookups.

## Run the dashboard on your LAN

```bash
python main.py --lan --port 8000 --name wifi-scanner --password choose-a-strong-password
```

Open the network URL printed by the application on an authorized device. If `zeroconf` is installed and mDNS is supported, the application also attempts to advertise `http://wifi-scanner.local:8000`. Use the printed IP address if the `.local` name does not resolve.

Set a password when enabling LAN access. Without a password, anyone who can reach the dashboard may view scan results and change saved labels.

| Option | Purpose |
|---|---|
| `--lan` | Listen on the network interface instead of localhost only |
| `--port PORT` | Select the HTTP server port (default: `8000`) |
| `--name NAME` | Set the optional mDNS service name |
| `--password PASSWORD` | Require HTTP Basic authentication |

## Project structure

```text
hardware-friendly-network-scanner/
├── main.py             # HTTP server, subnet discovery, ARP parsing and enrichment
├── webpage.py          # Dashboard HTML, CSS and browser-side JavaScript
├── device_labels.json  # Saved device labels and hardware flags
├── assets/
│   └── network-scanner-banner.jpg
└── README.md
```

## Technical implementation

- **Concurrency:** `ThreadPoolExecutor` runs ping probes concurrently and performs hostname and link-quality lookups across discovered devices.
- **ARP parsing:** The scanner parses the operating system's `arp -a` output to associate IP addresses with MAC addresses.
- **Vendor identification:** A built-in OUI-prefix dictionary provides best-effort vendor hints for selected devices; it is not a complete IEEE OUI database.
- **Hardware classification:** Known vendor hints and hostname patterns suggest likely embedded boards. Users can override the hardware flag in the dashboard.
- **Persistence:** Device labels and hardware flags are stored locally in JSON, keyed by MAC address.
- **Web API:** `GET /api/scan` returns scan results as JSON; `POST /api/label` updates a device label or hardware flag. The root route serves the dashboard.
- **Authentication:** When a password is supplied, the server checks HTTP Basic authentication for dashboard and API requests.

## Limitations and interpretation

- **Subnet assumption:** The current implementation assumes a local IPv4 `/24` network by taking the first three octets of the detected IP address. It does not calculate arbitrary subnet masks or scan multiple VLANs/subnets.
- **ARP visibility:** The ARP table contains devices the host has learned about. A device may not appear if it does not respond, is isolated, or is not represented in the current ARP cache.
- **Vendor guesses are not guaranteed identities:** MAC-prefix matching is limited to the built-in list. Unknown or randomized/private MAC addresses may not identify the manufacturer.
- **Hardware detection is heuristic:** A vendor or hostname match is only a hint; confirm the physical device when exact identification matters.
- **Ping is not Wi-Fi signal strength:** Outside the supported Linux access-point mode, displayed quality is estimated from ping latency and packet loss. It is not a measurement of each device's Wi-Fi RSSI.
- **Cloud hosting:** Hosting the application remotely scans the server's local network, not the Wi-Fi network of the browser viewing the page.
- **Platform dependencies:** Ping flags and ARP output differ between operating systems; results depend on host OS tools and permissions.

## Potential applications

- Finding Raspberry Pi boards and microcontroller development boards on a shared lab network.
- Locating devices during IoT prototyping and embedded-system debugging.
- Maintaining a simple local inventory of network-connected hardware.
- Copying device IP addresses and SSH commands while connecting to development boards.
- Checking which devices are visible from a development computer.

## Security and privacy

- Scan only networks where you have authorization.
- Use `--password` whenever LAN mode is enabled.
- Do not expose the dashboard to untrusted networks or the public internet.
- Treat scan results as network inventory information and share them only with authorized people.
- Saved labels are stored in `device_labels.json`; review this file before sharing or committing it if labels reveal private device information.

## Possible future improvements

Configurable CIDR scanning, broader vendor lookup, CSV/JSON export, scan history and comparison, improved device fingerprinting, and additional platform-specific discovery methods.

## License

No license is currently specified in this repository. Add a license file before distributing or reusing the project under explicit open-source terms.
