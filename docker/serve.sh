#!/usr/bin/env bash
# The edge server in the Docker image of docker/Dockerfile, for a client on the other end of an SSH connection:
# python -m edge.remote runs it there (EdgeControl: «Server Edge», «PC remoto»).
#
#   bash docker/serve.sh PORT [edge.server options]
#
# It listens on 127.0.0.1 only (the SSH tunnel reaches it, the network does not). The first line of stdin is the sudo
# password, used only where docker needs sudo (an empty line otherwise); then a line every few seconds says that the
# client is alive. The container is stopped when stdin closes or stays silent for a minute: a lost connection leaves
# nothing on the GPU.
set -uo pipefail
trap '' PIPE HUP
cd "$(dirname "$0")/.."
port=$1; shift
SILENCE_S=60

IFS= read -r password || password=""
if docker info >/dev/null 2>&1; then
    dock() { docker "$@"; }
elif printf '%s\n' "$password" | sudo -S -p '' docker info >/dev/null 2>&1; then
    dock() { printf '%s\n' "$password" | sudo -S -p '' docker "$@"; }
else
    echo "[remote] docker cannot be used here: not running, or the password is not accepted by sudo" >&2
    exit 3
fi

name="omvr-edge-$port"
dock rm -f "$name" >/dev/null 2>&1   # one left by a connection lost a moment ago
if ! dock image inspect omvr >/dev/null 2>&1; then
    echo "[remote] building the Docker image (only the first time)"
    dock build -f docker/Dockerfile -t omvr . || exit 4
fi

# host network: the server sees the port on this PC's loopback, where the tunnel ends
dock run --rm --name "$name" --gpus all --network host --user "$(id -u):$(id -g)" -v "$PWD":/work omvr \
    python -m edge.server --host 127.0.0.1 --port "$port" "$@" &
run=$!

silent=0
while kill -0 "$run" 2>/dev/null; do
    IFS= read -r -t 1 _
    status=$?
    if [ "$status" -eq 0 ]; then
        silent=0
    elif [ "$status" -gt 128 ]; then   # nothing within the second
        silent=$((silent + 1))
    else
        silent=$SILENCE_S               # stdin closed: the client has gone
    fi
    if [ "$silent" -ge "$SILENCE_S" ]; then
        dock stop -t 2 "$name" >/dev/null 2>&1
        break
    fi
done
wait "$run"
