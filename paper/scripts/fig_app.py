"""The four frames of Figure 1, cut out of the pictures of the app taken by app_frames.py.

    .venv/Scripts/python.exe paper/scripts/fig_app.py        # -> figures/app_0.png ... app_3.png

main.tex writes the times on the frames (seconds from the first request: 0, 1, 5, and when every mesh is finished)."""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PICTURES = ROOT / "benchmarks/results/paper_app_20261214"
TOP, BOTTOM = 195, 900  # rows kept: below there is only floor, above only sky
for i, time in enumerate(("00.0", "01.0", "05.0", "end")):
    picture = Image.open(PICTURES / f"vista_{time}.png").convert("RGB").crop((0, TOP, 1920, BOTTOM))
    picture.resize((1400, round(1400 * picture.height / picture.width)), Image.LANCZOS).save(ROOT / "paper/figures" / f"app_{i}.png")
