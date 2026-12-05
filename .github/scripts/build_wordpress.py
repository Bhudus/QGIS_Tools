"""Build the WordPress (publish.illinois.edu) copy of the GitHub Pages homepage.

Reads index.html and writes wordpress/qgis-drainage-tools-wordpress.html: the same
cards in classic HTML with inline styles, in wp:html blocks, because WordPress strips
<style> and scripts from page content. Run from anywhere:

    python3 .github/scripts/build_wordpress.py

The Release downloads workflow runs it after every push to main.
"""
import html
import os

GH = "https://github.com/Bhudus/QGIS_Tools"

import re as _re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_src = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
def _cards(section):
    sec = _re.search(r'<section id="%s".*?</section>' % section, _src, _re.S).group(0)
    pat = (r'<div class="card" id="([^"]+)">.*?<span class="tag">(.*?)</span><h3><a class="card-link" '
           r'href="([^"]+)">(.*?)</a></h3>.*?<p>(.*?)</p>(.*?)</div></div>')
    out = []
    for m in _re.finditer(pat, sec, _re.S):
        dl = _re.search(r'href="([^"]+\.zip)"', m.group(6))
        zipu = dl.group(1) if dl else m.group(3).replace("/tree/main/", "/raw/main/") + "/" + m.group(1) + ".zip"
        out.append((m.group(1), html.unescape(m.group(4)), html.unescape(m.group(2)), m.group(5), m.group(3), zipu))
    return out
plugins = _cards("tools")
sheets = _cards("spreadsheets")

BLUE, ROYAL, ORANGE, MUTED, LINE, PANEL = "#13294b", "#284c90", "#ff5f05", "#4a4f57", "#d9dbdf", "#f4f4f4"

def card(folder, title, tag, body, tree, zipu):
    return f'''<div id="{folder}" style="border:1px solid {LINE};display:flex;flex-direction:column;background-color:#ffffff;">
<div style="background-color:{ROYAL};color:#ffffff;padding:12px 18px;">
<div style="font-size:0.75em;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;">{html.escape(tag)}</div>
<h3 style="margin:2px 0 0;font-size:1.15em;line-height:1.3;color:#ffffff;"><a href="{tree}" style="color:#ffffff;text-decoration:none;">{html.escape(title)}</a></h3>
</div>
<div style="padding:14px 18px 16px;display:flex;flex-direction:column;flex-grow:1;">
<p style="margin:0 0 12px;color:{MUTED};font-size:0.95em;flex-grow:1;">{body}</p>
<p style="margin:0;font-weight:700;font-size:0.93em;text-align:center;"><a href="{zipu}" style="color:{BLUE};">Download zip file</a></p>
</div>
</div>'''

GRID = 'display:grid;gap:20px;grid-template-columns:repeat(auto-fill, minmax(260px, 1fr));'

def block(inner):
    return f"<!-- wp:html -->\n{inner}\n<!-- /wp:html -->"

parts = []

parts.append(block(f'''<div style="margin:0 0 32px;">
<p style="font-size:1.6em;font-weight:700;line-height:1.2;color:{BLUE};margin:0 0 12px;">Practical drainage-related QGIS tools and Excel spreadsheets</p>
<p style="margin:0 0 20px;">QGIS plugins, processing scripts, Excel workbooks and how-to guides that make subsurface drainage design faster and more repeatable.</p>
<p style="margin:0;">
<a href="#tools" style="display:inline-block;padding:10px 20px;border-radius:4px;font-weight:700;text-decoration:none;background-color:#1f3d7b;color:#ffffff;border:2px solid #1f3d7b;margin:0 10px 10px 0;">Browse the tools</a>
<a href="#spreadsheets" style="display:inline-block;padding:10px 20px;border-radius:4px;font-weight:700;text-decoration:none;background-color:#ffffff;color:#1f3d7b;border:2px solid #1f3d7b;margin:0 10px 10px 0;">Spreadsheets</a>
<a href="{GH}" style="display:inline-block;padding:10px 20px;border-radius:4px;font-weight:700;text-decoration:none;background-color:#ffffff;color:#1f3d7b;border:2px solid #1f3d7b;margin:0 10px 10px 0;">View on GitHub</a>
</p>
</div>'''))

parts.append(block(f'''<h2 id="tools" style="color:{BLUE};margin:32px 0 6px;">Tools</h2>
<p style="color:{MUTED};margin:8px 0 24px;">QGIS plugins for drainage and terrain work. Each card links to the plugin's folder on GitHub, with its README, install steps and source code, and to its zip file for installing in QGIS. Once installed, the drainage tools are grouped under <strong>Vector → Tile Drainage</strong> and <strong>Raster → Tile Drainage</strong> in QGIS.</p>
<div style="{GRID}">
''' + "\n".join(card(*p) for p in plugins) + "\n</div>"))

parts.append(block(f'''<h2 id="spreadsheets" style="color:{BLUE};margin:44px 0 6px;">Spreadsheets</h2>
<p style="color:{MUTED};margin:8px 0 24px;">Excel workbooks with macros for drainage design. Each card links to the workbook's folder on GitHub, with its README and its macro code as text, and to a zip of the workbook. Windows blocks macros in downloaded files: before opening, right-click the zip → <strong>Properties</strong> → tick <strong>Unblock</strong> → <strong>OK</strong>, then extract it and click <strong>Enable Content</strong> in Excel.</p>
<div style="{GRID}">
''' + "\n".join(card(*s) for s in sheets) + "\n</div>"))

parts.append(block(f'''<div id="about" style="background-color:{PANEL};padding:24px 28px;border-left:6px solid {ORANGE};margin:44px 0 20px;">
<h2 style="color:{BLUE};margin:0;">About</h2>
<p style="margin:10px 0 0;">This page provides a set of free, open-source QGIS tools and Excel spreadsheets for agricultural drainage analysis and design.</p>
<p style="margin:10px 0 0;">All tools are maintained in the <a href="{GH}">QGIS_Tools GitHub repository</a>, where users can access the source code, contribute, and follow updates.</p>
</div>
<div id="contact" style="background-color:{PANEL};padding:24px 28px;border-left:6px solid {ORANGE};margin:0 0 20px;">
<h2 style="color:{BLUE};margin:0;">Contact</h2>
<p style="margin:10px 0 0;">Found a bug or have an idea for a tool? <a href="{GH}/issues">Open an issue on GitHub</a>.</p>
</div>'''))

out = "\n\n".join(parts) + "\n"
os.makedirs(os.path.join(ROOT, "wordpress"), exist_ok=True)
with open(os.path.join(ROOT, "wordpress", "qgis-drainage-tools-wordpress.html"), "w", encoding="utf-8", newline="\n") as f:
    f.write(out)
print(f"{len(plugins)} plugins, {len(sheets)} spreadsheets, {len(out)} characters")
