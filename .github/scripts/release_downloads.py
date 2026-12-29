"""Publish each tool zip as a GitHub release asset and point download links at it.

GitHub counts downloads of release assets (not of files in the repository), so
every plugin and spreadsheet zip is attached to a release:

  tag   <folder>-v<version>        e.g. tile_profile-v0.9.0
  asset <folder>.zip

The version comes from the plugin's metadata.txt or, for spreadsheets, from the
"v..." tag on its card in index.html or sierra_leone.html. A new release is made only when a zip's
contents change (its sha256 is kept in the release notes); a changed zip with an
unchanged version gets -r2, -r3, ... Links to the zip in those pages and the
READMEs (raw/main/... or an older release) are rewritten to the newest release.

Runs in GitHub Actions with GH_TOKEN, GITHUB_REPOSITORY and GITHUB_SHA set.
"""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

REPO = os.environ["GITHUB_REPOSITORY"]          # Bhudus/QGIS_Tools
TOKEN = os.environ["GH_TOKEN"]
SHA = os.environ.get("GITHUB_SHA", "")
API = "https://api.github.com"
SITE = f"https://github.com/{REPO}"
PAGES = ["index.html", "sierra_leone.html"]     # pages with tool cards


def api(method, url, data=None, headers=None, raw=None):
    if not url.startswith("http"):
        url = API + url
    h = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
         "X-GitHub-Api-Version": "2022-11-28"}
    h.update(headers or {})
    body = raw if raw is not None else (json.dumps(data).encode() if data is not None else None)
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    with urllib.request.urlopen(req) as r:
        txt = r.read()
        return json.loads(txt) if txt else None


def all_releases():
    out, page = [], 1
    while True:
        batch = api("GET", f"/repos/{REPO}/releases?per_page=100&page={page}")
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def tool_zips():
    """(folder id, zip path) for every tracked folder/folder.zip."""
    files = subprocess.run(["git", "ls-files", "*.zip"], capture_output=True, text=True,
                           check=True).stdout.split()
    out = []
    for f in sorted(files):
        parts = f.split("/")
        if len(parts) >= 2 and parts[-1] == parts[-2] + ".zip":
            out.append((parts[-2], f))
    return out


def version_of(tool, path, index_html):
    meta = os.path.join(os.path.dirname(path), "metadata.txt")
    if os.path.exists(meta):
        m = re.search(r"^version\s*=\s*(\S+)", open(meta, encoding="utf-8").read(), re.M)
        if m:
            return m.group(1)
    # Spreadsheets: the card that links to this zip carries "... · v<version>"
    for card in re.findall(r'<div class="card"[^>]*>.*?</div></div>', index_html, flags=re.S):
        if re.search(r'/%s\.zip"' % re.escape(tool), card):
            m = re.search(r'class="tag">[^<]*?v([0-9][0-9A-Za-z.\-]*)', card)
            if m:
                return m.group(1)
    return "0"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    index_html = "\n".join(open(p, encoding="utf-8").read() for p in PAGES if os.path.exists(p))
    releases = all_releases()
    tags = {r["tag_name"] for r in releases}
    current = {}            # tool -> release download URL
    made = []
    for tool, path in tool_zips():
        digest = sha256(path)
        mine = [r for r in releases if re.fullmatch(re.escape(tool) + r"-v.+", r["tag_name"])]
        match = [r for r in mine if f"sha256: {digest}" in (r.get("body") or "")]
        if match:
            rel = match[0]
        else:
            version = version_of(tool, path, index_html)
            tag = f"{tool}-v{version}"
            n = 2
            while tag in tags:
                tag = f"{tool}-v{version}-r{n}"
                n += 1
            rel = api("POST", f"/repos/{REPO}/releases", {
                "tag_name": tag, "target_commitish": SHA or "main", "name": f"{tool} {tag[len(tool) + 1:]}",
                "body": f"Download: {tool}.zip\n\nsha256: {digest}\nsource: {path}",
                "draft": False, "prerelease": False, "make_latest": "false"})
            upload = rel["upload_url"].split("{")[0] + "?name=" + urllib.parse.quote(f"{tool}.zip")
            with open(path, "rb") as f:
                api("POST", upload, raw=f.read(), headers={"Content-Type": "application/zip"})
            tags.add(tag)
            made.append(tag)
            print(f"released {tag}")
        current[tool] = (path, f"{SITE}/releases/download/{rel['tag_name']}/{tool}.zip")

    # Point links at the newest release of each tool.
    targets = PAGES + [f for f in glob.glob("**/*.md", recursive=True) if not f.startswith(".github/")]
    changed = []
    for fname in targets:
        if not os.path.exists(fname):
            continue
        text = open(fname, encoding="utf-8").read()
        new = text
        for tool, (path, url) in current.items():
            new = new.replace(f"{SITE}/raw/main/{path}", url)
            new = re.sub(re.escape(SITE) + r"/releases/download/" + re.escape(tool) + r"-v[^/\s\"')]+/"
                         + re.escape(tool) + r"\.zip", url, new)
        if new != text:
            open(fname, "w", encoding="utf-8").write(new)
            changed.append(fname)
    print(f"{len(made)} new release(s); links updated in {len(changed)} file(s)")
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as out:
        out.write(f"changed={'true' if changed else 'false'}\n")


if __name__ == "__main__":
    sys.exit(main())
