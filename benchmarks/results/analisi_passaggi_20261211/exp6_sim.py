"""Experiment 6: the demo_room scene (12 objects, MeshInPainting spec_long, greedy: the exact decoder passes of each
object from exp3) under different placements/policies, with MEASURED per-pass costs (this PC's GT 1030, the Quest 2
sessions) and, where marked, ESTIMATED ones. Discrete-event simulation of one Edge (or one headset) serving requests.

Times in seconds. "visible" = when the user first sees geometry of the object: the end of generation without
streaming, the first triangle with streaming (prefill + 2 passes, as measured in exp3)."""
import json
import random
from pathlib import Path

D = Path(__file__).resolve().parent
gens = json.loads((D / "exp3" / "generations.json").read_text())
STEPS = {o: g["steps"] for o, g in gens.items()}
OBJS = sorted(STEPS)


def interp(table):
    ks = sorted(table)

    def f(b):
        if b in table:
            return table[b]
        lo = max(k for k in ks if k < b)
        hi = min(k for k in ks if k > b)
        return table[lo] + (table[hi] - table[lo]) * (b - lo) / (hi - lo)
    return f


EDGE_GRAPH_FP32 = interp({1: 0.0299, 2: 0.0349, 4: 0.0441, 6: 0.0476, 8: 0.0566})  # measured, exp2b (C 1024)
HEADSET_CPU_EST = lambda b: 0.080 + 0.030 * b  # noqa: E731  ESTIMATE: 110 ms at 1 (measured), +30 ms/object (FLOPs)
HEADSET_CPU_PROXY = interp({1: 0.110, 2: 0.111, 4: 0.147, 8: 0.158})  # ESTIMATE: 110 ms x the i5's ratios (exp5)

POLICIES = {
    # name: (pass_cost(b), max_batch, prefill_s, encoder_s on the critical path, startup_s, streaming, fps_gen)
    "Edge oggi (server, uno alla volta)": (lambda b: 0.072, 1, 0.25, 2.5, 0.0, False, "72"),
    "Edge + CUDA graph, uno alla volta, streaming": (EDGE_GRAPH_FP32, 1, 0.22, 0.0, 0.0, True, "72"),
    "Edge + CUDA graph + gruppo fino a 8, streaming": (EDGE_GRAPH_FP32, 8, 0.22, 0.0, 0.0, True, "72"),
    "Visore da solo oggi (CPU)": (lambda b: 0.110, 1, 1.8, 0.0, 62.8, False, "19"),
    "Split del prof (encoder Edge, decoder visore CPU)": (lambda b: 0.110, 1, 1.8, 0.0, 4.0, False, "19"),
    "Split + gruppo sul visore (stima prudente)": (HEADSET_CPU_EST, 4, 1.8, 0.0, 4.0, False, "<19?"),
    "Split + gruppo sul visore (stima dal PC)": (HEADSET_CPU_PROXY, 8, 1.8, 0.0, 4.0, False, "<19?"),
}


def simulate(arrivals, pass_cost, max_batch, prefill_s, encoder_s, startup_s, streaming):
    """arrivals: {object: t}. One server; FIFO admission; a joining object is encoded (if encoder_s) and prefilled
    between passes (the device does nothing else meanwhile); active rows advance one pass each."""
    t = startup_s
    waiting = sorted(arrivals, key=lambda o: arrivals[o])
    active = {}  # object -> passes left
    start, first, done = {}, {}, {}
    passes_done = {}
    while waiting or active:
        # admit
        while waiting and len(active) < max_batch and arrivals[waiting[0]] <= t:
            o = waiting.pop(0)
            t += encoder_s + prefill_s
            start[o] = t
            active[o] = STEPS[o]
            passes_done[o] = 0
        if not active:
            t = max(t, arrivals[waiting[0]])
            continue
        b = len(active)
        t += pass_cost(b)
        for o in list(active):
            active[o] -= 1
            passes_done[o] += 1
            if passes_done[o] == 2:
                first[o] = t
            if active[o] <= 0:
                done[o] = t
                first.setdefault(o, t)
                del active[o]
    lat = {o: done[o] - arrivals[o] for o in done}
    vis = {o: (first[o] if streaming else done[o]) - arrivals[o] for o in done}
    return lat, vis, max(done.values())


def med(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


rng = random.Random(0)
order = OBJS[:]
rng.shuffle(order)
SCEN = {"tutti insieme (t=0)": {o: 0.0 for o in OBJS},
        "girandosi: uno ogni 2 s": {o: 2.0 * i for i, o in enumerate(order)}}
rows = []
for sname, arr in SCEN.items():
    for pname, (cost, mb, pf, enc, su, stream, fps) in POLICIES.items():
        lat, vis, mk = simulate(arr, cost, mb, pf, enc, su, stream)
        rows.append({"scenario": sname, "policy": pname, "median_latency_s": round(med(lat.values()), 1),
                     "max_latency_s": round(max(lat.values()), 1), "median_visible_s": round(med(vis.values()), 1),
                     "max_visible_s": round(max(vis.values()), 1), "scene_done_s": round(mk, 1), "fps": fps})
        print(json.dumps(rows[-1], ensure_ascii=False))
(D / "exp6.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
print("passes per object:", STEPS, "total", sum(STEPS.values()))
