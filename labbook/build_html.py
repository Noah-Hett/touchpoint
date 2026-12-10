#!/usr/bin/env python3
"""Build labbook/lab-book.html: a single file with every figure and schematic embedded.

Usage: python3 labbook/build_html.py   (needs: pip install markdown)
Edit README.md, not the HTML.
"""
import base64, re, sys
from pathlib import Path
import markdown
here = Path(__file__).resolve().parent
src = Path(sys.argv[1]) if len(sys.argv) > 1 else here / "README.md"
out = Path(sys.argv[2]) if len(sys.argv) > 2 else here / "lab-book.html"
base = src.parent
def slug(value, sep):
    value = re.sub(r'[^\w\- ]', '', value.strip().lower())
    return value.replace(' ', '-')
html = markdown.markdown(src.read_text(), extensions=["tables", "toc", "sane_lists"],
                         extension_configs={"toc": {"slugify": slug}})
def embed(m):
    path = base / m.group(1)
    mime = "image/svg+xml" if path.suffix == ".svg" else "image/png"
    return f'src="data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"'
html = re.sub(r'src="((?:figures|schematics)/[^"]+)"', embed, html)
css = """body{font:15px/1.6 -apple-system,Helvetica,Arial,sans-serif;max-width:1000px;margin:2em auto;padding:0 16px;color:#222;background:#fff}
h1,h2,h3{line-height:1.25}h2{border-bottom:1px solid #ddd;padding-bottom:.2em;margin-top:2em}
table{border-collapse:collapse;margin:1em 0;font-size:13px;display:block;overflow-x:auto}th,td{border:1px solid #ccc;padding:4px 8px;text-align:left}th{background:#f4f4f4}
img{max-width:100%;height:auto;display:block;margin:1em auto;border:1px solid #eee}code{background:#f4f4f4;padding:1px 4px;border-radius:3px}
blockquote{border-left:4px solid #ccc;margin:1em 0;padding:.2em 1em;color:#444;background:#fafafa}em{color:#555}
@media print{body{max-width:none;margin:0}h2{page-break-before:auto}img,table{page-break-inside:avoid}}"""
out.write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
               f'<title>Piezo contact-mic lab book</title><style>{css}</style></head><body>{html}'
               f'<p style="color:#888;font-size:12px">Generated from labbook/README.md; edit the Markdown, not this file.</p></body></html>')
print(out, out.stat().st_size // 1024, "KB")
