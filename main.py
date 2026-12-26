"""Falling sand in a picture frame you can turn.  Run: python main.py"""

import argparse
import ctypes
import math
import sys
import time

import moderngl
import pygame

import sim as S
from render import Renderer

MATERIALS = [(S.SAND, "Sand", (222, 178, 110)), (S.WATER, "Water", (62, 150, 215)),
             (S.STONE, "Stone", (128, 130, 136)), (S.GOLD, "Gold", (255, 196, 60)),
             (S.ANTIGRAV, "Antigrav", (190, 176, 255)), (S.BEES, "Bees", (255, 158, 22)),
             (S.STYROFOAM, "Styrofoam", (238, 242, 248))]
HELP = [("Left / Right", "turn the frame"), ("R", "level it"), ("T", "turn by itself"),
        ("Mouse", "pour / erase"), ("Wheel", "brush size"), ("F", "add a sample mix"),
        ("Space", "pause"), ("C", "clear"), ("H", "hide this panel"), ("F11", "full screen")]

TURN_SPEED = 1.2       # radians per second while a key is held
AUTO_SPEED = 0.35
MAX_STEPS = 56         # per drawn frame; on a slow GPU time slows down instead of stuttering


def refresh_rate():
    """The monitor's refresh rate, or 60 where it cannot be found out."""
    if sys.platform == "win32":
        dc = ctypes.windll.user32.GetDC(None)
        hz = ctypes.windll.gdi32.GetDeviceCaps(dc, 116)      # VREFRESH
        ctypes.windll.user32.ReleaseDC(None, dc)
        if hz > 1:
            return hz
    return 60


class Panel:
    """The palette on the left, drawn with pygame and only redrawn when it changes."""

    def __init__(self, height):
        k = max(0.8, min(1.6, height / 1000))
        self.k = k
        self.width = round(212 * k)
        self.size = (self.width, height)
        self.font = pygame.font.SysFont("segoeui,arial", round(17 * k))
        self.small = pygame.font.SysFont("segoeui,arial", round(13 * k))
        self.rows = [pygame.Rect(round(14 * k), round((20 + 44 * i) * k), round(184 * k), round(38 * k))
                     for i in range(len(MATERIALS))]
        self.state = None

    def hit(self, pos):
        for (kind, _, _), r in zip(MATERIALS, self.rows):
            if r.collidepoint(pos):
                return kind

    def update(self, renderer, selected, hover, brush, fps, count, note):
        state = (selected, hover, brush, fps, count, note)
        if state == self.state:
            return
        self.state = state
        k = self.k
        s = pygame.Surface(self.size, pygame.SRCALPHA)
        for i, ((kind, name, col), r) in enumerate(zip(MATERIALS, self.rows)):
            on = kind == selected
            pygame.draw.rect(s, (255, 255, 255, 38 if on else 22 if kind == hover else 9), r, border_radius=round(9 * k))
            if on:
                pygame.draw.rect(s, (*col, 230), r, max(1, round(1.6 * k)), border_radius=round(9 * k))
            pygame.draw.circle(s, (*col, 255), (r.x + round(20 * k), r.centery), round(8 * k))
            self._text(s, self.font, name, (238, 238, 242) if on else (186, 188, 196), (r.x + round(38 * k), r.centery), "midleft")
            self._text(s, self.small, str(i + 1), (128, 130, 140), (r.right - round(12 * k), r.centery), "midright")
        y = self.rows[-1].bottom + round(18 * k)
        x = self.rows[0].x + round(4 * k)
        for line in (f"Brush {brush}", f"{count:,} grains", f"{fps} FPS{note}"):
            self._text(s, self.small, line, (170, 172, 182), (x, y), "topleft")
            y += round(19 * k)
        y = self.size[1] - round((len(HELP) * 19 + 16) * k)
        for key, what in HELP:
            self._text(s, self.small, key, (178, 180, 190), (x, y), "topleft")
            self._text(s, self.small, what, (122, 124, 134), (x + round(80 * k), y), "topleft")
            y += round(19 * k)
        renderer.set_ui(self.size, pygame.image.tobytes(s, "RGBA"))

    @staticmethod
    def _text(surface, font, text, color, pos, anchor):
        img = font.render(text, True, color)
        surface.blit(img, img.get_rect(**{anchor: pos}))


class App:
    def __init__(self, across):
        if sys.platform == "win32":
            # Draw at the screen's real resolution, and prefer the fast GPU on laptops with two.
            for call in (lambda: ctypes.windll.shcore.SetProcessDpiAwareness(2),
                         lambda: ctypes.WinDLL("nvapi64.dll")):
                try:
                    call()
                except OSError:
                    pass
        pygame.init()
        for attr, v in ((pygame.GL_CONTEXT_MAJOR_VERSION, 4), (pygame.GL_CONTEXT_MINOR_VERSION, 3),
                        (pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)):
            pygame.display.gl_set_attribute(attr, v)
        dw, dh = pygame.display.get_desktop_sizes()[0]
        h = min(1300, dh - 130)
        self.windowed = (min(dw - 40, round(h * 1.2)), h)
        pygame.display.set_caption("Falling Sand")
        self.fullscreen = False
        self.set_mode()
        self.ctx = moderngl.create_context(require=430)
        self.sim = S.Sim(self.ctx, across)
        self.panel = Panel(self.windowed[1])
        self.renderer = Renderer(self.sim, pygame.display.get_window_size())
        self.show_panel = True
        self.fit()

        self.kind = S.SAND
        self.brush = 5
        self.target = 0.0
        self.auto = self.paused = False
        self.last_mouse = None
        self.debt = 0.0
        self.fps = 0
        self.refresh = refresh_rate()

    def set_mode(self):
        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if self.fullscreen:
            pygame.display.set_mode((0, 0), flags | pygame.FULLSCREEN, vsync=1)
        else:
            pygame.display.set_mode(self.windowed, flags | pygame.RESIZABLE, vsync=1)

    def fit(self):
        size = pygame.display.get_window_size()
        self.ctx.screen.viewport = (0, 0, *size)
        if self.panel.size[1] != size[1]:
            self.panel = Panel(size[1])
        self.renderer.resize(size, self.panel.width if self.show_panel else 0)
        self.last_mouse = None

    def sample(self):
        """A bit of everything, arranged to do something interesting when turned."""
        s, q = self.sim, S.BOX / 760
        for a, b in (((-330, 40), (-90, 120)), ((330, -20), (90, 60)), ((-120, -190), (60, -210))):
            s.paint((a[0] * q, a[1] * q), (b[0] * q, b[1] * q), 9, S.STONE)
        s.fill(S.SAND, -330, -260, -170, 0)
        s.fill(S.GOLD, 180, -210, 300, -90)
        s.fill(S.WATER, -370, 235, 370, 370)
        s.fill(S.STYROFOAM, -100, -300, 40, -235)
        s.fill(S.ANTIGRAV, 60, 130, 200, 200)
        for i in range(12):
            s.paint((-60 + 14 * i, -20), (-60 + 14 * i, -20), 6, S.BEES)

    def key(self, key):
        if key == pygame.K_ESCAPE:
            return False
        if pygame.K_1 <= key <= pygame.K_7:
            self.kind = MATERIALS[key - pygame.K_1][0]
        elif key == pygame.K_c:
            self.sim.clear()
        elif key == pygame.K_SPACE:
            self.paused = not self.paused
        elif key == pygame.K_t:
            self.auto = not self.auto
        elif key == pygame.K_r:
            self.auto = False
            self.target = round(self.sim.angle / math.tau) * math.tau
        elif key == pygame.K_f:
            self.sample()
        elif key == pygame.K_h:
            self.show_panel = not self.show_panel
            self.fit()
        elif key == pygame.K_F11:
            self.fullscreen = not self.fullscreen
            self.set_mode()
            self.fit()
        return True

    def pour(self, pos, buttons):
        here = self.renderer.to_frame(*pos)
        last = self.last_mouse or here
        self.last_mouse = here if buttons[0] or buttons[2] else None
        radius = self.brush * 4.0
        if buttons[0]:
            self.sim.paint(last, here, radius, self.kind)
        elif buttons[2]:
            self.sim.erase(last, here, radius)

    def step(self, dt):
        if self.auto:
            self.target += AUTO_SPEED * dt
        if self.paused:
            return
        self.debt = min(self.debt + dt / S.SUBSTEP, MAX_STEPS)
        steps = int(self.debt)
        self.debt -= steps
        while steps > 0:      # ease towards the target angle in short stretches
            n = min(steps, 8)
            rate = (self.target - self.sim.angle) * 5.0
            self.sim.advance(n, max(-TURN_SPEED * 1.5, min(TURN_SPEED * 1.5, rate)))
            steps -= n

    def run(self, seconds=None):
        clock = pygame.time.Clock()
        start = last = time.perf_counter()
        next_stats, pressed_panel = 0.0, False
        while seconds is None or last - start < seconds:
            for e in pygame.event.get():
                if e.type == pygame.QUIT or e.type == pygame.KEYDOWN and not self.key(e.key):
                    return
                if e.type == pygame.MOUSEWHEEL:
                    self.brush = max(1, min(20, self.brush + e.y))
                elif e.type == pygame.VIDEORESIZE and not self.fullscreen:
                    self.windowed = (max(e.w, 400), max(e.h, 300))
                    self.fit()
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.show_panel:
                    kind = self.panel.hit(e.pos)
                    if kind:
                        self.kind, pressed_panel = kind, True
                elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                    pressed_panel = False

            now = time.perf_counter()
            dt, last = min(now - last, 0.1), now
            keys = pygame.key.get_pressed()
            turn = (keys[pygame.K_LEFT] or keys[pygame.K_a]) - (keys[pygame.K_RIGHT] or keys[pygame.K_d])
            self.target += turn * TURN_SPEED * dt

            pos = pygame.mouse.get_pos()
            hover = self.panel.hit(pos) if self.show_panel else None
            self.pour(pos, (False,) * 3 if pressed_panel else pygame.mouse.get_pressed())
            self.step(dt)

            if now >= next_stats:
                next_stats = now + 0.25
                self.fps = round(clock.get_fps())
                self.sim.sync_count()
            note = "  (paused)" if self.paused else ""
            if self.show_panel:
                self.panel.update(self.renderer, self.kind, hover, self.brush, self.fps, self.sim.count, note)
            color = next(c for k, _, c in MATERIALS if k == self.kind)
            ring = 0 if hover or not pygame.mouse.get_focused() else self.brush * 4.0 * self.renderer.scale
            self.renderer.draw(now - start, (*pos, ring), [c / 255 for c in color], self.show_panel)
            pygame.display.flip()
            clock.tick(self.refresh)      # vsync alone is not honoured on every system


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--grains", type=int, default=230, metavar="N",
                    help="grains across the frame, 60 to 300 (default 230); fewer is faster")
    ap.add_argument("--sample", action="store_true", help="start with a sample mix")
    args = ap.parse_args()
    try:
        app = App(max(60, min(300, args.grains)))
    except (ValueError, moderngl.Error) as e:
        sys.exit(f"This needs a GPU and driver with OpenGL 4.3 or newer.\n{e}")
    if args.sample:
        app.sample()
    app.run()
    pygame.quit()


if __name__ == "__main__":
    main()
