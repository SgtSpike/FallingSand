"""Particle physics for the falling sand frame, run on the GPU (see shaders/).

Nothing here is snapped to a grid.  Grains are discs with continuous positions,
solved with the discrete element method: spring + dashpot contacts, and Coulomb
friction with a remembered tangential spring, which is what lets a pile stand
still at its angle of repose.  Water is a position based fluid.  The uniform
grid is only used to find neighbours, so no direction is special and the
behaviour is the same at every tilt.

Positions are stored in the frame's own axes, while velocities are measured
against the room.  Stepping therefore only needs the frame's rotation applied
to each particle, and centrifugal, Coriolis and Euler effects come out exactly
without being modelled separately.

Axes are x right, y down.  A positive angle turns the frame clockwise.
"""

import math
import os
import re

import moderngl
import numpy as np

EMPTY, SAND, WATER, STONE, GOLD, ANTIGRAV, BEES, STYROFOAM = range(8)

BOX = 760.0            # inner side of the frame, in world units
GRAVITY = 1500.0       # world units / s^2
SUBSTEP = 1.0 / 2400.0

#                empty sand  water stone gold  anti  bees  styro
DENSITY      = [1.0, 2.0,  1.0,  1.0,  5.0,  0.7,  0.5,  0.2]    # stone is immovable
GRAVITY_SIGN = [0.0, 1.0,  1.0,  0.0,  1.0, -1.0,  1.0,  1.0]
AIR_DRAG     = [0.0, 0.15, 0.05, 0.0,  0.05, 0.6,  0.5,  2.5]    # 1/s
FRICTION     = [0.0, 0.50, 0.0,  0.6,  0.45, 0.45, 0.05, 0.45]
RADIUS_MIN   = [0.0, 0.40, 0.45, 0.50, 0.40, 0.42, 0.55, 0.52]   # in grain diameters
RADIUS_MAX   = [0.0, 0.58, 0.45, 0.50, 0.55, 0.58, 0.60, 0.62]
MAX_RADIUS = 0.625

# Contact stiffness and damping, as a share of the overlap corrected per substep.
# Contacts are evaluated at predicted positions, which is only stable while
# 3 * stiffness + 2 * damping < 4, summed over a grain's neighbours.  For six neighbours
# the sums are about 3 KN + KT and 3 BN + BT, so these cannot be raised much.
KN, KT = 0.28, 0.14
BN, BT = 0.10, 0.08
# A grain needs this many contacts, on average, for its full grip (see solve.glsl).
GRIP = 2.15

# Same limit for the water's pressure solve.
PRESSURE = 0.25

# In 2D, touching discs are watertight, so a sealed layer of beads under water could never
# float up.  Water seeps through instead: a grain and a water particle that touch and are in
# the wrong order by density trade places, at this rate per second.
SEEP_RATE = 15.0
SEEP_EVERY = 16        # substeps between tries

SPACING = {WATER: 0.95, STONE: 0.92}    # of newly painted particles; 1.16 otherwise

SHADERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shaders")


class Sim:
    def __init__(self, ctx, across=230):
        self.ctx = ctx
        self.d = BOX / across                       # mean grain diameter
        self.cell = 2 * MAX_RADIUS * self.d
        self.ng = math.ceil(BOX / self.cell)
        self.cap = int(across * across * 1.35)
        self.gravity = GRAVITY
        self.angle = 0.0
        self.count = 0
        self.tick = 0

        def floats(v):
            return ", ".join(repr(float(x)) for x in v)
        self.consts = dict(
            BOX=BOX, D=self.d, CELL=self.cell, NG=self.ng, CAP=self.cap, RHO0=self._rest_density(),
            SCAN=256 if self.ng <= 256 else 512, GRIP=GRIP, KN=KN, KT=KT, BN=BN, BT=BT, PRESSURE=PRESSURE,
            DENSITY=floats(DENSITY), GRAVITY_SIGN=floats(GRAVITY_SIGN), AIR_DRAG=floats(AIR_DRAG),
            SEEP_CHANCE=SEEP_RATE * SEEP_EVERY * SUBSTEP, FRICTION=floats(FRICTION), RADIUS_MIN=floats(RADIUS_MIN), RADIUS_MAX=floats(RADIUS_MAX))

        n, cells = self.cap, self.ng * self.ng
        sizes = [16 * n, 8 * n, 16 * n, 64 * n, 16 * n, 16 * n, 64 * n, 8 * n, 4 * n,
                 4 * (cells + 1), 4 * cells, 4 * (self.ng + 2), 4 * n]
        self.buffers = [ctx.buffer(data=bytes(s)) for s in sizes]
        self.meta = self.buffers[11]
        self.programs = {name: ctx.compute_shader(self.source(name)) for name in (
            "predict", "rows", "total", "offsets", "scatter", "density", "solve", "paint", "erase")}
        self.bind()

    def source(self, name, body=True):
        """A shader's text with the shared header and this simulation's constants."""
        with open(os.path.join(SHADERS, "common.glsl")) as f:
            text = "#version 430\n" + f.read()
        if body:
            with open(os.path.join(SHADERS, name + ".glsl")) as f:
                text += f.read()
        return re.sub(r"@(\w+)@", lambda m: str(self.consts[m[1]]), text)

    def _rest_density(self):
        """Kernel sum of a hexagonal packing with one water particle per grain-sized area."""
        a, h, total = 0.93, 2.3, 0.0
        for i in range(-4, 5):
            for j in range(-4, 5):
                total += max(0.0, 1 - math.hypot(a * (i + 0.5 * j), a * j * math.sqrt(3) / 2) / h) ** 2
        return total

    def bind(self):
        for i, b in enumerate(self.buffers):
            b.bind_to_storage_buffer(i)

    def swap_history(self):
        b = self.buffers
        b[3], b[6] = b[6], b[3]
        b[3].bind_to_storage_buffer(3)
        b[6].bind_to_storage_buffer(6)

    def _run(self, name, items, items_y=None):
        size = 8 if name == "paint" else 64
        self.programs[name].run(-(-items // size), 1 if items_y is None else -(-items_y // size), 1)
        self.ctx.memory_barrier(moderngl.SHADER_STORAGE_BARRIER_BIT)

    # ------------------------------------------------------------------ stepping

    def advance(self, steps, rate=0.0, dt=SUBSTEP):
        """Run substeps while the frame turns at `rate` radians per second."""
        if not self.count:
            self.angle += steps * rate * dt
            return
        p = self.programs
        dth = rate * dt
        turn = (math.cos(dth), math.sin(dth))
        for name in ("predict", "solve"):
            p[name]["turn"] = turn
        for name in ("predict", "density", "solve"):
            p[name]["dt"] = dt
        grav, tick = p["predict"]["grav"], p["predict"]["tick"]
        down, seep = p["solve"]["down"], p["solve"]["seep"]
        for _ in range(steps):
            grav.value = (math.sin(self.angle) * self.gravity, math.cos(self.angle) * self.gravity)
            tick.value = self.tick
            down.value = (math.sin(self.angle), math.cos(self.angle))
            seep.value = 0 if self.tick % SEEP_EVERY else 1 + self.tick
            self.tick = (self.tick + 1) & 0x7FFFFFFF
            self._run("predict", self.count)
            p["rows"].run(1, self.ng, 1)
            self.ctx.memory_barrier(moderngl.SHADER_STORAGE_BARRIER_BIT)
            self._run("total", 1)
            self._run("offsets", self.ng * self.ng)
            self._run("scatter", self.count)
            self._run("density", self.count)
            self._run("solve", self.count)
            self.swap_history()
            self.angle += dth

    # ------------------------------------------------------------------ editing

    def sync_count(self):
        self.ctx.memory_barrier(moderngl.BUFFER_UPDATE_BARRIER_BIT)
        self.count = min(self.cap, int(np.frombuffer(self.meta.read(4), np.int32)[0]))

    def clear(self):
        self.meta.write(bytes(4))
        self.buffers[9].clear()
        self.count = 0

    def _lattice(self, a, b, reach, radius, ptype, prob):
        """Offer every lattice point within `reach` of the middle of a..b to the paint shader."""
        s = SPACING.get(ptype, 1.16) * self.d
        tilt, phase = np.random.rand() * math.tau, np.random.rand(2)
        n = min(math.ceil(reach / s), 2 * math.ceil(BOX / s)) + 1
        m = math.ceil(n / 0.8660254)
        p = self.programs["paint"]
        for k, v in dict(a=a, b=b, radius=radius, type=ptype, spacing=s, prob=prob, phase=tuple(phase),
                         tilt=(math.cos(tilt), math.sin(tilt)), origin=(-n, -m), size=(2 * n + 1, 2 * m + 1),
                         tick=np.random.randint(1 << 30)).items():
            p[k] = v
        self._run("paint", 2 * n + 1, 2 * m + 1)
        self.sync_count()

    def paint(self, a, b, radius, ptype):
        """Fill the stroke from a to b (frame axes) with particles where there is room."""
        # Only the part near the frame matters, however far outside the mouse went.
        far = BOX / 2 + radius
        a, b = (tuple(max(-far, min(far, u)) for u in q) for q in (a, b))
        self._lattice(a, b, math.dist(a, b) / 2 + radius, radius, ptype, 1.0 if ptype == STONE else 0.7)

    def fill(self, ptype, x0, y0, x1, y1):
        """Fill a rectangle (frame axes)."""
        self._lattice((x0, y0), (x1, y1), math.hypot(x1 - x0, y1 - y0) / 2, -1.0, ptype,
                      1.0 if ptype in (WATER, STONE) else 0.85)

    def erase(self, a, b, radius):
        if self.count:
            p = self.programs["erase"]
            p["a"], p["b"], p["radius"] = a, b, radius
            self._run("erase", self.count)

    # ------------------------------------------------------------------ inspection

    def snapshot(self):
        """Live particles as numpy arrays: types, positions, velocities."""
        self.sync_count()
        n = self.count
        read = lambda i, w: np.frombuffer(self.buffers[i].read(4 * w * n), np.float32).reshape(n, w) if n else np.zeros((0, w))
        att = read(2, 4)
        t = att[:, 1].astype(int)
        keep = t != EMPTY
        return t[keep], read(0, 4)[keep][:, :2], read(1, 2)[keep]
