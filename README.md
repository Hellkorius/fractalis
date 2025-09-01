# The Daemon (Algorithm-Haunted Content Engine)

Purpose
- Optimize for CTR, early velocity, retention, rewatch, shares.
- Automate: topic selection (seeds), beat-sheet generation (grimoire), title/thumb variants (sigils), bandit selection, nightly reward updates.

What’s here (MVP)
- Event log: append-only JSONL for features → outcomes.
- Reward model: simple learned priors (feature → uplift).
- Bandit: Thompson sampling over title/thumb variants.
- Grimoire: 8 retention templates; beat-sheet with hooks, open loops, payoff, loop lines.
- Sigil Foundry: generates 8–12 title/thumbnail specs per seed.
- Renderer prep: captions (`.srt`), TTS/audio mix scripts, and ffmpeg video render scripts.
- Orchestrator CLI: runs daily cycle and writes outputs to `out/daemon/YYYY-MM-DD/<slug>/`.

No external dependencies. Pure Python 3.9+.

Quick start
- Create venv and install:
  - `python3 -m venv .venv && . .venv/bin/activate && pip install -e .`
- Or use the wrapper: `scripts/daemon --help`

Environment setup
- Check deps: `scripts/check_deps`
- One-liner venv + Python deps (incl. GPU moderngl): `scripts/setup_venv`
- System packages to install (as needed):
  - ffmpeg
    - Ubuntu: `sudo apt-get update && sudo apt-get install -y ffmpeg`
    - macOS (brew): `brew install ffmpeg`
    - Windows (winget): `winget install Gyan.FFmpeg`
  - TTS (optional):
    - Ubuntu: `sudo apt-get install -y espeak-ng` (provides `espeak`)
    - macOS: built-in `say`
    - Debian/Raspbian: `sudo apt-get install -y libttspico-utils` (provides `pico2wave`)
  - Claude CLI (optional): `npm i -g @anthropic-ai/claude` then `claude --help`
  - GPU (optional): Python `moderngl` (installed by `scripts/setup_venv`) and a working OpenGL/EGL driver.

Commands
- One-shot full pipeline (generate + captions + TTS + audio mix + render):
  - `daemonos run --count 10 --execute --font /path/Font.ttf --music /path/bed.mp3 --voice en-us --workdir out/daemon --verbose`
  - With Claude Code: `daemonos run --llm claude --llm-model sonnet --count 10 --execute --font /path/Font.ttf --music /path/bed.mp3`
- (Optional) Assemble-only for a given date without generating new items:
  - `daemonos assemble --workdir out/daemon --date YYYY-MM-DD --font /path/Font.ttf --music /path/bed.mp3 --voice en-us`
- After you have metrics (CTR/impressions/AVD/etc.), log outcomes:
  - `daemonos log-metrics --workdir out/daemon --input daemon/example_metrics.csv`
- Retrain nightly priors (no-op placeholder):
  - `daemonos train --workdir out/daemon`

Outputs
- `out/daemon/YYYY-MM-DD/<slug>/beats.json` – beat-sheet for the video.
- `out/daemon/YYYY-MM-DD/<slug>/sigils.json` – title/thumb variants.
- `out/daemon/YYYY-MM-DD/<slug>/selected.json` – chosen ritual + winning variant.
- `out/daemon/events.jsonl` – append-only event log (decisions + outcomes).
- `daemon/seeds.txt` – list of seed topics/entities.
- `daemon/config.json` – simple tunables (platform, reward weights, constraints).

Notes
- Requires `ffmpeg` to render; for TTS needs one of: `espeak`, `say` (macOS), or `pico2wave`.
- Claude integration: Install the `claude` CLI, login, and ensure it’s on PATH. Use `--llm claude` with `--llm-model sonnet|opus|...`.
- No external API keys needed. You can later plug an LLM to generate richer beats.
- The reward model starts naive; it learns from your logged outcomes.
- You can safely edit seeds and config; the CLI won’t overwrite them.

Fractal Engine
- Run (GPU if available): `scripts/fractals --count 6 --seconds 8 --fps 24 --execute --gpu gl --step 3 --out out/fractals`
- Evolve priors from metrics: `scripts/fractals evolve --metrics path/to/metrics.csv --model out/fractals/model.json --base out/fractals`
