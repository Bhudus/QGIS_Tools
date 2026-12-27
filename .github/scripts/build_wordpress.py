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
<a href="#install" style="display:inline-block;padding:10px 20px;border-radius:4px;font-weight:700;text-decoration:none;background-color:#ffffff;color:#1f3d7b;border:2px solid #1f3d7b;margin:0 10px 10px 0;">Add to QGIS</a>
<a href="#spreadsheets" style="display:inline-block;padding:10px 20px;border-radius:4px;font-weight:700;text-decoration:none;background-color:#ffffff;color:#1f3d7b;border:2px solid #1f3d7b;margin:0 10px 10px 0;">Spreadsheets</a>
<a href="{GH}" style="display:inline-block;padding:10px 20px;border-radius:4px;font-weight:700;text-decoration:none;background-color:#ffffff;color:#1f3d7b;border:2px solid #1f3d7b;margin:0 10px 10px 0;">View on GitHub</a>
</p>
</div>'''))

REPO_XML = "https://bhudus.github.io/QGIS_Tools/plugins.xml"
parts.append(block(f'''<div id="install" style="background-color:{PANEL};padding:24px 28px;border-left:6px solid {ORANGE};margin:0 0 20px;">
<h2 style="color:{BLUE};margin:0;">Install the plugins in QGIS</h2>
<p style="margin:10px 0 0;">Add this site to QGIS as a plugin repository once. You can then install any of the plugins from the QGIS Plugin Manager, and QGIS tells you when a new version is out.</p>
<ol style="margin:14px 0 0;padding-left:1.3em;">
<li style="margin:0 0 8px;">In QGIS, open <strong>Plugins → Manage and Install Plugins…</strong> and select the <strong>Settings</strong> tab.</li>
<li style="margin:0 0 8px;">Tick <strong>Show also experimental plugins</strong>. Many of the plugins are marked experimental while they are being tested, and QGIS hides them otherwise. Ticking <strong>Check for updates on startup</strong> is also recommended.</li>
<li style="margin:0 0 8px;">Under <strong>Plugin repositories</strong>, click <strong>Add…</strong>. Enter a name, such as <em>Drainage Tools</em>, and this URL:<br><code style="display:inline-block;margin:6px 0;padding:6px 10px;background-color:#ffffff;border:1px solid #d9dbdf;word-break:break-all;">{REPO_XML}</code><br>Leave <strong>Enabled</strong> ticked and click <strong>OK</strong>.</li>
<li style="margin:0 0 8px;">Click <strong>Reload all repositories</strong>.</li>
<li style="margin:0 0 8px;">On the <strong>All</strong> tab, search for a plugin by name, select it and click <strong>Install Plugin</strong>. New versions show up on the <strong>Upgradeable</strong> tab.</li>
</ol>
<p style="margin:14px 0 0;color:{MUTED};font-size:0.95em;">Each plugin lists the oldest QGIS version it works with (3.16, 3.22 or 3.34); QGIS only offers plugins that work with your version. You can still install a plugin from its zip file instead, under <strong>Install from ZIP</strong>. The Excel spreadsheets are not QGIS plugins: download them from their cards below.</p>
</div>'''))

parts.append(block(f'''<h2 id="tools" style="color:{BLUE};margin:32px 0 6px;">Tools</h2>
<p style="color:{MUTED};margin:8px 0 24px;">QGIS plugins for drainage and terrain work. Each card links to the plugin's folder on GitHub, with its README, install steps and source code, and to its zip file. To install it in QGIS, use the Plugin Manager after <a href="#install">adding this site as a plugin repository</a>, or install the zip file. Once installed, the drainage tools are grouped under <strong>Vector → Tile Drainage</strong> and <strong>Raster → Tile Drainage</strong> in QGIS.</p>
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
