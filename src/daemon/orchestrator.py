from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from .event_log import EventLog
from .features import extract_features
from .reward import RewardModel
from .bandit import ThompsonBandit
from .grimoire import RITUALS, make_beats
from .sigil import make_title_variants, make_thumb_specs
from .utils import slugify, write_json, read_json, today_str
from .render import write_srt, make_ffmpeg_script
from .audio import write_tts_script, write_audio_mix_script


DEFAULT_CONFIG = {
    "platform": "shorts",
    "reward_weights": {"ctr": 0.4, "retention": 0.4, "rewatch": 0.2},
}


def load_model(path: Path) -> RewardModel:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        return RewardModel.from_dict(data)
    return RewardModel()


def save_model(path: Path, model: RewardModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def pick_ritual(seed: str, model: RewardModel, platform: str) -> Dict[str, Any]:
    # Score each ritual using model priors on features inferred from default settings
    candidates = []
    for r in RITUALS:
        item = {
            "template_id": r["id"],
            "hook_len": 2.0,
            "beats_per_min": 60,
            "num_density": 0.15,
            "proper_noun_density": 0.15,
            "title_has_number": True,
            "title_len": 40,
            "thumb_warm_cool": "warm",
            "thumb_words": 4,
            "post_hour": datetime.utcnow().hour,
            "platform": platform,
        }
        score = model.predict(extract_features(item))
        candidates.append((score, r))
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def run_daily(
    workdir: Path,
    seeds_path: Path,
    count: int,
    verbose: bool,
    llm: str = "none",
    llm_model: str = "",
    execute: bool = False,
    font: str = "",
    music: str = "",
    voice: str = "en-us",
    voice_pack: str = "mentor",
    assets: str = "",
) -> None:
    config_path = Path("daemon/config.json")
    config = read_json(config_path, DEFAULT_CONFIG)
    workdir.mkdir(parents=True, exist_ok=True)
    events = EventLog(workdir / "events.jsonl")
    model_path = workdir / "model.json"
    model = load_model(model_path)

    if not seeds_path.exists():
        seeds_path.parent.mkdir(parents=True, exist_ok=True)
        seeds_path.write_text("OpenAI\nAnthropic\nNVIDIA\nGoogle\nTesla\nBitcoin\nNetflix\nApple\nMicrosoft\nMeta\n", encoding="utf-8")
    seeds = [s.strip() for s in seeds_path.read_text(encoding="utf-8").splitlines() if s.strip()]
    seeds = seeds[:count] if count > 0 else seeds

    day = today_str()
    for seed in seeds:
        ritual = pick_ritual(seed, model, platform=config.get("platform", "shorts"))
        beats = make_beats(
            seed,
            ritual_id=ritual["id"],
            platform=config.get("platform", "shorts"),
            llm=(llm if llm != "none" else None),
            model=llm_model or None,
            voice_pack=voice_pack,
        )
        titles = make_title_variants(
            seed, k=10, llm=(llm if llm != "none" else None), model=llm_model or None
        )
        sigils = make_thumb_specs(
            seed, titles, llm=(llm if llm != "none" else None), model=llm_model or None, voice_pack=voice_pack
        )

        # Build feature rows for each title/sigil and pick a winner via model + bandit prior (here model only)
        feature_rows: List[Dict[str, Any]] = []
        for spec in sigils:
            row = {
                "template_id": ritual["id"],
                "hook_len": beats["beats"][0]["len"],
                "beats_per_min": 60,
                "num_density": 0.15,
                "proper_noun_density": 0.15,
                "title_has_number": any(token.isdigit() for token in spec["title"].split()),
                "title_len": len(spec["title"]),
                "thumb_warm_cool": spec["warm_cool"],
                "thumb_words": spec["words"],
                "post_hour": datetime.utcnow().hour,
                "platform": config.get("platform", "shorts"),
            }
            row["pred_reward"] = model.predict(extract_features(row))
            feature_rows.append(row)
        feature_rows.sort(key=lambda r: r["pred_reward"], reverse=True)
        chosen_idx = 0

        # Write outputs
        slug = slugify(seed)
        out_dir = workdir / day / slug
        write_json(out_dir / "beats.json", beats)
        write_json(out_dir / "sigils.json", sigils)
        selection = {"seed": seed, "ritual": ritual, "selected": sigils[chosen_idx], "feature": feature_rows[chosen_idx]}
        write_json(out_dir / "selected.json", selection)

        # Log decision event
        events.append(
            "decision",
            {
                "seed": seed,
                "ritual": ritual["id"],
                "title": sigils[chosen_idx]["title"],
                "features": feature_rows[chosen_idx],
                "pred_reward": feature_rows[chosen_idx]["pred_reward"],
            },
        )

        # Integrated assembly and optional rendering
        beats_list = beats.get("beats", [])
        total_duration = sum(float(b.get("len", 1.0)) for b in beats_list)
        # captions
        write_srt(out_dir / "captions.srt", beats_list)
        # tts + mix
        write_tts_script(out_dir / "tts.sh", beats_list, out_dir / "tts.wav", voice=voice)
        music_path = Path(music) if music else None
        # Decide audio strategy based on tool availability
        have_ffmpeg = shutil.which("ffmpeg") is not None
        have_tts = (shutil.which("espeak") or shutil.which("say") or shutil.which("pico2wave")) is not None

        audio_for_render: Optional[Path] = None
        if have_tts or music_path:
            # Write a mix script that uses available sources
            tts_path = (out_dir / "tts.wav") if have_tts else None
            write_audio_mix_script(out_dir / "mix.sh", tts_path, out_dir / "audio.m4a", music=music_path, duration_s=total_duration)
            audio_for_render = out_dir / "audio.m4a"
        else:
            # No TTS/music; will rely on anullsrc in render
            audio_for_render = None

        # video
        bg = None
        if assets:
            # pick first matching image/video in assets dir
            ad = Path(assets)
            cand = next((p for p in ad.glob("*.*") if p.suffix.lower() in [".jpg",".jpeg",".png",".mp4",".mov",".webm"]), None)
            bg = cand
        make_ffmpeg_script(out_dir / "render.sh", beats_list, out_dir / "video.mp4", font=font or None, audio=audio_for_render if audio_for_render and audio_for_render.exists() else None)

        if execute:
            # Execute tts, mix, render if tools are available
            def run_sh(script: Path):
                subprocess.run(["bash", str(script)], check=True)

            if not have_tts and verbose:
                print(f"[warn] No TTS engine found for {out_dir}; install espeak/say/pico2wave")
            if not have_ffmpeg and verbose:
                print(f"[warn] ffmpeg not found; cannot render {out_dir}")
            try:
                if have_ffmpeg:
                    # Create audio if any available
                    if have_tts:
                        run_sh(out_dir / "tts.sh")
                    if (have_tts or music_path) and (out_dir / "mix.sh").exists():
                        run_sh(out_dir / "mix.sh")
                    run_sh(out_dir / "render.sh")
                    if verbose:
                        print(f"Rendered {out_dir / 'video.mp4'}")
            except subprocess.CalledProcessError as e:
                if verbose:
                    print(f"[error] Rendering failed in {out_dir}: {e}")

    if verbose:
        print(f"Wrote batch to {workdir / day}")

    # Save model (unchanged if no outcomes yet)
    save_model(model_path, model)


def log_metrics(workdir: Path, input_csv: Path, verbose: bool) -> None:
    events = EventLog(workdir / "events.jsonl")
    model_path = workdir / "model.json"
    model = load_model(model_path)

    # CSV headers: seed, title, impressions, clicks, avg_view_duration, completion_rate, rewatch_rate
    with input_csv.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                impressions = max(1, int(row.get("impressions", 0)))
                clicks = max(0, int(row.get("clicks", 0)))
                avd = float(row.get("avg_view_duration", 0.0))
                completion = float(row.get("completion_rate", 0.0))  # 0-1
                rewatch = float(row.get("rewatch_rate", 1.0))
                ctr = clicks / impressions
                # Reward blend (normalize to ~[0,1])
                reward = (0.4 * ctr) + (0.4 * completion) + (0.2 * max(1.0, rewatch) / 2.0)
                feat = {
                    "template_id": row.get("template_id", ""),
                    "hook_len": float(row.get("hook_len", 2.0)),
                    "beats_per_min": float(row.get("beats_per_min", 60)),
                    "num_density": float(row.get("num_density", 0.15)),
                    "proper_noun_density": float(row.get("proper_noun_density", 0.15)),
                    "title_has_number": row.get("title_has_number", "False") in ("True", "true", "1"),
                    "title_len": float(row.get("title_len", 40)),
                    "thumb_warm_cool": row.get("thumb_warm_cool", "warm"),
                    "thumb_words": float(row.get("thumb_words", 4)),
                    "post_hour": int(row.get("post_hour", 12)),
                    "platform": row.get("platform", "shorts"),
                }
                model.update(extract_features(feat), reward)
                events.append("outcome", {"seed": row.get("seed", ""), "title": row.get("title", ""), "ctr": ctr, "completion": completion, "rewatch": rewatch, "reward": reward, "features": feat})
            except Exception as e:
                if verbose:
                    print(f"Skipping row due to error: {e}")
                continue
    save_model(model_path, model)
    if verbose:
        print("Logged metrics and updated model priors.")


def train(workdir: Path, verbose: bool) -> None:
    # No-op for now since model is updated online via log_metrics
    model_path = workdir / "model.json"
    model = load_model(model_path)
    save_model(model_path, model)
    if verbose:
        print("Model saved (no-op train).")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="daemonos", description="The Daemon: algorithm-driven content engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="Run daily ritual: divination→conjuration→possession→augury")
    r.add_argument("--workdir", default="out/daemon", help="Output directory")
    r.add_argument("--seeds", default="daemon/seeds.txt", help="Seeds file")
    r.add_argument("--count", type=int, default=10, help="Max seeds to process")
    r.add_argument("--llm", choices=["none", "claude"], default="none", help="Use LLM backend for beats/sigils")
    r.add_argument("--llm-model", default="", help="LLM model alias/name (e.g., sonnet)")
    r.add_argument("--execute", action="store_true", help="Run TTS, mix, and render for each item")
    r.add_argument("--font", default="", help="Path to a .ttf font for drawtext")
    r.add_argument("--music", default="", help="Path to background music file (optional)")
    r.add_argument("--voice", default="en-us", help="TTS voice (depends on TTS engine)")
    r.add_argument("--voice-pack", choices=["contrarian","mentor","news","hype"], default="mentor", help="Writing style for beats/titles")
    r.add_argument("--assets", default="", help="Directory with background images/videos (optional)")
    r.add_argument("--verbose", action="store_true")

    m = sub.add_parser("log-metrics", help="Log outcomes from a CSV and update model")
    m.add_argument("--workdir", default="out/daemon")
    m.add_argument("--input", required=True, help="CSV with metrics")
    m.add_argument("--verbose", action="store_true")

    t = sub.add_parser("train", help="Train/serialize model priors (no-op)")
    t.add_argument("--workdir", default="out/daemon")
    t.add_argument("--verbose", action="store_true")

    d = sub.add_parser("render", help="Create SRT and ffmpeg render script for a generated item")
    d.add_argument("--path", required=True, help="Path to item folder containing beats.json")
    d.add_argument("--font", default="", help="Path to a .ttf font for drawtext")
    d.add_argument("--verbose", action="store_true")

    a = sub.add_parser("assemble", help="Create captions, TTS, audio mix, video render, and thumbnail specs for all items on a date")
    a.add_argument("--workdir", default="out/daemon")
    a.add_argument("--date", default=today_str(), help="Date folder (YYYY-MM-DD)")
    a.add_argument("--font", default="", help="Path to a .ttf font for drawtext")
    a.add_argument("--music", default="", help="Path to background music file (optional)")
    a.add_argument("--voice", default="en-us", help="TTS voice (espeak/pico/say dependent)")
    a.add_argument("--verbose", action="store_true")

    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "run":
        run_daily(
            Path(args.workdir),
            Path(args.seeds),
            args.count,
            args.verbose,
            llm=args.llm,
            llm_model=args.llm_model,
            execute=args.execute,
            font=args.font,
            music=args.music,
            voice=args.voice,
            voice_pack=args.voice_pack,
            assets=args.assets,
        )
    elif args.cmd == "log-metrics":
        log_metrics(Path(args.workdir), Path(args.input), args.verbose)
    elif args.cmd == "train":
        train(Path(args.workdir), args.verbose)
    elif args.cmd == "render":
        item_path = Path(args.path)
        beats = json.loads((item_path / "beats.json").read_text(encoding="utf-8"))
        beats_list = beats.get("beats", [])
        # Write captions
        write_srt(item_path / "captions.srt", beats_list)
        # Write render script
        make_ffmpeg_script(item_path / "render.sh", beats_list, item_path / "video.mp4", font=args.font or None)
        if args.verbose:
            print(f"Wrote captions and render script at {item_path}")
    elif args.cmd == "assemble":
        day_dir = Path(args.workdir) / args.date
        music = Path(args.music) if args.music else None
        for item_path in sorted(p for p in day_dir.iterdir() if p.is_dir()):
            beats = json.loads((item_path / "beats.json").read_text(encoding="utf-8"))
            beats_list = beats.get("beats", [])
            # captions
            write_srt(item_path / "captions.srt", beats_list)
            # tts + mix
            write_tts_script(item_path / "tts.sh", beats_list, item_path / "tts.wav", voice=args.voice)
            write_audio_mix_script(item_path / "mix.sh", item_path / "tts.wav", item_path / "audio.m4a", music=music)
            # video
            make_ffmpeg_script(item_path / "render.sh", beats_list, item_path / "video.mp4", font=args.font or None, audio=item_path / "audio.m4a")
        if args.verbose:
            print(f"Assembled scripts for {day_dir}")


if __name__ == "__main__":
    main()
