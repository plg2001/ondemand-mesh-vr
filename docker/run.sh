#!/usr/bin/env bash
# One command on the Ubuntu PC: update the repository, build the image, run every model on the GPU, write the tables.
#
#   tmux new -s modelli 'bash docker/run.sh; bash'      # survives a lost SSH connection; Ctrl+b d leaves it running,
#                                                        # `tmux attach -t modelli` comes back
#   bash docker/run.sh --only tests                      # options go to docker/run_all_models.py (--only, --skip, ...)
#
# Results: benchmarks/results/ubuntu3090_<timestamp>/ (tabelle.md, tabelle.xlsx, one log and one folder per step).
set -euo pipefail
cd "$(dirname "$0")/.."

# docker without sudo when the user may, else with sudo (asks the password here, once, before the long part)
DOCKER=docker
if ! docker info >/dev/null 2>&1; then
    DOCKER="sudo docker"
    sudo -v
fi

free_gb=$(df -BG --output=avail . | tail -1 | tr -dc '0-9')
need_gb=35   # image ~9 GB + weights ~21 GB + repos, results and some room
if [ "$free_gb" -lt "$need_gb" ] && [ -z "${OMVR_SKIP_SPACE_CHECK:-}" ]; then
    echo "Only ${free_gb} GB free in $(pwd): the image, weights and results need about ${need_gb} GB." >&2
    echo "Free some space, or clone the repository on a bigger disk (see: df -h). OMVR_SKIP_SPACE_CHECK=1 skips this check." >&2
    exit 1
fi
if [ -z "${TMUX:-}" ] && [ -z "${STY:-}" ]; then
    echo "Note: not inside tmux/screen: if the SSH connection drops, the run stops." >&2
fi

# What is measured must be the code on GitHub. git says why it refuses: no network, or files here that the new ones would write over
# (results made here and put on GitHub under the same name).
if [ -z "${OMVR_SKIP_PULL:-}" ] && ! git pull --ff-only; then
    echo "git pull failed (above): stopped, because this would have been a run of the old code." >&2
    echo "OMVR_SKIP_PULL=1 bash docker/run.sh ... runs the files as they are." >&2
    exit 1
fi

$DOCKER build -f docker/Dockerfile -t omvr .

OUT="benchmarks/results/${OMVR_LABEL:-ubuntu3090}_$(date +%Y%m%d_%H%M%S)"
echo "Results will be in $OUT"
set +e
$DOCKER run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD":/work omvr \
    python docker/run_all_models.py --out "$OUT" "$@"
status=$?
set -e

echo
echo "Done (exit $status). Tables: $OUT/tabelle.md and $OUT/tabelle.xlsx; step summary: $OUT/steps.json"
exit $status
