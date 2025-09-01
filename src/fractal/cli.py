from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import List

from .gen import FractalParams, render_frame, loop_params
from .attention import Priors, load_priors, save_priors, reward_from_row, julia_bins, mandel_bins
from .music import write_music_wav


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fractals", description="Generate looping fractal videos and images")
    p.add_argument("--out", default="out/fractals", help="Output directory")
    p.add_argument("--count", type=int, default=6, help="How many loops to generate")
    p.add_argument("--width", type=int, default=540)
    p.add_argument("--height", type=int, default=960)
    p.add_argument("--seconds", type=float, default=8.0)
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--kind", choices=["mandelbrot", "julia"], default="julia")
    p.add_argument("--palette", default="neon")
    p.add_argument("--max-iter", type=int, default=220)
    p.add_argument("--sym", type=int, default=3, help="Kaleidoscope symmetry folds (1=off)")
    p.add_argument("--step", type=int, default=2, help="Render every Nth frame; ffmpeg interpolates to fps")
    p.add_argument("--execute", action="store_true", help="Render frames to MP4 with ffmpeg")
    p.add_argument("--music", default="", help="Optional music file to mux")
    p.add_argument("--model", default="out/fractals/model.json", help="Priors model path (learned attention)")
    p.add_argument("--gpu", choices=["none","gl"], default="none", help="GPU backend (gl requires moderngl)")
    sub = p.add_subparsers(dest="cmd")

    evo = sub.add_parser("evolve", help="Update model priors from a metrics CSV")
    evo.add_argument("--metrics", required=True, help="CSV with columns: loop_path, ctr, completion, rewatch or reward")
    evo.add_argument("--model", default="out/fractals/model.json")
    evo.add_argument("--base", default="out/fractals", help="Base directory for loops (to find meta.json)")
    return p


def rand_params(kind: str, palette: str, max_iter: int) -> FractalParams:
    if kind == "julia":
        # Sample c on a ring that tends to produce interesting shapes
        r = random.uniform(0.2, 0.8)
        theta = random.uniform(0, 6.283)
        c_re = r * (random.choice([1, -1])) * abs(random.uniform(0.3, 0.9)) * 0.9 * (1 if random.random() < 0.5 else -1)
        c_im = r * (random.choice([1, -1])) * abs(random.uniform(0.2, 0.8))
        return FractalParams(kind=kind, c_re=c_re, c_im=c_im, center_x=0.0, center_y=0.0, scale=3.0, max_iter=max_iter, palette=palette)
    else:
        cx = random.uniform(-0.8, -0.2)
        cy = random.uniform(-0.3, 0.3)
        sc = random.uniform(2.5, 3.5)
        return FractalParams(kind=kind, center_x=cx, center_y=cy, scale=sc, max_iter=max_iter, palette=palette)


def sample_params_with_priors(priors: Priors, max_iter: int) -> FractalParams:
    import random, math
    # Candidates
    kinds = ["julia", "mandelbrot"]
    palettes = ["neon", "sunset"]
    syms = [1, 3, 4, 5, 6]
    # Build mean map
    kind_map = {k: priors.mu(f"kind:{k}", 0.5) for k in kinds}
    pal_map = {p: priors.mu(f"palette:{p}", 0.5) for p in palettes}
    sym_map = {str(s): priors.mu(f"sym:{s}", 0.5) for s in syms}
    # Choose
    from .attention import weighted_choice
    kind = weighted_choice(kind_map)
    palette = weighted_choice(pal_map)
    sym = int(weighted_choice(sym_map))
    if kind == "julia":
        # choose ring and quadrant then sample c on that region
        ring_keys = ["r0", "r1", "r2", "r3", "r4"]
        quad_keys = ["++", "+-", "-+", "--"]
        ring_map = {rk: priors.mu(f"julia_ring:{rk}", 0.5) for rk in ring_keys}
        quad_map = {qk: priors.mu(f"julia_quad:{qk}", 0.5) for qk in quad_keys}
        ring = weighted_choice(ring_map)
        quad = weighted_choice(quad_map)
        # sample radius within ring
        ring_bounds = {
            "r0": (0.05, 0.2),
            "r1": (0.2, 0.4),
            "r2": (0.4, 0.6),
            "r3": (0.6, 0.8),
            "r4": (0.8, 1.0),
        }
        r_lo, r_hi = ring_bounds.get(ring, (0.2, 0.8))
        r = random.uniform(r_lo, r_hi)
        ang = random.uniform(0, 2 * math.pi)
        re = r * math.cos(ang)
        im = r * math.sin(ang)
        if quad == "+-":
            im = -abs(im)
            re = abs(re)
        elif quad == "-+":
            im = abs(im)
            re = -abs(re)
        elif quad == "--":
            im = -abs(im)
            re = -abs(re)
        return FractalParams(kind=kind, c_re=re, c_im=im, center_x=0.0, center_y=0.0, scale=3.0, max_iter=max_iter, palette=palette, sym=sym)
    else:
        # pick coarse bins then sample center
        xbins = ["b0", "b1", "b2"]
        ybins = ["b0", "b1", "b2"]
        xmap = {b: priors.mu(f"mandel_x:{b}", 0.5) for b in xbins}
        ymap = {b: priors.mu(f"mandel_y:{b}", 0.5) for b in ybins}
        xb = weighted_choice(xmap)
        yb = weighted_choice(ymap)
        def sample_bin(b: str, edges=(-1.5, -0.5, 0.5)):
            if b == "b0":
                return random.uniform(-1.8, edges[0])
            if b == "b1":
                return random.uniform(edges[0], edges[1])
            if b == "b2":
                return random.uniform(edges[1], edges[2])
            return random.uniform(edges[0], edges[2])
        cx = sample_bin(xb, (-1.5, -0.5, 0.5))
        cy = sample_bin(yb, (-1.0, 0.0, 1.0))
        sc = random.uniform(2.5, 3.5)
        return FractalParams(kind=kind, center_x=cx, center_y=cy, scale=sc, max_iter=max_iter, palette=palette, sym=sym)


def ffmpeg_render(
    frames_dir: Path,
    mp4_path: Path,
    src_fps: int,
    tgt_fps: int,
    music: str | None = None,
    scale_up: tuple[int, int] | None = (1080, 1920),
) -> None:
    pattern = frames_dir / "%06d.ppm"
    cmd = ["ffmpeg", "-y", "-framerate", str(src_fps), "-i", str(pattern)]
    if music:
        cmd += ["-i", str(music)]
    # Build filter graph after inputs
    if scale_up:
        fc = f"[0:v]minterpolate=fps={tgt_fps},scale={scale_up[0]}:{scale_up[1]}:flags=lanczos,format=yuv420p[v]"
    else:
        fc = f"[0:v]minterpolate=fps={tgt_fps},format=yuv420p[v]"
    cmd += ["-filter_complex", fc, "-map", "[v]"]
    if music:
        cmd += ["-map", "1:a", "-shortest"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        str(mp4_path),
    ]
    subprocess.run(cmd, check=True)


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.cmd == "evolve":
        # Update priors model from metrics CSV
        import csv
        priors = load_priors(Path(args.model))
        base = Path(args.base)
        with open(args.metrics, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                loop_path = Path(row.get("loop_path", "")).strip() if hasattr(Path, 'strip') else Path(row.get("loop_path", ""))
                lp = Path(row.get("loop_path", ""))
                if not lp.is_absolute():
                    lp = base / lp
                meta_path = lp / "meta.json"
                if not meta_path.exists():
                    # try directly as a file path to meta.json
                    if Path(row.get("loop_path", "")).exists():
                        meta_path = Path(row.get("loop_path", ""))
                    else:
                        continue
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                r = reward_from_row(row)
                priors.update_from_meta(meta, r)
        save_priors(Path(args.model), priors)
        print(f"Updated priors at {args.model}")
        return
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    have_ffmpeg = shutil.which("ffmpeg") is not None
    total_frames = max(1, int(args.seconds * args.fps))
    priors = load_priors(Path(args.model))

    for idx in range(1, args.count + 1):
        seed = random.randint(0, 1_000_000_000)
        # sample with priors; fall back to CLI-provided defaults if needed
        try:
            params = sample_params_with_priors(priors, args.max_iter)
        except Exception:
            params = rand_params(args.kind, args.palette, args.max_iter)
        params.sym = max(1, int(args.sym))
        loop = loop_params(seed, params, frames=total_frames)
        loop_dir = out / f"loop_{idx:02d}"
        frames_dir = loop_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "seed": seed,
            "params": asdict(params),
            "frames": total_frames,
            "fps": args.fps,
            "seconds": args.seconds,
            "size": [args.width, args.height],
        }
        (loop_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        # Render frames (CPU or GPU)
        step = max(1, args.step)
        if args.gpu == "gl":
            from . import gpu_gl
            if gpu_gl.available():
                # subsample frames for speed
                sub_loop = [(phase, p) for i, (phase, p) in enumerate(loop, start=1) if (i - 1) % step == 0]
                gpu_gl.render_frames_gl(frames_dir, args.width, args.height, sub_loop)
            else:
                print("[warn] moderngl not available; falling back to CPU renderer")
                out_idx = 0
                for f_idx, (phase, p) in enumerate(loop, start=1):
                    if (f_idx - 1) % step != 0:
                        continue
                    out_idx += 1
                    frame_path = frames_dir / f"{out_idx:06d}.ppm"
                    render_frame(frame_path, args.width, args.height, p, palette_offset=phase)
        else:
            out_idx = 0
            for f_idx, (phase, p) in enumerate(loop, start=1):
                if (f_idx - 1) % step != 0:
                    continue
                out_idx += 1
                frame_path = frames_dir / f"{out_idx:06d}.ppm"
                render_frame(frame_path, args.width, args.height, p, palette_offset=phase)

        if args.execute and have_ffmpeg:
            mp4 = loop_dir / "video.mp4"
            source_fps = max(1, int(args.fps / max(1, args.step)))
            music_file = args.music or ""
            if not music_file:
                # generate procedural music for this loop
                music_path = loop_dir / "music.wav"
                try:
                    write_music_wav(music_path, args.seconds, params)
                    music_file = str(music_path)
                except Exception as e:
                    print(f"[warn] failed to generate music: {e}")
                    music_file = ""
            ffmpeg_render(frames_dir, mp4, src_fps=source_fps, tgt_fps=args.fps, music=(music_file or None), scale_up=(1080,1920))

    print(f"Generated {args.count} loops at {out}")


if __name__ == "__main__":
    main()
