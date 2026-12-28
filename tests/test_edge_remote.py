"""edge.remote: the server of another PC used as if it ran here. ssh is replaced by a program that starts the mock server
at the end of the "tunnel" (no network, no Docker); the askpass program and docker/serve.sh are run for real where the
system has what they need."""
import importlib.util
import io
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest

from edge import remote

ROOT = Path(__file__).resolve().parents[1]
FAKE_SSH = '''
import os, shlex, subprocess, sys
args = sys.argv[1:]
command = args[-1]
if "-L" not in args:  # the update before the server: what git would say there
    open(r"{pulled}", "w").write(command)
    print("Updating 1111111..2222222")
    print("Fast-forward")
    print("[commit] 2222222 The commit on GitHub")
    sys.exit(0)
local = args[args.index("-L") + 1].split(":")[1]
line = sys.stdin.readline().rstrip("\\n")
open(r"{seen}", "w").write(line + "\\n" + command + "\\n" + " ".join(args[:-1]))
server = shlex.split(command.split("exec bash docker/serve.sh ")[1])[1:]
server[server.index("--save-meshes") + 1] = r"{there}"
# not this program's stdin: on Windows a process that inherits a pipe somebody is reading starts only when data arrives (55 s)
p = subprocess.Popen([sys.executable, "-m", "edge.server", "--port", local, "--no-log", *server], cwd=r"{root}",
                     stdin=subprocess.DEVNULL)
while sys.stdin.readline():
    pass
p.terminate()
p.wait()
'''


def get(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def wait_until(check, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if check():
                return True
        except OSError:
            pass
        time.sleep(0.1)
    return False


def test_target_is_user_host_and_folder():
    assert remote.split_target("me@10.0.0.2:/data/repo") == ("me@10.0.0.2", "/data/repo")
    for wrong in ("me@10.0.0.2", "10.0.0.2:", "-oProxyCommand=x:/y", "a b:/c"):
        with pytest.raises(Exception):
            remote.split_target(wrong)


def test_server_options_reach_the_other_pc_quoted():
    args, rest = remote.parse_args(["--ssh", "me@pc:/my repo", "--host", "0.0.0.0", "--port", "8000", "--log-csv", "a.csv",
                                    "--backend", "model", "--model", "meshinpainting", "--batch", "12", "--objects", "a;rm x"])
    assert rest == ["--backend", "model", "--model", "meshinpainting", "--batch", "12", "--objects", "a;rm x"]
    command = remote.remote_command(args.ssh[1], 18000, rest)
    assert command.startswith("cd '/my repo' && ") and command.endswith("serve.sh 18000 --backend model --model meshinpainting "
                                                                          "--batch 12 --objects 'a;rm x'")
    with_password = remote.ssh_command("me@pc", 5000, 18000, command, True)
    assert "BatchMode=yes" not in with_password and "BatchMode=yes" in remote.ssh_command("me@pc", 5000, 18000, command, False)
    assert with_password[-2:] == ["me@pc", command] and "127.0.0.1:5000:127.0.0.1:18000" in with_password
    pull = remote.pull_command(args.ssh[1])  # as by hand: cd there && git pull --ff-only && git log --oneline -1
    assert pull.startswith("cd '/my repo' && ") and "git pull --ff-only" in pull and "git log --oneline -1" in pull
    assert "-L" not in remote.ssh_command("me@pc", None, None, pull, True)  # no tunnel for the update


def start_remote(tmp_path, port, change=""):
    """edge.remote with the fake ssh in place of the real one, and the mock server behind it."""
    seen, there, pulled = tmp_path / "seen.txt", tmp_path / "there", tmp_path / "pulled.txt"
    fake = tmp_path / "fake_ssh.py"
    fake.write_text(FAKE_SSH.format(seen=seen, there=there, root=ROOT, pulled=pulled), encoding="utf-8")
    run = tmp_path / "run.py"
    run.write_text("import sys\nfrom edge import remote\nreal = remote.ssh_command\n"
                   f"remote.ssh_command = lambda *a: [sys.executable, r'{fake}', *real(*a)[1:]]\n{change}\n"
                   "remote.ssh_program = lambda: 'ssh'\nsys.exit(remote.main(sys.argv[1:]))\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(ROOT), remote.PASSWORD: "p&ss %w"}
    return subprocess.Popen([sys.executable, str(run), "--ssh", "me@pc:/repo", "--port", str(port),
                             "--log-csv", str(tmp_path / "log" / "edge.csv"), "--save-meshes", str(tmp_path / "here"),
                             "--backend", "mock", "--mock-delay-s", "0"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL)


def reconstruct_box(base):
    points = np.random.default_rng(0).random((200, 3), dtype=np.float32)
    request = urllib.request.Request(f"{base}/reconstruct?object_id=box_01", data=points.tobytes(), method="POST")
    with urllib.request.urlopen(request, timeout=30) as r:
        return r.read()


def test_the_last_meshes_are_here_after_a_planned_outage(tmp_path):
    """The real processes: a session's outage kills edge.remote, which would have copied the rows a minute later."""
    spec = importlib.util.spec_from_file_location("quest_outage", ROOT / "tools" / "quest" / "quest.py")
    quest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(quest)
    port, log, here = remote.free_port(), tmp_path / "log" / "edge.csv", tmp_path / "here"
    p = start_remote(tmp_path, port, "remote.COPY_EVERY_S = 60")
    outage = quest.EdgeOutage(p, None, off_after=0)
    try:
        base = f"http://127.0.0.1:{port}"
        assert wait_until(lambda: json.loads(get(f"{base}/health"))["status"] == "ok")
        outage.last_look = lambda: quest.last_look(base, log, here)
        mesh = reconstruct_box(base)
        outage.event({"event": "requested", "object": "box_01", "where": "edge"})
        assert wait_until(lambda: outage.off_at and log.exists() and "box_01" in log.read_text("utf-8"), 10)
        assert [f.read_bytes() for f in here.glob("*.glb")] == [mesh]
    finally:
        outage.stop()
    assert p.poll() is not None and wait_until(lambda: not _open(port), 10)


def test_the_other_pc_server_is_used_as_if_it_were_here(tmp_path):
    seen, here, log, pulled = tmp_path / "seen.txt", tmp_path / "here", tmp_path / "log" / "edge.csv", tmp_path / "pulled.txt"
    port = remote.free_port()
    p = start_remote(tmp_path, port)
    try:
        base = f"http://127.0.0.1:{port}"

        bodies = []

        def starting():  # before the server there exists this PC already answers 503 with what it is doing
            try:
                get(f"{base}/health")
                return False
            except urllib.error.HTTPError as e:
                body = json.loads(e.read())
                bodies.append(body)
                return e.code == 503 and body["status"] == "starting" and body["phase"] == "ssh"

        assert wait_until(starting, 20)
        # first the code there was brought up to date: the headset's loading screen names the commit it runs
        assert pulled.read_text().startswith("cd /repo && ") and "git pull --ff-only" in pulled.read_text()
        assert {"phase": "pull", "text": "git pull · 2222222 The commit on GitHub"} in \
            [{k: s[k] for k in ("phase", "text")} for s in bodies[-1]["steps"]]
        assert wait_until(lambda: json.loads(get(f"{base}/health"))["status"] == "ok")
        mesh = reconstruct_box(base)
        assert mesh[:4] == b"glTF"
        assert wait_until(lambda: log.exists() and "box_01" in log.read_text("utf-8"), 10)
        assert [f.read_bytes() for f in here.glob("*.glb")] == [mesh]
        password, command, options = seen.read_text().splitlines()
        assert password == "p&ss %w" and password not in command + options
        assert "--save-meshes " + remote.REMOTE_MESHES in command and str(tmp_path) not in command
    finally:
        p.terminate()
        p.wait(timeout=20)
    assert wait_until(lambda: not _open(port), 10)


def test_a_server_started_again_adds_its_rows_to_the_sessions(tmp_path, monkeypatch):
    """After a planned outage a new edge.server answers there: it knows only its own requests."""
    header, log = "t_epoch,object_id,mesh_file\n", tmp_path / "edge_requests.csv"
    answer = [header]

    class Answer(io.BytesIO):
        pass

    monkeypatch.setattr(remote.urllib.request, "urlopen", lambda url, timeout: Answer(answer[0].encode()))
    first = remote.Copier("http://there", log, None)
    answer[0] = header + "1,box_01,\n"
    first.copy()
    second = remote.Copier("http://there", log, None)
    answer[0] = header
    second.copy()
    assert log.read_text("utf-8") == header + "1,box_01,\n"
    for rows in ("2,lamp_01,\n", "2,lamp_01,\n3,box_01,\n"):
        answer[0] = header + rows
        second.copy()
        assert log.read_text("utf-8") == header + "1,box_01,\n" + rows

    third = remote.Copier("http://there", log, None)  # another version of the server: its columns are not these
    answer[0] = "t_epoch,object_id,samples,mesh_file\n4,box_01,8,\n"
    third.copy()
    assert log.read_text("utf-8") == answer[0]


def test_the_meshes_of_simulated_headsets_stay_on_the_other_pc():
    """quest.py session --simulated N: nobody looks at them, and those of twenty headsets would fill the tunnel."""
    log = "object_id,user_agent,mesh_file\nbox_01,sim-headset/01,a.glb\nbox_01,UnityPlayer/6000.3,b.glb\nlamp_01,,c.glb\n"
    assert remote.mesh_names(log) == ["b.glb", "c.glb"]
    assert remote.mesh_names("object_id,mesh_file\nbox_01,a.glb\n") == ["a.glb"]  # an older server's log


def test_the_server_code_that_github_lacks_is_named(tmp_path):
    """The other PC takes its code from GitHub: what is only here would be missing there without a word."""
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *args], cwd=tmp_path, check=True,
                       capture_output=True, stdin=subprocess.DEVNULL)

    if shutil.which("git") is None:
        pytest.skip("no git")
    for name in ("edge/server.py", "edge/same.py", "models/a.py", "docs/notes.md"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("1\n", encoding="utf-8", newline="\n")
    git("init", "-q")
    git("add", ".")
    git("commit", "-q", "-m", "on GitHub")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    assert remote.only_here(tmp_path) == []
    (tmp_path / "models/a.py").write_text("2\n", encoding="utf-8", newline="\n")
    git("commit", "-q", "-a", "-m", "not pushed")
    (tmp_path / "edge/server.py").write_text("2\n", encoding="utf-8", newline="\n")  # not committed
    (tmp_path / "models/new.py").write_text("1\n", encoding="utf-8", newline="\n")  # not even added
    (tmp_path / "docs/notes.md").write_text("2\n", encoding="utf-8", newline="\n")  # the server does not use it
    assert remote.only_here(tmp_path) == ["edge/server.py", "models/a.py", "models/new.py"]


def test_without_git_nothing_is_said_about_github(tmp_path, monkeypatch):
    assert remote.only_here(tmp_path) == []  # not a repository
    monkeypatch.setenv("PATH", "")
    assert remote.only_here(ROOT) == []  # no git


def _open(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def test_a_refused_connection_ends_the_server(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(remote, "ssh_command", lambda *a: [sys.executable, "-c", "import sys; sys.exit(255)"])
    monkeypatch.setenv(remote.PASSWORD, "x")
    assert remote.main(["--ssh", "me@pc:/repo", "--port", str(remote.free_port())]) != 0
    assert remote.PASSWORD not in os.environ, "what it starts later must not inherit the password"


def test_ssh_gets_the_password_from_the_askpass_program(tmp_path):
    # ssh-keygen reads a key's passphrase through the same SSH_ASKPASS as ssh reads a password
    keygen = Path(remote.ssh_program()).with_name("ssh-keygen" + (".exe" if os.name == "nt" else ""))
    if not keygen.is_file():
        pytest.skip("no ssh-keygen")
    secret, key = 'a%PATH%&"b^c!', tmp_path / "key"
    made = subprocess.run([str(keygen), "-q", "-t", "ed25519", "-f", str(key), "-N", "plain-1"], capture_output=True)
    assert made.returncode == 0, made.stderr
    env = {**os.environ, **remote.askpass(tmp_path, "plain-1")}
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    read = subprocess.run([str(keygen), "-y", "-f", str(key)], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, **flags)
    assert read.returncode == 0 and read.stdout.startswith("ssh-ed25519"), read.stderr
    env = {**os.environ, **remote.askpass(tmp_path, secret)}
    said = subprocess.run([env["SSH_ASKPASS"], "password:"], env=env, capture_output=True, text=True, **flags)
    assert said.stdout.splitlines() == [secret]


BASH = shutil.which("bash")
FAKE_DOCKER = '''#!/usr/bin/env bash
echo "$@" >> "{calls}"
case "$1" in
  run) for i in $(seq 300); do [ -e "{stopped}" ] && exit 0; sleep 0.1; done;;
  stop) touch "{stopped}";;
esac
'''


@pytest.mark.skipif(BASH is None or "system32" in BASH.lower(), reason="needs a POSIX bash")
def test_an_older_repository_there_says_so(tmp_path):
    folder = tmp_path.as_posix()
    r = subprocess.run([BASH, "-c", remote.remote_command(folder, 18000, [])], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.returncode == 5 and "docker/serve.sh is missing" in r.stderr, r.stdout + r.stderr


@pytest.mark.skipif(BASH is None or "system32" in BASH.lower() or shutil.which("git") is None, reason="needs a POSIX bash and git")
def test_the_repository_there_is_pulled_and_its_commit_named(tmp_path, monkeypatch):
    """The update before the server, on real repositories (bash in place of ssh): GitHub's new commit arrives and is
    named; a history there that cannot be fast-forwarded is said, with the commit its server will run."""
    def git(cwd, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()

    github, there = tmp_path / "github", tmp_path / "there"
    github.mkdir()
    git(github, "init", "-q")
    (github / "a.txt").write_text("1\n", encoding="utf-8")
    git(github, "add", ".")
    git(github, "commit", "-q", "-m", "first")
    git(tmp_path, "clone", "-q", str(github), str(there))
    (github / "a.txt").write_text("2\n", encoding="utf-8")
    git(github, "commit", "-q", "-am", "pushed from the other PC")
    monkeypatch.setattr(remote, "ssh_command", lambda target, local, port, command, password: [BASH, "-c", command])
    code, commit, said = remote.pull("me@pc", there.as_posix(), dict(os.environ), False)
    assert code == 0 and commit == git(there, "log", "--oneline", "-1") and commit.endswith("pushed from the other PC"), said
    (there / "a.txt").write_text("3\n", encoding="utf-8")
    git(there, "commit", "-q", "-am", "made there")
    (github / "a.txt").write_text("4\n", encoding="utf-8")
    git(github, "commit", "-q", "-am", "and here")
    code, commit, said = remote.pull("me@pc", there.as_posix(), dict(os.environ), False)
    assert code != 0 and commit.endswith("made there") and said, said  # git said why; its server runs this commit
    code, commit, said = remote.pull("me@pc", (tmp_path / "nowhere").as_posix(), dict(os.environ), False)
    assert code != 0 and commit == ""  # no repository there: main() stops before starting anything


@pytest.mark.skipif(BASH is None or "system32" in BASH.lower(), reason="needs a POSIX bash")
def test_the_container_stops_when_the_client_goes(tmp_path):
    def posix(p):
        s = Path(p).as_posix()
        return f"/{s[0].lower()}{s[2:]}" if s[1:2] == ":" else s

    calls, stopped = tmp_path / "calls.txt", tmp_path / "stopped"
    docker = tmp_path / "docker"
    docker.write_text(FAKE_DOCKER.format(calls=posix(calls), stopped=posix(stopped)), encoding="utf-8", newline="\n")
    docker.chmod(0o755)
    p = subprocess.Popen([BASH, "-c", f"PATH={shlex.quote(posix(tmp_path))}:$PATH exec bash docker/serve.sh 18000 --backend mock"],
                         cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    p.stdin.write(b"\n")
    p.stdin.flush()
    assert wait_until(lambda: calls.exists() and "run --rm" in calls.read_text(), 20)
    time.sleep(2.5)
    p.stdin.write(b"\n")
    p.stdin.flush()
    assert p.poll() is None and not stopped.exists(), "it must live while the client is there"
    p.stdin.close()
    p.wait(timeout=20)
    log = calls.read_text()
    assert stopped.exists() and "stop -t 2 omvr-edge-18000" in log
    assert "--host 127.0.0.1 --port 18000 --backend mock" in log
