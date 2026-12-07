"""Build web pages from the master TIFFs.

    python3 build.py

Reads   source/*.tif(f) (or .jpg/.png), sorted by name: 01-front.tif ... 12-back.tif
Writes  pages/NN.webp      web-sized page images
        pages.json         page list + size, read by index.html
        dist/booklet.html  single self-contained file (images, viewer and PDF inlined)

Needs Pillow:  pip install pillow
"""
import base64, json, pathlib
from PIL import Image, ImageChops

ROOT = pathlib.Path(__file__).parent
SRC, OUT, DIST = ROOT / "source", ROOT / "pages", ROOT / "dist"
LONG_EDGE = 2000   # px; sharp on high-DPI screens without huge files
QUALITY = 85
PAGE_HEIGHT_IN = 8.5  # printed page height; sets the screen PDF's page size
TRIM = True        # crop white scanner margins; set False for clean digital exports

tiffs = sorted(p for p in SRC.iterdir() if p.suffix.lower() in (".tif", ".tiff", ".jpg", ".png"))
if not tiffs:
    raise SystemExit("No page images (.tif/.jpg/.png) in source/")

OUT.mkdir(exist_ok=True)
for old in OUT.glob("*.webp"):
    old.unlink()  # page count may have changed

def paper_box(path):
    """Bounding box of the parchment: rows/columns where >10% of pixels are warm-toned.
    White margins and gray scanner shadows aren't warm, so they fall outside."""
    im = Image.open(path).convert("RGB")
    k = 8
    r, _, b = im.reduce(k).split()
    warm = ImageChops.subtract(r, b).point(lambda v: 255 if v > 20 else 0)
    w, h = warm.size
    rows = [i for i, v in enumerate(warm.resize((1, h), Image.BOX).tobytes()) if v > 25]
    cols = [i for i, v in enumerate(warm.resize((w, 1), Image.BOX).tobytes()) if v > 25]
    if not rows or not cols:
        return (0, 0) + im.size  # nothing warm found: leave the page as-is
    return cols[0] * k, rows[0] * k, (cols[-1] + 1) * k, (rows[-1] + 1) * k

if TRIM:
    # Crop every page to the same size (the smallest parchment area, minus a small
    # inset for ragged edges), centred on its own parchment, so nothing is stretched.
    boxes = [paper_box(t) for t in tiffs]
    cw = min(b[2] - b[0] for b in boxes)
    ch = min(b[3] - b[1] for b in boxes)
    inset = round(ch * 0.004)
    cw, ch = cw - 2 * inset, ch - 2 * inset

pages = []
for i, tif in enumerate(tiffs, 1):
    im = Image.open(tif).convert("RGB")
    if TRIM:
        x0, y0, x1, y1 = boxes[i - 1]
        left, top = (x0 + x1 - cw) // 2, (y0 + y1 - ch) // 2
        im = im.crop((left, top, left + cw, top + ch))
    im.thumbnail((LONG_EDGE, LONG_EDGE), Image.LANCZOS)
    out = OUT / f"{i:02d}.webp"
    im.save(out, "WEBP", quality=QUALITY, method=6)
    pages.append(f"pages/{out.name}")
    if i == 1:
        size = im.size
    print(f"{tif.name} -> {out.name} {im.size}")

# Viewer page size: first page's aspect ratio, capped at 900px tall.
w, h = size
scale = min(1, 900 / h)
meta = {"width": round(w * scale), "height": round(h * scale), "pages": pages}
(ROOT / "pages.json").write_text(json.dumps(meta, indent=2) + "\n")

# Standalone file: same viewer with everything inlined as data URIs.
def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()

inline = dict(meta, pages=[data_uri(ROOT / p, "image/webp") for p in pages])
html = (ROOT / "index.html").read_text()
lib = (ROOT / "vendor/page-flip.browser.js").read_text()
html = html.replace('<script src="vendor/page-flip.browser.js"></script>',
                    f"<script>{lib}</script>\n<script>window.PAGES = {json.dumps(inline)};</script>")
# The print PDF is usually too big to inline, so embed a screen-resolution copy
# built from the web pages.
DIST.mkdir(exist_ok=True)
pdf = DIST / "booklet-screen.pdf"
ims = [Image.open(ROOT / p).convert("RGB") for p in pages]
ims[0].save(pdf, save_all=True, append_images=ims[1:], resolution=LONG_EDGE / PAGE_HEIGHT_IN, quality=80)
html = html.replace('href="booklet.pdf"', f'href="{data_uri(pdf, "application/pdf")}"')
(DIST / "booklet.html").write_text(html)
print(f"{len(pages)} pages; dist/booklet.html = {(DIST / 'booklet.html').stat().st_size / 1e6:.1f} MB")
