"""Times the physics at a few fill levels.  Run: python tests/speed.py [grains across]"""

import os
import sys
import time

import moderngl
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sim as S

ctx = moderngl.create_standalone_context(require=430)
print(ctx.info["GL_RENDERER"])
sim = S.Sim(ctx, int(sys.argv[1]) if len(sys.argv) > 1 else 230)
h = S.BOX / 2
for part in (0.25, 0.5, 0.9):
    sim.clear()
    sim.fill(S.WATER, -h, h - 2 * h * part, h, h - h * part)
    sim.fill(S.SAND, -h, h - h * part, h, h)
    times = []
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 5:
        t = time.perf_counter()
        sim.advance(40)
        ctx.finish()
        times.append((time.perf_counter() - t) * 1000)
    a = np.array(times[5:])
    print(f"{part:.0%} full, {sim.count} particles: 1/60 s of physics takes "
          f"{np.median(a):.1f} ms (99th percentile {np.percentile(a, 99):.1f})", flush=True)
