# -*- coding: utf-8 -*-
import os
from pathlib import Path
import markdown
import subprocess

BASE_DIR = Path(__file__).resolve().parent.parent
EDGE_PATH = os.getenv("EDGE_PATH", "msedge")
md_path = os.getenv(
    "AUDIT_MD_PATH",
    str(BASE_DIR / "outputs" / "reports_pdf" / "qna_verified_forensic_audit_en.md"),
)
html_path = str(BASE_DIR / "outputs" / "reports_pdf" / "qna_verified_forensic_audit_en.html")
pdf_path = str(BASE_DIR / "outputs" / "reports_pdf" / "qna_verified_forensic_audit_en.pdf")

with open(md_path, 'r', encoding='utf-8') as f:
    text = f.read()

html_body = markdown.markdown(text, extensions=['tables', 'fenced_code'])

css = """
@page { size: A4; margin: 18mm 15mm 18mm 15mm; @bottom-right { content: counter(page); } }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1e293b; line-height: 1.6; font-size: 10.5pt; }
h1 { color: #002B49; font-size: 19pt; border-bottom: 2.5px solid #005CA9; padding-bottom: 6px; }
h2 { color: #005CA9; font-size: 13.5pt; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; margin-top: 20px; page-break-after: avoid; }
h3 { color: #0f172a; font-size: 11.5pt; margin-top: 14px; page-break-after: avoid; }
p, li { font-size: 10pt; color: #334155; }
code { background-color: #f1f5f9; color: #b91c1c; padding: 2px 4px; border-radius: 4px; font-family: Consolas, monospace; font-size: 9pt; }
table { width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 9pt; page-break-inside: avoid; }
th, td { border: 1px solid #cbd5e1; padding: 7px 9px; text-align: left; }
th { background-color: #002B49; color: #ffffff; font-weight: 600; }
tr:nth-child(even) { background-color: #f8fafc; }
blockquote { border-left: 4px solid #005CA9; background-color: #f0f7ff; padding: 8px 12px; margin: 12px 0; border-radius: 0 4px 4px 0; }
blockquote p { color: #1e3a8a; font-style: italic; }
"""

full_html = f"<!DOCTYPE html>\n<html>\n<head>\n<meta charset=\"utf-8\">\n<title>ProRail Verified Forensic Audit & Q&A Alignment</title>\n<style>{css}</style>\n</head>\n<body>\n{html_body}\n</body>\n</html>"

with open(html_path, 'w', encoding='utf-8') as f:
    f.write(full_html)

cmd = [
    EDGE_PATH,
    "--headless",
    "--disable-gpu",
    "--run-all-compositor-stages-before-draw",
    f"--print-to-pdf={pdf_path}",
    f"file:///{os.path.abspath(html_path).replace(os.sep, '/')}"
]
res = subprocess.run(cmd, capture_output=True, text=True)
print(f"Generated PDF: {pdf_path} ({os.path.getsize(pdf_path)} bytes)")
