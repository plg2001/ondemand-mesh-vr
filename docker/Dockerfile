# Ubuntu + NVIDIA GPU image to run every model of the project (the lab's Ubuntu PC, RTX 3090).
# Only requirements.txt goes into the image (see .dockerignore): the repository itself, third_party/ and
# checkpoints/ are mounted at run time, so weights and results stay on the host.
#
#   docker build -f docker/Dockerfile -t omvr .
#   docker run --rm --gpus all -v "$PWD":/work omvr python docker/run_all_models.py
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 UV_NO_CACHE=1

# git: setup_models clones the pinned upstream repos; libgl1/libgomp1/libx11: Open3D and OpenCV
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git libgl1 libglib2.0-0 libgomp1 libx11-6 libxext6 libsm6 \
    && rm -rf /var/lib/apt/lists/*

# Python 3.11 (Open3D 0.18 has no wheels for >= 3.12; Ubuntu 22.04 ships 3.10) from uv's standalone builds
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python
RUN uv venv --python 3.11 /opt/venv && chmod -R a+rX /opt/python /opt/venv
ENV PATH=/opt/venv/bin:$PATH VIRTUAL_ENV=/opt/venv

# torch 2.7.1 cu118 + everything else: requirements.txt carries the extra index (the same wheels as setup_pc.py's
# "other NVIDIA" choice; Ampere sm_86 is covered; the driver on the host only has to be recent enough)
COPY requirements.txt /tmp/requirements.txt
RUN uv pip install -r /tmp/requirements.txt --index-strategy unsafe-best-match
# openpyxl: benchmarks/ubuntu_tables.py writes the tables as Excel too
RUN uv pip install openpyxl

# the container runs as the host user (docker run --user): give it a writable home and let git trust the mount
ENV HOME=/tmp/home
RUN mkdir -p /tmp/home && chmod 777 /tmp/home \
    && git config --system --add safe.directory '*'

WORKDIR /work
CMD ["python", "docker/run_all_models.py", "--dry-run"]
