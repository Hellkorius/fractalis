from __future__ import annotations

import json
import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Optional


class LLMError(RuntimeError):
    pass


def have_claude() -> bool:
    return shutil.which("claude") is not None


def _run_claude(prompt: str, model: Optional[str] = None, timeout_s: int = 120) -> str:
    if not have_claude():
        raise LLMError("'claude' CLI not found in PATH. Install Claude Code CLI and login.")
    cmd = ["claude", "-p", "--print"]
    if model:
        cmd += ["--model", model]
    cmd += [prompt]
    try:
        out = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=timeout_s)
        return out.stdout.strip()
    except subprocess.CalledProcessError as e:
        raise LLMError(f"claude CLI failed: {e.stderr.strip()}")
    except subprocess.TimeoutExpired:
        raise LLMError("claude CLI timed out")


def _extract_json_blob(text: str) -> Any:
    # Try direct parse, then fenced code blocks
    try:
        return json.loads(text)
    except Exception:
        pass
    # find first {...} or [...] blob
    start = text.find("{")
    if start == -1:
        start = text.find("[")
    if start != -1:
        for end in range(len(text), start, -1):
            chunk = text[start:end].strip()
            try:
                return json.loads(chunk)
            except Exception:
                continue
    raise LLMError("Failed to parse JSON from Claude output")


def gen_beats_with_claude(seed: str, ritual_id: str, platform: str = "shorts", model: Optional[str] = None, voice_pack: Optional[str] = None) -> Dict[str, Any]:
    voice_desc = {
        "contrarian": "Tone: decisive, counterintuitive, calls out myths; verbs > adjectives; short punchy lines; snappy payoffs.",
        "mentor": "Tone: calm, confident, shows steps; helpful but brisk; concrete examples and numbers.",
        "news": "Tone: neutral, sourced, crisp; who/what/why/impact; avoids hype.",
        "hype": "Tone: high energy, vivid verbs, rhythmic triads; keep it believable; no empty superlatives.",
    }.get(voice_pack or "mentor", "Tone: calm, confident, concrete.")

    prompt = textwrap.dedent(f"""
    You are a content engine optimizing for short-form retention. Create a beat-sheet in strict JSON only.
    {voice_desc}
    Constraints:
    - Hook: <= 2.3s (identity + stakes). Promise an open loop delivered at ~80%.
    - Beats change every <= 1.2s. Every 8–12s include at least one number and one proper noun if relevant.
    - Reading level: grade <= 6. Use concrete nouns and verbs. No fluff.
    - Final line hints a seamless loop that conceptually matches the first words.
    Output (JSON): {{
      "seed": string,
      "ritual": {{"id": string}},
      "beats": [{{"t": string, "len": float, "interrupt": bool, "loop_hint": bool?}}...],
      "constraints": {{"interrupt_max": 1.2, "reading_grade_max": 6}}
    }}

    seed: "{seed}"
    ritual_id: "{ritual_id}"
    platform: "{platform}"
    """)
    text = _run_claude(prompt, model=model)
    obj = _extract_json_blob(text)
    if not isinstance(obj, dict) or "beats" not in obj:
        raise LLMError("Claude did not return expected beat JSON")
    return obj


def gen_sigils_with_claude(seed: str, k: int = 10, model: Optional[str] = None, voice_pack: Optional[str] = None) -> List[Dict[str, Any]]:
    voice_hint = {
        "contrarian": "Prefer number-first, contrast ('X vs Y'), and 'the catch' phrasing.",
        "mentor": "Prefer benefit-first, concrete nouns, and time/money numbers.",
        "news": "Prefer who/what/why with a number or date; avoid hype.",
        "hype": "Prefer vivid verbs, number-first, and short rhythmic lines.",
    }.get(voice_pack or "mentor", "")
    prompt = textwrap.dedent(f"""
    Generate {k} short-form video title candidates and thumbnail specs for the topic below.
    Return strict JSON array of objects with keys: title (<= 55 chars), warm_cool ("warm"|"cool"), words (int 2..6), big_number (bool).
    Titles should start with a number when natural and include concrete nouns. {voice_hint}
    topic: "{seed}"
    """)
    text = _run_claude(prompt, model=model)
    obj = _extract_json_blob(text)
    if not isinstance(obj, list):
        raise LLMError("Claude did not return expected sigils JSON array")
    # basic normalization
    out: List[Dict[str, Any]] = []
    for it in obj:
        if not isinstance(it, dict):
            continue
        title = str(it.get("title", "")).strip()
        warm_cool = it.get("warm_cool", "warm")
        words = int(it.get("words", max(2, min(6, len(title.split())))))
        big_number = bool(it.get("big_number", any(tok.isdigit() for tok in title.split())))
        out.append({"title": title, "warm_cool": warm_cool, "words": words, "big_number": big_number, "subject": seed})
    return out
