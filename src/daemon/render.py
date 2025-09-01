from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any, Optional


def srt_timestamp(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path: Path, beats: List[Dict[str, Any]]) -> None:
    lines: List[str] = []
    t = 0.0
    idx = 1
    for b in beats:
        text = str(b.get("t", "")).strip()
        dur = float(b.get("len", 1.0))
        if not text:
            t += dur
            continue
        start = t
        end = t + dur
        lines.append(str(idx))
        lines.append(f"{srt_timestamp(start)} --> {srt_timestamp(end)}")
        lines.append(text)
        lines.append("")
        idx += 1
        t = end
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def make_ffmpeg_script(path: Path, beats: List[Dict[str, Any]], out_video: Path, font: Optional[str] = None, audio: Optional[Path] = None) -> None:
    total = sum(float(b.get("len", 1.0)) for b in beats)
    # Use subtitles filter with the generated SRT to render timed text; add a progress bar overlay.
    srt_path = out_video.parent / "captions.srt"
    # ASS style override. FontName is best-effort.
    style_parts = [
        f"FontName={(font.split('/')[-1].split('.')[0] if font else 'DejaVuSans')}",
        "FontSize=48",
        "PrimaryColour=&H00FFFFFF&",
        "Outline=2",
        "Shadow=0",
        "BorderStyle=1",
    ]
    style = ",".join(style_parts)
    # Progress bar at bottom (uses ffmpeg time variable t)
    prog = f"drawbox=x=0:y=ih-24:w=iw*(t/{total:.3f}):h=12:color=white@0.85:t=fill:enable='between(t,0,{total:.3f})'"
    filter_complex = f"subtitles='{str(srt_path)}':force_style='{style}',{prog}"

    script_lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f"FONT=\"${{FONT:-{font or ''}}}\"",
        "ffmpeg -y \\",
        f"  -f lavfi -t {total:.3f} -i color=c=0x111111:size=1080x1920 \\",
    ]
    if audio:
        script_lines.append(f"  -i '{audio}' \\")
    else:
        script_lines.append(f"  -f lavfi -t {total:.3f} -i anullsrc=channel_layout=stereo:sample_rate=44100 \\")
    script_lines += [
        f"  -vf \"{filter_complex}\" \\",
        "  -map 0:v:0 -map 1:a -shortest -c:v libx264 -preset veryfast -crf 20 -c:a aac -b:a 128k \\",
        f"  \"{out_video}\"",
        f"echo 'Rendered' \"{out_video}\"",
    ]

    path.write_text("\n".join(script_lines) + "\n", encoding="utf-8")
    path.chmod(0o755)
