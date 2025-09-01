from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any, Optional


def write_tts_script(path: Path, beats: List[Dict[str, Any]], out_wav: Path, voice: str = "en-us", rate_wpm: int = 165) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    lines.append("#!/usr/bin/env bash")
    lines.append("set -euo pipefail")
    lines.append("rm -f tts_*.wav filelist.txt \"%s\" 2>/dev/null || true" % out_wav)
    idx = 0
    for b in beats:
        text = str(b.get("t", "")).strip()
        if not text:
            continue
        idx += 1
        wav = f"tts_{idx:03d}.wav"
        # Try espeak, fallback to say (macOS), then pico2wave
        lines.append(
            "if command -v espeak >/dev/null 2>&1; then espeak -w '%s' -s %d -v %s -- \"%s\"; "
            "elif command -v say >/dev/null 2>&1; then say -v Alex -r %d -o '%s' --data-format=LEI16@44100 \"%s\"; "
            "elif command -v pico2wave >/dev/null 2>&1; then pico2wave -l en-US -w '%s' \"%s\"; else echo 'No TTS engine found (espeak/say/pico2wave)'; exit 1; fi" 
            % (wav, rate_wpm, voice, text, rate_wpm, wav, text, wav, text)
        )
        lines.append(f"echo file '{wav}' >> filelist.txt")

    # Concatenate
    lines.append("ffmpeg -y -f concat -safe 0 -i filelist.txt -c:a pcm_s16le '%s'" % out_wav)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o755)


def write_audio_mix_script(
    path: Path,
    tts_wav: Optional[Path],
    out_audio: Path,
    music: Optional[Path] = None,
    duck_db: float = 18.0,
    duration_s: Optional[float] = None,
) -> None:
    lines: List[str] = []
    lines.append("#!/usr/bin/env bash")
    lines.append("set -euo pipefail")
    if tts_wav and music:
        # Mix TTS with background music looped and ducked
        lines.append(
            "ffmpeg -y -stream_loop -1 -i '%s' -i '%s' -filter_complex "
            "\"[0:a]volume=0.15,aloop=loop=999999:size=22050,asetpts=N/SR/TB[bed];"
            "[1:a]volume=1.0[voice];[voice][bed]amix=inputs=2:duration=first,alimiter=limit=0.95[a]\" "
            "-map \"[a]\" -c:a aac -b:a 192k '%s'" % (music, tts_wav, out_audio)
        )
    elif tts_wav and not music:
        lines.append("ffmpeg -y -i '%s' -c:a aac -b:a 192k '%s'" % (tts_wav, out_audio))
    elif (not tts_wav) and music:
        # Music only, loop/truncate to duration if provided
        if duration_s is not None:
            lines.append(
                "ffmpeg -y -stream_loop -1 -t %.3f -i '%s' -c:a aac -b:a 192k '%s'" % (duration_s, music, out_audio)
            )
        else:
            lines.append("ffmpeg -y -i '%s' -c:a aac -b:a 192k '%s'" % (music, out_audio))
    else:
        # Neither TTS nor music; create 1s of silence and let video anullsrc handle the rest
        lines.append("ffmpeg -y -f lavfi -t 1 -i anullsrc=channel_layout=stereo:sample_rate=44100 '%s'" % out_audio)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o755)
