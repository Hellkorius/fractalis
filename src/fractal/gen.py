from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple, List

from .palette import gradient


@dataclass
class FractalParams:
    kind: str = "mandelbrot"  # or julia
    c_re: float = -0.7
    c_im: float = 0.27015
    center_x: float = -0.5
    center_y: float = 0.0
    scale: float = 3.0  # width of view in complex plane
    max_iter: int = 200
    palette: str = "neon"
    sym: int = 1  # kaleidoscope symmetry folds (1 = off)
    rotate: float = 0.0  # rotation radians applied to view


def mandelbrot(x: float, y: float, max_iter: int) -> float:
    zr = 0.0
    zi = 0.0
    cr = x
    ci = y
    it = 0
    while zr * zr + zi * zi <= 4.0 and it < max_iter:
        zr2 = zr * zr - zi * zi + cr
        zi = 2.0 * zr * zi + ci
        zr = zr2
        it += 1
    if it == max_iter:
        return 0.0
    # Smooth coloring
    mod = zr * zr + zi * zi
    mu = it - math.log(math.log(mod, 2.0), 2.0) if mod > 0 else it
    return mu / max_iter


def julia(x: float, y: float, cr: float, ci: float, max_iter: int) -> float:
    zr = x
    zi = y
    it = 0
    while zr * zr + zi * zi <= 4.0 and it < max_iter:
        zr2 = zr * zr - zi * zi + cr
        zi = 2.0 * zr * zi + ci
        zr = zr2
        it += 1
    if it == max_iter:
        return 0.0
    mod = zr * zr + zi * zi
    mu = it - math.log(math.log(mod, 2.0), 2.0) if mod > 0 else it
    return mu / max_iter


def render_frame(path: Path, width: int, height: int, p: FractalParams, palette_offset: float = 0.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write binary PPM (P6) to avoid external image libs
    aspect = width / height
    view_w = p.scale
    view_h = p.scale / aspect
    x0 = p.center_x - view_w / 2
    y0 = p.center_y - view_h / 2

    with path.open("wb") as f:
        header = f"P6\n{width} {height}\n255\n".encode("ascii")
        f.write(header)
        for j in range(height):
            # screen coords in [-1,1] for symmetry ops
            ny = (j / (height - 1)) * 2.0 - 1.0
            y = y0 + (j / (height - 1)) * view_h
            row = bytearray()
            for i in range(width):
                nx = (i / (width - 1)) * 2.0 - 1.0
                # Kaleidoscope fold in screen space (visual symmetry)
                if p.sym and p.sym > 1:
                    import math as _m
                    theta = _m.atan2(ny, nx)
                    r = (_m.hypot(nx, ny))
                    wedge = _m.pi * 2.0 / float(p.sym)
                    theta = (_m.fmod(theta, wedge) + wedge) % wedge
                    if theta > wedge / 2:
                        theta = wedge - theta
                    nx = r * _m.cos(theta)
                    ny = r * _m.sin(theta)
                # Rotation
                if p.rotate:
                    import math as _m
                    cx = nx
                    cy = ny
                    nx = cx * _m.cos(p.rotate) - cy * _m.sin(p.rotate)
                    ny = cx * _m.sin(p.rotate) + cy * _m.cos(p.rotate)
                # Map to complex plane
                x = x0 + ((nx + 1.0) * 0.5) * view_w
                y = y0 + ((ny + 1.0) * 0.5) * view_h
                if p.kind == "mandelbrot":
                    t = mandelbrot(x, y, p.max_iter)
                else:
                    t = julia(x, y, p.c_re, p.c_im, p.max_iter)
                r, g, b = gradient((t + palette_offset) % 1.0, scheme=p.palette)
                row += bytes((r, g, b))
            f.write(row)


def loop_params(seed: int, base: FractalParams, frames: int) -> List[Tuple[float, FractalParams]]:
    # Palette phase + spiral camera + rotation + (for Julia) c-param orbit
    out = []
    import math as _m
    rng = _m
    for f in range(frames):
        t = f / frames
        phase = (t) % 1.0
        # Spiral path around base center
        rad = 0.25 * (1.0 + _m.sin(2 * _m.pi * t))
        ang = 2 * _m.pi * t
        cx = base.center_x + rad * _m.cos(ang) * 0.5
        cy = base.center_y + rad * _m.sin(ang) * 0.5
        zoom = 1.0 + 0.22 * _m.sin(2 * _m.pi * t)
        rot = 2 * _m.pi * t
        p = FractalParams(
            kind=base.kind,
            c_re=(base.c_re + 0.2 * _m.cos(2 * _m.pi * t)) if base.kind == "julia" else base.c_re,
            c_im=(base.c_im + 0.2 * _m.sin(2 * _m.pi * t)) if base.kind == "julia" else base.c_im,
            center_x=cx,
            center_y=cy,
            scale=base.scale / zoom,
            max_iter=base.max_iter,
            palette=base.palette,
            sym=base.sym,
            rotate=rot,
        )
        out.append((phase, p))
    return out
