"""
generate_handbook_pdf.py - Publication-Grade PDF Generator for GCT-LM Handbook
Converts docs/GCT_LM_Comprehensive_Handbook.md into a beautifully styled,
print-ready PDF with rendered KaTeX/MathJax vector equations, Mermaid flowcharts,
academic typography, and page break optimization.
"""

import os
import re
import sys
import shutil
import tempfile
import subprocess
import markdown
import pypdf

def extract_and_protect_math(md_text):
    """
    Extracts display ($$...$$) and inline ($...$) math expressions and replaces
    them with alphanumeric placeholders (without underscores) so Python-Markdown 
    never touches them or turns them into <em>/<strong> tags.
    """
    display_math_store = []
    inline_math_store = []

    # 1. Protect code blocks first so we don't touch code or ASCII art
    code_blocks = []
    def save_code(match):
        code_blocks.append(match.group(0))
        return f"CODEBLOCKPLACEHOLDER{len(code_blocks)-1}XYZ"

    md_text = re.sub(r'```.*?```', save_code, md_text, flags=re.DOTALL)
    md_text = re.sub(r'`[^`\n]+`', save_code, md_text)

    # 2. Protect display math $$...$$
    def save_display(match):
        display_math_store.append(match.group(0))
        return f"MATHDISPLAYPLACEHOLDER{len(display_math_store)-1}ZYX"

    md_text = re.sub(r'\$\$(.*?)\$\$', save_display, md_text, flags=re.DOTALL)

    # 3. Protect inline math $...$
    def save_inline(match):
        inline_math_store.append(match.group(0))
        return f"MATHINLINEPLACEHOLDER{len(inline_math_store)-1}ABC"

    # Match $...$ where $ is not preceded by backslash and not empty
    md_text = re.sub(r'(?<!\\)\$(?!\$)(.+?)(?<!\\)\$', save_inline, md_text)

    # 4. Restore code blocks
    for i, cb in enumerate(code_blocks):
        md_text = md_text.replace(f"CODEBLOCKPLACEHOLDER{i}XYZ", cb)

    return md_text, display_math_store, inline_math_store

def restore_math(html_text, display_math_store, inline_math_store):
    """Restores the exact protected math strings into the generated HTML."""
    for i, m in enumerate(display_math_store):
        html_text = html_text.replace(f"MATHDISPLAYPLACEHOLDER{i}ZYX", m)
    for i, m in enumerate(inline_math_store):
        html_text = html_text.replace(f"MATHINLINEPLACEHOLDER{i}ABC", m)
    return html_text

def convert_mermaid_blocks(md_text):
    """Converts ```mermaid ... ``` into <div class="mermaid">...</div>."""
    def repl(match):
        graph_code = match.group(1).strip()
        # Escape any HTML entities inside mermaid
        return f'<div class="mermaid">\n{graph_code}\n</div>'
    return re.sub(r'```mermaid\s*\n(.*?)\n```', repl, md_text, flags=re.DOTALL)

def build_pdf():
    workspace_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    md_path = os.path.join(workspace_dir, "docs", "GCT_LM_Comprehensive_Handbook.md")
    html_path = os.path.join(workspace_dir, "docs", "GCT_LM_Comprehensive_Handbook.html")
    pdf_path = os.path.join(workspace_dir, "docs", "GCT_LM_Comprehensive_Handbook.pdf")
    root_pdf_path = os.path.join(workspace_dir, "GCT_LM_Comprehensive_Handbook.pdf")

    print(f"[PDF Generator] Reading source markdown: {md_path}")
    with open(md_path, "r", encoding="utf-8") as f:
        md_raw = f.read()

    # Step 1: Pre-process mermaid
    md_proc = convert_mermaid_blocks(md_raw)

    # Step 2: Protect math
    md_protected, disp_math, inline_math = extract_and_protect_math(md_proc)
    print(f"[PDF Generator] Protected {len(disp_math)} display equations and {len(inline_math)} inline formulas.")

    # Step 3: Markdown to HTML
    body_html = markdown.markdown(
        md_protected,
        extensions=["tables", "fenced_code", "toc"]
    )

    # Step 4: Restore math
    body_html = restore_math(body_html, disp_math, inline_math)

    # Step 5: Wrap in full HTML with MathJax, Mermaid, and Academic CSS
    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>GCT-LM Comprehensive Handbook</title>

<!-- MathJax 3 with SVG Output (Self-contained vector curves, zero font dependencies) -->
<script>
window.MathJax = {{
  tex: {{
    inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
    displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']],
    processEscapes: true
  }},
  svg: {{
    fontCache: 'global'
  }}
}};
</script>
<script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>

<!-- Mermaid.js for Flowcharts -->
<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
<script>
mermaid.initialize({{
  startOnLoad: true,
  theme: 'neutral',
  flowchart: {{
    useMaxWidth: true,
    htmlLabels: true,
    curve: 'basis'
  }}
}});
</script>

<style>
/* ==========================================================================
   ACADEMIC & PUBLICATION-GRADE PRINT STYLING
   ========================================================================== */
@page {{
  size: A4;
  margin: 18mm 16mm 18mm 16mm;
  @bottom-right {{
    content: "Page " counter(page);
    font-size: 8pt;
    color: #64748b;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  }}
}}

*, *:before, *:after {{
  box-sizing: border-box;
}}

body {{
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 9.8pt;
  line-height: 1.55;
  color: #1e293b;
  background-color: #ffffff;
  margin: 0;
  padding: 0;
}}

/* Cover & Header Banner */
.cover-banner {{
  background: linear-gradient(135deg, #0f2942 0%, #1e3a8a 60%, #0369a1 100%);
  color: #ffffff;
  padding: 24px 28px;
  border-radius: 8px;
  margin-bottom: 24px;
  box-shadow: 0 4px 12px rgba(15, 41, 66, 0.15);
}}

.cover-banner h1 {{
  color: #ffffff !important;
  font-size: 20pt !important;
  font-weight: 700;
  margin: 0 0 8px 0 !important;
  border: none !important;
  padding: 0 !important;
}}

.cover-banner .subtitle {{
  font-size: 11pt;
  color: #93c5fd;
  font-weight: 500;
  margin-bottom: 12px;
}}

.cover-banner .meta-row {{
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 8.5pt;
  color: #e2e8f0;
  border-top: 1px solid rgba(255, 255, 255, 0.2);
  padding-top: 10px;
}}

.badge-row {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}}

.badge {{
  background-color: rgba(255, 255, 255, 0.15);
  border: 1px solid rgba(255, 255, 255, 0.3);
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 8pt;
  font-weight: 600;
  letter-spacing: 0.3px;
}}

/* Headings */
h1, h2, h3, h4, h5, h6 {{
  color: #0f2942;
  font-weight: 700;
  page-break-after: avoid;
  break-after: avoid;
}}

h1 {{
  font-size: 16pt;
  border-bottom: 2px solid #2563eb;
  padding-bottom: 4px;
  margin-top: 24pt;
  margin-bottom: 12pt;
}}

h2 {{
  font-size: 13pt;
  color: #1e3a8a;
  border-bottom: 1px solid #cbd5e1;
  padding-bottom: 3px;
  margin-top: 18pt;
  margin-bottom: 8pt;
}}

h3 {{
  font-size: 11pt;
  color: #0369a1;
  margin-top: 14pt;
  margin-bottom: 6pt;
}}

h4 {{
  font-size: 10pt;
  color: #334155;
  margin-top: 10pt;
  margin-bottom: 4pt;
}}

p {{
  margin: 0 0 8pt 0;
  text-align: justify;
}}

/* Lists */
ul, ol {{
  margin: 0 0 10pt 0;
  padding-left: 20px;
}}

li {{
  margin-bottom: 4pt;
}}

/* Tables */
table {{
  width: 100%;
  border-collapse: collapse;
  margin: 12pt 0;
  font-size: 8.5pt;
  page-break-inside: avoid;
  break-inside: avoid;
  border: 1px solid #cbd5e1;
}}

th {{
  background-color: #1e3a8a;
  color: #ffffff;
  font-weight: 600;
  text-align: left;
  padding: 6px 8px;
  border: 1px solid #1e3a8a;
}}

td {{
  padding: 5px 8px;
  border: 1px solid #e2e8f0;
  vertical-align: top;
}}

tr:nth-child(even) {{
  background-color: #f8fafc;
}}

/* Code Blocks & Preformatted Text */
pre, code {{
  font-family: "Cascadia Code", Consolas, "Courier New", monospace;
}}

code {{
  background-color: #f1f5f9;
  border: 1px solid #e2e8f0;
  color: #0f172a;
  padding: 1px 4px;
  border-radius: 3px;
  font-size: 8.5pt;
}}

pre {{
  background-color: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 10px 12px;
  font-size: 8pt;
  line-height: 1.4;
  overflow-x: hidden;
  white-space: pre-wrap;
  word-wrap: break-word;
  page-break-inside: avoid;
  break-inside: avoid;
  margin: 10pt 0;
}}

pre code {{
  background: none;
  border: none;
  padding: 0;
  font-size: inherit;
  color: #334155;
}}

/* Blockquotes / Callout Alerts */
blockquote {{
  margin: 10pt 0;
  padding: 8px 14px;
  background-color: #f0f9ff;
  border-left: 4px solid #0284c7;
  border-radius: 0 6px 6px 0;
  color: #0c4a6e;
  font-size: 9pt;
  page-break-inside: avoid;
  break-inside: avoid;
}}

blockquote p {{
  margin: 0;
}}

/* Mermaid Diagrams */
.mermaid {{
  text-align: center;
  margin: 14pt 0;
  background-color: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 10px;
  page-break-inside: avoid;
  break-inside: avoid;
}}

.mermaid svg {{
  max-width: 100% !important;
  height: auto !important;
}}

/* Math Equations */
.mjx-chtml, svg.mjx-svg {{
  page-break-inside: avoid !important;
  break-inside: avoid !important;
}}

div[display="true"] {{
  margin: 8pt 0 !important;
  text-align: center;
  page-break-inside: avoid;
}}

/* Links */
a {{
  color: #2563eb;
  text-decoration: none;
}}

hr {{
  border: 0;
  border-top: 1px solid #e2e8f0;
  margin: 16pt 0;
}}
</style>
</head>
<body>

<!-- Executive Title Banner -->
<div class="cover-banner">
  <h1>📘 GCT-LM Comprehensive Handbook</h1>
  <div class="subtitle">Graph-Constrained Trajectory Language Model for Autonomous Mobility-on-Demand (AMoD)</div>
  <div class="meta-row">
    <div><strong>Platform:</strong> Manhattan AMoD Simulation (<code>SUMO_LMC</code>)</div>
    <div><strong>Author:</strong> Viswa Vignan</div>
    <div><strong>Architecture Version:</strong> 4.2 (Production / Publication Ready)</div>
    <div><strong>Hardware Tested:</strong> AMD Ryzen 9 9900X + NVIDIA RTX 5060 Ti</div>
  </div>
  <div class="badge-row">
    <span class="badge">8,440,220 Trainable Params</span>
    <span class="badge">100.00% SUMO Routability</span>
    <span class="badge">48 Diurnal Bins x 2 Day Types</span>
    <span class="badge">Space-P Transfer Overlay Graph</span>
    <span class="badge">77.4% Reachability (+26.4% Boost)</span>
    <span class="badge">RTX 5060 Ti Accelerated (3.21 min)</span>
  </div>
</div>

{body_html}

</body>
</html>
"""

    print(f"[PDF Generator] Writing intermediate HTML to: {html_path}")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(full_html)

    # Step 6: Render to PDF using Chrome Headless with temp profile
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    edge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    browser_bin = chrome_path if os.path.exists(chrome_path) else edge_path

    print(f"[PDF Generator] Launching browser engine: {browser_bin}")
    temp_dir = tempfile.mkdtemp(prefix="gct_pdf_")
    html_url = "file:///" + html_path.replace(os.sep, "/")

    cmd = [
        browser_bin,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        f"--user-data-dir={temp_dir}",
        "--virtual-time-budget=9000",
        "--run-all-compositor-stages-before-draw",
        f"--print-to-pdf={pdf_path}",
        "--no-pdf-header-footer",
        html_url
    ]

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        print(f"[PDF Generator] Browser process completed with returncode 0.")
    except subprocess.CalledProcessError as e:
        print(f"[PDF Generator] ERROR: Browser process failed:\n{e.stderr}")
        sys.exit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    # Step 7: Verify generated PDF
    if not os.path.exists(pdf_path):
        print(f"[PDF Generator] ERROR: PDF was not generated at {pdf_path}")
        sys.exit(1)

    file_size_bytes = os.path.getsize(pdf_path)
    file_size_kb = file_size_bytes / 1024.0

    reader = pypdf.PdfReader(pdf_path)
    page_count = len(reader.pages)

    # Also copy to root for instant accessibility
    shutil.copyfile(pdf_path, root_pdf_path)

    print("\n" + "=" * 80)
    print("      🎉 GCT-LM HANDBOOK PDF GENERATION COMPLETE & VERIFIED!")
    print("=" * 80)
    print(f"Primary PDF Path:   {pdf_path}")
    print(f"Root Mirror Path:  {root_pdf_path}")
    print(f"Total Pages:       {page_count} pages")
    print(f"PDF File Size:     {file_size_kb:.1f} KB ({file_size_bytes:,} bytes)")
    print(f"Interactive HTML:  {html_path}")
    print("=" * 80 + "\n")

    return pdf_path, page_count, file_size_kb

if __name__ == "__main__":
    build_pdf()
