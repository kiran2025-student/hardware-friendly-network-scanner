#!/usr/bin/env python3
"""
Wi-Fi Device Scanner for hardware engineers and students
Run:   python wifi_scanner.py                      -> http://localhost:8000
       python wifi_scanner.py --lan --password XXXX  -> http://coe-monitor.local:8000
Options: --lan (open to your network)  --name coe-monitor  --port 8000  --password XXXX
Optional: pip install zeroconf  (lets other PCs/phones open  http://<name>.local )

Features
  * Scans your local /24 network (ping sweep + ARP table)
  * Name/tag devices by MAC address (saved in device_labels.json)
  * "Hardware only" filter (ESP32, ESP8266, Raspberry Pi, Arduino ...)
  * One-click copy of a ready SSH command
  * Signal strength: true RSSI (Linux hotspot/AP mode), otherwise
    link quality from ping latency + packet loss
Standard library only. Scan only networks you own or have permission to scan.
"""
import argparse, base64, hmac, json, os, platform, re, socket, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASSWORD = None  # set with --password
OS = platform.system().lower()
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "device_labels.json")
db_lock = threading.Lock()
scan_lock = threading.Lock()

# ---------- vendor knowledge (starter list; use the HW checkbox for gaps) ----------
ESP = "Espressif (ESP32/ESP8266)"
RPI = "Raspberry Pi"
OUI = {
    "B8:27:EB": RPI, "DC:A6:32": RPI, "E4:5F:01": RPI, "28:CD:C1": RPI,
    "D8:3A:DD": RPI, "2C:CF:67": RPI,
    "24:6F:28": ESP, "30:AE:A4": ESP, "A4:CF:12": ESP, "84:0D:8E": ESP,
    "5C:CF:7F": ESP, "18:FE:34": ESP, "24:0A:C4": ESP, "24:62:AB": ESP,
    "7C:9E:BD": ESP, "8C:AA:B5": ESP, "94:B9:7E": ESP, "EC:FA:BC": ESP,
    "CC:50:E3": ESP, "BC:DD:C2": ESP, "68:C6:3A": ESP, "3C:71:BF": ESP,
    "40:F5:20": ESP, "9C:9C:1F": ESP, "B4:E6:2D": ESP, "10:52:1C": ESP,
    "08:3A:F2": ESP, "34:94:54": ESP, "48:3F:DA": ESP, "4C:11:AE": ESP,
    "A0:20:A6": ESP, "60:01:94": ESP, "A8:61:0A": "Arduino",
    "00:1A:11": "Google", "F4:F5:D8": "Google", "3C:5A:B4": "Google",
    "00:50:56": "VMware", "08:00:27": "VirtualBox", "00:17:88": "Philips Hue",
    "B0:BE:76": "TP-Link", "50:C7:BF": "TP-Link", "F4:F2:6D": "TP-Link",
    "C0:06:C3": "TP-Link", "A4:2B:B0": "TP-Link", "D8:0D:17": "TP-Link",
}
HW_VENDORS = ("Espressif", "Raspberry", "Arduino")
HW_NAME_RE = re.compile(r"esp|arduino|raspberry|rpi|pico|jetson|nodemcu|wemos|stm32|teensy", re.I)


def vendor(mac):
    if mac == "—":
        return "This computer"
    if int(mac[1], 16) in (2, 6, 10, 14):  # locally-administered bit
        return "Private / randomized MAC (often a phone)"
    return OUI.get(mac[:8], "Unknown")


# ---------- small helpers ----------
def sh(cmd, t=8):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=t).stdout
    except Exception:
        return ""


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def load_db():
    with db_lock:
        try:
            with open(DB_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}


def update_db(mac, label=None, hw=None):
    with db_lock:
        try:
            with open(DB_FILE, encoding="utf-8") as f:
                db = json.load(f)
        except Exception:
            db = {}
        entry = db.get(mac, {})
        if label is not None:
            entry["label"] = label[:60]
        if hw is not None:
            entry["hw"] = bool(hw)
        db[mac] = entry
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2)


# ---------- discovery ----------
def ping_once(ip):
    if OS == "windows":
        cmd = ["ping", "-n", "1", "-w", "700", ip]
    elif OS == "darwin":
        cmd = ["ping", "-c", "1", "-W", "700", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip]
    sh(cmd, 3)


def norm_mac(m):
    return ":".join(p.zfill(2) for p in re.split(r"[:-]", m)).upper()


def read_arp():
    out = sh(["arp", "-a"], 10)
    found = {}
    for line in out.splitlines():
        ip = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
        mac = re.search(r"\b([0-9a-fA-F]{1,2}(?:[:-][0-9a-fA-F]{1,2}){5})\b", line)
        if not (ip and mac):
            continue
        ip, mac = ip.group(1), norm_mac(mac.group(1))
        if mac == "FF:FF:FF:FF:FF:FF" or int(ip.split(".")[0]) >= 224 or ip.endswith(".255"):
            continue
        found[ip] = mac
    return found


def hostname(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return ""


# ---------- signal strength ----------
def dbm_bars(dbm):
    return 4 if dbm >= -55 else 3 if dbm >= -65 else 2 if dbm >= -75 else 1


def linux_ifaces():
    return re.findall(r"Interface\s+(\S+)", sh(["iw", "dev"]))


def wifi_info():
    """Signal of THIS computer's own connection to the router."""
    info = {"ssid": "", "rssi": None}
    if OS == "windows":
        out = sh(["netsh", "wlan", "show", "interfaces"])
        m = re.search(r"^\s*Signal\s*:\s*(\d+)%", out, re.M)
        if m:
            info["rssi"] = int(int(m.group(1)) / 2 - 100)  # standard % -> dBm estimate
        s = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
        info["ssid"] = s.group(1).strip() if s else ""
    elif OS == "darwin":
        ap = "/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport"
        out = sh([ap, "-I"])
        m = re.search(r"agrCtlRSSI:\s*(-\d+)", out)
        s = re.search(r"\bSSID:\s*(.+)", out)
        info["rssi"] = int(m.group(1)) if m else None
        info["ssid"] = s.group(1).strip() if s else ""
    else:
        for i in linux_ifaces():
            out = sh(["iw", "dev", i, "link"])
            m = re.search(r"signal:\s*(-\d+)", out)
            if m:
                info["rssi"] = int(m.group(1))
                s = re.search(r"SSID:\s*(.+)", out)
                info["ssid"] = s.group(1).strip() if s else ""
                break
        if info["rssi"] is None:
            for line in sh(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL", "dev", "wifi"]).splitlines():
                if line.startswith("*:"):
                    parts = line.split(":")
                    try:
                        info["rssi"] = int(int(parts[-1]) / 2 - 100)
                        info["ssid"] = parts[1]
                    except ValueError:
                        pass
                    break
    return info


def station_rssi():
    """True per-device RSSI. Works only on Linux when this PC is the AP/hotspot."""
    res = {}
    if OS != "linux":
        return res
    for i in linux_ifaces():
        cur = None
        for line in sh(["iw", "dev", i, "station", "dump"]).splitlines():
            m = re.match(r"Station\s+([0-9a-f:]{17})", line, re.I)
            if m:
                cur = m.group(1).upper()
                continue
            m = re.search(r"signal:\s+(-\d+)", line)
            if m and cur and cur not in res:
                res[cur] = int(m.group(1))
    return res


def link_quality(ip):
    """Ping 3x -> (avg_ms, loss_pct, bars 0-4)."""
    if OS == "windows":
        cmd = ["ping", "-n", "3", "-w", "700", ip]
    elif OS == "darwin":
        cmd = ["ping", "-c", "3", "-i", "0.3", "-W", "700", ip]
    else:
        cmd = ["ping", "-c", "3", "-i", "0.3", "-W", "1", ip]
    out = sh(cmd, 8)
    loss = re.search(r"(\d+(?:\.\d+)?)%\s*(?:packet\s*)?loss", out, re.I)
    loss = float(loss.group(1)) if loss else 100.0
    avg = re.search(r"Average = (\d+)ms", out) or re.search(r"=\s*[\d.]+/([\d.]+)/", out)
    avg = float(avg.group(1)) if avg else None
    if avg is None or loss >= 100:
        return None, 100.0, 0
    if loss >= 50:
        bars = 1
    elif loss == 0 and avg < 20:
        bars = 4
    elif loss <= 34 and avg < 60:
        bars = 3
    elif avg < 150:
        bars = 2
    else:
        bars = 1
    return round(avg, 1), loss, bars


# ---------- main scan ----------
def scan():
    me = local_ip()
    base = ".".join(me.split(".")[:3])
    with ThreadPoolExecutor(max_workers=64) as ex:
        list(ex.map(ping_once, [f"{base}.{i}" for i in range(1, 255)]))
    arp = {ip: m for ip, m in read_arp().items() if ip.startswith(base + ".")}
    if me not in arp:
        arp[me] = "—"
    ips = list(arp)

    with ThreadPoolExecutor(max_workers=32) as ex:
        names = dict(zip(ips, ex.map(hostname, ips)))
        quality = dict(zip(ips, ex.map(link_quality, [i for i in ips])))

    db = load_db()
    ap = station_rssi()
    devices = []
    for ip in ips:
        mac = arp[ip]
        is_me = ip == me
        name = names.get(ip) or (socket.gethostname() if is_me else "")
        v = vendor(mac)
        entry = db.get(mac, {})
        auto_hw = (not is_me) and (any(k in v for k in HW_VENDORS) or bool(HW_NAME_RE.search(name)))
        ms, loss, qbars = quality[ip]
        rssi = ap.get(mac)
        devices.append({
            "ip": ip, "mac": mac, "hostname": name, "vendor": v,
            "label": entry.get("label", ""),
            "is_hw": entry.get("hw", auto_hw),
            "is_me": is_me, "is_gateway": ip.endswith(".1"),
            "rssi": rssi, "ms": ms, "loss": loss,
            "bars": dbm_bars(rssi) if rssi is not None else (0 if is_me else qbars),
            "sig_src": "rssi" if rssi is not None else ("none" if is_me else "ping"),
        })
    devices.sort(key=lambda d: tuple(int(x) for x in d["ip"].split(".")))
    return {"subnet": f"{base}.0/24", "my_ip": me, "wifi": wifi_info(), "devices": devices}


# ---------- web page ----------
from webpage import PAGE


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        if not PASSWORD:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                pw = base64.b64decode(h[6:]).decode().split(":", 1)[1]
                if hmac.compare_digest(pw, PASSWORD):
                    return True
            except Exception:
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Wi-Fi Scanner"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def do_GET(self):
        if not self._authorized():
            return
        if self.path == "/api/scan":
            with scan_lock:
                body = json.dumps(scan()).encode()
            self._send(200, body, "application/json")
        elif self.path in ("/", "/index.html"):
            self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        else:
            self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        if not self._authorized():
            return
        if self.path != "/api/label":
            return self._send(404, b"Not found", "text/plain")
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n))
            mac = str(req.get("mac", "")).upper()
            if not re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", mac):
                raise ValueError("bad mac")
            label = req.get("label")
            hw = req.get("hw")
            update_db(mac, label if isinstance(label, str) else None,
                      hw if isinstance(hw, bool) else None)
            self._send(200, b'{"ok":true}', "application/json")
        except Exception:
            self._send(400, b'{"ok":false}', "application/json")


def register_mdns(name, port, ip):
    """Announce http://<name>.local on the LAN (needs: pip install zeroconf)."""
    try:
        from zeroconf import Zeroconf, ServiceInfo
    except ImportError:
        print(f"  Tip: pip install zeroconf  -> enables http://{name}.local for other devices")
        return None
    info = ServiceInfo("_http._tcp.local.", f"{name}._http._tcp.local.",
                       addresses=[socket.inet_aton(ip)], port=port, server=f"{name}.local.")
    zc = Zeroconf()
    zc.register_service(info)
    return zc


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Wi-Fi Device Scanner")
    ap.add_argument("--lan", action="store_true", help="open to other devices on your network")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--name", default="coe-monitor", help="custom name -> http://NAME.local")
    ap.add_argument("--password", default=None, help="require a password (any username)")
    a = ap.parse_args()
    PASSWORD = a.password
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    try:
        server = ThreadingHTTPServer((host, a.port), Handler)
    except OSError as e:
        raise SystemExit(f"Could not start on port {a.port}: {e}\nTry --port 8080 (ports below 1024 need admin/sudo).")
    suffix = "" if a.port == 80 else f":{a.port}"
    print("Wi-Fi Device Scanner running  (Ctrl+C to stop)")
    print(f"  This PC:   http://localhost{suffix}")
    zc = None
    if a.lan:
        ip = local_ip()
        print(f"  Network:   http://{ip}{suffix}")
        zc = register_mdns(a.name, a.port, ip)
        if zc:
            print(f"  Custom:    http://{a.name}.local{suffix}")
        if not PASSWORD:
            print("  WARNING: no --password set; anyone on this network can open the page.")
    try:
        server.serve_forever()
    finally:
        if zc:
            zc.unregister_all_services()
            zc.close()
