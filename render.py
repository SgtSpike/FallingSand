"""Draws the simulation straight from the particle buffers (see shaders/scene.frag)."""

import math
import os

import moderngl

import sim as S

WOOD = 38.0            # width of the frame's wood, in world units
LEVELS = 5             # of bloom


class Renderer:
    def __init__(self, sim, size, target=None):
        self.sim, self.ctx = sim, sim.ctx
        self.target = target or self.ctx.screen
        sim.consts.update(WOOD=WOOD, SUBRATE=1 / S.SUBSTEP)
        self.occupancy = self.ctx.compute_shader(sim.source("occupancy"))
        self.lighting = self.ctx.compute_shader(sim.source("light"))
        n = (sim.ng, sim.ng)
        self.occ = self._texture(n, moderngl.LINEAR_MIPMAP_LINEAR)
        self.light = [self._texture(n), self._texture(n)]

        self.scene = self._quad(sim.source("common", body=False) + self._read("scene.frag", sim.consts))
        self.bloom = self._quad(self._read("bloom.frag"))
        self.final = self._quad(self._read("final.frag"))
        self.ui = None
        self.tick = 0
        self.resize(size)

    def _read(self, name, consts=None):
        with open(os.path.join(S.SHADERS, name)) as f:
            text = f.read()
        for k, v in (consts or {}).items():
            text = text.replace(f"@{k}@", str(v))
        return text

    def _quad(self, fragment):
        p = self.ctx.program(vertex_shader=self._read("quad.vert"), fragment_shader=fragment)
        return self.ctx.vertex_array(p, [])

    def _texture(self, size, minify=moderngl.LINEAR):
        t = self.ctx.texture(size, 4, dtype="f2", data=bytes(8 * size[0] * size[1]))
        t.filter = (minify, moderngl.LINEAR)
        t.repeat_x = t.repeat_y = False
        return t

    @staticmethod
    def _set(vao, **values):
        for k, v in values.items():
            if k in vao.program:
                vao.program[k] = v

    def resize(self, size, left=0):
        """Fit the frame, at any angle, into the window to the right of `left` pixels."""
        self.size = size
        w, h = size
        self.center = ((w + left) / 2, h / 2)
        self.scale = 0.985 * min(w - left, h) / ((S.BOX + 2 * WOOD) * math.sqrt(2))
        for fbo in getattr(self, "fbos", []):
            fbo.color_attachments[0].release()
            fbo.release()
        self.fbos = [self.ctx.framebuffer([self._texture((max(1, w >> k), max(1, h >> k)))]) for k in range(LEVELS + 1)]

    def to_frame(self, x, y):
        """Window pixel to frame coordinates."""
        dx, dy = (x - self.center[0]) / self.scale, (y - self.center[1]) / self.scale
        c, s = math.cos(self.sim.angle), math.sin(self.sim.angle)
        return c * dx + s * dy, -s * dx + c * dy

    def set_ui(self, size, rgba):
        if self.ui is None or self.ui.size != size:
            if self.ui:
                self.ui.release()
            self.ui = self.ctx.texture(size, 4)
        self.ui.write(rgba)

    def draw(self, time, brush=(0, 0, 0), brush_color=(1, 1, 1), show_ui=True):
        sim, ctx = self.sim, self.ctx
        c, s = math.cos(sim.angle), math.sin(sim.angle)
        groups = -(-sim.ng // 8)
        self.tick = (self.tick + 1) & 0xFFFFFF

        self.occ.bind_to_image(0, read=False, write=True)
        self.occupancy.run(groups, groups, 1)
        ctx.memory_barrier()
        self.occ.build_mipmaps()
        self.light.reverse()
        self.occ.use(0)
        self.light[1].use(1)
        self.light[0].bind_to_image(1, read=False, write=True)
        lx, ly = -0.555, -0.832
        self.lighting["occTex"], self.lighting["lastLight"] = 0, 1
        self.lighting["lamp"] = (c * lx + s * ly, -s * lx + c * ly)
        self.lighting["tick"] = self.tick
        self.lighting.run(groups, groups, 1)
        ctx.memory_barrier()

        self.fbos[0].use()
        self.light[0].use(1)
        self._set(self.scene, res=self.size, center=self.center, scale=self.scale, rot=(c, s),
                  time=time % 3600, occTex=0, lightTex=1)
        self.scene.render(vertices=3)

        # Bloom: shrink step by step, then grow back, adding each size on the way.
        self._set(self.bloom, src=0)
        for k in range(1, LEVELS + 1):
            self._pass(k - 1, k, 0 if k == 1 else 1)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        for k in range(LEVELS, 1, -1):
            self._pass(k, k - 1, 2)
        ctx.disable(moderngl.BLEND)

        self.target.use()
        self.fbos[0].color_attachments[0].use(0)
        self.fbos[1].color_attachments[0].use(1)
        if self.ui:
            self.ui.use(2)
        self._set(self.final, scene=0, bloom=1, ui=2, res=self.size,
                  uiSize=self.ui.size if self.ui and show_ui else (0, 0),
                  brush=(*brush, 0), brushColor=brush_color)
        self.final.render(vertices=3)

    def _pass(self, src, dst, mode):
        self.fbos[dst].use()
        self.fbos[src].color_attachments[0].use(0)
        self._set(self.bloom, size=self.fbos[dst].size, mode=mode)
        self.bloom.render(vertices=3)
