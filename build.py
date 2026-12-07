"""Build web pages from the master TIFFs.

    python3 build.py

Reads   source/*.tif(f) (or .jpg/.png), sorted by name: 01-front.tif ... 12-back.tif
Writes  pages/NN.webp      web-sized page images
        pages.json         page list + size, read by index.html
        dist/booklet.html  single self-contained file (images, viewer and PDF inlined)

Needs Pillow:  pip install pillow
"""
import base64, json, pathlib
from PIL import Image

ROOT = pathlib.Path(__file__).parent
SRC, OUT, DIST = ROOT / "source", ROOT / "pages", ROOT / "dist"
LONG_EDGE = 2000   # px; sharp on high-DPI screens without huge files
QUALITY = 85

tiffs = sorted(p for p in SRC.iterdir() if p.suffix.lower() in (".tif", ".tiff", ".jpg", ".png"))
if not tiffs:
    raise SystemExit("No page images (.tif/.jpg/.png) in source/")

OUT.mkdir(exist_ok=True)
for old in OUT.glob("*.webp"):
    old.unlink()  # page count may have changed

pages = []
for i, tif in enumerate(tiffs, 1):
    im = Image.open(tif).convert("RGB")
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
# built from the web pages (~240 dpi at 8.5 in tall).
DIST.mkdir(exist_ok=True)
pdf = DIST / "booklet-screen.pdf"
ims = [Image.open(ROOT / p).convert("RGB") for p in pages]
ims[0].save(pdf, save_all=True, append_images=ims[1:], resolution=LONG_EDGE / 8.5, quality=80)
html = html.replace('href="booklet.pdf"', f'href="{data_uri(pdf, "application/pdf")}"')
(DIST / "booklet.html").write_text(html)
print(f"{len(pages)} pages; dist/booklet.html = {(DIST / 'booklet.html').stat().st_size / 1e6:.1f} MB")
