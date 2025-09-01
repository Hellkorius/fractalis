Fractal Attention Loop (MVP)

Goal
- Generate diverse fractal loops, post batches, and evolve parameter distributions toward higher attention (CTR, completion, rewatch) per platform.

Signals
- Basic: likes, views, watch time, saves (normalize to [0,1]).
- Reward: R = 0.4*CTR + 0.4*completion + 0.2*rewatch.

Features to learn
- Kind: mandelbrot vs julia
- c_re, c_im (Julia) binned into rings/quadrants
- center_x, center_y, scale bins (Mandelbrot)
- palette scheme
- motion: palette phase speed, zoom amplitude (future)
- symmetry/tiling mode (future)

Update Rule (simple priors)
- Track mean reward per feature bin + global mean.
- Sample next generation with higher probability from top quartile bins.

Workflow
1) Generate N loops: `fractals --count N --seconds 8 --fps 24 --execute`.
2) Post; collect metrics CSV with columns: loop_path, ctr, completion, rewatch.
3) Update priors and suggest next params (future CLI: `fractals evolve --metrics file.csv`).

Next Steps
- Implement `fractals evolve` to read metrics, update priors, and output `next_params.json`.
- Add symmetry modes (kaleidoscope), flow fields overlays, reaction-diffusion backgrounds.
- Programmatic thumbnail composites for IG covers.

