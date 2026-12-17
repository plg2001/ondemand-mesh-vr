r"""Are the meshes made on the headset those of the Edge, triangle by triangle?

    py -3 paper\scripts\check_meshes.py

The reference is the .glb files that the Edge sent in a session; the others are the .obj files that the headset wrote in its
own. Degenerate and repeated triangles are dropped, as the server's cleanup does; every mesh is centred on the box around the
triangles left and scaled to a longest side of 1; two triangles are the same when their corners fall on the same points of a
grid of 1/2000 (the model's own grid is 1/128), whatever corner comes first."""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

import numpy as np

QUEST = Path(__file__).resolve().parents[2] / "benchmarks" / "results" / "quest"
REFERENCE = "20261214_162646_wifi"
SESSIONS = {"20261213_153943_wifi": "the Edge, the day before", "20261214_110459_wifi": "Edge killed, finished by the headset",
            "20261214_124446_device": "headset alone", "20261214_161942_wifi": "encoder on the Edge, decoder on the headset",
            "20261216_101344_wifi": "another Edge (GTX 1080 Ti), Quest 3S", "20261216_102209_wifi": "that Edge encoding, Quest 3S decoding",
            "20261216_104128_usb": "that Edge encoding, a Quest 2 decoding"}


def glb(path: Path) -> np.ndarray:
    """(triangles, 3, 3) of a .glb with one mesh."""
    data = path.read_bytes()
    size, = struct.unpack_from("<I", data, 12)
    doc, body = json.loads(data[20:20 + size]), data[28 + size:]

    def read(index: int) -> np.ndarray:
        a = doc["accessors"][index]
        v = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        n = a["count"] * {"SCALAR": 1, "VEC3": 3}[a["type"]]
        return np.frombuffer(body, kind, n, start)

    p = doc["meshes"][0]["primitives"][0]
    points = read(p["attributes"]["POSITION"]).reshape(-1, 3).astype(float)
    return points[read(p["indices"]).astype(int).reshape(-1, 3)] if "indices" in p else points.reshape(-1, 3, 3)


def obj(path: Path) -> np.ndarray:
    points, faces = [], []
    for line in path.read_text("utf-8").splitlines():
        kind, *rest = line.split() or [""]
        if kind == "v":
            points.append([float(x) for x in rest[:3]])
        elif kind == "f":
            faces.append([int(x.split("/")[0]) - 1 for x in rest[:3]])
    return np.array(points)[np.array(faces)]


def triangles(soup: np.ndarray) -> set:
    """The triangles of a mesh as a set that does not depend on their order nor on the position and size of the mesh."""
    flat = np.linalg.norm(np.cross(soup[:, 1] - soup[:, 0], soup[:, 2] - soup[:, 0]), axis=1) < 1e-9
    soup = soup[~flat]
    low, high = soup.min((0, 1)), soup.max((0, 1))
    grid = np.rint((soup - (low + high) / 2) / (high - low).max() * 2000).astype(int)
    return {tuple(sorted(map(tuple, t))) for t in grid.tolist()}


def meshes(session: str) -> dict[str, set]:
    """object id -> its triangles; of two meshes of one object, the last."""
    out = {}
    for path in sorted((QUEST / session / "meshes").glob("*.*"), key=lambda p: p.name):
        if path.suffix == ".glb":
            out[path.stem.split("_", 1)[1]] = triangles(glb(path))
        elif path.suffix == ".obj":
            out[re.sub(r"^\d{8}_\d{6}_|_a\d+$", "", path.stem)] = triangles(obj(path))
    return out


def close(a: set, b: set) -> bool:
    """The same triangles, allowing one step of the grid for the rounding."""
    if a == b:
        return True
    if len(a) != len(b):
        return False
    x, y = (np.array([np.array(t).reshape(9) for t in sorted(s)]) for s in (a, b))
    left = list(range(len(y)))
    for t in x:
        near = next((i for i in left if any(np.abs(y[i].reshape(3, 3)[list(p)].reshape(9) - t).max() <= 1
                                            for p in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)))), None)
        if near is None:
            return False
        left.remove(near)
    return True


def compare(session: str) -> tuple[int, int, list[str]]:
    """(meshes equal to the reference's, meshes compared, the objects that differ)."""
    reference, mine = meshes(REFERENCE), meshes(session)
    different = [o for o, t in mine.items() if not close(t, reference[o])]
    return len(mine) - len(different), len(mine), different


if __name__ == "__main__":
    bad = 0
    for s, what in SESSIONS.items():
        same, n, different = compare(s)
        bad += len(different)
        print(f"{s}  {what}: {same} of {n} meshes are the Edge's" + (f"; different: {', '.join(different)}" if different else ""))
    sys.exit(bool(bad))
