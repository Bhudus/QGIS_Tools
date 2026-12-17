"""Build plugins.xml, the QGIS plugin repository file for this site.

Users add https://bhudus.github.io/QGIS_Tools/plugins.xml once, in QGIS under
Plugins > Manage and Install Plugins > Settings > Add, and can then install every
plugin from the Plugin Manager and be told when one has a new version.

Run it after release_downloads.py, which attaches every zip to a release. Each
<folder>/<folder>.zip with a metadata.txt gets one entry:

  - the details come from the metadata.txt inside the zip, which is what QGIS installs
  - the download is the release whose notes carry that zip's sha256
  - a plugin marked deprecated in its folder is deprecated here too, even when
    its zip was made before that
  - a plugin named in .github/plugins_in_testing.txt is left out

If any plugin cannot be listed correctly nothing is written, so the last good
plugins.xml stays in place, and the run fails with the reason.

In GitHub Actions: GH_TOKEN and GITHUB_REPOSITORY set, no arguments.
Offline: gh api --paginate 'repos/Bhudus/QGIS_Tools/releases?per_page=100' > r.json
         python3 .github/scripts/build_plugins_xml.py --releases r.json
"""
import argparse
import configparser
import io
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

os.environ.setdefault("GITHUB_REPOSITORY", "Bhudus/QGIS_Tools")
os.environ.setdefault("GH_TOKEN", "")
from release_downloads import REPO, all_releases, sha256, tool_zips  # noqa: E402

OWNER, NAME = REPO.split("/")
PAGES = f"https://{OWNER.lower()}.github.io/{NAME}"
OUT = "plugins.xml"
TESTING = ".github/plugins_in_testing.txt"
REQUIRED = ("name", "version", "description", "author", "qgisMinimumVersion")
# plugins.xml element <- metadata.txt key
FIELDS = (
    ("description", "description"), ("about", "about"), ("version", "version"),
    ("qgis_minimum_version", "qgisMinimumVersion"),
    ("qgis_maximum_version", "qgisMaximumVersion"),
    ("author_name", "author"), ("author_email", "email"),
    ("homepage", "homepage"), ("tracker", "tracker"), ("repository", "repository"),
    ("category", "category"), ("tags", "tags"), ("changelog", "changelog"),
    ("plugin_dependencies", "plugin_dependencies"),
)


def read_metadata(text):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str                    # keys such as qgisMinimumVersion keep their case
    cp.read_file(io.StringIO(text.lstrip("﻿")))
    return {k: v.strip() for k, v in cp["general"].items()}


def is_true(value):
    return (value or "").strip().lower() in ("true", "yes", "1")


def xml_safe(text):
    """Drop the control characters XML does not allow."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]", "", text)


def in_testing():
    """Folder names of the plugins to leave out for now."""
    if not os.path.exists(TESTING):
        return set()
    with open(TESTING, encoding="utf-8") as f:
        return {n for n in (line.split("#")[0].strip() for line in f) if n}


def plugin_zips():
    return [(t, p) for t, p in tool_zips()
            if os.path.exists(os.path.join(os.path.dirname(p), "metadata.txt"))]


def release_for(tool, digest, releases):
    """(release holding this exact zip, date of the plugin's first release)."""
    mine = [r for r in releases if re.fullmatch(re.escape(tool) + r"-v.+", r["tag_name"])
            and not r.get("draft")]
    match = [r for r in mine if f"sha256: {digest}" in (r.get("body") or "")
             and any(a["name"] == f"{tool}.zip" for a in r.get("assets", []))]
    if not match:
        return None, None
    return match[0], min(r["published_at"] for r in mine)


def entry(tool, path, releases):
    """(pyqgis_plugin element, warnings). Raises ValueError if it cannot be listed."""
    with zipfile.ZipFile(path) as z:
        tops = {n.split("/")[0] for n in z.namelist()}
        if tops != {tool}:
            # QGIS matches the installed folder to the zip's name
            raise ValueError(f"zip must hold one folder named {tool}, has {sorted(tops)}")
        meta = read_metadata(z.read(f"{tool}/metadata.txt").decode("utf-8"))
    with open(os.path.join(os.path.dirname(path), "metadata.txt"), encoding="utf-8") as f:
        folder = read_metadata(f.read())

    missing = [k for k in REQUIRED if not meta.get(k)]
    if missing:
        raise ValueError("metadata.txt in the zip lacks " + ", ".join(missing))
    rel, first = release_for(tool, sha256(path), releases)
    if rel is None:
        raise ValueError("no release holds this zip; run release_downloads.py first")

    warnings = []
    if folder.get("version") != meta["version"]:
        warnings.append(f"folder is v{folder.get('version')} but the zip is v{meta['version']}: rebuild the zip")
    if re.fullmatch(re.escape(f"{tool}-v{meta['version']}") + r"-r\d+", rel["tag_name"]):
        warnings.append(f"the zip changed but the version is still {meta['version']}: "
                        "QGIS will not offer it as an update until the version goes up")

    el = ET.Element("pyqgis_plugin", name=xml_safe(meta["name"]), version=meta["version"])

    def add(tag, text):
        if text:
            ET.SubElement(el, tag).text = xml_safe(text)

    for tag, key in FIELDS:
        add(tag, meta.get(key))
    icon = meta.get("icon")
    if icon and os.path.exists(os.path.join(os.path.dirname(path), icon)):
        add("icon", f"{PAGES}/{os.path.dirname(path)}/{icon}")
    add("file_name", f"{tool}.zip")
    add("download_url", f"https://github.com/{REPO}/releases/download/{rel['tag_name']}/{tool}.zip")
    add("create_date", first)
    add("update_date", rel["published_at"])
    add("experimental", str(is_true(meta.get("experimental"))))
    add("deprecated", str(is_true(meta.get("deprecated")) or is_true(folder.get("deprecated"))))
    return el, warnings


def build(releases):
    """(list of elements sorted by name, list of errors, list of warnings)."""
    els, errors, warnings = [], [], []
    zips, held = plugin_zips(), in_testing()
    for name in sorted(held - {tool for tool, _ in zips}):
        warnings.append(f"{name} in {TESTING} is not a plugin folder here")
    for tool, path in zips:
        if tool in held:
            print(f"{tool}: left out, in testing")
            continue
        try:
            el, warn = entry(tool, path, releases)
            els.append(el)
            warnings += [f"{tool}: {w}" for w in warn]
        except (ValueError, KeyError, configparser.Error, zipfile.BadZipFile) as e:
            errors.append(f"{tool}: {e}")
    els.sort(key=lambda e: e.get("name").lower())
    return els, errors, warnings


def main():
    ap = argparse.ArgumentParser(description="Build the QGIS plugin repository file.")
    ap.add_argument("--releases", help="JSON file of the releases, instead of asking GitHub")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

    if args.releases:
        with open(args.releases, encoding="utf-8") as f:
            els, errors, warnings = build(json.load(f))
    else:
        for attempt in range(3):            # a release made seconds ago can be slow to be listed
            els, errors, warnings = build(all_releases())
            if not any("no release holds" in e for e in errors):
                break
            if attempt < 2:
                time.sleep(10)

    for w in warnings:
        print(f"::warning::{w}")
    for e in errors:
        print(f"::error::{e}")
    if errors or not els:
        print(f"{args.out} not written")
        return 1

    root = ET.Element("plugins")
    root.extend(els)
    ET.indent(root)
    ET.ElementTree(root).write(args.out, encoding="utf-8", xml_declaration=True)
    print(f"{args.out}: {len(els)} plugins")
    return 0


if __name__ == "__main__":
    sys.exit(main())
