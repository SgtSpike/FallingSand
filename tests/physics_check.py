"""Measures the physics at several tilts.  Every number should be the same
whatever the tilt; exits non-zero if not.

    python tests/physics_check.py               everything, about a minute
    python tests/physics_check.py --only sand --across 230
"""

import argparse
import math
import os
import sys

import numpy as np
import moderngl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sim as S

TILTS = (0, 15, 30, 45, 60, 137)


def to_room(p, deg):
    a = math.radians(deg)
    return np.stack([p[:, 0] * math.cos(a) - p[:, 1] * math.sin(a),
                     p[:, 0] * math.sin(a) + p[:, 1] * math.cos(a)], 1)


def run(sim, seconds):
    # In chunks, so other programs keep getting their share of the GPU.
    for _ in range(round(seconds / S.SUBSTEP / 40)):
        sim.advance(40)
        sim.ctx.finish()


def wedge(sim, deg, ptype, slope, seconds, average):
    """Start from a steep slope through the middle of a round stone drum, let it settle,
    and return its slope averaged over the last `average` seconds.

    The drum is round, and made of irregularly placed stones, so that only the
    direction of gravity differs from one tilt to the next."""
    sim.clear()
    sim.angle = math.radians(deg)
    h = S.BOX / 2 - 1
    sim.fill(ptype, -h, -h, h, h)
    # Shake the grains out of the regular pattern they are placed in: a regular pack is
    # stronger along some directions than others.
    pos = np.frombuffer(sim.buffers[0].read(), np.float32).reshape(-1, 4).copy()
    pos += np.tile(np.random.default_rng().uniform(-0.3, 0.3, (len(pos), 2)), 2).astype(np.float32) * sim.d
    sim.buffers[0].write(pos.tobytes())
    g, sim.gravity = sim.gravity, 0.0
    run(sim, 0.1)
    sim.gravity = g
    sim.buffers[1].clear()
    att = np.frombuffer(sim.buffers[2].read(), np.float32).reshape(-1, 4).copy()
    pos = np.frombuffer(sim.buffers[0].read(), np.float32).reshape(-1, 4)
    room = to_room(pos[:, :2], deg)
    far = np.hypot(room[:, 0], room[:, 1])
    rim = far > h - 6 * sim.d
    att[(far > h) | ~rim & (room[:, 1] < math.tan(math.radians(slope)) * room[:, 0]), 1] = 0
    att[rim & (far <= h), 1] = S.STONE + 0.5
    sim.buffers[2].write(att.tobytes())
    run(sim, seconds - average)
    fits = []
    for _ in range(10):
        run(sim, average / 10)
        t, p, v = sim.snapshot()
        p, v = p[t == ptype], v[t == ptype]
        q = to_room(p, deg)
        xs = np.arange(-170, 171, 2 * sim.d)
        top = [q[np.abs(q[:, 0] - x) < sim.d, 1].min() for x in xs]
        fits.append(math.degrees(math.atan(np.polyfit(xs, top, 1)[0])))
    return float(np.mean(fits)), float(np.sqrt((v ** 2).sum(1)).mean()), len(p)


def sorting(sim, deg):
    """Start with the light layers underneath and return each material's mean height in the
    room (up is negative) once they have traded places."""
    sim.clear()
    sim.angle = math.radians(deg)
    h = S.BOX / 2 - 1
    sim.fill(S.STYROFOAM, -h, 300, h, h)
    sim.fill(S.WATER, -h, 20, h, 298)
    sim.fill(S.SAND, -120, -60, 0, 15)
    sim.fill(S.GOLD, 10, -60, 120, 15)
    sim.fill(S.ANTIGRAV, -h, -200, h, -160)
    run(sim, 9)
    t, p, _ = sim.snapshot()
    y = to_room(p, deg)[:, 1]
    return [float(y[t == k].mean()) for k in (S.ANTIGRAV, S.STYROFOAM, S.WATER, S.SAND, S.GOLD)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=("sand", "water", "sorting"))
    ap.add_argument("--across", type=int, default=120, help="grains across the frame")
    args = ap.parse_args()
    sim = S.Sim(moderngl.create_standalone_context(require=430), args.across)
    bad = []

    #                                  start, seconds, averaged over, allowed: spread, slope range
    for name, ptype, slope, secs, avg, spread_max, (lo, hi) in (
            ("sand", S.SAND, 60, 3, 0.2, 5, (24, 36)),
            ("water", S.WATER, 25, 7, 2.5, 1, (-1, 1))):
        if args.only not in (None, name):
            continue
        res = []
        for deg in TILTS:
            fit, speed, n = wedge(sim, deg, ptype, slope, secs, avg)
            res.append(fit)
            print(f"{name:6s} tilt {deg:4d}  resting slope {fit:6.2f} deg  mean speed {speed:5.2f}  n={n}", flush=True)
        spread = max(res) - min(res)
        print(f"{name:6s} spread over tilts: {spread:.2f} deg", flush=True)
        if spread > spread_max or min(res) < lo or max(res) > hi:
            bad.append(name)

    if args.only in (None, "sorting"):
        for deg in (0, 40, 135):
            y = sorting(sim, deg)
            print(f"sorting tilt {deg:4d}  heights: " + "  ".join(
                f"{n} {-v:.0f}" for n, v in zip(("antigrav", "styrofoam", "water", "sand", "gold"), y)), flush=True)
            if y != sorted(y):
                bad.append(f"sorting at {deg}")

    print("FAILED: " + ", ".join(bad) if bad else "OK")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
