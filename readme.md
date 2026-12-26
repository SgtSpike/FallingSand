# Falling Sand

A picture frame full of sand, water, gold, bees and more. Turn it and watch everything pour.

![Screenshot](screenshot.PNG)

## Run

Needs Python 3.9+ and a GPU with OpenGL 4.3 (nearly any from the last ten years; not macOS).

On Windows, double-click `play.bat`. The first run also installs what it needs.

Or, on any system:

```
pip install -r requirements.txt
python main.py --sample
```

Leave out `--sample` to start with an empty frame. `--grains N` sets how fine the grains are
(60 to 300 across the frame, default 230); fewer is faster.

| Control | |
|---|---|
| Left / Right, or A / D | turn the frame |
| R / T | level it / let it turn by itself |
| 1 to 7, or the palette | sand, water, stone, gold, antigrav, bees, styrofoam |
| Left / right mouse button | pour / erase |
| Mouse wheel | brush size |
| F | add a sample mix |
| Space / C | pause / clear |
| H / F11 / Esc | hide the panel / full screen / quit |

## How it works

Every grain is a disc with a continuous position, not a cell in a grid, so no direction is
special and everything behaves the same at any tilt.

- **Grains** push apart like stiff springs and hold each other with friction that remembers how
  far it has been stretched (the discrete element method). That is what lets a pile stand still.
- **Water** is a position based fluid.
- **Turning** the frame gives centrifugal and Coriolis effects without modelling them
  separately: velocities are kept relative to the room, positions relative to the frame.
- **Density** decides what floats and what sinks.

It all runs on the GPU, 2400 steps per simulated second. The renderer reads the grains directly
from GPU memory.

| File | |
|---|---|
| `main.py` | window, controls, palette |
| `sim.py`, `shaders/*.glsl` | physics; material properties are at the top of `sim.py` |
| `render.py`, `shaders/*.frag` | drawing |
| `tests/physics_check.py` | checks that slopes, water level and sorting are the same at every tilt |
| `tests/speed.py` | times the physics |
