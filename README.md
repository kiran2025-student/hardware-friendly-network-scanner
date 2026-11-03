# Wi-Fi Network Scanner

A small Python web app for scanning devices on a local IPv4 `/24` network. It shows IP and MAC addresses, hostnames, vendor guesses, ping-based link quality, and lets you save device labels and mark hardware boards.

> Use this scanner only on networks you own or have permission to scan. Its ping sweep sends requests to addresses on the local subnet.

## Files

- `main.py` — Python server and network scanner
- `webpage.py` — HTML, CSS, and browser-side JavaScript for the interface
- `url_config.py` — optional settings file for port, LAN access, service name, and password

Keep these files in the same folder. If `url_config.py` is not present, the server uses its built-in defaults.

## Requirements

- Python 3.8 or later
- No third-party packages are required for local use
- Optional: install `zeroconf` to advertise a `.local` name on your LAN:

```bash
python -m pip install zeroconf
```

## Run locally

```bash
python main.py
```

Open [http://localhost:8000](http://localhost:8000).

## Customize the address

Edit `url_config.py` in the same folder. For example:

```python
LAN_MODE = True
PORT = 8000
SERVICE_NAME = "wifi-scanner"
PASSWORD = "choose-a-password"
```

With LAN mode enabled, the app listens on the network interface and prints its network IP when it starts. If `zeroconf` is installed, it also advertises `http://wifi-scanner.local:8000`. The `.local` address depends on mDNS support on your network. Use the printed IP address if it does not resolve.

You can also set options on the command line:

```bash
python main.py --lan --port 8000 --name wifi-scanner --password choose-a-password
```

A password is recommended when allowing access from other devices. Anyone who can reach the server can otherwise view scan results and change saved labels.

## Data and limitations

- Saved device labels are written to `device_labels.json` beside `main.py`.
- A scan covers the server computer's local `/24` subnet. Hosting the app on a cloud server scans the cloud server's network, not your home or school Wi-Fi.
- Signal for other devices is estimated using ping latency and packet loss. True per-device RSSI is available only on Linux when the computer is acting as the Wi-Fi access point.
