"""The edge server on another PC (Linux, Docker, reached with SSH), used as if it ran here.

    python -m edge.remote --ssh user@host:/path/of/the/repository --host 0.0.0.0 --port 8000 \
        --backend model --model meshinpainting --batch 12

The options are edge.server's: this module takes its place in the commands that start it (quest.py --edge-ssh,
EdgeControl's «PC remoto»). A first ssh updates the repository there, as one would by hand (cd there && git pull --ff-only
&& git log --oneline -1: the commit it runs is printed, and shown on the headset's loading screen; a pull that fails is
said, and its files are used as they are). Then one ssh process does the rest: it runs docker/serve.sh, which starts
edge.server in the container, and carries the tunnel to its port. Only this PC needs to reach the other one (a VPN is
enough): the headset asks this PC, over Wi-Fi or the cable, as always.

This PC's port is taken at once by StartupStatus (/health 503 "starting"), so that the headset shows what is going on
while ssh connects; when the server there answers, the same listening socket relays every connection to the tunnel. It
is Python that listens, not ssh.exe: the firewall rule of the local server also serves this one.

--log-csv and --save-meshes stay on this PC: the rows and the meshes are copied over HTTP while the server runs, so they
are here also when the connection is lost. When this process ends, ssh loses its input and the container stops.

The password (SSH's, and sudo's where docker needs it) comes from the environment variable EDGE_SSH_PASSWORD, set by
EdgeControl, or is asked in the terminal. It is handed to ssh with SSH_ASKPASS and to serve.sh through the encrypted
connection: never on a command line, never in a file. With an SSH key and docker without sudo none is needed."""
from __future__ import annotations

import argparse
import csv
import getpass
import io
import os
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from edge.startup import StartupStatus

ROOT = Path(__file__).resolve().parents[1]
SERVER_CODE = ("edge", "models", "docker", "data/scenes", "requirements.txt")
PASSWORD = "EDGE_SSH_PASSWORD"
REMOTE_PORT_SHIFT = 10000  # 8000 here is 18000 there: another server of that PC on 8000 is left alone
REMOTE_MESHES = "benchmarks/results/tmp/remote_meshes"  # there, git-ignored; GET /meshes/<file> serves them
HEARTBEAT_S = 5.0
COPY_EVERY_S = 1.5


def split_target(text: str) -> tuple[str, str]:
    """"user@host:/path" -> ("user@host", "/path")."""
    target, sep, folder = text.strip().partition(":")
    if not sep or not target or not folder or target.startswith("-") or any(c.isspace() for c in target):
        raise argparse.ArgumentTypeError("user@host:/path/of/ondemand-mesh-vr")
    return target, folder


def parse_args(argv=None) -> tuple[argparse.Namespace, list[str]]:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument("--ssh", required=True, type=split_target, metavar="USER@HOST:PATH", help="the other PC and the repository there")
    p.add_argument("--host", default="127.0.0.1", help="where this PC listens: 127.0.0.1, or 0.0.0.0 for the headset")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--log-csv", type=Path, default=None, help="the server's request log, copied here")
    p.add_argument("--save-meshes", type=Path, default=None, help="the meshes, copied here")
    return p.parse_known_args(argv)


def ssh_program() -> str:
    """Windows' own OpenSSH first: Git's ssh does not read SSH_ASKPASS the same way."""
    own = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / "ssh.exe"
    found = str(own) if os.name == "nt" and own.is_file() else shutil.which("ssh")
    if not found:
        raise SystemExit("[edge] ssh not found on this PC")
    return found


PULL_TIMEOUT_S = 90  # a GitHub that does not answer must not hold the start for ever
SSH_FAILED = 255     # ssh's own exit code: no connection, or the password refused
COMMIT = "[commit] "  # the line of pull_command with `git log --oneline -1`


def pull_command(folder: str) -> str:
    """The update of the repository there, before its server starts: what one would type by hand (cd there, git pull
    --ff-only, git log --oneline -1). The commit is printed also when the pull fails, and the pull's exit code is kept."""
    return (f"cd {shlex.quote(folder)} && {{ timeout {PULL_TIMEOUT_S} git pull --ff-only </dev/null 2>&1; pulled=$?; "
            f"printf '{COMMIT}%s\\n' \"$(git log --oneline -1 2>/dev/null)\"; exit $pulled; }}")


def remote_command(folder: str, port: int, server_args: list[str]) -> str:
    """What the shell there runs to serve (pull_command has updated the repository just before)."""
    return (f"cd {shlex.quote(folder)} && "
            f"{{ [ -f docker/serve.sh ] || {{ echo '[remote] docker/serve.sh is missing there: that repository is older than "
            f"this one (push from this PC, git pull there)' >&2; exit 5; }}; }} && "
            f"exec bash docker/serve.sh {port} " + " ".join(shlex.quote(a) for a in server_args))


def ssh_command(target: str, local_port: Optional[int], remote_port: Optional[int], command: str, password: bool) -> list[str]:
    """ssh running command there; with local_port, the tunnel from this PC's local_port to remote_port there."""
    options = ["ExitOnForwardFailure=yes", "ConnectTimeout=15", "ServerAliveInterval=5", "ServerAliveCountMax=3",
               "StrictHostKeyChecking=accept-new", "NumberOfPasswordPrompts=1"]
    if not password:
        options.append("BatchMode=yes")  # a key, or an error: never a question nobody can answer
    tunnel = ["-L", f"127.0.0.1:{local_port}:127.0.0.1:{remote_port}"] if local_port is not None else []
    return [ssh_program(), "-T", *[x for o in options for x in ("-o", o)], *tunnel, target, command]


def pull(target: str, folder: str, env: dict, password: bool) -> tuple[int, str, str]:
    """git pull in the repository there: (exit code, the commit it is at, what git said). Exit code 255 = ssh failed."""
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        r = subprocess.run(ssh_command(target, None, None, pull_command(folder), password), env=env, capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=PULL_TIMEOUT_S + 30, **flags)
    except subprocess.TimeoutExpired:
        return SSH_FAILED, "", f"no answer from {target} in {PULL_TIMEOUT_S + 30} s"
    lines = [line.strip() for line in r.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
    commit = next((line[len(COMMIT):].strip() for line in lines if line.startswith(COMMIT.strip())), "")
    said = "\n".join([line for line in lines if not line.startswith(COMMIT.strip())] +
                     [r.stderr.decode("utf-8", "replace").strip()]).strip()
    return r.returncode, commit, said


def askpass(folder: Path, password: str) -> dict:
    """The environment with which ssh asks a program for the password: the program prints the variable only ssh (and
    its child) inherits."""
    code = f"import os; print(os.environ['{PASSWORD}'])"
    if os.name == "nt":
        program = folder / "askpass.cmd"
        program.write_text(f'@"{sys.executable}" -I -c "{code}"\r\n', encoding="mbcs", newline="")
    else:
        program = folder / "askpass.sh"
        program.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -I -c "{code}"\n', encoding="utf-8")
        program.chmod(0o700)
    return {PASSWORD: password, "SSH_ASKPASS": str(program), "SSH_ASKPASS_REQUIRE": "force", "PYTHONUTF8": "1",
            "DISPLAY": os.environ.get("DISPLAY") or ":0"}


def only_here(repo: Path = ROOT) -> list[str]:
    """The server's files that are not as on GitHub: changed, new, or committed and not pushed. The other PC takes its
    code from there and works without them, and nothing else would say it."""
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}

    def git(*args: str) -> list[str]:
        return subprocess.run(["git", *args, "--", *SERVER_CODE], cwd=repo, check=True, capture_output=True, text=True, encoding="utf-8",
                              stdin=subprocess.DEVNULL, timeout=20, **flags).stdout.splitlines()

    try:
        return sorted({*git("diff", "--name-only", "origin/main"), *git("ls-files", "--others", "--exclude-standard")})
    except (OSError, subprocess.SubprocessError):
        return []  # no git here, or not a repository


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def answers(base: str) -> bool:
    """Something speaks HTTP at the other end: the server, or its "starting" (503)."""
    try:
        with urllib.request.urlopen(f"{base}/health", timeout=3):
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError, urllib.error.URLError):
        return False


# ------------------------------------------------------------------ the relay
def _pump(source: socket.socket, dest: socket.socket) -> None:
    try:
        while data := source.recv(65536):
            dest.sendall(data)
        dest.shutdown(socket.SHUT_WR)  # this direction is over, the other may still carry the answer
    except OSError:
        for s in (source, dest):  # one side lost: the other must not wait for it
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def _serve_one(client: socket.socket, port: int) -> None:
    with client:
        try:
            tunnel = socket.create_connection(("127.0.0.1", port), timeout=10)
        except OSError:
            return
        with tunnel:
            tunnel.settimeout(None)
            for s in (client, tunnel):
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # the tokens of a pass at once
            back = threading.Thread(target=_pump, args=(tunnel, client), daemon=True)
            back.start()
            _pump(client, tunnel)
            back.join()


def relay(listener: socket.socket, port: int) -> None:
    """Every connection to the listening socket goes to 127.0.0.1:port; ends when the socket is closed."""
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        client.settimeout(None)
        threading.Thread(target=_serve_one, args=(client, port), daemon=True).start()


# ------------------------------------------------------------------ the log and the meshes
def mesh_names(text: str) -> list[str]:
    """The files of the meshes in the server's log, but those of simulated headsets (benchmarks.headsets): not kept."""
    return [n for r in csv.DictReader(io.StringIO(text)) if (n := r.get("mesh_file")) and Path(n).name == n
            and not (r.get("user_agent") or "").startswith("sim-headset")]


def together(here: str, there: str) -> str:
    """The log of the server with the rows that only this PC has in front: those of a server that was stopped."""
    a, b = (io.StringIO(t, newline="").readlines() for t in (here, there))
    if not a or not b or a[0] != b[0]:  # nothing here, or another version's columns
        return there
    known = set(b)
    return "".join([b[0], *(row for row in a[1:] if row not in known), *b[1:]])


class Copier:
    """The server's rows and meshes written here while it runs. A log that is here already keeps its rows: a session whose
    server was stopped and started again has those of both."""

    def __init__(self, base: str, log_csv: Optional[Path], meshes: Optional[Path]):
        self.base, self.log_csv, self.meshes = base, log_csv, meshes
        self._here = log_csv.read_bytes().decode("utf-8") if log_csv is not None and log_csv.exists() else ""
        self._text, self._have = "", set(mesh_names(self._here))  # a row is written after its mesh

    def fetch(self) -> Callable[[], None]:
        """Gets what is not here yet; the function returned writes it."""
        files = {}
        while True:  # a mesh may be finished while the others are fetched
            with urllib.request.urlopen(f"{self.base}/requests?since=0", timeout=10) as r:
                text = r.read().decode("utf-8")
            new = [] if self.meshes is None else [n for n in mesh_names(text) if n not in self._have and n not in files]
            if not new:
                return lambda: self._write(text, files)
            for name in new:
                with urllib.request.urlopen(f"{self.base}/meshes/{name}", timeout=30) as r:
                    files[name] = r.read()

    def _write(self, text: str, files: dict[str, bytes]) -> None:
        for name, data in files.items():
            self.meshes.mkdir(parents=True, exist_ok=True)
            (self.meshes / name).write_bytes(data)
            self._have.add(name)
        if self.log_csv is not None and text != self._text:
            self.log_csv.parent.mkdir(parents=True, exist_ok=True)
            part = self.log_csv.with_name(self.log_csv.name + ".part")
            part.write_text(together(self._here, text), encoding="utf-8", newline="")
            os.replace(part, self.log_csv)
        self._text = text

    def copy(self) -> None:
        self.fetch()()

    def run(self) -> None:
        while True:
            try:
                self.copy()
            except (OSError, ValueError):
                pass  # the server is still starting, or the file is being read: next time
            time.sleep(COPY_EVERY_S)


# ------------------------------------------------------------------ the whole
def heartbeat(pipe) -> None:
    try:
        while True:
            time.sleep(HEARTBEAT_S)
            pipe.write(b"\n")
            pipe.flush()
    except (OSError, ValueError):
        pass  # ssh has ended


def main(argv=None) -> int:
    args, server_args = parse_args(argv)
    target, folder = args.ssh
    password = os.environ.pop(PASSWORD, None)
    if password is None and sys.stdin is not None and sys.stdin.isatty():
        password = getpass.getpass(f"password of {target} (empty: SSH key): ")
    password = password or ""

    model = server_args[server_args.index("--model") + 1] if "--model" in server_args[:-1] else ""
    backend = server_args[server_args.index("--backend") + 1] if "--backend" in server_args[:-1] else "mock"
    try:
        status = StartupStatus(args.host, args.port, backend=backend, model=model).start()
    except OSError as e:
        print(f"[edge] cannot start: port {args.port} on {args.host} is not free ({e}): is another edge server "
              f"running?", file=sys.stderr)
        return 1
    missing = only_here()
    local, remote = free_port(), args.port + REMOTE_PORT_SHIFT if args.port + REMOTE_PORT_SHIFT < 65536 else args.port
    if args.save_meshes is not None:
        server_args = [*server_args, "--save-meshes", REMOTE_MESHES]
    base = f"http://127.0.0.1:{local}"
    if missing:
        print("[edge] the other PC runs the code on GitHub, without this PC's " + ", ".join(missing[:4])
              + (f" and {len(missing) - 4} more" if len(missing) > 4 else ""), flush=True)

    with tempfile.TemporaryDirectory(prefix="edge_remote_") as tmp:
        env = {**os.environ, **(askpass(Path(tmp), password) if password else {})}
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        # 1. the code there brought up to date, as by hand: cd, git pull --ff-only, git log --oneline -1
        status.begin("pull", f"git pull · {target}")
        print(f"[edge] git pull --ff-only in {folder} on {target}...", flush=True)
        code, commit, said = pull(target, folder, env, bool(password))
        for line in said.splitlines():
            print(f"[remote] {line}", flush=True)
        if code == SSH_FAILED or not commit:  # no connection, password refused, or no repository there
            print(f"[edge] cannot reach the repository {folder} on {target} (exit code {code}): "
                  f"{said.splitlines()[-1] if said else 'no answer'}", file=sys.stderr, flush=True)
            status.close()
            return 1
        if code == 0:
            print(f"[edge] the other PC is up to date: {commit}", flush=True)
        else:  # no network there, local changes, a history that does not follow GitHub's: its files as they are
            print(f"[edge] git pull failed there (exit code {code}): its server runs {commit}, not GitHub's latest",
                  file=sys.stderr, flush=True)
        status.advance(text=f"git pull · {commit}" if code == 0 else f"git pull FAILED · runs {commit}")
        # 2. its server, through the tunnel
        status.begin("ssh", f"SSH {target}" + (f" · {len(missing)} files not on GitHub" if missing else ""))
        print(f"[edge] SSH to {target}: edge.server in Docker there, {args.host}:{args.port} here", flush=True)
        ssh = subprocess.Popen(ssh_command(target, local, remote, remote_command(folder, remote, server_args), bool(password)),
                               stdin=subprocess.PIPE, env=env, **flags)
        try:
            ssh.stdin.write(password.encode("utf-8") + b"\n")  # serve.sh reads it, for sudo
            ssh.stdin.flush()
            threading.Thread(target=heartbeat, args=(ssh.stdin,), daemon=True).start()
            while ssh.poll() is None and not answers(base):
                time.sleep(0.5)
            if ssh.poll() is None:
                print("[edge] the server there answers: its start follows", flush=True)
                listener = status.handover()
                threading.Thread(target=relay, args=(listener, local), daemon=True).start()
                if args.log_csv is not None or args.save_meshes is not None:
                    threading.Thread(target=Copier(base, args.log_csv, args.save_meshes).run, daemon=True).start()
            code = ssh.wait()
            print(f"[edge] the connection to {target} has ended (ssh exit code {code})", file=sys.stderr, flush=True)
            return code or 1
        except KeyboardInterrupt:
            return 0
        except OSError as e:  # ssh ended before the password was written
            print(f"[edge] ssh: {e} (exit code {ssh.wait(timeout=20)})", file=sys.stderr, flush=True)
            return 1
        finally:
            status.close()
            try:
                ssh.stdin.close()  # the container stops, and ssh ends with it
                ssh.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                ssh.kill()


if __name__ == "__main__":
    sys.exit(main())
