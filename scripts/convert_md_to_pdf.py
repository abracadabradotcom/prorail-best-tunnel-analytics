# -*- coding: utf-8 -*-
"""
Convert Markdown reports to professional styled HTML, and render directly to high-quality PDF
using Microsoft Edge headless print-to-pdf.
"""
import os
from pathlib import Path
import re
import subprocess
import markdown

WORKSPACE_DIR = os.getenv("PRORAIL_DATA_DIR", str(Path(__file__).resolve().parent.parent))
REPORTS_DIR = os.getenv("REPORTS_DIR", os.path.join(WORKSPACE_DIR, "outputs", "reports_pdf"))
EDGE_PATH = os.getenv("EDGE_PATH", "msedge")

CSS_STYLE = """
@page {
    size: A4;
    margin: 18mm 15mm 18mm 15mm;
    @bottom-right {
        content: counter(page);
    }
}
body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #1e293b;
    line-height: 1.6;
    font-size: 11pt;
}
h1 {
    color: #002B49;
    font-size: 20pt;
    border-bottom: 2.5px solid #005CA9;
    padding-bottom: 6px;
    margin-top: 0;
    margin-bottom: 16px;
}
h2 {
    color: #005CA9;
    font-size: 14pt;
    border-bottom: 1px solid #cbd5e1;
    padding-bottom: 4px;
    margin-top: 22px;
    margin-bottom: 10px;
    page-break-after: avoid;
}
h3 {
    color: #0f172a;
    font-size: 12pt;
    margin-top: 16px;
    margin-bottom: 8px;
    page-break-after: avoid;
}
p, li {
    font-size: 10.5pt;
    color: #334155;
}
code {
    background-color: #f1f5f9;
    color: #b91c1c;
    padding: 2px 5px;
    border-radius: 4px;
    font-family: Consolas, "Courier New", monospace;
    font-size: 9.5pt;
}
pre {
    background-color: #0f172a;
    color: #f8fafc;
    padding: 12px;
    border-radius: 6px;
    overflow-x: auto;
    font-size: 9pt;
}
pre code {
    background-color: transparent;
    color: inherit;
    padding: 0;
}
table {
    width: 100%;
    border-collapse: collapse;
    margin: 16px 0;
    font-size: 9.5pt;
    page-break-inside: avoid;
}
th, td {
    border: 1px solid #cbd5e1;
    padding: 8px 10px;
    text-align: left;
}
th {
    background-color: #002B49;
    color: #ffffff;
    font-weight: 600;
}
tr:nth-child(even) {
    background-color: #f8fafc;
}
blockquote {
    border-left: 4px solid #005CA9;
    background-color: #f0f7ff;
    padding: 10px 14px;
    margin: 14px 0;
    border-radius: 0 6px 6px 0;
}
blockquote p {
    margin: 0;
    color: #1e3a8a;
}
img {
    max-width: 100%;
    height: auto;
    display: block;
    margin: 14px auto;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    page-break-inside: avoid;
}
hr {
    border: 0;
    height: 1px;
    background: #cbd5e1;
    margin: 20px 0;
}
"""

md_files = [
    "executive_one_pager_prorail_en.md",
    "ranking_8_critical_problems_en.md",
    "master_report_prorail_best_tunnel_en.md",
    "qna_verified_forensic_audit_en.md"
]

def preprocess_markdown(text):
    # Fix alerts like > [!IMPORTANT]
    text = re.sub(r'>\s*\[!(IMPORTANT|NOTE|TIP)\]', r'> **\1:**', text)
    text = re.sub(r'>\s*\[!(WARNING|CAUTION)\]', r'> **ALERT (\1):**', text)
    
    # Fix local image paths to absolute file URIs
    def replace_img(match):
        alt = match.group(1)
        path = match.group(2)
        if not path.startswith('http'):
            clean_path = path.replace('\\', '/')
            if not os.path.isabs(clean_path):
                # Search in outputs or brain
                candidate = os.path.join(WORKSPACE_DIR, 'outputs', clean_path)
                if os.path.exists(candidate):
                    clean_path = candidate.replace('\\', '/')
                else:
                    clean_path = os.path.abspath(clean_path).replace('\\', '/')
            return f'![{alt}](file:///{clean_path})'
        return match.group(0)

    text = re.sub(r'!\[(.*?)\]\((.*?)\)', replace_img, text)
    return text

for fname in md_files:
    md_path = os.path.join(REPORTS_DIR, fname)
    if not os.path.exists(md_path):
        print(f"File not found: {md_path}")
        continue
    
    base_name = os.path.splitext(fname)[0]
    html_path = os.path.join(REPORTS_DIR, f"{base_name}.html")
    pdf_path = os.path.join(REPORTS_DIR, f"{base_name}.pdf")
    
    with open(md_path, 'r', encoding='utf-8') as f:
        md_text = f.read()
    
    processed_text = preprocess_markdown(md_text)
    html_body = markdown.markdown(processed_text, extensions=['tables', 'fenced_code'])
    
    full_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>{base_name}</title>
    <style>{CSS_STYLE}</style>
</head>
<body>
{html_body}
</body>
</html>
"""
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(full_html)
    
    print(f"Generated HTML: {html_path}")
    
    # Run Edge Headless to produce PDF
    cmd = [
        EDGE_PATH,
        "--headless",
        "--disable-gpu",
        "--run-all-compositor-stages-before-draw",
        f"--print-to-pdf={pdf_path}",
        f"file:///{html_path.replace(os.sep, '/')}"
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0:
        print(f"SUCCESS: Generated PDF ({os.path.getsize(pdf_path)} bytes) -> {pdf_path}")
    else:
        print(f"ERROR generating PDF for {fname}:", res.stderr)
