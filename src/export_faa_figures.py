"""Export each chosen FAA figure as an optimised PNG for the web panel.

Run it from the project root, after downloading the handbooks into
design/source/faa (they are too big for git, so .gitignore keeps them out):

    .venv\\Scripts\\python src/export_faa_figures.py design/source/faa web/public/images/faa

Which figure comes from which handbook, chapter and page is recorded in
reference/faa_figures.csv. The boxes below are the figure frames on the
page, measured in PDF points from the top left corner.

Each image is rendered at twice the size it is shown at, so it stays sharp
on a high-density screen. It is shown at most 350px wide and 340px tall,
which is the panel's width and a height that keeps the figure from taking
over the panel.
"""
import io
import json
import sys

import pymupdf
from PIL import Image

SRC, OUT = sys.argv[1], sys.argv[2]

SHOWN_WIDTH = 350
SHOWN_HEIGHT = 340
SCALE = 2

PHAK = "faa-h-8083-25c.pdf"
AIRFRAME = "faa-h-8083-31b-airframe.pdf"

FIGURES = [
    ("landing-gear", AIRFRAME, 736, (54.25, 45.25, 540.25, 570.25)),
    ("engines", PHAK, 182, (36.99, 45.66, 519.99, 186.76)),
    ("wings", PHAK, 157, (70, 205, 312, 693)),
    ("cockpit-instruments", PHAK, 204, (38.01, 45.85, 519.80, 339.30)),
    ("electrical", PHAK, 192, (35.25, 45.23, 522.85, 596.83)),
    ("fuel", AIRFRAME, 835, (47.04, 36.33, 547.48, 512.22)),
    ("pressurization", PHAK, 195, (72.88, 341.01, 307.83, 691.35)),
    ("airframe-structure", AIRFRAME, 34, (295.13, 467.25, 545.82, 693.96)),
]

sizes = {}
for name, book, page_no, box in FIGURES:
    clip = pymupdf.Rect(*box)

    # The box it is shown in, keeping the figure's shape.
    fit = min(SHOWN_WIDTH / clip.width, SHOWN_HEIGHT / clip.height)
    dpi = round(72 * fit * SCALE)

    doc = pymupdf.open(f"{SRC}/{book}")
    pix = doc[page_no - 1].get_pixmap(dpi=dpi, clip=clip)
    doc.close()

    image = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")

    # These are flat illustrations, so a 256-colour palette is kept when it
    # is clearly smaller and the full-colour version when it is not.
    full = io.BytesIO()
    image.save(full, "PNG", optimize=True)
    small = io.BytesIO()
    image.quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(
        small, "PNG", optimize=True
    )
    best, kind = (
        (small, "256 colours")
        if small.tell() < full.tell() * 0.8
        else (full, "full colour")
    )

    path = f"{OUT}/{name}.png"
    with open(path, "wb") as fh:
        fh.write(best.getvalue())

    sizes[name] = {
        "width": pix.width,
        "height": pix.height,
        "shown_width": round(pix.width / SCALE),
        "shown_height": round(pix.height / SCALE),
    }
    print(
        f"{name:20} {pix.width:4}x{pix.height:4}px  "
        f"shown {round(pix.width/SCALE):3}x{round(pix.height/SCALE):3}  "
        f"{best.tell()/1024:6.1f} KB  {kind}"
    )

print(json.dumps(sizes, indent=2))
