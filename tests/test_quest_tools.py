"""Quest helpers: project settings parsing, adb discovery, LAN addresses (no headset needed)."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("quest", ROOT / "tools" / "quest" / "quest.py")
quest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(quest)

SETTINGS = """PlayerSettings:
  productName: OnDemandMeshVR
  applicationIdentifier:
    Android: com.example.ondemand
    Standalone: com.example.desktop
  buildNumber:
    Standalone: 0
  AndroidMinSdkVersion: 32
  AndroidTargetSdkVersion: 34
"""


def test_project_android_settings():
    assert quest.project_android_settings(SETTINGS) == ("com.example.ondemand", 32)
    assert quest.project_android_settings(SETTINGS.replace("\n", "\r\n")) == ("com.example.ondemand", 32)
    assert quest.project_android_settings("nothing here") == (None, None)


def test_real_project_has_a_package_name():
    package, min_sdk = quest.project_android_settings()
    assert package and "." in package and min_sdk


def test_app_files_dir_is_persistent_data_path():
    assert quest.app_files_dir("com.a.b") == "/sdcard/Android/data/com.a.b/files"


def test_override_file_name_matches_unity():
    cs = (ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "Scripts" / "EdgeClient.cs").read_text(encoding="utf-8")
    assert f'ServerOverrideFile = "{quest.OVERRIDE_FILE}"' in cs


def test_find_adb_returns_an_existing_file_or_none():
    path = quest.find_adb()
    assert path is None or Path(path).exists()


def test_lan_addresses_exclude_loopback():
    from edge.netinfo import lan_ipv4_addresses

    for ip in lan_ipv4_addresses():
        assert not ip.startswith(("127.", "169.254.")) and ip.count(".") == 3


def test_apk_path_matches_the_unity_build_script():
    cs = (ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "Editor" / "QuestBuild.cs").read_text(encoding="utf-8")
    assert f'OutputFile = "{quest.APK.name}"' in cs
    assert quest.APK.parent.name == "Builds"  # Builds/ is git-ignored by unity/.gitignore


def test_quest_build_script_lowers_the_minimum_api_level_to_29():
    cs = (ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "Editor" / "QuestBuild.cs").read_text(encoding="utf-8")
    assert "AndroidApiLevel29" in cs


class _FakeAdb:
    def __init__(self, outputs):
        self.outputs = list(outputs)

    def shell(self, *args):
        return self.outputs.pop(0)


def test_clock_offset_uses_headset_date(monkeypatch):
    clock = iter([100.0, 100.2, 200.0, 200.1])  # PC time before/after each adb call
    monkeypatch.setattr(quest.time, "time", lambda: next(clock))
    off = quest.clock_offset(_FakeAdb(["114.2", "214.15"]), samples=2)
    assert off == 14.1  # second sample: shortest round trip, midpoint 200.05


def test_clock_offset_without_a_number_is_none():
    assert quest.clock_offset(_FakeAdb(["date: bad format"] * 3), samples=3) is None


def test_copy_server_rows_keeps_the_session_window(tmp_path):
    src, dest = tmp_path / "log.csv", tmp_path / "out.csv"
    src.write_text("timestamp,object_id\n2026-11-11T11:00:00.000,a\n2026-11-11T11:05:00.000,b\n"
                   "2026-11-11T11:20:00.000,c\n", encoding="utf-8")
    start = quest.dt.datetime(2026, 11, 11, 11, 1).timestamp()
    end = quest.dt.datetime(2026, 11, 11, 11, 10).timestamp()
    assert quest.copy_server_rows(src, dest, start, end) == 1
    assert dest.read_text(encoding="utf-8").splitlines()[1].endswith(",b")


def test_session_command_line_as_edgecontrol_builds_it():
    # EdgeControl passes the server's options as one "--server-args=..." argument (a value that starts with "--" must be
    # glued to its option for argparse)
    args = quest.build_parser().parse_args(["--port", "8000", "session", "usb", "--no-restart",
                                            "--server-args=--backend mock --mock-delay-s 2"])
    assert (args.command, args.link, args.no_restart, args.port) == ("session", "usb", True, 8000)
    assert args.server_args == "--backend mock --mock-delay-s 2"
    remote = quest.build_parser().parse_args(["session", "wifi", "--ip", "192.168.1.5", "--server", "http://192.168.1.50:8000"])
    assert (remote.ip, remote.server) == ("192.168.1.5", "http://192.168.1.50:8000")


def test_adb_candidates_for_each_system(tmp_path):
    hub = tmp_path / "Unity" / "Hub" / "Editor" / "6000.3.26f1" / "Editor" / "Data" / "PlaybackEngines" / \
        "AndroidPlayer" / "SDK" / "platform-tools"
    hub.mkdir(parents=True)
    (hub / "adb").write_text("")
    linux = quest.adb_candidates("linux", home=tmp_path, env={"ANDROID_HOME": "/opt/sdk"})
    assert linux[0] == Path("/opt/sdk/platform-tools/adb")           # an SDK named in the environment first
    assert linux[1] == hub / "adb"                                    # then Unity's own adb
    assert linux[2] == tmp_path / "Android" / "Sdk" / "platform-tools" / "adb"
    windows = quest.adb_candidates("win32", home=tmp_path, env={"LOCALAPPDATA": str(tmp_path / "Local")})
    assert all(p.name == "adb.exe" for p in windows)
    assert tmp_path / "Local" / "Android" / "Sdk" / "platform-tools" / "adb.exe" in windows
    mac = quest.adb_candidates("darwin", home=tmp_path, env={})
    assert mac[0] == tmp_path / "Library" / "Android" / "sdk" / "platform-tools" / "adb"
    assert windows[-1] == quest.ROOT / "tools" / "platform-tools" / "adb.exe"  # the project's copy comes last


def test_headset_utc_offset():
    assert quest.headset_utc_offset(_FakeAdb(["+0100"])) == 3600
    assert quest.headset_utc_offset(_FakeAdb(["-0530"])) == -(5 * 3600 + 30 * 60)
    assert quest.headset_utc_offset(_FakeAdb(["date: unknown option"])) is None


def test_server_clock_offset_without_a_server_is_none():
    assert quest.server_clock_offset("http://127.0.0.1:9", samples=1) is None


def test_pull_ondevice_meshes_takes_only_this_sessions_files(tmp_path):
    import datetime as dt
    import subprocess

    class Adb:
        pulled = []

        def run(self, *args, timeout=60):
            if args[:2] == ("shell", "ls"):
                names = "20261124_115959_box_01_a1.obj\n20261124_120005_box_01_a1.obj\n" \
                        "20261124_120310_lamp_01_a2.obj\nnotes.txt\n"
                return subprocess.CompletedProcess(args, 0, names, "")
            if args[0] == "pull":
                Adb.pulled.append(args[1].rsplit("/", 1)[1])
                return subprocess.CompletedProcess(args, 0, "", "")
            raise AssertionError(args)

    start = dt.datetime(2026, 11, 24, 12, 0, 6, tzinfo=dt.timezone(dt.timedelta(hours=1))).timestamp()
    n = quest.pull_ondevice_meshes(Adb(), "com.x", tmp_path / "meshes", start, 3600)
    assert n == 2 and Adb.pulled == ["20261124_120005_box_01_a1.obj", "20261124_120310_lamp_01_a2.obj"]  # 2 s margin


def test_session_device_and_ondevice_commands_parse():
    args = quest.build_parser().parse_args(["session", "device"])
    assert args.link == "device"
    for action in ("push", "off", "status", "clear", "export"):
        assert quest.build_parser().parse_args(["ondevice", action]).action == action


class _Headset:
    """A fake adb with the app's data folder (remote path -> text): what quest.py reads, writes and runs there. The app
    opens as on the Quest 2 (measured on 23 December 2026): Unity makes one job thread less than the big cores it finds as
    it starts, unless it is given the number: three when the headset is awake. While it sleeps the app waits, and as it
    wakes up may find itself in the background, with one. Nothing opens while the error window of another app is there."""

    def __init__(self, files=None, running=True, sizes=None, asleep=False, error_window=False):
        self.path = "adb"
        self.files = {"/dev/cpuset/immersive/cpus": "4-6\n", **(files or {})}
        self.sizes = dict(sizes or {})
        self.running, self.asleep, self.error_window = running, asleep, error_window
        self.job_threads, self.on_waking = 2, None
        self.calls = []

    def opens(self, command):
        asked = re.search(r"-job-worker-count (\d+)", command)
        if not self.error_window:
            self.running = True
            self.job_threads = 0 if self.asleep else int(asked[1]) if asked else 3
            self.on_waking = (int(asked[1]) if asked else 1) if self.asleep else None

    def run(self, *args, timeout=60):
        import subprocess
        self.calls.append(args)
        out, code = "", 0
        if args[:2] == ("shell", "cat") and args[2].startswith("/proc/"):
            if self.running:
                out = "Cpus_allowed_list:\t4-6\nUnityMain\nCloudJob.Worker\n" + "".join(
                    f"Job.Worker {i}\n" for i in range(self.job_threads))
        elif args[:2] == ("shell", "cat"):
            code, out = (0, self.files[args[2]]) if args[2] in self.files else (1, "")
        elif args[:3] == ("shell", "am", "force-stop"):
            self.running = False
        elif args[:3] == ("shell", "am", "start") or args[:2] == ("shell", "monkey"):
            self.opens(" ".join(args))
        elif args[:3] == ("shell", "am", "broadcast") and args[-1].endswith("CLOSE_SYSTEM_DIALOGS"):
            self.error_window = False
        elif args == ("shell", "input", "keyevent", "KEYCODE_WAKEUP"):
            self.asleep = False
            if self.on_waking:
                self.job_threads, self.on_waking = self.on_waking, None
        elif args[0] == "pull":
            code = 1  # the app has written nothing
        elif args[:2] == ("shell", "rm"):
            for path in args[2:]:
                self.files.pop(path, None)
        elif args[:2] == ("shell", "pidof"):
            out = "4242\n" if self.running else ""
        elif args[:2] == ("shell", "stat"):
            out = str(self.sizes.get(args[-1], ""))
        elif args[:2] == ("shell", "pm"):
            out = f"package:{args[-1]}\n"
        elif args[0] == "push":
            self.files[args[2]] = Path(args[1]).read_text(encoding="utf-8")
        return subprocess.CompletedProcess(args, code, out, "")

    def shell(self, *args):
        return self.run("shell", *args).stdout.strip()

    def device(self):
        return "device", "1WMHH000000000"


PACKAGE = quest.project_android_settings()[0]
ONDEVICE_JSON = f"{quest.app_files_dir(PACKAGE)}/{quest.ONDEVICE_FILE}"


def _restarts(headset):
    return [c for c in headset.calls if c[1:3] == ("am", "force-stop")]


def _starts(headset):
    """Where in its calls the app was opened."""
    return [i for i, c in enumerate(headset.calls) if c[1:3] == ("am", "start")]


def test_the_app_has_its_job_threads_also_when_the_headset_sleeps():
    """Unity counts the cores once, as the app starts. A session opened it while the headset, put down to click on
    «Avvia sessione», was asleep: one job thread for the whole session, which the model kept busy while the frames waited
    behind it, 15-23 fps instead of 72 (23 December 2026)."""
    for asleep in (False, True):
        headset = _Headset(running=False, asleep=asleep)
        quest.start_app(headset, PACKAGE)
        assert quest.app_threads(headset, PACKAGE) == {"job_threads": 2, "cores": "4-6"}, asleep


def test_job_threads_leave_one_core_to_the_frames():
    for cores, threads in (("4-6", 2), ("2-5", 3), ("0-3,7", 4), ("4,5,6", 2)):
        assert quest.job_threads(_Headset({"/dev/cpuset/immersive/cpus": cores + "\n"})) == threads, cores
    # the small cores do not count, as for Unity: the first three are what it did on the Quest 2 (masks 0x70, 0xf0, 0x8f)
    capacities = {"/sys/devices/system/cpu/cpu[0-9]*/cpu_capacity": "351\n351\n351\n351\n871\n871\n871\n1024\n"}
    for cores, threads in (("4-6", 2), ("4-7", 3), ("0-3,7", 1), ("0-6", 2)):
        assert quest.job_threads(_Headset({"/dev/cpuset/immersive/cpus": cores + "\n", **capacities})) == threads, cores
    unknown = _Headset({"/dev/cpuset/immersive/cpus": ""}, running=False)  # another headset: Unity counts by itself
    assert quest.job_threads(unknown) is None
    quest.start_app(unknown, PACKAGE)
    assert len(_starts(unknown)) == 1 and "job-worker" not in " ".join(unknown.calls[_starts(unknown)[0]])


def test_the_app_is_opened_through_its_real_activity():
    settings = quest.PROJECT_SETTINGS.read_text(encoding="utf-8")
    activity = {"1": "com.unity3d.player.UnityPlayerActivity", "2": "com.unity3d.player.UnityPlayerGameActivity"}
    assert quest.ACTIVITY == activity[re.search(r"androidApplicationEntry: (\d)", settings)[1]]


def test_the_error_window_of_another_app_does_not_keep_the_app_closed():
    """com.oculus.presence, a service of Meta's, stops by itself now and then: until its error window is closed the headset
    opens no app. The third session of 23 December started like that: the user closed it and opened the app by hand."""
    headset = _Headset(running=False, error_window=True)
    quest.start_app(headset, PACKAGE)
    assert quest.app_threads(headset, PACKAGE)


def _no_waiting(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(quest.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(quest.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return now


def test_an_app_that_opened_badly_is_opened_again(monkeypatch, capsys):
    class WrongOnce(_Headset):  # one job thread the first time
        def opens(self, command):
            super().opens(command)
            if len(_starts(self)) == 1:
                self.job_threads = 1

    class LostOnce(_Headset):  # an error window came just before the first request
        def opens(self, command):
            if len(_starts(self)) > 1:
                super().opens(command)

    _no_waiting(monkeypatch)
    for headset in (WrongOnce(running=False), LostOnce(running=False)):
        app = quest.open_app(headset, PACKAGE)
        assert app == {"job_threads": 2, "cores": "4-6", "opened_again": True}, type(headset)
        assert len(_starts(headset)) == 2 and "once more" in capsys.readouterr().out

    class AlwaysWrong(_Headset):
        def opens(self, command):
            super().opens("-job-worker-count 1")

    headset = AlwaysWrong(running=False)
    assert quest.open_app(headset, PACKAGE)["job_threads"] == 1
    assert len(_starts(headset)) == 2 and "15-23 fps" in capsys.readouterr().out  # not for ever

    headset = _Headset(running=False, asleep=True)
    assert quest.open_app(headset, PACKAGE) == {"job_threads": 2, "cores": "4-6"} and len(_starts(headset)) == 1
    assert "2 job threads" in capsys.readouterr().out


def test_an_app_that_does_not_open_is_said(monkeypatch, capsys):
    class Holding(_Headset):  # a message that only who wears the headset can close, as the play area's
        def opens(self, command):
            pass

    now = _no_waiting(monkeypatch)
    assert quest.open_app(Holding(running=False), PACKAGE) is None
    assert now[0] < 15 and "Put it on" in capsys.readouterr().out


def test_pointing_the_app_at_a_server_turns_the_model_on_the_headset_off():
    headset = _Headset({ONDEVICE_JSON: '{"model": "meshpad"}\n'})
    assert quest.use_edge_server(headset, PACKAGE)
    assert ONDEVICE_JSON not in headset.files
    assert len(_restarts(headset)) == 1  # it was running with the model: restarted, so that it asks the server
    assert not quest.use_edge_server(headset, PACKAGE)  # already on the server: nothing removed or restarted
    assert len(_restarts(headset)) == 1


def test_every_server_link_brings_the_app_back_to_the_edge_server(monkeypatch):
    monkeypatch.setattr(quest, "lan_ipv4_addresses", lambda: ["192.168.1.5"])
    for argv in (["usb"], ["wifi"], ["--port", "8001", "wifi", "--ip", "192.168.1.50"]):  # the last: another PC
        headset = _Headset({ONDEVICE_JSON: '{"model": "meshpad"}'}, running=False)
        args = quest.build_parser().parse_args(argv)
        assert {"usb": quest.cmd_usb, "wifi": quest.cmd_wifi}[args.command](headset, args) == 0, argv
        assert ONDEVICE_JSON not in headset.files, argv
        assert not _restarts(headset), argv  # the app was not running: nothing to restart


WLAN0 = ("10: wlan0    inet 192.168.1.40/24 brd 192.168.1.255 scope global wlan0\\       "
         "valid_lft forever preferred_lft forever")  # the Quest 2's `ip -4 -o addr show wlan0`


class _HeadsetOnWifi(_Headset):
    def __init__(self, wlan0=WLAN0, **kw):
        super().__init__(**kw)
        self.wlan0 = wlan0

    def run(self, *args, timeout=60):
        if args[:2] == ("shell", "ip"):
            import subprocess
            self.calls.append(args)
            return subprocess.CompletedProcess(args, 0, self.wlan0 + "\n", "")
        return super().run(*args, timeout=timeout)


def test_wifi_gives_the_headset_this_pc_address_on_its_network(monkeypatch):
    # 18 Dec 2026: a VPN owned the default route, the headset was given the VPN's address and found no server
    monkeypatch.setattr(quest, "lan_ipv4_addresses", lambda: ["10.8.0.6", "192.168.1.20"])
    override = f"{quest.app_files_dir(PACKAGE)}/{quest.OVERRIDE_FILE}"
    headset = _HeadsetOnWifi(running=False)
    assert quest.cmd_wifi(headset, quest.build_parser().parse_args(["wifi"])) == 0
    assert headset.files[override].strip() == "http://192.168.1.20:8000"
    headset = _HeadsetOnWifi(wlan0="", running=False)  # the headset has no Wi-Fi address: the default route's, as before
    assert quest.cmd_wifi(headset, quest.build_parser().parse_args(["wifi"])) == 0
    assert headset.files[override].strip() == "http://10.8.0.6:8000"
    headset = _HeadsetOnWifi(running=False)  # --ip still wins (a server on another PC)
    assert quest.cmd_wifi(headset, quest.build_parser().parse_args(["wifi", "--ip", "192.168.1.50"])) == 0
    assert headset.files[override].strip() == "http://192.168.1.50:8000"


def test_wifi_session_gives_the_headset_this_pc_address_on_its_network(monkeypatch):
    import pytest

    class Reached(Exception):
        pass

    def server_mode(adb, package, restart=True):
        raise Reached  # the address is written: far enough

    monkeypatch.setattr(quest, "lan_ipv4_addresses", lambda: ["10.8.0.6", "192.168.1.20"])
    monkeypatch.setattr(quest, "use_edge_server", server_mode)
    headset = _HeadsetOnWifi()
    with pytest.raises(Reached):
        quest.cmd_session(headset, quest.build_parser().parse_args(["session", "wifi"]))
    assert headset.files[f"{quest.app_files_dir(PACKAGE)}/{quest.OVERRIDE_FILE}"].strip() == "http://192.168.1.20:8000"


def test_sessions_set_where_the_meshes_are_generated(monkeypatch):
    import pytest

    class Reached(Exception):
        pass

    def server_mode(adb, package, restart=True):
        calls.append(("server", restart))
        raise Reached  # far enough: the rest of the session needs a real headset

    calls = []
    monkeypatch.setattr(quest, "use_edge_server", server_mode)
    monkeypatch.setattr(quest, "push_package",
                        lambda adb, args, package: calls.append(("device", args.backend, args.objects)))  # None: failed
    with pytest.raises(Reached):
        quest.cmd_session(_Headset(), quest.build_parser().parse_args(["session", "usb"]))
    assert calls == [("server", False)]  # the session restarts the app itself
    calls.clear()
    args = quest.build_parser().parse_args(["session", "device", "--backend", "cpu", "--objects", "box_01"])
    assert quest.cmd_session(_Headset(), args) == 1  # the model could not be set up: nothing else is done
    assert calls == [("device", "cpu", "box_01")]


def test_device_session_copies_only_what_is_missing_and_writes_its_own_settings(tmp_path, monkeypatch):
    import json
    folder = tmp_path / "meshpad"
    folder.mkdir()
    (folder / "encoder.safetensors").write_bytes(b"enc")
    (folder / "decoder.safetensors").write_bytes(b"deco")
    manifest = {"id": "abc", "display": "MeshPad",
                "files": {"encoder": {"name": "encoder.safetensors"}, "decoder": {"name": "decoder.safetensors"}}}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path)
    copied = []
    monkeypatch.setattr(quest.subprocess, "call", lambda cmd, **kw: copied.append(Path(cmd[2]).name) or 0)
    remote = f"{quest.app_files_dir(PACKAGE)}/{quest.ONDEVICE_DIR}/meshpad"
    headset = _Headset({f"{remote}/manifest.json": json.dumps(manifest)}, sizes={f"{remote}/encoder.safetensors": 3})
    args = quest.build_parser().parse_args(["session", "device", "--backend", "cpu", "--precision", "fp32",
                                            "--objects", "box_01,lamp_01", "--no-speculator"])
    settings = quest.push_package(headset, args, PACKAGE)
    assert copied == ["decoder.safetensors"]  # the encoder is already there, same package and size
    assert json.loads(headset.files[ONDEVICE_JSON]) == settings == quest.ondevice_settings(args)
    assert (settings["backend"], settings["precision"], settings["speculator"], settings["objects"]) == \
        ("cpu", "fp32", False, ["box_01", "lamp_01"])


def test_progress_lines_of_the_app_log():
    parse = quest.ProgressPrinter.parse
    assert parse("12-04 15:24:44.126 I/Unity   ( 1234): [Progress] box_01: requested on the headset") == \
        "15:24:44  box_01: requested on the headset"
    assert parse("12-04 15:24:47.900 I/Unity   ( 1234): [Progress] box_01: done in 3.3 s, 12 triangles\n") == \
        "15:24:47  box_01: done in 3.3 s, 12 triangles"
    assert parse("12-04 15:24:47.900 I/Unity   ( 1234): [PointCloudScene] box_01: in view -> mesh") is None
    old = ("12-04 15:26:13.113 I/Unity   ( 1234): [PointCloudScene] box_01: in view -> mesh shown in 22300 ms "
           "(waited 19000 ms before its request) | generated on the headset (x) | meshes shown 3/6")
    assert parse(old) == "15:26:13  box_01: done (mesh 22.3 s after it came into view)"
    assert parse(old.replace("generated on the headset (x)", "from the cache, no request")) is None


def test_session_waits_for_a_server_that_is_still_starting(monkeypatch):
    """The first time on a PC the edge server also writes MeshInPainting's package before it answers (minutes on a slow
    disk): the session waits as long as the server is running, and gives up at once when it has ended."""
    now = [0.0]
    monkeypatch.setattr(quest.time, "time", lambda: now[0])
    monkeypatch.setattr(quest.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(quest, "server_answers", lambda url: now[0] >= 400)

    class Server:
        def __init__(self, ends=float("inf")):
            self.ends = ends

        def poll(self):
            return 1 if now[0] >= self.ends else None

    assert quest.wait_for_server("http://edge", quest.SERVER_START_S, Server()) and now[0] >= 400
    now[0] = 0.0
    assert not quest.wait_for_server("http://edge", quest.SERVER_START_S, Server(ends=5)) and now[0] < 10
    now[0] = 0.0
    assert not quest.wait_for_server("http://edge", 30) and 30 <= now[0] < 40  # no process to watch: the time only


def test_session_restarts_the_app_before_the_server_gets_ready(monkeypatch, tmp_path):
    """The app is restarted before the server starts (it reads the server address at start): its loading screen shows
    what the server is doing (loading the model, encoding the scene's sketches) and it asks for no object meanwhile."""
    import pytest

    class Reached(Exception):
        pass

    def server_starts(cmd, **kw):
        launched.append(len(headset.calls))
        raise Reached

    monkeypatch.setattr(quest, "QUEST_RESULTS", tmp_path)
    monkeypatch.setattr(quest, "clock_offset", lambda adb: None)
    monkeypatch.setattr(quest, "server_answers", lambda url: False)
    monkeypatch.setattr(quest.subprocess, "Popen", server_starts)
    for options, restarted in (([], 1), (["--no-restart"], 0)):  # --no-restart: the app is left alone
        headset, launched = _Headset(), []
        with pytest.raises(Reached):
            quest.cmd_session(headset, quest.build_parser().parse_args(["session", "usb", *options]))
        assert len(_restarts(headset)) == restarted, options
        started = _starts(headset)
        assert len(started) == restarted and all(i < launched[0] for i in started), options  # before the server


def test_the_app_on_the_headset_is_compared_with_this_folders_apk(tmp_path):
    import hashlib
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"new build")
    base = f"/data/app/~~x==/{PACKAGE}-y==/base.apk"

    class Headset(_Headset):
        def __init__(self, installed, size=None):
            super().__init__(sizes={} if installed is None else {base: len(installed) if size is None else size})
            self.installed = installed

        def run(self, *args, timeout=60):
            import subprocess
            if args[:3] == ("shell", "pm", "path"):
                return subprocess.CompletedProcess(args, 0, f"package:{base}\n" if self.installed is not None else "", "")
            if args[:2] == ("shell", "sha256sum"):
                return subprocess.CompletedProcess(args, 0, f"{hashlib.sha256(self.installed).hexdigest()}  {args[2]}\n", "")
            return super().run(*args, timeout=timeout)

    assert not quest.app_is_another(Headset(b"new build"), PACKAGE, apk)
    assert quest.app_is_another(Headset(b"the build before"), PACKAGE, apk)  # another size
    assert quest.app_is_another(Headset(b"old build"), PACKAGE, apk)  # the same size, other contents
    # when it cannot be told, the app is left as it is: no answer from the headset, no APK in this folder
    assert not quest.app_is_another(Headset(None), PACKAGE, apk)
    assert not quest.app_is_another(_Headset(), PACKAGE, apk)
    assert not quest.app_is_another(Headset(b"old build"), PACKAGE, tmp_path / "missing.apk")


def test_session_updates_an_app_of_another_build(monkeypatch):
    """The meshes did not grow in the first session of phase 2 (13 December): the new app had not been installed. A
    session brings its own app to the headset, so that there is no step to remember."""
    import pytest

    class Reached(Exception):
        pass

    def link(adb, package, restart=True):
        raise Reached

    installed = []
    monkeypatch.setattr(quest, "use_edge_server", link)  # the first thing a session does after the app
    monkeypatch.setattr(quest, "cmd_install", lambda adb, args: installed.append((args.apk, args.run)) or 0)
    for another, options, times in ((True, [], 1), (False, [], 0), (True, ["--no-restart"], 0)):
        monkeypatch.setattr(quest, "app_is_another", lambda adb, package, apk: another)
        installed.clear()
        with pytest.raises(Reached):
            quest.cmd_session(_Headset(), quest.build_parser().parse_args(["session", "usb", *options]))
        assert installed == [(None, False)] * times, (another, options)
    monkeypatch.setattr(quest, "app_is_another", lambda adb, package, apk: True)
    monkeypatch.setattr(quest, "cmd_install", lambda adb, args: 1)  # no space, for example: its message says what to do
    assert quest.cmd_session(_Headset(), quest.build_parser().parse_args(["session", "usb"])) == 1


RESERVE_ARGS = "--backend model --model meshinpainting --batch 8 --time-budget-s 300"


def test_session_with_the_reserve_copies_the_decoder_only(tmp_path, monkeypatch):
    """Phase 3: the edge keeps the encoder (1.2 GB), the headset gets what it needs to go on without it."""
    import json
    folder = tmp_path / "meshinpainting"
    folder.mkdir()
    parts = {"encoder": b"1234567", "decoder": b"dec", "speculator": b"sp"}
    for name, data in parts.items():
        (folder / f"{name}.safetensors").write_bytes(data)
    manifest = {"id": "abc", "display": "MeshInPainting", "files": {k: {"name": f"{k}.safetensors"} for k in parts}}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path)
    copied = []
    monkeypatch.setattr(quest.subprocess, "call", lambda cmd, **kw: copied.append(Path(cmd[2]).name) or 0)
    headset = _Headset()
    args = quest.build_parser().parse_args(["session", "wifi", "--reserve", "--server-args",
                                            RESERVE_ARGS + " --objects box_01,lamp_01"])
    settings = quest.push_reserve(headset, args, PACKAGE)
    assert copied == ["decoder.safetensors", "speculator.safetensors"]
    assert json.loads(headset.files[ONDEVICE_JSON]) == settings
    assert (settings["reserve"], settings["encoder"], settings["backend"], settings["precision"], settings["all_objects"]) == \
        (True, "edge", "cpu", "fp32", False)
    assert settings["objects"] == ["box_01", "lamp_01"]  # those the server serves
    assert settings["split"] is False and settings["help"] is False
    helping = ["session", "wifi", "--reserve", "--help-from-headset", "--server-args"]
    assert quest.push_reserve(headset, quest.build_parser().parse_args([*helping, RESERVE_ARGS]), PACKAGE)["help"] is True
    # an edge that makes nothing is not helped, nor one whose objects do not take turns
    for server, more in ((RESERVE_ARGS, ["--split"]), (RESERVE_ARGS + " --no-turns", [])):
        args = quest.build_parser().parse_args([*helping, server, *more])
        assert quest.push_reserve(headset, args, PACKAGE)["help"] is False
    args = quest.build_parser().parse_args(["session", "wifi", "--split", "--server-args", RESERVE_ARGS])
    split = quest.push_reserve(headset, args, PACKAGE)  # the edge only encodes: the same copy, every mesh made there
    assert split["split"] and split["reserve"] and json.loads(headset.files[ONDEVICE_JSON]) == split
    assert (split["backend"], split["precision"]) == ("auto", "auto")  # the app chooses, unless asked otherwise
    args = quest.build_parser().parse_args(["session", "wifi", "--split", "--backend", "gpu", "--precision", "fp16",
                                            "--max-new-tokens", "2000", "--server-args", RESERVE_ARGS])
    asked = quest.push_reserve(headset, args, PACKAGE)
    assert (asked["backend"], asked["precision"], asked["max_new_tokens"]) == ("gpu", "fp16", 2000)
    assert not asked["all_objects"]  # the objects in view, unless asked


def test_the_split_can_make_every_object_without_looking(tmp_path, monkeypatch):
    """«anche senza guardarli» with the encoder on the edge: the headset makes every mesh, so it can make them all one
    after the other wherever it looks (comparable runs on two headsets). The reserve only finishes what the edge was
    making: there the option means nothing."""
    import json
    folder = tmp_path / "meshinpainting"
    folder.mkdir()
    for part in ("decoder", "speculator"):
        (folder / f"{part}.safetensors").write_bytes(b"x")
    (folder / "manifest.json").write_text(json.dumps({"id": "abc", "files": {
        k: {"name": f"{k}.safetensors"} for k in ("encoder", "decoder", "speculator")}}), encoding="utf-8")
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path)
    monkeypatch.setattr(quest.subprocess, "call", lambda cmd, **kw: 0)
    headset = _Headset()
    for options, every in ((["--split", "--all-objects"], True), (["--split"], False), (["--reserve", "--all-objects"], False)):
        args = quest.build_parser().parse_args(["session", "wifi", *options, "--server-args", RESERVE_ARGS])
        settings = quest.push_reserve(headset, args, PACKAGE)
        assert settings["all_objects"] is every, options
        assert json.loads(headset.files[ONDEVICE_JSON])["all_objects"] is every, options


def test_a_package_the_headset_already_has_is_not_needed_on_this_pc(tmp_path, monkeypatch, capsys):
    """The checkpoints may be on a disk that is not connected: a session with the reserve, or with the model on the headset,
    only needs from this PC what the headset does not have."""
    import json
    parts = {"encoder": 7, "decoder": 3, "speculator": 2}
    manifest = {"id": "abc", "display": "MeshInPainting", "model": "meshinpainting",
                "files": {k: {"name": f"{k}.safetensors", "bytes": n} for k, n in parts.items()}}
    remote = f"{quest.app_files_dir(PACKAGE)}/{quest.ONDEVICE_DIR}/meshinpainting"
    exported, copied = [], []
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path / "none")
    monkeypatch.setattr(quest, "export_package", lambda model, scene: exported.append(model) or 1)  # no weights to do it with
    monkeypatch.setattr(quest.subprocess, "call", lambda cmd, **kw: copied.append(cmd) or 0)

    def headset(**sizes):
        return _Headset({f"{remote}/manifest.json": json.dumps(manifest)},
                        sizes={f"{remote}/{k}.safetensors": n for k, n in sizes.items()})

    reserve = quest.build_parser().parse_args(["session", "wifi", "--reserve", "--server-args", RESERVE_ARGS])
    device = quest.build_parser().parse_args(["session", "device", "--model", "meshinpainting"])
    ready = headset(decoder=3, speculator=2)  # what a reserve needs
    settings = quest.push_reserve(ready, reserve, PACKAGE)
    assert settings["reserve"] and json.loads(ready.files[ONDEVICE_JSON]) == settings
    assert json.loads(ready.files[f"{remote}/manifest.json"]) == manifest and not exported and not copied
    assert "the copy on the headset" in capsys.readouterr().out
    assert quest.push_package(ready, device, PACKAGE) is None  # by itself it also needs the encoder
    assert ONDEVICE_JSON in ready.files and json.loads(ready.files[ONDEVICE_JSON])["reserve"]  # the settings are untouched
    whole = headset(**parts)
    exported.clear()
    assert quest.push_package(whole, device, PACKAGE) == quest.ondevice_settings(device) == json.loads(whole.files[ONDEVICE_JSON])
    assert not exported and not copied
    encoded = quest.build_parser().parse_args(["session", "device", "--model", "meshinpainting", "--encoder", "pc"])
    assert quest.push_package(whole, encoded, PACKAGE) is None  # the sketches encoded on a PC are not on that headset
    manifest["conditions"] = {encoded.scene: {"name": "cond.safetensors", "bytes": 5}}
    whole = headset(**parts)
    whole.sizes[f"{remote}/cond.safetensors"] = 5
    assert quest.push_package(whole, encoded, PACKAGE)["conditions"] == "cond.safetensors" and not copied
    for broken in (headset(decoder=3, speculator=1), headset(decoder=3), _Headset(), _Headset({f"{remote}/manifest.json": "{"})):
        exported.clear()
        assert quest.push_reserve(broken, reserve, PACKAGE) is None and exported == ["meshinpainting"]  # as before


def test_a_session_sets_the_reserve_before_the_app_starts(tmp_path, monkeypatch):
    """The whole start of a session: a model the headset ran by itself is put aside, the reserve takes its place, and only
    then the server starts. Without --reserve, or with another server, the app has no model to load."""
    import json
    import pytest

    class Reached(Exception):
        pass

    def server_starts(cmd, **kw):
        raise Reached

    folder = tmp_path / "meshinpainting"
    folder.mkdir()
    for part in ("decoder", "speculator"):
        (folder / f"{part}.safetensors").write_bytes(b"x")
    (folder / "manifest.json").write_text(json.dumps({"id": "abc", "files": {
        k: {"name": f"{k}.safetensors"} for k in ("encoder", "decoder", "speculator")}}), encoding="utf-8")
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path)
    monkeypatch.setattr(quest, "QUEST_RESULTS", tmp_path / "quest")
    monkeypatch.setattr(quest, "clock_offset", lambda adb: None)
    monkeypatch.setattr(quest, "server_answers", lambda url: False)
    monkeypatch.setattr(quest.subprocess, "call", lambda cmd, **kw: 0)
    monkeypatch.setattr(quest.subprocess, "Popen", server_starts)
    for server_args, options, reserve in ((RESERVE_ARGS, ["--reserve", "--edge-off-after", "10"], True), (RESERVE_ARGS, [], False),
                                          ("--mock-delay-s 2", ["--reserve"], False)):
        headset = _Headset({ONDEVICE_JSON: '{"model": "fastmesh"}'})
        args = quest.build_parser().parse_args(["session", "usb", "--server-args", server_args, *options])
        with pytest.raises(Reached):
            quest.cmd_session(headset, args)
        written = json.loads(headset.files.get(ONDEVICE_JSON, "{}"))
        assert (written.get("reserve") is True, written.get("model")) == ((True, "meshinpainting") if reserve else (False, None)), options


def test_a_session_goes_on_without_a_reserve_it_cannot_prepare(tmp_path, monkeypatch, capsys):
    """The reserve is on by default in EdgeControl. With the checkpoints on another disk and no copy on the headset it
    cannot be prepared: the edge makes the meshes all the same. A session about the reserve itself (the edge turned off on
    purpose) and the split stop instead: they would measure something else."""
    import pytest

    class Reached(Exception):
        pass

    def server_starts(cmd, **kw):
        raise Reached

    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path)  # no package
    monkeypatch.setattr(quest, "export_package", lambda model, scene: 1)  # nor weights to make one from
    monkeypatch.setattr(quest, "QUEST_RESULTS", tmp_path / "quest")
    monkeypatch.setattr(quest, "clock_offset", lambda adb: None)
    monkeypatch.setattr(quest, "server_answers", lambda url: False)
    monkeypatch.setattr(quest.subprocess, "Popen", server_starts)

    def session(*options):
        headset = _Headset({ONDEVICE_JSON: '{"model": "fastmesh"}'})
        return headset, quest.build_parser().parse_args(["session", "usb", "--server-args", RESERVE_ARGS, *options])

    headset, args = session("--reserve")
    with pytest.raises(Reached):
        quest.cmd_session(headset, args)
    assert ONDEVICE_JSON not in headset.files and "goes on with the edge server only" in capsys.readouterr().out
    for options in (["--reserve", "--edge-off-after", "10"], ["--split"]):
        assert quest.cmd_session(*session(*options)) == 1, options


def test_the_reserve_needs_the_server_that_streams(monkeypatch):
    """The model that goes on is the one that was generating: MeshInPainting or MeshPad with --batch, whose encodings the
    server gives away. One already running says itself which it is."""
    parse = quest.build_parser().parse_args
    for server_args, model in ((RESERVE_ARGS, "meshinpainting"), ("--mock-delay-s 2", None),
                               ("--backend model --model meshpad --batch 3", "meshpad"),
                               ("--backend model --model meshpad", None), ("--backend model --model meshanything --batch 8", None),
                               ("--backend model --model meshinpainting", None)):
        assert quest.reserve_model(parse(["session", "wifi", "--reserve", "--server-args", server_args])) == model, server_args
    asked = []
    for health, model in (({"model": "meshpad", "condition": True}, "meshpad"), ({"model": "meshpad", "condition": False}, None),
                          ({"model": "meshinpainting", "condition": True}, "meshinpainting"), ({"model": "mock"}, None), ({}, None)):
        monkeypatch.setattr(quest, "server_health", lambda url: asked.append(url) or health)
        args = parse(["session", "wifi", "--reserve", "--server", "http://10.0.0.7:8000/"])
        assert quest.reserve_model(args) == model, health
    assert set(asked) == {"http://10.0.0.7:8000"}


def test_a_server_already_running_says_what_it_keeps():
    """It gives at once the meshes it has already made (edge/sharing.py): a session against it does not measure them."""
    say = quest.running_server_text
    assert say({}) == say({"share": True, "requests_served": 0}) == say({"share": False, "requests_served": 9})
    assert "keeping it" in say({}) and "already made" not in say({})
    text = say({"share": True, "requests_served": 9})
    assert text.startswith(say({})) and "already made" in text and "start it again" in text


def test_meshpad_goes_on_or_generates_on_the_headset(tmp_path, monkeypatch):
    """The same two modes with MeshPad: its own package, up to three sequences for a mesh as on the edge, and the
    speculator, which the edge always uses (the split may do without)."""
    import json
    folder = tmp_path / "meshpad"
    folder.mkdir()
    for part in ("decoder", "speculator"):
        (folder / f"{part}.safetensors").write_bytes(b"x")
    (folder / "manifest.json").write_text(json.dumps({"id": "abc", "files": {
        k: {"name": f"{k}.safetensors"} for k in ("encoder", "decoder", "speculator")}}), encoding="utf-8")
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path)
    copied = []
    monkeypatch.setattr(quest.subprocess, "call", lambda cmd, **kw: copied.append((Path(cmd[2]).name, cmd[3])) or 0)
    headset = _Headset()
    meshpad = "--backend model --model meshpad --batch 3"
    remote = f"{quest.app_files_dir(PACKAGE)}/{quest.ONDEVICE_DIR}/meshpad"
    args = quest.build_parser().parse_args(["session", "wifi", "--reserve", "--no-speculator", "--server-args", meshpad])
    settings = quest.push_reserve(headset, args, PACKAGE)
    assert [name for name, _ in copied] == ["decoder.safetensors", "speculator.safetensors"]
    assert all(to.startswith(remote) for _, to in copied) and f"{remote}/manifest.json" in headset.files
    assert (settings["model"], settings["package"], settings["attempts"], settings["seed"]) == ("meshpad", "ondevice/meshpad", 3, 0)
    assert (settings["reserve"], settings["split"], settings["encoder"], settings["backend"], settings["precision"]) == \
        (True, False, "edge", "cpu", "fp32")
    assert settings["speculator"] is True  # the edge's tokens were made with it
    for options, speculator in ((["--split"], True), (["--split", "--no-speculator"], False)):
        args = quest.build_parser().parse_args(["session", "wifi", *options, "--all-objects", "--server-args", meshpad])
        settings = quest.push_reserve(headset, args, PACKAGE)
        assert settings["split"] and settings["all_objects"] and settings["speculator"] is speculator, options


def test_the_encoder_may_be_on_another_pc_and_the_decoder_on_the_headset(tmp_path, monkeypatch):
    """«Visore da solo», «Encoding» Edge, «PC remoto»: the weights are only on the other PC, whose server encodes, and on
    the headset, which makes every mesh. This PC has neither: it relays."""
    import json
    import pytest

    class Reached(Exception):
        pass

    def server_starts(cmd, **kw):
        started.append(cmd)
        raise Reached

    started, meshpad = [], "--backend model --model meshpad --batch 3"
    parts = {"encoder": 7, "decoder": 3, "speculator": 2}
    remote = f"{quest.app_files_dir(PACKAGE)}/{quest.ONDEVICE_DIR}/meshpad"
    manifest = {"id": "abc", "display": "MeshPad", "model": "meshpad",
                "files": {k: {"name": f"{k}.safetensors", "bytes": n} for k, n in parts.items()}}
    headset = _Headset({f"{remote}/manifest.json": json.dumps(manifest)}, sizes={f"{remote}/{k}.safetensors": n for k, n in parts.items()})
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path / "none")
    monkeypatch.setattr(quest, "export_package", lambda model, scene: pytest.fail("there are no weights here to export"))
    monkeypatch.setattr(quest, "QUEST_RESULTS", tmp_path / "quest")
    monkeypatch.setattr(quest, "clock_offset", lambda adb: None)
    monkeypatch.setattr(quest, "server_answers", lambda url: False)
    monkeypatch.setattr(quest.subprocess, "Popen", server_starts)
    args = quest.build_parser().parse_args(["--edge-ssh", "me@pc:/repo", "session", "usb", "--server-args", meshpad, "--split", "--all-objects"])
    with pytest.raises(Reached):
        quest.cmd_session(headset, args)
    settings = json.loads(headset.files[ONDEVICE_JSON])
    assert settings["split"] and settings["all_objects"] and settings["model"] == "meshpad"
    command = " ".join(started[0])
    assert "-m edge.remote --ssh me@pc:/repo --host 127.0.0.1" in command and command.endswith(meshpad)


def test_the_edge_goes_off_and_comes_back_by_itself(monkeypatch):
    """--edge-off-after: whoever wears the headset cannot also stop the server. It is killed for real, S seconds after
    the first object is asked for, and started again B seconds later."""
    import threading

    class Server:
        def __init__(self):
            self.stopped = False

        def terminate(self):
            self.stopped = True

        def wait(self, timeout=None):
            return 0

        def poll(self):
            return 0 if self.stopped else None

    servers = []
    start = lambda: servers.append(Server()) or servers[-1]  # noqa: E731
    back = threading.Event()
    outage = quest.EdgeOutage(start(), start, off_after=0.05, back_after=0.05, on_back=back.set)
    assert not servers[0].stopped
    outage.event({"event": "done", "object": "box_01"})
    outage.event({"event": "requested", "object": "box_01", "where": "edge"})
    outage.event({"event": "requested", "object": "lamp_01", "where": "edge"})  # only the first one counts
    assert back.wait(5)
    assert servers[0].stopped and len(servers) == 2 and outage.proc is servers[1]
    assert outage.off_at and outage.back_at >= outage.off_at + 0.04
    outage.stop()
    assert servers[1].stopped

    servers.clear()  # for good, and a session that ends before its time
    outage = quest.EdgeOutage(start(), start, off_after=60, back_after=None)
    outage.event({"event": "requested", "object": "box_01", "where": "edge"})
    outage.stop()
    assert servers[0].stopped and len(servers) == 1 and outage.off_at is None


def test_a_planned_outage_loses_none_of_the_other_pcs_meshes(tmp_path):
    """--edge-ssh: edge.remote copies the rows and the meshes of the other PC every 1.5 s and the outage kills it between
    two looks, when a fast GPU has just finished some: they are fetched just before and written just after."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    header, there = "t_epoch,object_id,mesh_file\n", {"box.glb": b"glTF box", "lamp.glb": b"glTF lamp", "table.glb": b"glTF table"}
    done = ["1,box_01,box.glb\n", "2,lamp_01,lamp.glb\n", "3,cat_01,\n"]
    asked = []

    class Relay(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            if self.path.startswith("/meshes/"):
                body = there[self.path.rsplit("/", 1)[1]]
                if len(done) == 3:  # another mesh is finished while this one is fetched
                    done.append("4,table_01,table.glb\n")
            else:
                body = (header + "".join(done)).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    class Edge:
        stopped = False

        def terminate(self):  # nobody answers any more, and nobody else writes the files here
            assert sorted(p.name for p in meshes.iterdir()) == ["box.glb"] and "lamp_01" not in log.read_text("utf-8")
            relay.shutdown()
            relay.server_close()
            self.stopped = True

        def wait(self, timeout=None):
            assert self.stopped

        def poll(self):
            return 0 if self.stopped else None

    log, meshes = tmp_path / "edge_requests.csv", tmp_path / "meshes"
    log.write_text(header + done[0], encoding="utf-8")  # what edge.remote had copied by then
    meshes.mkdir()
    (meshes / "box.glb").write_bytes(there["box.glb"])
    relay = ThreadingHTTPServer(("127.0.0.1", 0), Relay)
    threading.Thread(target=relay.serve_forever, daemon=True).start()
    url, saved = f"http://127.0.0.1:{relay.server_address[1]}", threading.Event()

    def look():
        write = quest.last_look(url, log, meshes)
        return lambda: (write(), saved.set())

    outage = quest.EdgeOutage(Edge(), None, off_after=0.01, last_look=look)
    outage.event({"event": "requested", "object": "box_01", "where": "edge"})
    assert saved.wait(10) and outage.proc.stopped
    assert {p.name: p.read_bytes() for p in meshes.iterdir()} == there
    assert log.read_text("utf-8") == header + "".join(done) and len(done) == 4
    assert "/meshes/box.glb" not in asked  # already here

    quest.last_look(url, log, meshes)()  # the connection was already lost: what was copied stays
    assert log.read_text("utf-8") == header + "".join(done)


def test_events_of_a_mesh_the_headset_takes_over():
    event = quest.ProgressPrinter.event
    e = event(HEAD + "[Progress] chair_01: requested on the headset, the edge was lost after 312 tokens")
    assert (e["event"], e["where"], e["edge_tokens"]) == ("requested", "headset", 312)
    e = event(HEAD + "[Progress] lamp_01: requested on the headset, the edge is not there")
    assert (e["event"], e["where"], e["edge_tokens"]) == ("requested", "headset", 0)
    e = event(HEAD + "[Progress] chair_01: resumed on the headset after 4.21 s")
    assert (e["event"], e["object"], e["restart_s"]) == ("resumed", "chair_01", 4.21)


def test_session_waits_for_the_scene(monkeypatch, capsys):
    """The edge encodes the scene's objects in the background at start (/health preparing): the measures start when they
    are all ready, as with an Edge that is always on. The mock and the classical methods have nothing to prepare."""
    answers = [{"preparing": 3}, {}, {"preparing": 3}, {"preparing": 1}, {"preparing": 0}]  # {}: an answer missed
    asked = []
    monkeypatch.setattr(quest, "server_health", lambda url: asked.append(url) or answers.pop(0))
    monkeypatch.setattr(quest.time, "sleep", lambda s: None)
    assert quest.wait_for_scene("http://edge")
    assert len(asked) == 5
    out = capsys.readouterr().out
    assert out.count("3 sketches") == 1 and out.count("1 sketch ") == 1
    answers[:] = [{"status": "ok"}]
    assert quest.wait_for_scene("http://edge") and not answers
    answers[:] = [{"preparing": 2}] * 400
    assert not quest.wait_for_scene("http://edge", seconds=0)
    answers[:] = [{"preparing": 2, "input": "points"}, {"preparing": 1, "input": "points"}, {"preparing": 0, "input": "points"}]
    capsys.readouterr()
    assert quest.wait_for_scene("http://edge")
    out = capsys.readouterr().out
    assert "2 point clouds to go" in out and "1 point cloud to go" in out and "sketch" not in out


def test_session_turns_the_wear_sensor_off_and_back_on():
    calls = []

    class FakeAdb:
        def shell(self, *args):
            calls.append(args)
            return ""

    quest.set_wear_sensor(FakeAdb(), on=False)
    quest.set_wear_sensor(FakeAdb(), on=True)
    assert calls == [("input", "keyevent", "KEYCODE_WAKEUP"),
                     ("am", "broadcast", "-a", "com.oculus.vrpowermanager.prox_close"),
                     ("am", "broadcast", "-a", "com.oculus.vrpowermanager.automation_disable")]


HEAD = "12-04 15:24:44.126 I/Unity   ( 1234): "


def test_event_of_each_progress_line():
    import datetime as dt

    event = quest.ProgressPrinter.event
    e = event(HEAD + "[Progress] box_01: requested on the headset")
    assert (e["object"], e["event"], e["where"]) == ("box_01", "requested", "headset")
    assert abs(e["t"] - dt.datetime(dt.date.today().year, 12, 4, 15, 24, 44, 126000).timestamp()) < 1e-3
    assert event(HEAD + "[Progress] box_01: requested to the Edge")["where"] == "edge"
    e = event(HEAD + "[Progress] bookcase_01: generating 513 tokens 190 steps 21.9 s")
    assert (e["object"], e["event"], e["tokens"], e["steps"], e["seconds"]) == ("bookcase_01", "generating", 513, 190, 21.9)
    e = event(HEAD + "[Progress] box_01: done in 3.3 s, 12 triangles, 43 tokens, 14 steps (in view -> mesh 22.3 s)")
    assert (e["event"], e["seconds"], e["triangles"], e["tokens"], e["steps"], e["view_s"]) == ("done", 3.3, 12, 43, 14, 22.3)
    e = event(HEAD + "[Progress] box_01: done in 3.1 s, 12 triangles (in view -> mesh 9.0 s)")
    assert e["event"] == "done" and e["triangles"] == 12 and "tokens" not in e
    old = (HEAD + "[PointCloudScene] box_01: in view -> mesh shown in 22300 ms (waited 19000 ms before its request) | "
           "generated on the headset (x) | meshes shown 3/6")
    e = event(old)
    assert (e["object"], e["event"], e["view_s"]) == ("box_01", "done", 22.3)
    e = event(HEAD + "[Progress] box_01: failed after 12.0 s, timeout (TooSlow, not retried)")
    assert (e["event"], e["seconds"], e["error"]) == ("failed", 12.0, "timeout (TooSlow, not retried)")
    assert event(HEAD + "[PointCloudScene] box_01: out of view for 3 s, mesh removed") is None
    e = event(HEAD + "[Progress] chair_01: first piece after 0.8 s")  # the Edge streams the mesh while it is generated
    assert (e["object"], e["event"], e["first_s"]) == ("chair_01", "first", 0.8) and "seconds" not in e


def test_events_go_to_a_json_lines_file(tmp_path):
    import json

    got = []

    def on_done(e):
        got.append(e)
        return {**e, "fscore": 0.5, "mesh": "meshes/x.obj"}

    printer = quest.ProgressPrinter(None, events=tmp_path / "events.jsonl", on_done=on_done)
    for line in ("[Progress] box_01: requested on the headset", "[Progress] box_01: generating 3 tokens 1 steps 0.7 s",
                 "[Progress] box_01: done in 3.3 s, 12 triangles, 43 tokens, 14 steps (in view -> mesh 22.3 s)",
                 "[PointCloudScene] something else"):
        printer.handle(HEAD + line)
    rows = [json.loads(r) for r in (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in rows] == ["requested", "generating", "done"]
    assert rows[2]["fscore"] == 0.5 and rows[2]["mesh"] == "meshes/x.obj"
    assert [g["event"] for g in got] == ["done"]


VRAPI = "         1794393384.004  8362  9205 I VrApi   : FPS=19/72,Stale=0,App=6.31ms\n"


def test_recording_starts_again_when_the_cable_link_drops(tmp_path, monkeypatch):
    # the Quest restarts its USB link when it asks for access to its files: adb logcat ends in mid session
    spawned, dropped = [], []

    class Proc:
        def __init__(self, lines):
            self.stdout = iter(lines)

        def poll(self):
            return 0

        def terminate(self):
            pass

    def popen(cmd, **kw):
        spawned.append(cmd)
        return Proc([VRAPI] if len(spawned) <= 2 else [])

    class FakeAdb:
        path = "adb"

        def shell(self, *args):
            return "PID NAME\n8362 com.example.app"

    monkeypatch.setattr(quest.subprocess, "Popen", popen)
    monkeypatch.setattr(quest.LogcatFollower, "RETRY_S", 0.01)
    fps = quest.FpsRecorder(FakeAdb(), tmp_path / "fps.csv", "com.example.app", on_drop=lambda: dropped.append(1))
    fps.start()
    deadline = quest.time.time() + 5
    while fps.rows < 2 and quest.time.time() < deadline:
        quest.time.sleep(0.01)
    fps.stop()
    assert fps.rows == 2 and dropped
    assert len((tmp_path / "fps.csv").read_text(encoding="utf-8").splitlines()) == 3  # one header, both rows


def test_session_end_waits_for_a_headset_that_is_away(capsys):
    class FakeAdb:
        def __init__(self, states):
            self.states, self.waited = states, []

        def device(self):
            return self.states.pop(0), "SERIAL"

        def run(self, *args, **kw):
            self.waited.append(args)

    here = FakeAdb(["device"])
    assert quest.wait_for_headset(here) and not here.waited and capsys.readouterr().out == ""
    back = FakeAdb(["none", "device"])
    assert quest.wait_for_headset(back) and back.waited == [("wait-for-device",)]
    gone = FakeAdb(["none", "none"])
    assert not quest.wait_for_headset(gone)
    assert "cable" in capsys.readouterr().out


def test_accuracy_libraries_are_loaded_before_the_session_waits_for_enter(tmp_path, monkeypatch):
    # Windows: importing numpy/open3d in the progress thread while the main thread waits on stdin hangs until Enter
    scene = tmp_path / "data" / "scenes" / "room"
    scene.mkdir(parents=True)
    (scene / "box_01_ref.npy").write_bytes(b"")
    seen = []
    monkeypatch.setattr(quest, "ROOT", tmp_path)
    monkeypatch.setattr(quest, "object_quality", lambda path, name: seen.append((path.name, name, path.read_text())))
    quest.warm_up_quality("room")
    assert [(n, s) for n, s, _ in seen] == [("00000000_000000_box_01_a1.obj", "room")]
    assert seen[0][2].count("\nf ") == 4  # a closed shape with triangles: the whole computation runs
    quest.warm_up_quality("no_such_room")  # nothing to warm up, nothing raised
    source = (Path(__file__).resolve().parents[1] / "tools" / "quest" / "quest.py").read_text(encoding="utf-8")
    assert source.index("warm_up_quality(args.scene)") < source.index("progress.start()")


def test_what_a_session_starts_does_not_share_its_input(tmp_path):
    """A session waits for Enter on its standard input, a pipe when EdgeControl runs it. A program it starts must not
    inherit that pipe: on Windows it can stay blocked as long as the session waits, or take the Enter in its place."""
    import subprocess
    import sys
    code = ("import sys, importlib.util as u\n"
            f"s = u.spec_from_file_location('quest', r'{ROOT / 'tools' / 'quest' / 'quest.py'}')\n"
            "q = u.module_from_spec(s); s.loader.exec_module(q)\n"
            "reads = ['-c', 'import sys; print(repr(sys.stdin.read()))']\n"
            "print(q.Adb(sys.executable).run(*reads, timeout=10).stdout.strip())\n"
            "f = q.LogcatFollower.__new__(q.LogcatFollower); f.cmd = [sys.executable, *reads]\n"
            "print(f._spawn().communicate(timeout=10)[0].strip())\n"
            "print('enter', repr(input()))\n")
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    try:
        lines = [p.stdout.readline().strip() for _ in range(2)]
        assert lines == ["''", "''"], lines  # an empty input at once, not the session's
        assert p.communicate("\n", timeout=10)[0].strip() == "enter ''"
    finally:
        p.kill()


def test_a_session_writes_down_the_job_threads_of_its_app(monkeypatch, tmp_path, capsys):
    """From the first to the last line, with a fake headset: session.json says what the app had, whoever makes the meshes,
    also when the app opened late (a message on the headset, closed during the session). An app left open
    (--no-restart) is only looked at."""
    import json
    import shutil
    import types
    from benchmarks import measures

    class Recorder:
        rows, last_app, last_app_at = 0, None, 0.0

        def __init__(self, *args, **kw):
            pass

        def start(self):
            pass

        stop = start

    class Late(_Headset):
        def opens(self, command):
            pass

    server = types.SimpleNamespace(poll=lambda: 0, terminate=lambda: None, kill=lambda: None, wait=lambda timeout=None: 0,
                                   returncode=0, pid=0)
    for name, fake in (("QUEST_RESULTS", tmp_path), ("clock_offset", lambda adb: None), ("server_answers", lambda url: False),
                       ("headset_utc_offset", lambda adb: 3600), ("wait_for_server", lambda *a: True),
                       ("wait_for_scene", lambda url: True), ("server_health", lambda url: {}), ("FpsRecorder", Recorder),
                       ("ProgressPrinter", Recorder), ("warm_up_quality", lambda scene: None), ("drop_early_input", lambda: 0),
                       ("push_package", lambda adb, args, package: {"model": "meshpad", "backend": "cpu"})):
        monkeypatch.setattr(quest, name, fake)
    monkeypatch.setattr(quest.subprocess, "Popen", lambda cmd, **kw: server)
    monkeypatch.setattr(measures, "TABLE", tmp_path / "misure.csv")
    _no_waiting(monkeypatch)
    left_open = _Headset()
    left_open.job_threads = 1
    for options, headset, threads in ((["usb"], _Headset(asleep=True), 2), (["device"], _Headset(asleep=True), 2),
                                      (["usb"], Late(running=False), 2), (["usb", "--no-restart"], left_open, 1)):
        def user_ends_it():
            headset.running = True  # by now the late one is open too
            return "enter"

        monkeypatch.setattr(quest, "wait_for_end", user_ends_it)
        assert quest.cmd_session(headset, quest.build_parser().parse_args(["session", *options])) == 0
        folder = max((p for p in tmp_path.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime_ns)
        app = json.loads((folder / "session.json").read_text(encoding="utf-8"))["app"]
        assert app == {"job_threads": threads, "cores": "4-6"}, (options, type(headset))
        assert ("one job thread only" in capsys.readouterr().out) is (threads == 1), options
        shutil.rmtree(folder)


def test_the_app_can_be_opened_by_itself(monkeypatch, capsys):
    """quest.py start, what EdgeControl's «Avvia» and «Riavvia» run: the same way of opening it as a session's."""
    _no_waiting(monkeypatch)
    for options, closed in (([], 0), (["--restart"], 1)):
        headset = _Headset(running=False, asleep=True)
        assert quest.cmd_start(headset, quest.build_parser().parse_args(["start", *options])) == 0
        assert len(_restarts(headset)) == closed and headset.job_threads == 2, options
        assert "2 job threads" in capsys.readouterr().out


def test_the_server_of_a_session_has_no_input(monkeypatch, tmp_path):
    import subprocess
    import pytest

    class Reached(Exception):
        pass

    def starts(cmd, **kw):
        assert kw.get("stdin") == subprocess.DEVNULL
        raise Reached

    monkeypatch.setattr(quest, "QUEST_RESULTS", tmp_path)
    monkeypatch.setattr(quest, "clock_offset", lambda adb: None)
    monkeypatch.setattr(quest, "server_answers", lambda url: False)
    monkeypatch.setattr(quest.subprocess, "Popen", starts)
    with pytest.raises(Reached):
        quest.cmd_session(_Headset(), quest.build_parser().parse_args(["session", "usb"]))


def _session_end_child(tmp_path, early: bytes, late: bytes | None):
    """A child process that waits for the end like a session, its stdin a pipe as EdgeControl gives it: `early` is
    written before it starts waiting, `late` after (None: the pipe is closed)."""
    import subprocess
    import sys as _sys
    import time as _time
    from pathlib import Path as _Path
    ready = tmp_path / f"ready_{_time.time_ns()}"
    code = ("import sys, time, pathlib; sys.path.insert(0, sys.argv[1]); import quest; time.sleep(1.5); "
            "n = quest.drop_early_input(); pathlib.Path(sys.argv[2]).write_text('x'); "
            "print(n, quest.wait_for_end(), flush=True)")
    tools = str(_Path(__file__).resolve().parents[1] / "tools" / "quest")
    p = subprocess.Popen([_sys.executable, "-c", code, tools, str(ready)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True)
    p.stdin.write(early.decode())
    p.stdin.flush()
    deadline = _time.time() + 60
    while not ready.exists() and _time.time() < deadline:
        _time.sleep(0.05)
    if late is None:
        p.stdin.close()
    else:
        p.stdin.write(late.decode())
        p.stdin.flush()
    out, _ = p.communicate(timeout=60)
    return out.split()


def test_an_enter_sent_while_the_session_starts_does_not_end_it(tmp_path):
    import os as _os
    import pytest as _pytest
    if _os.name != "nt":
        _pytest.skip("the early input is looked for on Windows pipes only")
    assert _session_end_child(tmp_path, b"\n", b"\n") == ["1", "enter"]   # the early Enter dropped, the later one ends it
    assert _session_end_child(tmp_path, b"", b"\n") == ["0", "enter"]
    assert _session_end_child(tmp_path, b"", None) == ["0", "eof"]


def test_the_gpu_bench_is_asked_for_and_encodes_again():
    plain, bench = (quest.build_parser().parse_args(["session", "device", "--model", "meshinpainting", "--backend", "gpu", *more])
                    for more in ([], ["--gpu-bench"]))
    assert (quest.ondevice_settings(plain)["gpu_bench"], quest.ondevice_settings(plain)["encode_again"]) == (False, False)
    # the encoder too is a measure: a sketch kept from an earlier run would skip it
    assert (quest.ondevice_settings(bench)["gpu_bench"], quest.ondevice_settings(bench)["encode_again"]) == (True, True)


def test_the_encoder_can_run_elsewhere_than_the_decoder():
    parse = lambda *more: quest.ondevice_settings(quest.build_parser().parse_args(["session", "device", *more]))  # noqa: E731
    assert (parse("--backend", "cpu")["backend"], parse("--backend", "cpu")["encoder_backend"]) == ("cpu", "")
    split = parse("--backend", "cpu", "--encoder-backend", "gpu")
    assert (split["backend"], split["encoder_backend"]) == ("cpu", "gpu")
    assert (parse()["backend"], parse()["precision"]) == ("auto", "auto")  # the app chooses


def test_the_report_says_what_the_app_chose():
    from benchmarks import quest_report

    row = {"backend": "gpu", "precision": "fp16"}
    assert [quest_report.ran_on({"backend": b}, row, "backend") for b in ("auto", "cpu")] == ["gpu", "cpu"]
    assert quest_report.ran_on({}, row, "precision") == "fp16"


# ----------------------------------------------------------------------------- one real headset, the others simulated
def _requests(path):
    import csv
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_what_the_server_did_for_the_simulated_headsets_is_set_aside(tmp_path):
    """The reports, the tables, the forecasts and EdgeControl read edge_requests.csv and meshes/: the real headset only."""
    rows = ["timestamp,object_id,status,client,user_agent,mesh_file,t_epoch",
            "2026-12-28T12:00:00,box_01,ok,127.0.0.1,sim-headset/01,a_box_01.glb,1.0",
            "2026-12-28T12:00:01,box_01,ok,192.168.1.9,UnityPlayer/6000.3,b_box_01.glb,2.0",
            "2026-12-28T12:00:02,lamp_01,error,127.0.0.1,sim-headset/02,,3.0"]
    (tmp_path / "edge_requests.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (tmp_path / "meshes").mkdir()
    for name in ("a_box_01.glb", "b_box_01.glb"):
        (tmp_path / "meshes" / name).write_bytes(b"glb")
    assert quest.set_simulated_aside(tmp_path) == 2
    assert [r["user_agent"] for r in _requests(tmp_path / "edge_requests.csv")] == ["UnityPlayer/6000.3"]
    assert [r["object_id"] for r in _requests(tmp_path / "simulated_requests.csv")] == ["box_01", "lamp_01"]
    assert [p.name for p in (tmp_path / "meshes").iterdir()] == ["b_box_01.glb"]  # the others are the same objects again
    assert quest.set_simulated_aside(tmp_path) == 0  # nothing left to set aside: the file stays
    assert len(_requests(tmp_path / "simulated_requests.csv")) == 2


def test_a_session_beside_simulated_headsets(monkeypatch, tmp_path, capsys):
    """session --simulated N from the first to the last line, with a real server, the real other headsets and a fake adb:
    they are at work before the app opens (the real headset enters a busy Edge) and until the user ends the session."""
    import json
    import time
    import urllib.request
    from benchmarks import measures
    from live_edge import ScriptedModel, live, sketch_png

    class Recorder:
        rows, last_app, last_app_at = 0, None, 0.0

        def __init__(self, *args, **kw):
            pass

        def start(self):
            pass

        stop = start

    asked_before_the_app = []

    class Headset(_Headset):
        def opens(self, command):
            super().opens(command)
            asked_before_the_app.append(model.requests)

    model, log = ScriptedModel(places=8, passes=2, pass_s=0.02), tmp_path / "server_log.csv"
    sessions = tmp_path / "quest"
    for name, fake in (("QUEST_RESULTS", sessions), ("SERVER_LOG", log), ("clock_offset", lambda adb: None),
                       ("headset_utc_offset", lambda adb: 3600), ("FpsRecorder", Recorder), ("ProgressPrinter", Recorder),
                       ("SIMULATED_WARM_S", 2.0), ("drop_early_input", lambda: 0)):
        monkeypatch.setattr(quest, name, fake)
    monkeypatch.setattr(measures, "TABLE", tmp_path / "misure.csv")
    with live(model, log_csv=log) as base:
        def user_ends_it():  # after the app has asked for an object
            urllib.request.urlopen(urllib.request.Request(
                f"{base}/reconstruct?format=sketch&object_id=box_01", data=sketch_png(), method="POST",
                headers={"User-Agent": "UnityPlayer/6000.3"}), timeout=30).read()
            return "enter"

        monkeypatch.setattr(quest, "wait_for_end", user_ends_it)
        args = ["--port", base.rsplit(":", 1)[1], "session", "usb", "--simulated", "8", "--simulated-room-s", "2"]
        assert quest.cmd_session(Headset(), quest.build_parser().parse_args(args)) == 0
        asked = model.requests
        time.sleep(1)
        assert model.requests == asked  # they have stopped with the session
    assert len(asked_before_the_app) == 1 and asked_before_the_app[0] > 0
    folder, = sessions.iterdir()
    assert [r["user_agent"] for r in _requests(folder / "edge_requests.csv")] == ["UnityPlayer/6000.3"]
    assert {r["outcome"] for r in _requests(folder / "simulated.csv")} >= {"done"}
    assert json.loads((folder / "session.json").read_text(encoding="utf-8"))["simulated"] == {"headsets": 8, "room_s": 2.0}


def test_a_session_beside_simulated_headsets_does_not_measure_the_accuracy(monkeypatch, tmp_path):
    """As the measures of benchmarks/headsets.py: the accuracy of every mesh takes 0.1 s of the server's processor, and with sixty
    headsets that is time taken from the decoder's passes. The session must be about the same Edge that was measured."""
    import pytest

    class Reached(Exception):
        pass

    def server_starts(cmd, **kw):
        commands.append(cmd)
        raise Reached

    commands = []
    for name, fake in (("QUEST_RESULTS", tmp_path), ("clock_offset", lambda adb: None), ("server_answers", lambda url: False)):
        monkeypatch.setattr(quest, name, fake)
    monkeypatch.setattr(quest.subprocess, "Popen", server_starts)
    server = "--backend model --model meshinpainting --batch 32"
    for options, times in (([server], 0), ([server, "--simulated", "3"], 1), ([f"{server} --no-quality", "--simulated", "3"], 1)):
        with pytest.raises(Reached):
            quest.cmd_session(_Headset(), quest.build_parser().parse_args(["session", "usb", "--server-args", *options]))
        assert commands[-1].count("--no-quality") == times, options


def test_the_simulated_headsets_help_if_the_real_one_does(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr(quest.subprocess, "Popen", lambda cmd, **kw: commands.append(cmd))
    for helping in (False, True):
        quest.SimulatedHeadsets("http://127.0.0.1:8000", 3, 120, tmp_path, helping)
    assert ["--help-from-headset" in cmd for cmd in commands] == [False, True]


def test_simulated_headsets_need_an_edge_that_makes_the_meshes(monkeypatch, tmp_path, capsys):
    """On the headset alone, or with the encoder only on the Edge, there is nothing to share: said, not simulated."""
    import pytest

    class Reached(Exception):
        pass

    def far_enough(*args, **kw):
        raise Reached

    monkeypatch.setattr(quest, "push_package", lambda adb, args, package: {"model": "meshpad", "backend": "cpu"})
    monkeypatch.setattr(quest, "push_reserve", lambda adb, args, package: {"model": "meshpad", "split": True})
    monkeypatch.setattr(quest, "QUEST_RESULTS", tmp_path)
    monkeypatch.setattr(quest, "clock_offset", far_enough)
    server = "--backend model --model meshinpainting --batch 8"
    for options in (["device"], ["usb", "--split", "--server-args", server]):
        with pytest.raises(Reached):
            quest.cmd_session(_Headset(), quest.build_parser().parse_args(["session", *options, "--simulated", "3"]))
        assert "--simulated is ignored" in capsys.readouterr().out, options
