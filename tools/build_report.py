#!/usr/bin/env python
"""Build docs/report.md into a printable HTML (A4, figures with captions) and, when WeasyPrint is installed, a PDF.

  pip install markdown weasyprint          # once (any Python 3 environment)
  python tools/build_report.py             # -> docs/report.html, docs/report.pdf
  python tools/build_report.py --src docs/rapor.md

Without WeasyPrint: open docs/report.html in a browser and print to PDF (A4). The Markdown also converts with pandoc:
  pandoc docs/report.md -o docs/report.pdf --resource-path=docs --pdf-engine=xelatex -V geometry:margin=2cm"""
import argparse
import html as htmllib
import re
from pathlib import Path

import markdown

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm;
        @bottom-center { content: counter(page) " / " counter(pages); font-size: 8pt; color: #666; } }
body { font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif; font-size: 9.5pt; line-height: 1.42; color: #111; }
h1 { font-size: 17pt; margin: 0 0 6pt 0; line-height: 1.2; }
h2 { font-size: 13.5pt; margin-top: 16pt; border-bottom: 1px solid #999; padding-bottom: 2pt; page-break-after: avoid; }
h3 { font-size: 11pt; margin-top: 12pt; page-break-after: avoid; }
p, li { orphans: 3; widows: 3; }
p.formula { text-align: center; font-family: "DejaVu Serif", serif; font-size: 10pt; margin: 6pt 0; }
ul, ol { padding-left: 16pt; margin: 3pt 0; }
li { margin: 1pt 0; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.3pt; background: #f2f2f2; padding: 0 2pt; border-radius: 2px; }
pre { background: #f2f2f2; padding: 6pt; font-size: 8pt; white-space: pre-wrap; page-break-inside: avoid; }
table { border-collapse: collapse; margin: 6pt 0; font-size: 8.2pt; width: 100%; page-break-inside: avoid; }
th, td { border: 1px solid #bbb; padding: 2.5pt 4pt; vertical-align: top; text-align: left; }
th { background: #eceff3; }
tr:nth-child(even) td { background: #fafafa; }
figure { margin: 8pt 0 10pt 0; page-break-inside: avoid; text-align: center; }
figure img { max-width: 100%; max-height: 82mm; }
figcaption { font-size: 8.3pt; color: #333; text-align: left; margin-top: 3pt; }
hr { border: none; border-top: 1px solid #ccc; margin: 10pt 0; }
"""
LIST = re.compile(r"^( *)([-*+]|\d+\.) ")


def preprocess(md: str) -> str:
    """Python-Markdown needs a blank line before a list and nests lists by 4 spaces; the report (written for GitHub / pandoc) has no
    blank line after a lead-in and nests by 2. Insert the blank line and double the indent of list items and their continuation lines.
    A stand-alone line indented by 2 spaces (the formulas) becomes a centred formula paragraph."""
    out, in_list = [], False
    for line in md.splitlines():
        m = LIST.match(line)
        if m:
            if not in_list and out and out[-1].strip() and not out[-1].lstrip().startswith("|"):
                out.append("")
            in_list = True
            line = " " * (2 * len(m.group(1))) + line.lstrip()
        elif not line.strip():
            in_list = False
        elif line.startswith(" ") and not line.lstrip().startswith("|"):
            if in_list:
                line = " " * (2 * (len(line) - len(line.lstrip()))) + line.lstrip()
            else:
                line = f'<p class="formula">{htmllib.escape(line.strip())}</p>'
        out.append(line)
    return "\n".join(out)


def figures(html: str) -> str:
    """<p><img alt="Figure n. caption" src=...></p> -> <figure> with the alt text as caption."""
    return re.sub(r'<p><img alt="([^"]*)" src="([^"]*)" ?/?></p>',
                  lambda m: f'<figure><img src="{m.group(2)}" alt=""><figcaption>{m.group(1)}</figcaption></figure>', html)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", default="docs/report.md")
    p.add_argument("--no-pdf", action="store_true")
    a = p.parse_args()
    src = Path(a.src)
    md = preprocess(src.read_text(encoding="utf-8"))
    body = figures(markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"]))
    title = re.search(r"^# (.+)$", md, re.M)
    page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title.group(1) if title else src.stem}</title>'
            f"<style>{CSS}</style></head><body>{body}</body></html>")
    out_html = src.with_suffix(".html")
    out_html.write_text(page, encoding="utf-8")
    print("wrote", out_html)
    if a.no_pdf:
        return
    try:
        from weasyprint import HTML
    except ImportError:
        print("WeasyPrint not installed: print", out_html, "to PDF from a browser, or `pip install weasyprint`")
        return
    out_pdf = src.with_suffix(".pdf")
    HTML(filename=str(out_html), base_url=str(src.parent)).write_pdf(str(out_pdf))
    print("wrote", out_pdf)


if __name__ == "__main__":
    main()
