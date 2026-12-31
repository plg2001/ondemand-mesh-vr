"""Helpers to test the Unity app on a Meta Quest connected to this PC with a USB cable (adb).

Windows: EdgeControl.exe in the repository root runs all of these from one window (pages Server and Visore). Any system
(Windows, Linux, macOS), from the repository root:
    python tools/quest/quest.py check          # headset connected and authorised? Android recent enough? app installed?
    python tools/quest/quest.py install        # install Builds/OnDemandMeshVR.apk (--run also starts it)
    python tools/quest/quest.py start          # open the app (--restart: close it first)
    python tools/quest/quest.py usb --serve    # the app reaches the edge server through the cable; start the server
    python tools/quest/quest.py wifi --serve   # the app reaches the edge server over Wi-Fi; start it on the LAN
    python tools/quest/quest.py logs           # live Unity logs of the app (Ctrl+C to stop)
    python tools/quest/quest.py pull           # copy the CSV timings from the headset to benchmarks/results/quest/
    python tools/quest/quest.py session usb    # one measured session (usb | wifi): server, fps, results, summary
    python tools/quest/quest.py ondevice push  # a model on the headset itself (no server): package + settings
                                               #   (--model meshpad, the default, meshanything or fastmesh)
    python tools/quest/quest.py session device # measured session of the model running on the headset (copies it too)
    python tools/quest/quest.py ondevice status  # what is on the headset (ondevice clear: remove the model files)

USB mode uses "adb reverse": on the headset, 127.0.0.1:8000 is forwarded to this PC's port 8000, so the app's default
address works unchanged, with no Wi-Fi and no firewall rule. It tests the pipeline, not the Wi-Fi.
Wi-Fi mode writes this PC's LAN address into edge_server.txt in the app's data folder on the headset; the app reads it
at start (EdgeClient.ResolveUrl), so switching between the two modes needs no rebuild.

`session usb|wifi` does a whole measured session: sets the link, starts the edge server with its own log, restarts the
app, records the headset's frame rate (VrApi lines in logcat, one per second) while you look around, and when you
press Enter copies everything to benchmarks/results/quest/<timestamp>_<link>/ and writes summary.md
(benchmarks/quest_report.py). In wifi mode the cable stays plugged in, but only for the fps log: the USB tunnel is
removed, so the app's requests really travel over the Wi-Fi (the server log records the address they came from).
`--edge-ssh user@host:path` (before the command) runs the server of usb|wifi --serve and session usb|wifi on another PC
reached with SSH (edge.remote): the headset still asks this PC.
`session wifi --server http://<ip>:8000` uses an edge server already running on another PC (e.g. the lab's GPU
machine, started there with --host 0.0.0.0): it is not started here, and at the end its log rows and saved meshes
of this session are fetched over HTTP (GET /requests, /meshes). The clocks of headset, this PC and that server are
all measured, so the summary lines them up even if the three differ or sit in different time zones.

`ondevice push` copies a model packaged by models/export_ondevice.py (checkpoints/ondevice/<model>/: ~1.9 GB for
MeshPad, ~1.5 GB for MeshInPainting, ~1 GB for MeshAnything V2, ~1.7 GB for FastMesh; only the files that changed) to <app data>/ondevice/<model>/
and writes ondevice.json with how to run it (model, backend, precision, encoder, speculator, limits): at its next start
the app generates the meshes by itself with Unity Sentis, without any server (MeshPad and MeshInPainting from the objects'
sketches, MeshAnything V2 and FastMesh from their points). A package exported with random weights (export_ondevice.py --random-weights) is never copied. `session device` does the same with its own options (what is already there is not copied
again), restarts the app and measures the run: fps, the app's CSVs (ondevice_timings.csv, ondevice_load.csv) and the
OBJ meshes it generated, whose accuracy the summary computes here on the PC. Nothing has to be switched back by hand:
every command that points the app at a server (usb, wifi, session usb|wifi) removes ondevice.json (the model files
stay) and restarts the app if it was running that way; `ondevice off` does only that.

adb: from PATH, ANDROID_SDK_ROOT / ANDROID_HOME, the usual Android SDK folder, Meta Quest Developer Hub or the one in
Unity's Android Build Support, on Windows, Linux and macOS (Linux: `sudo apt install adb` is enough).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import http.client
import ipaddress
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from edge.netinfo import lan_ipv4_addresses  # noqa: E402
from edge.remote import Copier  # noqa: E402
from benchmarks.quest_report import FPS_FIELDS, object_quality, parse_vrapi_line, write_report  # noqa: E402

PROJECT_SETTINGS = ROOT / "unity" / "OnDemandMeshVR" / "ProjectSettings" / "ProjectSettings.asset"
ACTIVITY = "com.unity3d.player.UnityPlayerGameActivity"  # what opens the app: androidApplicationEntry 2 in that file
OVERRIDE_FILE = "edge_server.txt"  # must match EdgeClient.ServerOverrideFile
ONDEVICE_FILE = "ondevice.json"  # must match OnDevice.OnDeviceSettings.FileName: present = the app generates by itself
ONDEVICE_DIR = "ondevice"  # packages on the headset: <files>/ondevice/<model>/ (models/export_ondevice.py)
ONDEVICE_MESHES = "ondevice_meshes"  # meshes the app generated (OBJ), for the accuracy on the PC
ONDEVICE_MODELS = {"meshpad": "MeshPad", "meshanything": "MeshAnything V2",
                   "fastmesh": "FastMesh", "meshinpainting": "MeshInPainting"}  # OnDeviceSettings.model
RESERVE_MODELS = ("meshinpainting", "meshpad")  # with --batch the server gives their encodings (POST /condition)
ONDEVICE_RESULTS = ("ondevice_timings.csv", "ondevice_load.csv")
RESERVE_RESULTS = ("reserve_events.csv",)  # the meshes the headset took over from a lost edge
ONDEVICE_PACKAGES = ROOT / "checkpoints" / "ondevice"
RESULT_FILES = ("edge_timings.csv", "ondemand_events.csv")
ADB = "adb.exe" if os.name == "nt" else "adb"
GUIDE = "README.md, section 8"
DEFAULT_SERVER_ARGS = "--mock-delay-s 2"
SERVER_START_S = 900  # at most: the first start on a PC also writes the model's package (1.6 GB, about a minute here)
QUEST_RESULTS = ROOT / "benchmarks" / "results" / "quest"
SERVER_LOG = ROOT / "benchmarks" / "results" / "tmp" / "edge_requests.csv"  # edge.server's default --log-csv
SIMULATED_AGENT = "sim-headset"  # benchmarks.headsets' User-Agent
SIMULATED_WARM_S = 20.0  # how long the simulated headsets have been at work when the app opens
APK = ROOT / "unity" / "OnDemandMeshVR" / "Builds" / "OnDemandMeshVR.apk"  # written by Unity: Tools > Quest


# ----------------------------------------------------------------------------- discovery
def adb_candidates(platform: str = sys.platform, home: Optional[Path] = None,
                   env: Optional[dict] = None) -> list[Path]:
    """Places where adb usually is, in order of preference, for 'win32', 'linux' or 'darwin'."""
    home = home or Path.home()
    env = os.environ if env is None else env
    exe = "adb.exe" if platform == "win32" else "adb"
    sdks = [Path(env[v]) for v in ("ANDROID_SDK_ROOT", "ANDROID_HOME") if env.get(v)]
    if platform == "win32":
        local = Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local")
        sdks.append(local / "Android" / "Sdk")
        hubs = [Path(env.get("ProgramFiles") or "C:/Program Files") / "Unity" / "Hub" / "Editor"]
        unity_tail = "*/Editor/Data/PlaybackEngines/AndroidPlayer/SDK/platform-tools/adb.exe"
        extra = [Path(env.get("ProgramFiles") or "C:/Program Files") / "Meta Quest Developer Hub" / "resources" / "bin" / exe]
    elif platform == "darwin":
        sdks.append(home / "Library" / "Android" / "sdk")
        hubs = [Path("/Applications/Unity/Hub/Editor")]
        unity_tail = "*/PlaybackEngines/AndroidPlayer/SDK/platform-tools/adb"
        extra = [Path("/Applications/Meta Quest Developer Hub.app/Contents/Resources/bin/adb")]
    else:
        sdks.append(home / "Android" / "Sdk")
        hubs = [home / "Unity" / "Hub" / "Editor"]
        unity_tail = "*/Editor/Data/PlaybackEngines/AndroidPlayer/SDK/platform-tools/adb"
        extra = []
    # an SDK named in the environment, then Unity's own adb (the editor runs that one: mixing two adb versions makes
    # them kill each other's server), then the default SDK folder and Meta Quest Developer Hub, and last a copy of
    # platform-tools inside the project (tools/platform-tools, git-ignored: for a PC without Unity or an SDK)
    found = [sdk / "platform-tools" / exe for sdk in sdks[:-1]]
    for hub in hubs:  # newest editor first
        found += sorted(hub.glob(unity_tail), reverse=True) if hub.exists() else []
    return found + [sdks[-1] / "platform-tools" / exe] + extra + [ROOT / "tools" / "platform-tools" / exe]


def find_adb() -> Optional[str]:
    """adb from PATH, else the first of adb_candidates() that exists."""
    on_path = shutil.which("adb")
    if on_path:
        return on_path
    return next((str(c) for c in adb_candidates() if c.exists()), None)


def project_android_settings(text: Optional[str] = None) -> tuple[Optional[str], Optional[int]]:
    """(package name, minimum Android API level) from the Unity project's ProjectSettings.asset."""
    if text is None:
        text = PROJECT_SETTINGS.read_text(encoding="utf-8") if PROJECT_SETTINGS.exists() else ""
    package = None
    block = re.search(r"^  applicationIdentifier:[ \t]*\r?\n((?:    .*\r?\n)*)", text, re.M)
    if block:
        found = re.search(r"^    Android: (\S+)", block.group(1), re.M)
        package = found.group(1) if found else None
    sdk = re.search(r"^  AndroidMinSdkVersion: (\d+)", text, re.M)
    return package, int(sdk.group(1)) if sdk else None


def app_files_dir(package: str) -> str:
    """Application.persistentDataPath of the app on the headset."""
    return f"/sdcard/Android/data/{package}/files"


def server_answers(base_url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(f"{base_url}/health", timeout=timeout) as r:
            return r.status == 200
    except OSError:
        return False


class Adb:
    def __init__(self, path: str):
        self.path = path

    def run(self, *args: str, timeout: float = 60) -> subprocess.CompletedProcess:
        return subprocess.run([self.path, *args], capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL)  # never the session's own, where it waits for Enter

    def shell(self, *args: str) -> str:
        return self.run("shell", *args).stdout.strip()

    def device(self) -> tuple[str, Optional[str]]:
        """('device' | 'unauthorized' | 'offline' | 'none', serial)."""
        out = self.run("devices").stdout
        rows = [line.split() for line in out.splitlines()[1:] if line.strip() and not line.startswith("*")]
        ready = [r for r in rows if len(r) >= 2 and r[1] == "device"]
        if ready:
            return "device", ready[0][0]
        if rows:
            return (rows[0][1] if len(rows[0]) > 1 else "unknown"), rows[0][0]
        return "none", None


def require_device(adb: Adb) -> Optional[str]:
    state, serial = adb.device()
    if state == "device":
        return serial
    hints = {
        "none": "No headset found. Is it switched on and connected with a USB DATA cable? Is Developer Mode on?",
        "unauthorized": "Put on the headset and accept 'Allow USB debugging' (tick 'Always allow from this computer').",
        "offline": "The headset is offline: unplug and plug the cable again.",
    }
    print(hints.get(state, f"Headset state '{state}': unplug and plug the cable again."))
    print(f"Step by step: {GUIDE}")
    return None


# ----------------------------------------------------------------------------- commands
def cmd_check(adb: Adb, args) -> int:
    print(f"adb: {adb.path}")
    serial = require_device(adb)
    if not serial:
        return 1
    model = adb.shell("getprop", "ro.product.model")
    sdk = adb.shell("getprop", "ro.build.version.sdk")
    package, min_sdk = project_android_settings()
    print(f"headset: {model} (serial {serial}), Android API level {sdk}")
    if min_sdk and sdk.isdigit() and int(sdk) < min_sdk:
        print(f"PROBLEM: the Unity project requires API level {min_sdk} or newer, the headset has {sdk}. Update the "
              f"headset software, or lower 'Minimum API Level' in Unity: Project Settings > Player > Android > "
              f"Other Settings.")
    else:
        print(f"Android version: OK (project needs {min_sdk or '?'})")
    if package:
        installed = f"package:{package}" in adb.shell("pm", "list", "packages", package).split()
        print(f"app {package}: {'installed' if installed else 'not installed yet (Build And Run from Unity)'}")
        override = adb.shell("cat", f"{app_files_dir(package)}/{OVERRIDE_FILE}")
        print("server address on the headset: " + (override if override.startswith("http")
                                                    else "default of the app (http://127.0.0.1:8000)"))
        try:
            ondevice = json.loads(remote_text(adb, f"{app_files_dir(package)}/{ONDEVICE_FILE}") or "null")
        except ValueError:
            ondevice = None
        print("model on the headset: " + (f"{ondevice.get('model')} ({ondevice.get('backend')}, "
                                          f"{ondevice.get('precision')}): the app generates by itself, no server"
                                          if ondevice else "none (the app uses the edge server)"))
    reverse = adb.run("reverse", "--list").stdout.strip()
    print("USB tunnel: " + (reverse.replace("\n", "; ") if reverse else "off"))
    print("edge server on this PC: " + ("running" if server_answers(f"http://127.0.0.1:{args.port}") else "not running"))
    return 0


def cmd_install(adb: Adb, args) -> int:
    apk = Path(args.apk) if args.apk else APK
    if not apk.exists():
        print(f"APK not found: {apk}")
        print("Build it in Unity first: Tools > Quest > Prepare and build APK.")
        return 1
    if not require_device(adb):
        return 1
    print(f"Installing {apk.name} ({apk.stat().st_size / 1048576:.0f} MB) on the headset: about a minute...")
    r = adb.run("install", "-r", "-d", str(apk), timeout=900)  # -r keeps the app's data, -d allows older builds
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or "Success" not in out:
        print(out)
        if "OLDER_SDK" in out:
            print("The headset's Android is older than the app's Minimum API Level: update the headset software "
                  "or, in Unity, run Tools > Quest > Prepare project and build again.")
        elif "INSUFFICIENT_STORAGE" in out:
            print("The headset is out of space: free some in the Quest library, then try again.")
        elif "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in out or "SIGNATURES" in out:
            print("An older build signed differently is installed: uninstall it in the headset library, then retry.")
        return 1
    package, _ = project_android_settings()
    print("Installed. In the headset: Library > filter 'Unknown sources' > OnDemandMeshVR.")
    if args.run and package:
        open_app(adb, package)
    return 0


def cmd_usb(adb: Adb, args) -> int:
    if not require_device(adb):
        return 1
    r = adb.run("reverse", f"tcp:{args.port}", f"tcp:{args.port}")
    if r.returncode != 0:
        print(f"adb reverse failed: {r.stderr.strip()}")
        return 1
    package, _ = project_android_settings()
    if package:  # back to the app's default address (127.0.0.1), which the tunnel now serves
        adb.shell("rm", "-f", f"{app_files_dir(package)}/{OVERRIDE_FILE}")
        use_edge_server(adb, package)
    print(f"USB tunnel on: on the headset, http://127.0.0.1:{args.port} now reaches this PC.")
    print("The app uses its default address. If it was already running, restart it.")
    print("The tunnel is lost when the cable is unplugged or the headset restarts: run this again then.")
    return serve(args, "127.0.0.1") if args.serve else 0


def headset_network(adb: Adb) -> Optional[ipaddress.IPv4Network]:
    """The headset's Wi-Fi network (wlan0's address and prefix), None when it has none or adb cannot tell."""
    m = re.search(r"\binet (\d{1,3}(?:\.\d{1,3}){3})/(\d{1,2})\b", adb.shell("ip", "-4", "-o", "addr", "show", "wlan0"))
    try:
        return ipaddress.ip_network(f"{m.group(1)}/{m.group(2)}", strict=False) if m else None
    except ValueError:
        return None


def address_for_headset(adb: Optional[Adb], args) -> Optional[str]:
    """This PC's address to give the headset over Wi-Fi: --ip, else the one on the headset's Wi-Fi network (asked over
    the cable), else the default route's. A VPN or a virtual adapter may own the default route: on 18 Dec 2026 the
    headset was given a VPN's address and found no server. None, with a message, when the PC has none."""
    if args.ip:
        return args.ip
    addresses = lan_ipv4_addresses()
    if not addresses:
        print("No local network address found: is this PC connected to the Wi-Fi / LAN?")
        return None
    network = headset_network(adb) if adb is not None else None
    on_network = [ip for ip in addresses if network is not None and ipaddress.ip_address(ip) in network]
    ip = (on_network or addresses)[0]
    if network is not None and not on_network:
        print(f"The headset is on {network} and none of this PC's addresses is ({', '.join(addresses)}): are they on "
              f"the same Wi-Fi? Using {ip}. Use --ip to choose another.")
    elif len(addresses) > 1:
        where = f", the one on the headset's network {network}" if on_network else ""
        print(f"This PC has several addresses ({', '.join(addresses)}): using {ip}{where}. Use --ip to choose another.")
    return ip


def cmd_wifi(adb: Adb, args) -> int:
    state, _ = adb.device()
    ip = address_for_headset(adb if state == "device" else None, args)
    if ip is None:
        return 1
    url = f"http://{ip}:{args.port}"
    if state == "device":
        if not write_server_address(adb, url):
            return 1
        use_edge_server(adb, project_android_settings()[0])
        print(f"The app on the headset will use {url}. If it was already running, restart it.")
        print("Headset and PC must be on the same Wi-Fi network (not a guest network, which isolates devices).")
        print("You can now unplug the cable.")
    elif args.serve:  # no headset: start the server anyway, the network can be tested from a phone
        print("Headset not connected: its address will be written next time you run this with the cable (if the app "
              "is set to generate the meshes by itself, it still does until then).")
    else:
        require_device(adb)
        return 1
    print(f"Network test without the headset: from a phone on the same Wi-Fi open {url}/health")
    print("  if it shows {\"status\":\"ok\", ...} the headset will reach the server too; if it does not load,")
    print("  check the Windows firewall and that the Wi-Fi is a PRIVATE network.")
    return serve(args, "0.0.0.0", lan_url=url) if args.serve else 0


def write_server_address(adb: Adb, url: str) -> bool:
    """Writes edge_server.txt in the app's data folder on the headset; the app reads it at start."""
    package, _ = project_android_settings()
    if not package:
        print(f"Cannot read the app's package name from {PROJECT_SETTINGS}")
        return False
    files = app_files_dir(package)
    adb.shell("mkdir", "-p", files)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, newline="\n", encoding="utf-8") as f:
        f.write(url + "\n")
        tmp = f.name
    try:
        r = adb.run("push", tmp, f"{files}/{OVERRIDE_FILE}")
    finally:
        os.unlink(tmp)
    if r.returncode != 0:
        print(f"Could not write the address on the headset: {r.stderr.strip()}")
        print("Start the app once on the headset (it creates its data folder), then run this again.")
        return False
    adb.run("reverse", "--remove", f"tcp:{url.rsplit(':', 1)[1]}")  # make sure the app really goes through the Wi-Fi
    return True


def job_threads(adb: Adb) -> Optional[int]:
    """The job threads the app must have: Unity's own rule (one less than the big cores it may use, at least one; big =
    from twice the capacity of the slowest) on the cores the headset gives to the app in front. None: it does not say."""
    cores = []
    for part in adb.shell("cat", "/dev/cpuset/immersive/cpus").split(","):
        first, _, last = part.strip().partition("-")
        if first.isdigit() and (last or first).isdigit():
            cores += range(int(first), int(last or first) + 1)
    capacity = [int(c) for c in adb.shell("cat", "/sys/devices/system/cpu/cpu[0-9]*/cpu_capacity").split() if c.isdigit()]
    if cores and len(capacity) > max(cores):
        cores = [c for c in cores if capacity[c] >= 2 * min(capacity)]
    return max(len(cores) - 1, 1) if cores else None


def start_app(adb: Adb, package: str, restart: bool = False) -> None:
    """Starts the app on the headset; restart: closes it first, so that it reads its files again (address, model).

    Unity counts the cores once, as the app starts, and keeps that many job threads for the app's whole life. An app asked
    for while the headset sleeps waits, and as the headset wakes up it may find itself in the background, with one big
    core: one thread, which a model on the headset keeps busy while the frames wait behind it, 15-23 fps instead of 72
    (23 December 2026, Quest 2). So the headset is woken first, and Unity is given the number. The error window of another
    app (Meta's com.oculus.presence stops now and then) keeps every app from opening: it is closed."""
    if restart:
        adb.shell("am", "force-stop", package)
    adb.shell("input", "keyevent", "KEYCODE_WAKEUP")  # nothing when it is awake
    adb.shell("am", "broadcast", "-a", "android.intent.action.CLOSE_SYSTEM_DIALOGS")
    threads = job_threads(adb)
    adb.shell("am", "start", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER",
              "-n", f"{package}/{ACTIVITY}", *(("-e", "unity", f"'-job-worker-count {threads}'") if threads else ()))


def app_threads(adb: Adb, package: str) -> Optional[dict]:
    """What the running app has: its job threads and the cores it may use now. None while it is not open."""
    out = adb.shell("cat", f"/proc/$(pidof {package})/status", f"/proc/$(pidof {package})/task/*/comm")
    threads, cores = re.findall(r"^Job\.Worker", out, re.M), re.search(r"^Cpus_allowed_list:\s*(\S+)", out, re.M)
    return {"job_threads": len(threads), "cores": cores[1] if cores else ""} if threads else None


OPENING_S = 5  # at most, from asking for the app to its threads being there (1.2 s as a rule)
ONE_THREAD = ("The app has one job thread only: with a model on the headset it runs at 15-23 fps instead of 72, and slower. "
              "Restart the app, or the session.")


def wait_for_app(adb: Adb, package: str) -> Optional[dict]:
    """app_threads once the app has made its threads; None if it has not opened."""
    deadline = time.monotonic() + OPENING_S
    while app_threads(adb, package) is None:
        if time.monotonic() > deadline:
            return None
        time.sleep(0.3)
    time.sleep(0.5)  # they are made one after the other
    return app_threads(adb, package)


def open_app(adb: Adb, package: str, restart: bool = False) -> Optional[dict]:
    """start_app, then a look at what the app got: when it has not opened, or has one job thread only, once more. None
    when it still has not opened."""
    for again in (False, True):
        start_app(adb, package, restart or again)
        app = wait_for_app(adb, package)
        if again and app:
            app["opened_again"] = True
        if again or app and app["job_threads"] > 1:
            break
        print("The app has not opened" if app is None else "The app started with one job thread only", end=": once more.\n")
    if app is None:
        print("The app has not opened: the headset is probably showing a message. Put it on, close the message and open the "
              "app from there.", flush=True)
    else:
        print(ONE_THREAD if app["job_threads"] == 1 else
              f"App open on the headset: {app['job_threads']} job threads (cores {app['cores']}).", flush=True)
    return app


def cmd_start(adb: Adb, args) -> int:
    """Opens the app as a session does."""
    if not require_device(adb):
        return 1
    open_app(adb, project_android_settings()[0], restart=args.restart)
    return 0


def use_edge_server(adb: Adb, package: str, restart: bool = True) -> bool:
    """The app asks the edge server for the meshes again if a model on the headset was active: removes ondevice.json
    (the model files stay) and, with `restart`, restarts the app if it is running, so that it leaves that model.
    Every command that points the app at a server calls this, so nothing has to be switched back by hand after a
    session on the headset (session device writes the file again). True if a model was active."""
    path = f"{app_files_dir(package)}/{ONDEVICE_FILE}"
    if not remote_text(adb, path).strip():
        return False
    adb.shell("rm", "-f", path)
    print("The app was generating the meshes by itself: now it asks the edge server again (ondevice.json removed, "
          "the model files stay on the headset).")
    if restart and adb.shell("pidof", package):
        start_app(adb, package, restart=True)
        print("App restarted on the headset, so that it leaves the model it was running.")
    return True


def server_command(args, host: str, *own: str) -> list[str]:
    """The edge server's process: on this PC, or with --edge-ssh on another one behind an SSH tunnel (edge.remote listens
    here in its place, with the same options). ``own``: the options this script adds (log, meshes)."""
    module = ["edge.remote", "--ssh", args.edge_ssh] if args.edge_ssh else ["edge.server"]
    return [sys.executable, "-m", *module, "--host", host, "--port", str(args.port), *own, *shlex.split(args.server_args)]


def serve(args, host: str, lan_url: Optional[str] = None) -> int:
    local = f"http://127.0.0.1:{args.port}"
    if server_answers(local):
        if lan_url and not server_answers(lan_url):
            print("An edge server is running but only for this PC (127.0.0.1): stop it (close its window, or "
                  "«Ferma server» in EdgeControl), then run this again.")
            return 1
        print("An edge server is already running: keeping it.")
        return 0
    cmd = server_command(args, host)
    print("Starting the edge server: " + " ".join(cmd[2:]))
    print("Ctrl+C (in EdgeControl: «Ferma server») stops it.\n")
    try:
        return subprocess.call(cmd, cwd=ROOT)
    except KeyboardInterrupt:
        return 0


def cmd_logs(adb: Adb, args) -> int:
    if not require_device(adb):
        return 1
    adb.run("logcat", "-c")
    print("Unity logs from the headset (Ctrl+C to stop). Start or restart the app now.\n")
    try:
        return subprocess.call([adb.path, "logcat", "-v", "time", "-s", "Unity:V"])
    except KeyboardInterrupt:
        return 0


def pull_files(adb: Adb, package: str, dest: Path, names=RESULT_FILES, optional=ONDEVICE_RESULTS) -> int:
    """The app's CSVs to dest; the `optional` ones (on-device runs) only if the app wrote them."""
    copied = 0
    for name in (*names, *optional):
        r = adb.run("pull", f"{app_files_dir(package)}/{name}", str(dest / name))
        if r.returncode == 0:
            copied += 1
            print(f"copied {name} ({(dest / name).stat().st_size} bytes)")
        elif name in names:
            print(f"{name}: not on the headset yet (no reconstruction logged?)")
    return copied


def cmd_pull(adb: Adb, args) -> int:
    if not require_device(adb):
        return 1
    package, _ = project_android_settings()
    if not package:
        print(f"Cannot read the app's package name from {PROJECT_SETTINGS}")
        return 1
    dest = QUEST_RESULTS / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    dest.mkdir(parents=True, exist_ok=True)
    copied = pull_files(adb, package, dest)
    if not copied:
        dest.rmdir()
        return 1
    print(f"saved in {dest}")
    return 0


# ----------------------------------------------------------------------------- models on the headset
def ondevice_settings(args) -> dict:
    """What the app reads from ondevice.json (OnDevice.OnDeviceSettings): which package, and how to run it.
    MeshAnything V2 and FastMesh have no speculator and make one attempt, as the edge server (MeshAnything V2 is greedy,
    FastMesh samples with the seed); the seed also picks the server's repeated points. MeshInPainting is greedy (one
    attempt) and its spec_long package always uses its speculator (the app reads speculator_required)."""
    meshpad = args.model == "meshpad"
    speculator = (meshpad and not args.no_speculator) or args.model == "meshinpainting"
    return {"model": args.model, "package": f"{ONDEVICE_DIR}/{args.model}", "backend": args.backend or "auto",
            "encoder_backend": args.encoder_backend or "",
            "precision": args.precision or "auto", "encoder": args.encoder, "speculator": speculator,
            "sync_readback": args.sync_readback, "max_new_tokens": args.max_new_tokens,
            "time_budget_s": args.time_budget_s, "attempts": args.attempts if meshpad else 1, "seed": args.seed,
            "scene": args.scene, "objects": [o for o in (args.objects or "").split(",") if o],
            "all_objects": bool(getattr(args, "all_objects", False)), "frame_ms": getattr(args, "frame_ms", 4),
            "encoder_workers": args.encoder_workers, "encode_again": args.encode_again or args.gpu_bench,
            "gpu_bench": args.gpu_bench}


def remote_text(adb: Adb, path: str) -> str:
    r = adb.run("shell", "cat", path)
    return r.stdout if r.returncode == 0 else ""


def remote_size(adb: Adb, path: str) -> Optional[int]:
    out = adb.shell("stat", "-c", "%s", path)
    return int(out) if out.isdigit() else None


def app_is_another(adb: Adb, package: str, apk: Path) -> bool:
    """True when the app on the headset is not this folder's APK: an older build, or the one of another copy of the
    project. False when it cannot be told (no APK in this folder, no answer from the headset)."""
    lines = adb.shell("pm", "path", package).splitlines()  # package:/data/app/.../base.apk
    installed = lines[0].removeprefix("package:").strip() if lines else ""
    size = remote_size(adb, installed) if installed else None
    if size is None or not apk.exists():
        return False
    if size != apk.stat().st_size:
        return True
    answer = adb.shell("sha256sum", installed).split()
    return bool(answer) and len(answer[0]) == 64 and answer[0] != hashlib.sha256(apk.read_bytes()).hexdigest()


def push_text(adb: Adb, text: str, remote: str) -> bool:
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, newline="\n", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")  # EdgeControl reads it with cat: end on a newline
        tmp = f.name
    try:
        return adb.run("push", tmp, remote).returncode == 0
    finally:
        os.unlink(tmp)


def export_package(model: str, scene: Optional[str]) -> int:
    cmd = [sys.executable, str(ROOT / "models" / "export_ondevice.py"), "--model", model]
    if scene:
        cmd += ["--scene", scene]
    print("Packaging the model for the headset: " + " ".join(cmd[1:]), flush=True)
    return subprocess.call(cmd, cwd=ROOT)


def copy_files(adb: Adb, folder: Path, manifest: dict, names: list, remote_dir: str) -> Optional[int]:
    """Copies a package's files that are not on the headset yet (same package id and size): how many were copied,
    None when one could not be (why printed)."""
    adb.shell("mkdir", "-p", remote_dir)
    try:
        remote_id = json.loads(remote_text(adb, f"{remote_dir}/manifest.json") or "{}").get("id")
    except ValueError:
        remote_id = None
    pushed = 0
    for name in names:
        local = folder / name
        size = local.stat().st_size
        if remote_id == manifest["id"] and remote_size(adb, f"{remote_dir}/{name}") == size:
            print(f"{name}: already on the headset ({size / 2**20:.0f} MB)")
            continue
        print(f"copying {name} ({size / 2**20:.0f} MB) to the headset...", flush=True)
        t0 = time.time()
        if subprocess.call([adb.path, "push", str(local), f"{remote_dir}/{name}"], stdin=subprocess.DEVNULL) != 0:
            print(f"Could not copy {name}: is there enough space on the headset? ('ondevice status')")
            return None
        print(f"  {size / 2**20 / max(time.time() - t0, 1e-3):.0f} MB/s", flush=True)
        pushed += 1
    return pushed


def headset_package(adb: Adb, folder: Path, remote_dir: str, parts: Optional[tuple] = None,
                    scene: Optional[str] = None) -> Optional[dict]:
    """The manifest of the package on the headset, when this PC has none and all its files (or those of ``parts``) are
    there, with the encoder's output for ``scene`` if one is given: the checkpoints may be on a disk that is not
    connected, and nothing has to be copied then."""
    if (folder / "manifest.json").exists():
        return None
    try:
        manifest = json.loads(remote_text(adb, f"{remote_dir}/manifest.json") or "{}")
    except ValueError:
        return None
    files = [f for part, f in manifest.get("files", {}).items() if parts is None or part in parts]
    if scene is not None:
        files.append((manifest.get("conditions") or {}).get(scene))
    if not files or None in files or any(remote_size(adb, f"{remote_dir}/{f['name']}") != f.get("bytes") for f in files):
        return None
    print(f"{manifest.get('display', folder.name)}: no package on this PC, the copy on the headset is used.")
    return manifest


def local_packages() -> list:
    """The packages of this PC that can go to a headset: (model, folder, manifest, file names); the random-weights
    ones (for the checks on this PC) are left out."""
    found = []
    for model in ONDEVICE_MODELS:
        folder = ONDEVICE_PACKAGES / model
        if not (folder / "manifest.json").exists():
            continue
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("random_weights") or manifest.get("model", model) != model:
            continue
        names = [f["name"] for f in manifest["files"].values()]
        if all((folder / n).exists() for n in names):
            found.append((model, folder, manifest, names))
    return found


def reserve_model(args) -> Optional[str]:
    """The model the headset can go on with when this session's server is lost, or decode when it only encodes: the
    server's own, if it streams its tokens and gives the encoder's output (MeshInPainting or MeshPad with --batch). One
    already running says itself what it is."""
    if args.server:
        health = server_health(args.server.rstrip("/"))
        return health["model"] if health.get("condition") and health.get("model") in RESERVE_MODELS else None
    given = shlex.split(args.server_args)
    model = given[given.index("--model") + 1] if "--model" in given[:-1] else ""
    return model if model in RESERVE_MODELS and "--batch" in given else None


def push_reserve(adb: Adb, args, package: str) -> Optional[dict]:
    """The headset goes on by itself when the edge is lost: copies the decoder and the speculator of the server's model
    (MeshInPainting 343 MB, MeshPad 709 MB, once; the encoder stays on the edge) and writes ondevice.json with "reserve".
    The settings, or None (why printed)."""
    files, model = app_files_dir(package), reserve_model(args)
    folder, remote_dir = ONDEVICE_PACKAGES / model, f"{files}/{ONDEVICE_DIR}/{model}"
    parts = ("decoder", "speculator")
    there = headset_package(adb, folder, remote_dir, parts)
    if there is None and not (folder / "manifest.json").exists() and export_package(model, None) != 0:
        return None
    manifest = there or json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    given = shlex.split(args.server_args)
    objects = given[given.index("--objects") + 1] if "--objects" in given[:-1] else ""
    split = {"backend": args.backend or "auto", "precision": args.precision or "auto", "sync_readback": args.sync_readback,
             "speculator": model != "meshpad" or not args.no_speculator,
             "max_new_tokens": args.max_new_tokens, "time_budget_s": args.time_budget_s} if args.split else {}
    settings = {"model": model, "package": f"{ONDEVICE_DIR}/{model}", "reserve": True, "split": bool(args.split),
                # an object that waits for its turn on a full edge is made here meanwhile: with the engine that takes turns
                "help": bool(args.help_from_headset and model == "meshinpainting" and not args.split and "--no-turns" not in given),
                "encoder": "edge",
                "backend": "cpu", "precision": "fp32",  # not yet tried on the GPU (our kernels, 23 December, beat the CPU)
                # the edge's tokens are made with the speculator: whoever goes on with them uses it too
                "frame_ms": args.frame_ms, "speculator": True, "sync_readback": False, "max_new_tokens": 4000,
                "time_budget_s": 300, **split, "attempts": args.attempts if model == "meshpad" else 1, "seed": 0,
                "scene": args.scene,
                "objects": [o for o in objects.split(",") if o],
                # the split makes every mesh on the headset, so it can make them all wherever the headset looks; the
                # reserve only finishes what the edge was making
                "all_objects": bool(args.split and getattr(args, "all_objects", False))}
    if there is None and copy_files(adb, folder, manifest, [manifest["files"][part]["name"] for part in parts], remote_dir) is None:
        return None
    if not push_text(adb, json.dumps(manifest, indent=2), f"{remote_dir}/manifest.json") or \
            not push_text(adb, json.dumps(settings, indent=2), f"{files}/{ONDEVICE_FILE}"):
        print("Could not write the settings on the headset: start the app once (it creates its data folder).")
        return None
    if args.split:
        print("Split: the edge server encodes the sketches, the headset generates every mesh"
              + (", all of them one after the other, in view or not" if settings["all_objects"] else "") + ".")
    else:
        print("Reserve on the headset: it goes on by itself if the edge server is lost" + (", or full." if settings["help"] else "."))
    return settings


def free_bytes(adb: Adb) -> Optional[int]:
    lines = adb.shell("df", "/sdcard").splitlines()
    parts = lines[-1].split() if len(lines) > 1 else []
    return int(parts[3]) * 1024 if len(parts) > 3 and parts[3].isdigit() else None


def cmd_prepare(adb: Adb, args) -> int:
    """Everything a headset needs, in one go (another person's Quest too): the app and every model packaged on this PC.
    The app's mode is left as it is: a session, or `usb` / `wifi`, choose it."""
    apk = Path(args.apk) if args.apk else APK
    packages = local_packages()
    print("On this PC:")
    print(f"  APK: {apk.name}, built {dt.datetime.fromtimestamp(apk.stat().st_mtime):%d/%m %H:%M}"
          if apk.exists() else f"  APK missing: {apk} (build it in Unity: Tools > Quest)")
    for model, name in ONDEVICE_MODELS.items():
        found = next((p for p in packages if p[0] == model), None)
        if found:
            print(f"  {name}: package ready ({sum((found[1] / n).stat().st_size for n in found[3]) / 2**30:.1f} GB)")
        else:
            print(f"  {name}: no package (python models/export_ondevice.py --model {model})")
    addresses = lan_ipv4_addresses()
    print(f"  Wi-Fi address of this PC: {addresses[0] if addresses else 'none (not connected to a network)'}")
    if not apk.exists():
        return 1
    if args.pc_only:
        return 0 if packages else 1

    if not require_device(adb):
        return 1
    headset = adb.shell("getprop", "ro.product.model")
    sdk = adb.shell("getprop", "ro.build.version.sdk")
    package, min_sdk = project_android_settings()
    print(f"headset: {headset}, Android API level {sdk}")
    if min_sdk and sdk.isdigit() and int(sdk) < min_sdk:
        print(f"PROBLEM: the app needs API level {min_sdk}: update the headset's software.")
        return 1
    files = app_files_dir(package)
    needed = apk.stat().st_size * 2
    for model, folder, manifest, names in packages:
        needed += sum((folder / n).stat().st_size for n in names
                      if remote_size(adb, f"{files}/{ONDEVICE_DIR}/{model}/{n}") != (folder / n).stat().st_size)
    free = free_bytes(adb)
    if free is not None:
        print(f"space on the headset: {free / 2**30:.1f} GB free, {needed / 2**30:.1f} GB needed")
        if free < needed:
            print("Not enough space: free some in the headset's library, then run this again.")
            return 1
    if cmd_install(adb, argparse.Namespace(apk=str(apk), run=False)) != 0:
        return 1
    start_app(adb, package)  # the app creates its data folder at its first start
    time.sleep(8)
    adb.shell("am", "force-stop", package)
    for model, folder, manifest, names in packages:
        print(f"--- {ONDEVICE_MODELS[model]}", flush=True)
        remote_dir = f"{files}/{ONDEVICE_DIR}/{model}"
        if copy_files(adb, folder, manifest, names, remote_dir) is None:
            return 1
        if not push_text(adb, json.dumps(manifest, indent=2), f"{remote_dir}/manifest.json"):
            print(f"Could not write {model}'s manifest on the headset.")
            return 1
    print(f"Ready: {headset} has the app and {len(packages)} models "
          f"({', '.join(ONDEVICE_MODELS[p[0]] for p in packages) or 'none'}).")
    return 0


def push_package(adb: Adb, args, package: str) -> Optional[dict]:
    """Copies the model's package to the headset (only the files that differ) and writes ondevice.json with the
    settings in args: at its next start the app generates the meshes by itself. The settings, or None (why printed)."""
    files = app_files_dir(package)
    folder, remote_dir = ONDEVICE_PACKAGES / args.model, f"{files}/{ONDEVICE_DIR}/{args.model}"
    there = headset_package(adb, folder, remote_dir, scene=args.scene if args.encoder == "pc" else None)
    if there is None and not (folder / "manifest.json").exists():
        if not args.export:
            print(f"No package in {folder}: run python models/export_ondevice.py (or add --export).")
            return None
        if export_package(args.model, args.scene if args.encoder == "pc" else None) != 0:
            return None
    manifest = there or json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("random_weights") or manifest.get("model", args.model) != args.model:
        print(f"{folder} does not hold {args.model}'s own weights"
              + (" (random weights, for the checks on this PC only)" if manifest.get("random_weights") else "")
              + ": not copied to the headset.")
        return None
    names = [f["name"] for f in manifest["files"].values()]
    settings = ondevice_settings(args)
    if args.encoder == "pc":  # the encoder's output for the scene's objects, computed on this PC
        cond = (manifest.get("conditions") or {}).get(args.scene)
        if cond is None:
            if not args.export or export_package(args.model, args.scene) != 0:
                print(f"No condition tokens for the scene {args.scene}: python models/export_ondevice.py "
                      f"--model {args.model} --scene {args.scene} (or add --export).")
                return None
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            cond = manifest["conditions"][args.scene]
        names.append(cond["name"])
        settings["conditions"] = cond["name"]
    pushed = 0 if there else copy_files(adb, folder, manifest, names, remote_dir)
    if pushed is None:
        return None
    if not push_text(adb, json.dumps(manifest, indent=2), f"{remote_dir}/manifest.json") or \
            not push_text(adb, json.dumps(settings, indent=2), f"{files}/{ONDEVICE_FILE}"):
        print("Could not write the settings on the headset: start the app once (it creates its data folder).")
        return None
    print(f"{manifest.get('display', args.model)} on the headset ({pushed} files copied): {settings['backend'].upper()}, "
          f"{settings['precision']}, encoder {args.encoder}"
          + (f", speculator {'on' if settings['speculator'] else 'off'}" if args.model == "meshpad" else
             ", greedy" if args.model == "meshanything" else
             f", {manifest.get('variant', '')}, greedy" if args.model == "meshinpainting" else f", sampled (seed {args.seed})")
          + f", objects {', '.join(settings['objects']) or 'all'}"
          + (", all of them one after the other, in view or not" if settings["all_objects"] else "") + ".")
    return settings


def cmd_ondevice(adb: Adb, args) -> int:
    if args.action == "export":  # no headset needed
        return export_package(args.model, args.scene if args.encoder == "pc" else None)
    if not require_device(adb):
        return 1
    package, _ = project_android_settings()
    if not package:
        print(f"Cannot read the app's package name from {PROJECT_SETTINGS}")
        return 1
    files = app_files_dir(package)
    settings_path = f"{files}/{ONDEVICE_FILE}"
    if args.action == "off":  # usb, wifi and session usb|wifi do this by themselves
        if not use_edge_server(adb, package):
            print("The app already asks the edge server (no ondevice.json on the headset).")
        return 0
    if args.action == "clear":
        adb.shell("rm", "-rf", f"{files}/{ONDEVICE_DIR}", settings_path)
        print("Model files removed from the headset; the app uses the edge server.")
        return 0
    if args.action == "status":
        current = remote_text(adb, settings_path).strip()
        print("on the headset: " + (f"the app generates by itself ({ONDEVICE_FILE}):\n{current}" if current
                                    else "the app uses the edge server (no ondevice.json)"))
        listing = adb.run("shell", "ls", "-l", f"{files}/{ONDEVICE_DIR}/*").stdout.strip()
        print("model files:\n" + (listing or "  none"))
        return 0

    if push_package(adb, args, package) is None:
        return 1
    print("Restart the app: it generates the meshes by itself, no server. Pointing it at a server again (usb, wifi, "
          "session usb|wifi) ends that by itself.")
    return 0


# ----------------------------------------------------------------------------- measured session
def clock_offset(adb: Adb, samples: int = 5) -> Optional[float]:
    """Headset clock - PC clock in seconds, from the `date` sample with the shortest adb round trip."""
    best = None
    for _ in range(samples):
        t0 = time.time()
        out = adb.shell("date", "+%s.%N")
        t1 = time.time()
        try:
            headset = float(out)
        except ValueError:
            continue
        if best is None or t1 - t0 < best[0]:
            best = (t1 - t0, headset - (t0 + t1) / 2)
    return None if best is None else round(best[1], 3)


def headset_utc_offset(adb: Adb) -> Optional[int]:
    """Time zone of the headset in seconds (e.g. +3600 for +0100): the app writes local times without a zone."""
    out = adb.shell("date", "+%z").strip()
    if len(out) == 5 and out[0] in "+-" and out[1:].isdigit():
        seconds = int(out[1:3]) * 3600 + int(out[3:5]) * 60
        return seconds if out[0] == "+" else -seconds
    return None


def server_clock_offset(base_url: str, samples: int = 5) -> Optional[float]:
    """Server clock - PC clock in seconds (GET /health server_time, the sample with the shortest round trip)."""
    best = None
    for _ in range(samples):
        t0 = time.time()
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=5) as r:
                server_time = json.loads(r.read().decode("utf-8")).get("server_time")
        except (OSError, ValueError):
            continue
        t1 = time.time()
        if isinstance(server_time, (int, float)) and (best is None or t1 - t0 < best[0]):
            best = (t1 - t0, server_time - (t0 + t1) / 2)
    return None if best is None else round(best[1], 3)


def server_health(base_url: str) -> dict:
    try:
        with urllib.request.urlopen(f"{base_url}/health", timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return {}


def running_server_text(health: dict) -> str:
    """What a session says of a server that it did not start. Its meshes may be ready (edge/sharing.py)."""
    text = "An edge server is already running: keeping it; its rows of this session are copied at the end."
    if health.get("share") and health.get("requests_served"):
        text += (" The meshes it has already made come at once: start it again to measure how long it takes to make them.")
    return text


def fetch_server_rows(base_url: str, since_server_time: float, dest: Path) -> int:
    """The rows the server logged since a time of ITS clock (GET /requests), saved as a CSV: number of rows."""
    with urllib.request.urlopen(f"{base_url}/requests?since={since_server_time:.3f}", timeout=30) as r:
        text = r.read().decode("utf-8")
    dest.write_text(text, encoding="utf-8", newline="")
    return max(0, len([line for line in text.splitlines() if line.strip()]) - 1)


def fetch_meshes(base_url: str, server_log: Path, dest: Path) -> int:
    """The meshes listed in the rows (mesh_file), from GET /meshes/<file>: number fetched."""
    if not server_log.exists():
        return 0
    with server_log.open(encoding="utf-8", newline="") as f:
        names = [r.get("mesh_file") for r in csv.DictReader(f) if r.get("mesh_file")]
    fetched = 0
    for name in names:
        try:
            with urllib.request.urlopen(f"{base_url}/meshes/{name}", timeout=30) as r:
                dest.mkdir(parents=True, exist_ok=True)
                (dest / name).write_bytes(r.read())
                fetched += 1
        except OSError:
            pass  # the server was started without --save-meshes
    return fetched


def last_look(base_url: str, server_log: Path, meshes: Path) -> Callable[[], None]:
    """--edge-ssh: edge.remote copies the rows and the meshes of the other PC every 1.5 s, and is about to be killed between
    two looks. Gets the rest; the function returned writes it, once edge.remote no longer writes the same files."""
    try:
        save = Copier(base_url, server_log, meshes).fetch()
    except (OSError, ValueError, http.client.HTTPException) as e:
        print(f"Could not get the last rows of the other PC ({e}): those copied so far stay.", flush=True)
        return lambda: None

    def write() -> None:
        for left in reversed(range(5)):
            try:
                return save()
            except OSError as e:  # a file still open for a moment
                if not left:
                    print(f"Could not write the last rows of the other PC ({e}): those copied so far stay.", flush=True)
                time.sleep(0.2)
    return write


class LogcatFollower:
    """The lines of `adb logcat ...` until stop(). adb ends the stream when the cable link drops (the Quest restarts
    its USB link when it asks for access to its files): it is started again, from the newest line."""
    RETRY_S = 2.0

    def __init__(self, adb: Adb, options: list, on_drop: Optional[Callable[[], None]] = None):
        self.cmd = [adb.path, "logcat", "-T", "1", *options]
        self.on_drop = on_drop
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.proc = self._spawn()

    def _spawn(self) -> subprocess.Popen:
        return subprocess.Popen(self.cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")

    def lines(self):
        while True:
            yield from self.proc.stdout
            if self.stopped.is_set():
                return
            if self.on_drop:
                self.on_drop()
            if self.stopped.wait(self.RETRY_S):
                return
            with self.lock:
                if self.stopped.is_set():
                    return
                self.proc = self._spawn()  # waits for the device by itself

    def stop(self) -> None:
        with self.lock:
            self.stopped.set()
            if self.proc.poll() is None:
                self.proc.terminate()


class FpsRecorder:
    """Follows `adb logcat -v epoch -s VrApi` and appends one fps.csv row per FPS line, with the process name
    (several processes log VrApi lines: the system menu at 90 Hz, the app at 72 Hz, ...)."""

    def __init__(self, adb: Adb, out: Path, package: str, on_drop: Optional[Callable[[], None]] = None):
        self.adb, self.out, self.package, self.on_drop = adb, out, package, on_drop
        self.names: dict[int, str] = {}
        self.last_app: Optional[dict] = None
        self.last_app_at = 0.0  # when the app's last line arrived (PC clock): old = closed, standby or cable
        self.rows = 0
        self.follower: Optional[LogcatFollower] = None
        self.thread: Optional[threading.Thread] = None

    def process_name(self, pid: int) -> str:
        if pid not in self.names:
            for line in self.adb.shell("ps", "-A", "-o", "PID,NAME").splitlines()[1:]:
                parts = line.split()
                if len(parts) >= 2 and parts[0].isdigit():
                    self.names[int(parts[0])] = parts[1]
            self.names.setdefault(pid, "?")
        return self.names[pid]

    def _dropped(self) -> None:
        self.last_app = None
        print("[session] the cable link dropped (did the headset ask for access to its files?): recording again",
              flush=True)
        if self.on_drop:
            self.on_drop()

    def start(self) -> None:
        self.follower = LogcatFollower(self.adb, ["-v", "epoch", "-s", "VrApi:I"], self._dropped)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        with self.out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FPS_FIELDS)
            w.writeheader()
            for line in self.follower.lines():
                row = parse_vrapi_line(line)
                if row is None:
                    continue
                row["process"] = self.process_name(row["pid"])
                w.writerow(row)
                f.flush()
                self.rows += 1
                if row["process"] == self.package:
                    self.last_app, self.last_app_at = row, time.time()

    def stop(self) -> None:
        if self.follower:
            self.follower.stop()
        if self.thread:
            self.thread.join(timeout=5)


class ProgressPrinter:
    """Follows the app's Unity log and prints its "[Progress]" lines (an object requested, done or failed) in this
    console while the session runs: `[session] 15:24:44  box_01: requested on the headset`."""

    MARK = "[Progress] "
    NUMBERS = (("tokens", r"(\d+) tokens", int), ("steps", r"(\d+) steps", int),
               ("triangles", r"(\d+) triangles", int), ("view_s", r"in view -> mesh ([\d.]+) s", float))

    def __init__(self, adb: Optional[Adb], events: Optional[Path] = None,
                 on_done: Optional[Callable[[dict], dict]] = None,
                 on_event: Optional[Callable[[dict], None]] = None):
        """on_event: called with every event as it happens. events: the session's events.jsonl (one JSON object per line, for EdgeControl's live page); on_done: called
        with every "done" event, returns the event to write (on the headset it adds the mesh and its F-score)."""
        self.adb = adb
        self.events = events
        self.on_done = on_done
        self.on_event = on_event
        self.follower: Optional[LogcatFollower] = None
        self.thread: Optional[threading.Thread] = None
        self.done: set[str] = set()

    @classmethod
    def event(cls, line: str) -> Optional[dict]:
        """The line as an event: t (epoch from the log's local time, this year), object, event (requested | generating |
        first = the first piece of a mesh the Edge streams | resumed = the headset's first tokens of a mesh it took over
        from a lost edge | done | failed) and the numbers it carries; None for the other lines."""
        m = re.match(r"\s*(\d\d)-(\d\d)\s+(\d\d):(\d\d):(\d\d)\.(\d+)", line)
        t = None
        if m:
            mo, d, h, mi, s, frac = m.groups()
            t = dt.datetime(dt.date.today().year, int(mo), int(d), int(h), int(mi), int(s),
                            int(frac.ljust(6, "0")[:6])).timestamp()
        i = line.find(cls.MARK)
        if i < 0:  # an APK older than the "[Progress]" lines logs only the mesh shown (not from the cache)
            old = re.search(r"\[PointCloudScene\] (\S+): in view -> mesh shown in (\d+) ms [^|]*\| (?!from the cache)",
                            line)
            return {"t": t, "object": old.group(1), "event": "done", "view_s": int(old.group(2)) / 1000} if old else None
        body = line[i + len(cls.MARK):].strip()
        m = re.match(r"(\S+): (requested|generating|first|resumed|done|failed)\b(.*)", body)
        if not m:
            return None
        obj, kind, rest = m.groups()
        e = {"t": t, "object": obj, "event": kind}
        if kind == "requested":
            e["where"] = "headset" if "headset" in rest else "edge"
            f = re.search(r"the edge (?:was lost after (\d+) tokens|is not there)", rest)
            if f:
                e["edge_tokens"] = int(f.group(1) or 0)
        elif kind == "resumed":
            f = re.search(r"after ([\d.]+) s", rest)
            if f:
                e["restart_s"] = float(f.group(1))
        elif kind == "failed":
            f = re.match(r" after ([\d.]+) s, (.*)", rest)
            if f:
                e["seconds"], e["error"] = float(f.group(1)), f.group(2).strip()
        elif kind == "first":
            f = re.match(r" piece after ([\d.]+) s", rest)
            if f:
                e["first_s"] = float(f.group(1))
        else:
            s = re.search(r"(?:in )?([\d.]+) s\b", rest)
            if s:
                e["seconds"] = float(s.group(1))
            for key, pattern, cast in cls.NUMBERS:
                n = re.search(pattern, rest)
                if n:
                    e[key] = cast(n.group(1))
        return e

    def handle(self, line: str) -> None:
        """One logcat line: printed when it says an object was requested, done or failed; written to events.jsonl."""
        text = self.parse(line)
        e = self.event(line)
        if text and not (e and e["event"] == "generating"):  # one line a second per object would flood the console
            m = re.match(r"(?:\d\d:\d\d:\d\d  )?(\S+): done", text)
            if m:
                self.done.add(m.group(1))
                text += f"  [{len(self.done)} done]"
            print(f"[session] {text}", flush=True)
        if e is not None and self.on_event:
            self.on_event(e)
        if e is None or self.events is None:
            return
        if e["event"] == "done" and self.on_done:
            try:
                e = self.on_done(e)
            except Exception as ex:  # a failed pull must not stop the session's log
                print(f"[session] {e['object']}: mesh not copied ({ex})", flush=True)
        with self.events.open("a", encoding="utf-8") as f:
            f.write(json.dumps(e) + "\n")

    @classmethod
    def parse(cls, line: str) -> Optional[str]:
        """'12-04 15:24:44.126 I/Unity   ( 1234): [Progress] box_01: done in 3.3 s' -> '15:24:44  box_01: done in 3.3 s'."""
        m = re.match(r"\s*\d\d-\d\d\s+(\d\d:\d\d:\d\d)", line)
        when = m.group(1) + "  " if m else ""
        i = line.find(cls.MARK)
        if i >= 0:
            return when + line[i + len(cls.MARK):].strip()
        # an APK older than the "[Progress]" lines logs only the mesh shown (not from the cache)
        old = re.search(r"\[PointCloudScene\] (\S+): in view -> mesh shown in (\d+) ms [^|]*\| (?!from the cache)", line)
        return f"{when}{old.group(1)}: done (mesh {int(old.group(2)) / 1000:.1f} s after it came into view)" if old else None

    def start(self) -> None:
        self.follower = LogcatFollower(self.adb, ["-v", "time", "-s", "Unity:I"])
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        for line in self.follower.lines():
            self.handle(line)

    def stop(self) -> None:
        if self.follower:
            self.follower.stop()
        if self.thread:
            self.thread.join(timeout=5)


class EdgeOutage:
    """The session's server, killed for real ``off_after`` seconds after the first object is asked for and started again
    ``back_after`` seconds later (None: never): what the headset does without it, measured the same way every time.
    Whoever wears the headset cannot also stop the server."""

    def __init__(self, proc, start: Callable[[], object], off_after: Optional[float] = None,
                 back_after: Optional[float] = None, on_back: Optional[Callable[[], None]] = None,
                 last_look: Optional[Callable[[], Callable[[], None]]] = None):
        """last_look: called just before the server is killed; what it returns, just after."""
        self.proc, self.start = proc, start
        self.off_after, self.back_after, self.on_back, self.last_look = off_after, back_after, on_back, last_look
        self.off_at: Optional[float] = None
        self.back_at: Optional[float] = None
        self._ended = threading.Event()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def event(self, e: dict) -> None:
        """An event of the session: the first request starts the clock."""
        if self.off_after is not None and self._thread is None and e["event"] == "requested":
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _run(self) -> None:
        if self._ended.wait(self.off_after):
            return
        with self._lock:
            if self._ended.is_set():
                return
            save = self.last_look() if self.last_look else None
            self.off_at = time.time()
            self._kill()
            if save:
                save()
        print("[session] EDGE OFF (planned): the headset goes on by itself", flush=True)
        if self.back_after is None or self._ended.wait(self.back_after):
            return
        with self._lock:
            if self._ended.is_set():
                return
            self.proc = self.start()
            self.back_at = time.time()
        print("[session] EDGE STARTING AGAIN (planned)", flush=True)
        if self.on_back:
            self.on_back()

    def _kill(self) -> None:
        self.proc.terminate()
        self.proc.wait(timeout=10)

    def stop(self) -> None:
        self._ended.set()
        with self._lock:
            if self.proc.poll() is None:
                save = self.last_look() if self.last_look else None
                self._kill()
                if save:
                    save()


WEAR_SENSOR_OFF = "com.oculus.vrpowermanager.prox_close"     # the headset behaves as worn: no pause when put down
WEAR_SENSOR_ON = "com.oculus.vrpowermanager.automation_disable"  # back to normal (a reboot does it too)


def set_wear_sensor(adb: Adb, on: bool) -> None:
    """The Quest pauses the app when its proximity sensor says nobody wears it. During a session it is turned off,
    so the headset can rest on a table facing the objects while they are generated."""
    if not on:
        adb.shell("input", "keyevent", "KEYCODE_WAKEUP")  # turning the sensor off does not wake a headset in standby
    adb.shell("am", "broadcast", "-a", WEAR_SENSOR_ON if on else WEAR_SENSOR_OFF)


def warm_up_quality(scene: str) -> None:
    """Loads what the F-score needs (numpy, open3d, scipy) now, in the main thread, by computing one on a throw-away
    tetrahedron. On Windows the same imports made later by the progress thread hang while the main thread waits for
    Enter on a pipe (EdgeControl, any script): meshes, events and progress lines then stop until the session ends."""
    ref = next(iter(sorted((ROOT / "data" / "scenes" / scene).glob("*_ref.npy"))), None)
    if ref is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        mesh = Path(tmp) / f"00000000_000000_{ref.name[:-len('_ref.npy')]}_a1.obj"
        mesh.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\n"
                        "f 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n", encoding="utf-8")
        try:
            object_quality(mesh, scene)
        except Exception as e:  # the session still measures times; the accuracy comes with the summary
            print(f"[session] accuracy not available during the session ({e})", flush=True)


class SimulatedHeadsets:
    """The other headsets of a session (--simulated N): benchmarks.headsets in a process of its own, next to the real
    one. It ends when its input is closed: with this script too, whatever way that ends."""

    def __init__(self, base: str, count: int, room_s: float, dest: Path, helping: bool = False):
        self.rows = dest / "simulated.csv"  # one row per object, as soon as its mesh is there
        self.proc = subprocess.Popen([sys.executable, "-m", "benchmarks.headsets", "--url", base, "--headsets", str(count),
                                      "--room-s", f"{room_s:g}", "--until-stopped", "--out", str(dest),
                                      *(["--help-from-headset"] if helping else [])],
                                     cwd=ROOT, stdin=subprocess.PIPE)

    def warm_up(self) -> bool:
        """Until they have filled the edge as they will go on doing. False: they ended by themselves."""
        while not self.rows.exists():
            if self.proc.poll() is not None:
                return False
            time.sleep(0.1)
        print(f"The simulated headsets are at work: the app opens in {SIMULATED_WARM_S:.0f} s.", flush=True)
        time.sleep(SIMULATED_WARM_S)
        return self.proc.poll() is None

    def stop(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()


def set_simulated_aside(folder: Path) -> int:
    """What the server did for the simulated headsets, out of the files every report reads: its rows go from
    edge_requests.csv to simulated_requests.csv, its meshes (the same objects as the real headset's, over and over) are
    not kept. How many rows."""
    log = folder / "edge_requests.csv"
    if not log.exists():
        return 0
    with log.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    simulated = [(r.get("user_agent") or "").startswith(SIMULATED_AGENT) for r in rows]
    if not any(simulated):
        return 0
    for path, theirs in ((folder / "simulated_requests.csv", True), (log, False)):
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(r for r, s in zip(rows, simulated) if s is theirs)
    for r, s in zip(rows, simulated):
        if s and r.get("mesh_file"):
            (folder / "meshes" / r["mesh_file"]).unlink(missing_ok=True)
    return sum(simulated)


def wait_for_headset(adb: Adb, seconds: float = 120) -> bool:
    """True when the headset answers; one that is away (cable) is waited for, so its files can still be copied."""
    if adb.device()[0] == "device":
        return True
    print(f"The headset does not answer: check the cable (waiting up to {seconds:.0f} s)...", flush=True)
    try:
        adb.run("wait-for-device", timeout=seconds)
    except subprocess.TimeoutExpired:
        pass
    if adb.device()[0] == "device":
        return True
    print("Still no headset: its timings and meshes stay on it (the CSVs add up: the next session's copy has them), "
          "but this session is saved without them. Check the cable.")
    return False


def wait_for_server(url: str, seconds: float = 30, proc: Optional[subprocess.Popen] = None) -> bool:
    """Until the server answers; False after ``seconds``, or as soon as its process (proc) has ended."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if server_answers(url):
            return True
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.5)
    return False


def wait_for_scene(url: str, seconds: float = 300) -> bool:
    """The edge encodes the scene's objects, sketches or point clouds, in the background at start (/health preparing: how
    many are left): waits for them, as an Edge that is always on would have them ready when somebody looks at one."""
    deadline, shown = time.time() + seconds, None
    while True:
        health = server_health(url)
        left = health.get("preparing", shown or 0)  # an answer missed: as before
        if not left:
            return True
        if left != shown:
            one, many = ("point cloud", "point clouds") if health.get("input") == "points" else ("sketch", "sketches")
            print(f"The edge server is preparing the scene: {left} {many if left > 1 else one} to go.", flush=True)
            shown = left
        if time.time() >= deadline:
            return False
        time.sleep(1)


def copy_server_rows(src: Path, dest: Path, start: float, end: float) -> int:
    """Rows of the shared server log written during the session (PC clock)."""
    if not src.exists():
        return 0
    with src.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return 0
    keep = [r for r in rows if start <= dt.datetime.fromisoformat(r["timestamp"]).timestamp() <= end]
    with dest.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(keep)
    return len(keep)


def pull_object_mesh(adb: Adb, package: str, object_id: str, dest: Path) -> Optional[Path]:
    """The newest OBJ the app saved for an object (yyyyMMdd_HHmmss_<object>_a<attempt>.obj), copied into dest."""
    remote = f"{app_files_dir(package)}/{ONDEVICE_MESHES}"
    names = sorted(n for n in adb.run("shell", "ls", remote).stdout.split()
                   if n.endswith(".obj") and n[16:].rsplit("_a", 1)[0] == object_id)
    if not names:
        return None
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / names[-1]
    return target if adb.run("pull", f"{remote}/{names[-1]}", str(target)).returncode == 0 else None


def pull_ondevice_meshes(adb: Adb, package: str, dest: Path, since_headset: float,
                         utc_offset: Optional[int]) -> int:
    """The OBJ meshes the app generated since a time of the headset's clock: their names start with its local time
    (yyyyMMdd_HHmmss_<object>_a<attempt>.obj)."""
    remote = f"{app_files_dir(package)}/{ONDEVICE_MESHES}"
    names = [n for n in adb.run("shell", "ls", remote).stdout.split() if n.endswith(".obj")]
    zone = dt.timezone(dt.timedelta(seconds=utc_offset)) if utc_offset is not None else None
    first = dt.datetime.fromtimestamp(since_headset - 2, zone).strftime("%Y%m%d_%H%M%S")
    pulled = 0
    for name in sorted(n for n in names if n[:15] >= first):
        dest.mkdir(parents=True, exist_ok=True)
        if adb.run("pull", f"{remote}/{name}", str(dest / name)).returncode == 0:
            pulled += 1
    return pulled


def waiting_input_bytes() -> int:
    """Bytes already waiting on stdin when it is a pipe (EdgeControl), 0 otherwise (a terminal, or not Windows)."""
    if os.name != "nt":
        return 0
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        available = wintypes.DWORD()
        if not ctypes.windll.kernel32.PeekNamedPipe(wintypes.HANDLE(handle), None, 0, None, ctypes.byref(available), None):
            return 0
        return available.value
    except (AttributeError, OSError, ValueError):
        return 0


def drop_early_input() -> int:
    """Throws away the lines that reached stdin before the session waited for its Enter, and says how many: an Enter
    sent while the session was starting (15 Dec, twice) would otherwise end it the moment it begins."""
    dropped = 0
    while waiting_input_bytes() > 0:
        if not sys.stdin.readline():
            break
        dropped += 1
    return dropped


def wait_for_end() -> str:
    """Waits for the Enter that ends the session: "enter", or "eof" / "interrupt" when the input closes or Ctrl+C."""
    try:
        input()
        return "enter"
    except EOFError:
        return "eof"
    except KeyboardInterrupt:
        return "interrupt"


def cmd_session(adb: Adb, args) -> int:
    serial = require_device(adb)
    if not serial:
        return 1
    package, _ = project_android_settings()
    if not package:
        print(f"Cannot read the app's package name from {PROJECT_SETTINGS}")
        return 1
    if f"package:{package}" not in adb.shell("pm", "list", "packages", package).split():
        print(f"The app {package} is not installed: install it first (EdgeControl.exe, page Visore, or "
              f"python tools/quest/quest.py install).")
        return 1
    # the app of this folder: with another build the session would measure something else (13 December: the meshes did
    # not grow, the new app had not been installed)
    if not args.no_restart and app_is_another(adb, package, APK):
        print("The app on the headset is not the one built in this folder: it is updated first.", flush=True)
        if cmd_install(adb, argparse.Namespace(apk=None, run=False)) != 0:
            return 1

    # 1. link
    local = f"http://127.0.0.1:{args.port}"
    remote = args.server.rstrip("/") if args.server else None
    ondevice = None
    if args.link == "device":  # the app generates by itself: no server, the cable only carries the fps log
        if remote:
            print("Note: --server is ignored in a session on the headset.")
            remote = None
        ondevice = push_package(adb, args, package)  # what is missing of the model, and this session's settings
        if ondevice is None:
            return 1
        url, host = None, None
        print(f"on the headset: {ondevice.get('model')} ({ondevice.get('backend')}, {ondevice.get('precision')}, "
              f"encoder {ondevice.get('encoder')}), no edge server. Keep the cable plugged in: it carries the fps log.")
    elif remote:
        if args.link != "wifi":
            print("--server needs the wifi link: the USB tunnel only reaches this PC.")
            return 1
        if not server_answers(remote):
            print(f"No edge server answers at {remote}. Start it on that PC, reachable from the network:\n"
                  f"  python -m edge.server --host 0.0.0.0 --save-meshes benchmarks/results/edge_meshes ...")
            return 1
        if args.server_args != DEFAULT_SERVER_ARGS:
            print("Note: --server-args is ignored with --server (the server is already running there).")
        url, host = remote, None
        if not write_server_address(adb, url):  # also removes the USB tunnel
            return 1
        print(f"link: Wi-Fi to the edge server on another PC, {url}. Keep the cable plugged in: it carries the fps "
              f"log.")
    elif args.link == "usb":
        r = adb.run("reverse", f"tcp:{args.port}", f"tcp:{args.port}")
        if r.returncode != 0:
            print(f"adb reverse failed: {r.stderr.strip()}")
            return 1
        adb.shell("rm", "-f", f"{app_files_dir(package)}/{OVERRIDE_FILE}")
        host, url = "127.0.0.1", local
        print(f"link: USB cable (adb reverse), the app uses {url}")
    else:
        ip = address_for_headset(adb, args)
        if ip is None:
            return 1
        url = f"http://{ip}:{args.port}"
        if not write_server_address(adb, url):  # also removes the USB tunnel
            return 1
        host = "0.0.0.0"
        print(f"link: Wi-Fi, the app uses {url}. Keep the cable plugged in: it only carries the fps log.")
    if not ondevice:  # a model active on the headset would not ask this session's server
        use_edge_server(adb, package, restart=args.no_restart)
    reserve = None
    if (args.reserve or args.split) and not ondevice:
        if reserve_model(args) is None:
            if args.split:  # without it the edge would make the meshes: another measure
                print("The headset cannot generate from this server: it needs MeshInPainting or MeshPad with --batch.")
                return 1
            print("No reserve on the headset: it needs MeshInPainting or MeshPad with --batch on the server.")
        else:
            reserve = push_reserve(adb, args, package)
            if reserve is None:
                if args.split or args.edge_off_after is not None:  # the session is about what the headset does
                    return 1
                print("No reserve on the headset this time (the reason is above): the session goes on with the edge server only.")

    simulated = args.simulated
    if simulated and (ondevice or (reserve or {}).get("split")):
        print("--simulated is ignored: the headset makes its meshes by itself, there is no edge to share.")
        simulated = 0
    if simulated and "--no-quality" not in shlex.split(args.server_args):
        # the Edge of the measures (benchmarks/headsets.py): the accuracy takes 0.1 s of the server's processor for each mesh, and
        # those of sixty headsets would take it from the decoder's passes
        args.server_args += " --no-quality"

    dest = QUEST_RESULTS / f"{dt.datetime.now():%Y%m%d_%H%M%S}_{args.link}"
    dest.mkdir(parents=True, exist_ok=True)
    print(f"session folder: {dest}", flush=True)  # EdgeControl deletes it when the session is ended without saving
    offset_start = clock_offset(adb)
    if offset_start is not None:
        print(f"headset clock - PC clock: {offset_start:+.2f} s (stored; the summary corrects for it)")
    def other_clock(when: str) -> Optional[float]:  # a server on another PC stamps its rows with its own clock
        shift = server_clock_offset(remote or local) if remote or tunnelled else None
        if shift is not None and when == "start":
            print(f"server clock - PC clock: {shift:+.2f} s (stored; the summary corrects for it)")
        return shift

    tunnelled = False  # the session's server runs on another PC, behind edge.remote
    server_offset_start = other_clock("start")

    # 2. server, with a log of its own when this session starts it. The app is restarted now (it reads the server
    # address at start): its loading screen shows what the server is doing (loading the model, encoding the scene's
    # sketches) and it asks for no object before the server is ready. On the headset alone it starts at step 3, and so
    # with simulated headsets: it asks as soon as the server is ready, and they must be at work before
    started_early = not args.no_restart and not ondevice and not simulated
    app = None  # what the app got when it opened (its job threads), for session.json
    if not args.no_restart:
        adb.shell("am", "force-stop", package)
        if started_early:
            app = open_app(adb, package)
            print("Until the edge server is ready the app shows what the server is doing.")
    server_log, outage = dest / "edge_requests.csv", None
    if remote or ondevice:
        pass  # running on the other PC, or no server at all
    elif server_answers(local):
        if args.link == "wifi" and not server_answers(url):
            print("An edge server is running but only for this PC (127.0.0.1): stop it (close its window, or "
                  "«Ferma server» in EdgeControl), then run this again.")
            return 1
        print(running_server_text(server_health(local)))
    else:
        cmd = server_command(args, host, "--log-csv", str(server_log), "--save-meshes", str(dest / "meshes"))
        print("Starting the edge server: " + " ".join(cmd[2:]))
        start_server = lambda: subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL)  # noqa: E731
        outage = EdgeOutage(start_server(), start_server, args.edge_off_after, args.edge_back_after)
        if not wait_for_server(local, SERVER_START_S, outage.proc):
            print("The edge server did not start: see the messages above.")
            outage.stop()
            return 1
        tunnelled = bool(args.edge_ssh)
        if tunnelled:
            server_offset_start = other_clock("start")
            outage.last_look = lambda: last_look(local, server_log, dest / "meshes")
    if outage is None and args.edge_off_after is not None:
        print("Note: --edge-off-after is ignored, this session did not start the server.")
    others = None
    if simulated:
        wait_for_scene(remote or local)
        others = SimulatedHeadsets(remote or local, simulated, args.simulated_room_s, dest, bool((reserve or {}).get("help")))
        if not others.warm_up():
            print("The simulated headsets stopped by themselves: see the messages above.")
            if outage:
                outage.stop()
            return 1

    # 3. fps and the app's progress lines from here: the app started at step 2 asks for the objects in view as soon as
    # the server has prepared the scene's sketches, which may come a moment before this script sees it (the report
    # keeps the rows after `started` only, as before)
    def relink() -> None:  # a restarted USB link also loses the tunnel to the server
        if args.link == "usb":
            adb.run("wait-for-device", timeout=120)
            adb.run("reverse", f"tcp:{args.port}", f"tcp:{args.port}")

    fps = FpsRecorder(adb, dest / "fps.csv", package, on_drop=relink)
    fps.start()
    on_done = None
    if args.link == "device":  # each mesh comes to the PC as soon as it is done, with its accuracy
        warm_up_quality(args.scene)
        def on_done(e: dict) -> dict:
            path = pull_object_mesh(adb, package, e["object"], dest / "meshes")
            if path is not None:
                q = object_quality(path, args.scene)
                e = {**e, "mesh": f"meshes/{path.name}", "fscore": q["fscore@0.01"] if q else None}
            return e
    # objects requested / done / failed, printed as they happen and written to events.jsonl for EdgeControl
    progress = ProgressPrinter(adb, events=dest / "events.jsonl", on_done=on_done,
                               on_event=outage.event if outage else None)
    progress.start()
    set_wear_sensor(adb, on=False)
    print("Wear sensor off until the end of the session: the headset keeps running when put down "
          "(leave it facing the objects).")

    if not ondevice and not wait_for_scene(remote or local):
        print("Some sketches are not ready yet: the app keeps showing what the edge server is doing until they "
              "are.")
    info = {} if ondevice else server_health(remote or local)  # what serves it: at the end it may be off

    # 4. the session: on the headset alone, a fresh start of the app now
    started = time.time()
    if not args.no_restart and not started_early:
        app = open_app(adb, package, restart=True)
    elif args.no_restart and (app_threads(adb, package) or {}).get("job_threads") == 1:
        print(ONE_THREAD)
    if (ondevice or reserve or {}).get("all_objects"):
        print("\nThe headset generates every object one after the other, wherever it looks: it can rest facing them.")
    else:
        print("\nPut on the headset and look around the room: first all objects in view, then away and back.")
    print("Press Enter here to end the session.\n")

    stop = threading.Event()

    def report_fps():
        while not stop.wait(10):
            row = fps.last_app
            if row and time.time() - fps.last_app_at > 15:
                print(f"[session] {time.time() - started:4.0f} s, no fps from the app for "
                      f"{time.time() - fps.last_app_at:.0f} s: closed, in standby, or the headset is asking something",
                      flush=True)
            elif row:
                print(f"[session] {time.time() - started:4.0f} s, app fps {row['fps']}/{row['fps_target']}",
                      flush=True)
            else:
                print(f"[session] {time.time() - started:4.0f} s, no fps line from the app yet "
                      f"({fps.rows} from other processes)"
                      + (": the headset is probably in standby, press its power button or put it on"
                         if time.time() - started > 30 else ""), flush=True)

    threading.Thread(target=report_fps, daemon=True).start()
    early = drop_early_input()
    if early:
        print(f"[session] {early} Enter sent while the session was starting: ignored. "
              "Press Enter again to end the session.", flush=True)
    ended_by = wait_for_end()
    ended = time.time()
    print(f"[session] ended by {ended_by} after {ended - started:.1f} s", flush=True)
    if others:
        others.stop()
    stop.set()
    fps.stop()
    progress.stop()
    wait_for_headset(adb)  # the sensor and the files need it
    app = {**(app or {}), **(app_threads(adb, package) or {})}  # the app may have opened late, or been opened by hand
    set_wear_sensor(adb, on=True)
    print("Wear sensor back on.")

    # 5. results
    offset_end = clock_offset(adb)
    server_offset_end = other_clock("end")
    if remote:
        shift = server_offset_start if server_offset_start is not None else 0.0
        try:
            n = fetch_server_rows(remote, started + shift - 5, server_log)
            print(f"fetched {n} rows of the server log from {remote}")
            set_simulated_aside(dest)  # before the meshes, which are fetched by row
            print(f"fetched {fetch_meshes(remote, server_log, dest / 'meshes')} meshes")
        except OSError as e:
            print(f"Could not fetch the server log from {remote}: {e}")
    elif outage:
        outage.stop()
    elif not ondevice:
        print(f"copied {copy_server_rows(SERVER_LOG, server_log, started, ended)} rows of the server log")
    if others:
        set_simulated_aside(dest)
    pull_files(adb, package, dest, names=ONDEVICE_RESULTS if ondevice else RESULT_FILES,
               optional=RESULT_FILES if ondevice else (*ONDEVICE_RESULTS, *RESERVE_RESULTS))
    utc_offset = headset_utc_offset(adb)
    if ondevice or reserve:
        n = pull_ondevice_meshes(adb, package, dest / "meshes", started + (offset_start or 0.0), utc_offset)
        print(f"copied {n} meshes generated on the headset")
    model = adb.shell("getprop", "ro.product.model")
    session = {"label": args.label.strip(), "link": args.link, "server_url": url, "package": package, "headset": model,
               "started_pc": started, "ended_pc": ended,
               "clock_offset_s": {"start": offset_start, "end": offset_end},
               "headset_utc_offset_s": utc_offset,
               "server_args": "(server on another PC)" if remote else "(no server)" if ondevice else args.server_args,
               "app_restarted": not args.no_restart, "fps_rows": fps.rows,
               "ended_by": ended_by, "early_enters_ignored": early}
    if app:
        session["app"] = app
    if ondevice:
        session["ondevice"] = ondevice
    if reserve:
        session["reserve"] = reserve
    if others:
        session["simulated"] = {"headsets": simulated, "room_s": args.simulated_room_s}
    if outage and outage.off_at:
        session["edge_off"] = {"off_pc": outage.off_at, "back_pc": outage.back_at}
    if info:
        session["server"] = {k: info.get(k) for k in ("label", "backend", "model", "variant", "device", "device_name",
                                                      "precision", "points", "budget_s", "objects", "max_batch", "rows",
                                                      "turns") if k in info}
    if remote or tunnelled:
        session.update(server_remote=True, server_clock_offset_s={"start": server_offset_start,
                                                                   "end": server_offset_end})
    (dest / "session.json").write_text(json.dumps(session, indent=2), encoding="utf-8")
    out = write_report(dest)
    print(f"\nsaved in {dest}")
    print(f"summary: {out}")
    try:
        from benchmarks import measures
        measures.write(QUEST_RESULTS, measures.TABLE)
        print(f"measures table: {measures.TABLE}")
    except OSError as e:  # open in Excel, most likely
        print(f"measures table not updated ({e}): close it, then python -m benchmarks.measures")
    return 0


def add_ondevice_options(p) -> None:
    """How the model runs on the headset: the options of `ondevice push`, taken by `session device` too."""
    p.add_argument("--model", default="meshpad", choices=tuple(ONDEVICE_MODELS),
                   help="meshpad or meshinpainting (from the objects' sketches), meshanything (MeshAnything V2) or "
                        "fastmesh (FastMesh), from their points")
    p.add_argument("--backend", default=None, choices=("auto", "gpu", "cpu"),
                   help="where the headset runs the decoder (default auto: the app chooses for the model, "
                        "OnDeviceSettings.Choose)")
    p.add_argument("--encoder-backend", default=None, choices=("auto", "gpu", "cpu"),
                   help="where the headset runs the encoder, when it is not where it runs the decoder (--backend)")
    p.add_argument("--encoder-workers", type=int, default=0, metavar="N",
                   help="worker threads while the encoder runs on the headset CPU (0: all; 1 froze the headset on 14 Dec 2026)")
    p.add_argument("--encode-again", action="store_true",
                   help="sketch models: encode also the sketches the headset keeps from an earlier run (to measure the encoder)")
    p.add_argument("--gpu-bench", action="store_true",
                   help="also measure the GPU's own time for a sketch and for whole decoder passes (ondevice_load.csv), "
                        "and encode the sketches again")
    p.add_argument("--all-objects", action="store_true",
                   help="generate every object one after the other, in view or not (no need to look at them): the "
                        "model on the headset, also with session usb|wifi --split")
    p.add_argument("--precision", default=None, choices=("auto", "fp16", "fp32"),
                   help="decoder weights in memory: fp16 (half the memory, converted at every use) or fp32 "
                        "(default auto: fp32 on the CPU, fp16 on the GPU)")
    p.add_argument("--encoder", default="start", choices=("start", "demand", "pc"),
                   help="encoder of the sketches (MeshPad) or of the points (MeshAnything V2, FastMesh: with their "
                        "normals): on the headset at start for every object (then freed), on the headset at each "
                        "request (kept in memory), or computed on this PC (--scene; points models: from the input the "
                        "edge server prepares)")
    p.add_argument("--no-speculator", action="store_true", help="MeshPad: one token per decoder pass")
    p.add_argument("--sync-readback", action="store_true",
                   help="wait for the GPU on the main thread: faster generation, frames held up to ~50 ms")
    p.add_argument("--max-new-tokens", type=int, default=4000, help="token limit of a mesh (default 4000)")
    p.add_argument("--time-budget-s", type=float, default=300, help="give up on a mesh after this (default 300)")
    p.add_argument("--attempts", type=int, default=3,
                   help="MeshPad: sequences that do not decode are sampled again (MeshAnything V2, FastMesh: one, "
                        "as the server)")
    p.add_argument("--seed", type=int, default=0,
                   help="first seed of MeshPad's sampling; points models: the seed of the server's repeated points "
                        "(FastMesh: of its sampling too)")
    p.add_argument("--scene", default="demo_room", help="scene of the objects for --encoder pc")
    p.add_argument("--objects", default="", help="only these object ids (comma-separated), e.g. box_01; default all")
    p.add_argument("--export", action="store_true", help="package the model on this PC first, if needed")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000, help="edge server port (default 8000)")
    ap.add_argument("--edge-ssh", default=None, metavar="USER@HOST:PATH",
                    help="usb|wifi --serve and session usb|wifi: the edge server runs on that PC (Linux, Docker), in the "
                         "repository at PATH, and this PC relays it through SSH; password in EDGE_SSH_PASSWORD, or asked")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="is the headset ready?")
    p = sub.add_parser("install", help="install the .apk built by Unity")
    p.add_argument("--apk", default=None, help=f"path of the .apk (default {APK.relative_to(ROOT)})")
    p.add_argument("--run", action="store_true", help="start the app after installing it")
    p = sub.add_parser("start", help="open the app on the headset")
    p.add_argument("--restart", action="store_true", help="close it first, so that it reads its files again")
    for name, text in (("usb", "reach the server through the USB cable"), ("wifi", "reach the server over Wi-Fi")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--serve", action="store_true", help="then start the edge server in this window")
        p.add_argument("--server-args", default="--mock-delay-s 2", help="options for edge.server (default: mock, 2 s)")
        if name == "wifi":
            p.add_argument("--ip", default=None, help="this PC's address to give the headset (default: detected)")
    sub.add_parser("logs", help="live Unity logs from the headset")
    sub.add_parser("pull", help="copy the CSV timings from the headset")
    p = sub.add_parser("ondevice", help="a model that runs on the headset itself, with no server")
    p.add_argument("action", choices=("push", "off", "status", "clear", "export"),
                   help="push: copy the package and the settings (the app then generates by itself); off: back to "
                        "the edge server (usb, wifi and session usb|wifi do it by themselves); status; clear: remove "
                        "the model files; export: only package it on this PC")
    add_ondevice_options(p)
    p = sub.add_parser("prepare", help="install the app and copy every model packaged on this PC to the headset")
    p.add_argument("--apk", default=None, help=f"path of the .apk (default {APK.relative_to(ROOT)})")
    p.add_argument("--pc-only", action="store_true", help="only say what this PC has ready (no headset needed)")
    p = sub.add_parser("session", help="one measured session: link, server, fps, results and summary")
    p.add_argument("--label", default="", help="a name for the measure, e.g. 'Claudia, Quest 3': stored in the "
                                               "session and in benchmarks/results/misure.csv")
    p.add_argument("link", choices=("usb", "wifi", "device"),
                   help="how the app reaches the edge server; device = the app generates by itself (the model is "
                        "copied and set up as by ondevice push, with the options below)")
    p.add_argument("--server-args", default=DEFAULT_SERVER_ARGS, help="options for edge.server (default: mock, 2 s)")
    p.add_argument("--server", default=None,
                   help="wifi: use the edge server already running on another PC, e.g. http://192.168.1.50:8000")
    p.add_argument("--ip", default=None, help="wifi: this PC's address to give the headset (default: detected)")
    p.add_argument("--no-restart", action="store_true", help="do not restart the app at the start of the session")
    p.add_argument("--simulated", type=int, default=0, metavar="N",
                   help="usb|wifi: N simulated headsets share the edge with the real one, asking for the scene's objects at the "
                        "instants of the recorded sessions (benchmarks.headsets); the app opens when they are at work")
    p.add_argument("--simulated-room-s", type=float, default=120, metavar="S",
                   help="their mean time in a room, between half and one and a half times as much (default 120)")
    p.add_argument("--reserve", action="store_true",
                   help="MeshInPainting or MeshPad with --batch: the headset finishes the meshes by itself if the edge is "
                        "lost (copies the model's decoder there, 343 or 709 MB, the first time)")
    p.add_argument("--help-from-headset", action="store_true",
                   help="with --reserve and MeshInPainting: also when the edge is full, the headset finishes by itself an object left half-way; "
                        "so do the simulated ones")
    p.add_argument("--split", action="store_true",
                   help="MeshInPainting or MeshPad with --batch: the edge only encodes the sketches, the headset generates "
                        "every mesh")
    p.add_argument("--frame-ms", type=float, default=4, help="the model on the headset: main-thread time per frame to queue its work (0: no limit)")
    p.add_argument("--edge-off-after", type=float, default=None, metavar="S",
                   help="kill the server S seconds after the first object is asked for, to see the headset go on")
    p.add_argument("--edge-back-after", type=float, default=None, metavar="S", help="and start it again S seconds later")
    add_ondevice_options(p.add_argument_group("session device", "the model on the headset, as for ondevice push"))
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    adb_path = find_adb()
    if adb_path is None:
        print("adb not found. It comes with Unity's Android Build Support (Unity Hub > Installs > Add modules), "
              "with Meta Quest Developer Hub or with the Android platform-tools (Linux: sudo apt install adb; then, "
              "if it says 'no permissions', add a udev rule for vendor 2833). " + f"See {GUIDE}")
        return 1
    commands = {"check": cmd_check, "install": cmd_install, "usb": cmd_usb, "wifi": cmd_wifi, "logs": cmd_logs,
                "pull": cmd_pull, "ondevice": cmd_ondevice, "session": cmd_session, "prepare": cmd_prepare,
                "start": cmd_start}
    return commands[args.command](Adb(adb_path), args)


if __name__ == "__main__":
    sys.exit(main())
