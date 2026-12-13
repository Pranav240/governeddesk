"""Upgrade phase 8: turn the frames from web/scripts/record-demo.mjs into the README demo GIF.

    cd api; uv run python ../scripts/frames-to-gif.py <frames-dir> ../docs/demo-ask-stream.gif

Frames are named <n>-<ms>.png; each frame is shown until the next one's time (real speed), the last
one for 2.5 s. Pillow comes with the API's environment (a dependency of a dependency).
"""

import sys
from pathlib import Path

from PIL import Image

src, out = Path(sys.argv[1]), Path(sys.argv[2])
WIDTH = 760
files = sorted(src.glob("*.png"))
times = [int(f.stem.split("-")[1]) for f in files]
durations = [max(60, b - a) for a, b in zip(times, times[1:])] + [2500]

frames = []
for f in files:
    im = Image.open(f).convert("RGB")
    im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    frames.append(im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))

frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
print(f"{out}: {len(frames)} frames, {sum(durations) / 1000:.1f} s, {out.stat().st_size / 1e6:.2f} MB")
