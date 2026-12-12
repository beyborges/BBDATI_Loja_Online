"""Generate the ModaFiscal install icons (requires Pillow at build time)."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent.parent / "static" / "icons"
ROOT.mkdir(parents=True, exist_ok=True)
FONT = Path("C:/Windows/Fonts/arialbd.ttf")

for size in (180, 192, 512):
    image = Image.new("RGB", (size, size), "#fff9f0")
    draw = ImageDraw.Draw(image)
    margin = round(size * 0.09)
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=round(size * 0.19),
        fill="#ff9800",
    )
    font = ImageFont.truetype(str(FONT), round(size * 0.31))
    box = draw.textbbox((0, 0), "MF", font=font)
    x = (size - (box[2] - box[0])) / 2 - box[0]
    y = (size - (box[3] - box[1])) / 2 - box[1]
    draw.text((x, y), "MF", font=font, fill="#ffffff")
    image.save(ROOT / f"icon-{size}.png", optimize=True)
