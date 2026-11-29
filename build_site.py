#!/usr/bin/env python3
"""build_site.py - builds the PowerSound hub website as static files in _site/.

It finds every public GitHub repository tagged "powersound-bag", reads the newest release's
.psbag, and writes a page per bag (author = repository owner, description = bag.json).
Run by .github/workflows/build.yml every hour; standard library only.

    GITHUB_TOKEN=... python build_site.py

Optional: SITE_BASE (path prefix, e.g. /powersound-hub), SITE_OUT (default _site),
          GITHUB_API (default https://api.github.com).
"""
import base64
import hashlib
import html
import io
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

API = os.environ.get("GITHUB_API", "https://api.github.com").rstrip("/")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("SITE_OUT", "_site")
TOPIC = "powersound-bag"
NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}$")
MAX_BAGS, MAX_BAG_SIZE, MAX_UNPACKED, MAX_DESCRIPTION = 300, 50 << 20, 400 << 20, 2000
E = html.escape


def site_base():
    if "SITE_BASE" in os.environ:
        return os.environ["SITE_BASE"].rstrip("/")
    owner, _, name = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    return "" if not name or name.lower() == f"{owner.lower()}.github.io" else "/" + name


BASE = site_base()
HUB_REPO = os.environ.get("GITHUB_REPOSITORY", "")


# ================================================================ talking to GitHub
def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "powersound-hub"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    with urllib.request.urlopen(urllib.request.Request(API + path, headers=headers), timeout=30) as r:
        return json.load(r)


def download(url, limit):
    """The bag file. No token here: the link redirects to another host."""
    request = urllib.request.Request(url, headers={"User-Agent": "powersound-hub"})
    with urllib.request.urlopen(request, timeout=60) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("bag is too large")
    return data


def inspect_bag(data):
    """Return the manifest of a valid .psbag, or raise ValueError."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("not a zip file")
    with z:
        infos = z.infolist()
        if len(infos) > 5000 or sum(i.file_size for i in infos) > MAX_UNPACKED:
            raise ValueError("too large when unpacked")
        for i in infos:
            parts = i.filename.replace("\\", "/").split("/")
            if i.filename.startswith(("/", "\\")) or ".." in parts or ":" in i.filename:
                raise ValueError("unsafe file paths")
        manifest = json.loads(z.read("bag.json").decode("utf-8-sig"))
        if not any(n.startswith(("scripts/", "sounds/")) for n in z.namelist()):
            raise ValueError("no scripts or sounds")
    if not isinstance(manifest, dict) or not NAME_RE.match(str(manifest.get("name", ""))):
        raise ValueError("bag.json has no valid name")
    return manifest


def find_repos():
    repos, page = [], 1
    while len(repos) < MAX_BAGS:
        found = api(f"/search/repositories?q=topic:{TOPIC}&sort=updated&per_page=100&page={page}")
        items = found.get("items", [])
        repos += [r for r in items if not r.get("fork") and not r.get("private")]
        if len(items) < 100:
            break
        page += 1
    return repos[:MAX_BAGS]


def read_bag(repo):
    """One bag's data from a repository's newest release, or None."""
    full = repo["full_name"]
    releases = api(f"/repos/{full}/releases?per_page=30")
    mine = [(r, a) for r in releases if not r.get("draft") and not r.get("prerelease")
            for a in r.get("assets", []) if a["name"].lower().endswith(".psbag")]
    if not mine:
        return None
    release, asset = mine[0]
    if asset["size"] > MAX_BAG_SIZE:
        raise ValueError("bag is too large")
    data = download(asset["browser_download_url"], MAX_BAG_SIZE)
    manifest = inspect_bag(data)
    return {"owner": repo["owner"]["login"], "repo": repo["name"], "name": str(manifest["name"]),
            "version": str(manifest.get("version", "1.0"))[:32],
            "description": str(manifest.get("description", ""))[:MAX_DESCRIPTION],
            "scripts": [str(x).split("/", 1)[-1] for x in (manifest.get("scripts") or [])[:50]],
            "sounds": [str(x).split("/", 1)[-1] for x in (manifest.get("sounds") or [])[:50]],
            "updated": str(release.get("published_at") or "")[:10], "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "url": asset["browser_download_url"],
            "downloads": sum(a.get("download_count", 0) for _, a in mine),
            "page": f"{BASE}/bags/{urllib.parse.quote(repo['owner']['login'])}/{urllib.parse.quote(repo['name'])}/",
            "source": repo["html_url"], "created": str(repo.get("created_at") or "")}


# ================================================================ design (same look as the CLI)
CSS = """
:root{--paper:#EEEAF6;--ink:#1E1745;--muted:#5E5883;--line:#CFC8E6;--cyan:#00A7C7;--purple:#6A3DE8;
--pink:#D6218F;--slab:#1E1745;--slab-text:#EDEAFF;
--font:"Avenir Next","Segoe UI","Helvetica Neue",Ubuntu,system-ui,sans-serif;
--mono:ui-monospace,"Cascadia Code","SF Mono",Menlo,Consolas,monospace}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.6 var(--font)}
a{color:var(--purple);text-underline-offset:.18em}
a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid var(--cyan);outline-offset:3px;border-radius:3px}
.wrap{max-width:60rem;margin:0 auto;padding:0 1.25rem}
.top{display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;padding:1.1rem 0}
.brand{color:var(--ink);text-decoration:none;font-weight:800;font-size:1.15rem;letter-spacing:-.01em}
.grad,.ps{background:linear-gradient(90deg,var(--cyan),var(--purple),var(--pink));-webkit-background-clip:text;background-clip:text;color:transparent}
nav{display:flex;gap:1.1rem;align-items:center;font-size:.95rem}
h1{font-size:clamp(2.3rem,7vw,4.2rem);line-height:1.02;letter-spacing:-.03em;font-weight:800;margin:.5em 0 .3em}
h1.name{font-size:clamp(2rem,6vw,3.2rem)}
h2{font-size:1.25rem;letter-spacing:-.01em;margin:2.2rem 0 .5rem}
p{max-width:40rem}
.lede{font-size:1.2rem;color:var(--muted);max-width:34rem}
.wave{display:block;width:100%;height:auto}
.hero{margin:1.5rem 0 .5rem}
.wave.hero rect,.wave.banner rect{transform-box:fill-box;transform-origin:center;animation:rise .55s cubic-bezier(.2,.8,.2,1) backwards;animation-delay:calc(var(--i)*14ms)}
@keyframes rise{from{transform:scaleY(.05)}}
@media(prefers-reduced-motion:reduce){.wave rect{animation:none!important}}
.slab{display:flex;gap:1rem;align-items:center;justify-content:space-between;background:var(--slab);color:var(--slab-text);border-radius:6px;padding:.85rem 1rem;margin:1rem 0;overflow-x:auto}
.slab code{font:15px/1.5 var(--mono);white-space:nowrap}
.ps{font-weight:700;margin-right:.4rem}
.btn,.slab button{font:inherit;font-weight:700;cursor:pointer;border:2px solid var(--ink);background:var(--ink);color:#fff;padding:.55rem 1rem;border-radius:4px;text-decoration:none;display:inline-block}
.btn.alt{background:transparent;color:var(--ink)}
.slab button{background:transparent;border-color:#6F66A8;color:var(--slab-text);padding:.3rem .8rem;font-size:.9rem;flex:none}
.actions{display:flex;gap:.8rem;flex-wrap:wrap}
input[type=search]{font:inherit;color:inherit;background:#fff;border:2px solid var(--ink);border-radius:4px;padding:.55rem .7rem;width:100%;margin-top:2rem}
.mods{list-style:none;margin:1rem 0 2rem;padding:0;border-top:2px solid var(--ink)}
.mods li{display:grid;grid-template-columns:8rem 1fr auto;gap:1.2rem;align-items:center;padding:1rem 0;border-bottom:1px solid var(--line)}
.mods h3{margin:0;font-size:1.15rem}
.mods p{margin:.1rem 0 0;color:var(--muted)}
.ver{font-weight:400;color:var(--muted);font-size:.9rem;margin-left:.3rem}
.meta{text-align:right;font-size:.9rem;color:var(--muted);font-variant-numeric:tabular-nums}
.about{white-space:pre-line}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.35rem 1.5rem;margin:0;max-width:40rem}
dt{color:var(--muted)}dd{margin:0;word-break:break-word}
.hash{font:13px/1.4 var(--mono)}
.note{color:var(--muted);font-size:.95rem}
.empty{padding:2rem 0;color:var(--muted)}
footer{margin:4rem 0 2rem;color:var(--muted);font-size:.9rem;border-top:1px solid var(--line);padding-top:1rem}
@media(max-width:640px){.mods li{grid-template-columns:5.5rem 1fr;gap:.9rem}.meta{grid-column:2;text-align:left}}
"""

SCRIPT = ("document.querySelectorAll('[data-copy]').forEach(function(b){b.addEventListener('click',function(){"
          "var t=b.textContent;if(navigator.clipboard){navigator.clipboard.writeText(b.dataset.copy).then(function(){"
          "b.textContent='Copied';setTimeout(function(){b.textContent=t},1400)},function(){})}})});"
          "var q=document.getElementById('q');if(q){q.addEventListener('input',function(){"
          "var v=q.value.toLowerCase().trim(),n=0;document.querySelectorAll('.mods li').forEach(function(li){"
          "var show=li.dataset.t.indexOf(v)>-1;li.hidden=!show;if(show)n++});"
          "document.getElementById('none').hidden=n>0})}")

FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
           "%3Crect width='32' height='32' rx='6' fill='%231E1745'/%3E"
           "%3Crect x='7' y='11' width='4' height='10' rx='2' fill='%2300A7C7'/%3E"
           "%3Crect x='14' y='6' width='4' height='20' rx='2' fill='%236A3DE8'/%3E"
           "%3Crect x='21' y='10' width='4' height='12' rx='2' fill='%23D6218F'/%3E%3C/svg%3E")

# GitHub Pages can't send headers, so the policy goes in the page. The script is allowed by its hash.
CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; "
       "script-src 'sha256-" + base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode() + "'")


def wave_svg(name, bars=48, cls="", w=480, h=80):
    """A waveform that is unique to the name: every bag gets its own picture."""
    seed = hashlib.sha256(name.encode()).digest()
    f1, f2, f3 = 1 + seed[0] % 5, 2 + seed[1] % 7, 5 + seed[2] % 9
    p1, p2, p3 = seed[3] / 40, seed[4] / 40, seed[5] / 40
    gid = "g" + seed[:4].hex()
    step, rects = w / bars, []
    bw = step * 0.62
    for i in range(bars):
        x = i / (bars - 1)
        v = abs(math.sin(f1 * x * math.pi + p1) * .55 + math.sin(f2 * x * math.pi + p2) * .3
                + math.sin(f3 * x * math.pi + p3) * .15)
        env = math.sin(math.pi * (.08 + .84 * x)) ** .6
        bh = max(h * .06, h * min(1.0, v) * env * .95)
        rects.append(f'<rect style="--i:{i}" x="{i * step:.1f}" y="{(h - bh) / 2:.1f}" '
                     f'width="{bw:.1f}" height="{bh:.1f}" rx="{bw / 2:.1f}"/>')
    return (f'<svg class="wave {cls}" viewBox="0 0 {w} {h}" aria-hidden="true">'
            f'<defs><linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{w}" y2="0">'
            '<stop offset="0" stop-color="#00A7C7"/><stop offset=".5" stop-color="#6A3DE8"/>'
            f'<stop offset="1" stop-color="#D6218F"/></linearGradient></defs>'
            f'<g fill="url(#{gid})">{"".join(rects)}</g></svg>')


def command_slab(text):
    return (f'<div class="slab"><code><span class="ps">PS\u266b \u276f</span>{E(text)}</code>'
            f'<button type="button" data-copy="{E(text, quote=True)}">Copy</button></div>')


def layout(title, body):
    repo_link = (f'<a href="https://github.com/{E(HUB_REPO)}">Hub on GitHub</a>' if HUB_REPO else "")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<title>{E(title)} - PowerSound Hub</title><link rel="icon" href="{FAVICON}">
<style>{CSS}</style></head><body><div class="wrap">
<header class="top"><a class="brand" href="{BASE}/"><span class="grad">PowerSound</span> Hub</a><nav>{repo_link}</nav></header>
<main>{body}</main>
<footer>Bags are listed automatically from public GitHub repositories tagged {TOPIC}. Nobody reviews them first.
A bag is a Python program and runs with the same access as PowerSound, so only install bags from authors you trust.</footer>
</div><script>{SCRIPT}</script></body></html>"""


def bag_rows(bags):
    items = []
    for b in bags:
        blurb = " ".join(b["description"].split())[:140]
        text = f'{b["name"]} {b["owner"]} {b["description"]}'.lower()
        items.append(
            f'<li data-t="{E(text, quote=True)}">{wave_svg(b["owner"] + "/" + b["repo"], 32, "", 192, 56)}'
            f'<div><h3><a href="{E(b["page"], quote=True)}">{E(b["name"])}</a>'
            f'<span class="ver">{E(b["version"])}</span></h3><p>{E(blurb)}</p></div>'
            f'<div class="meta">by <a href="https://github.com/{E(urllib.parse.quote(b["owner"]))}">{E(b["owner"])}</a>'
            f'<br>{b["downloads"]:,} downloads</div></li>')
    return '<ul class="mods">' + "".join(items) + "</ul>"


def human_size(n):
    if n < 1024:
        return f"{n} bytes"
    return f"{n / 1024:.1f} KB" if n < 1 << 20 else f"{n / (1 << 20):.1f} MB"


def index_page(bags):
    empty = ('<p class="empty">No bags yet. Publish the first one.</p>' if not bags else "")
    return layout("Bags", f"""{wave_svg("powersound", 72, "hero", 960, 110)}
<h1>Bags for PowerSound</h1>
<p class="lede">Instruments, drum kits and shell commands made by other PowerSound users.</p>
{command_slab("publish path/to/your.psbag")}
<p class="note">Run this in the PowerSound shell. It signs you in with GitHub, which hosts your bag.
New bags appear here within an hour.</p>
<input id="q" type="search" aria-label="Search bags" placeholder="Search by name, description or author">
{bag_rows(bags)}{empty}<p id="none" class="empty" hidden>Nothing matches your search.</p>""")


def bag_page(b):
    who = f'<a href="https://github.com/{E(urllib.parse.quote(b["owner"]))}">{E(b["owner"])}</a>'
    about = (f'<p class="about">{E(b["description"])}</p>' if b["description"]
             else '<p class="note">The author didn\u2019t write a description.</p>')
    rows = [("Author", who), ("Version", E(b["version"])), ("Updated", E(b["updated"])),
            ("Size", human_size(b["size"])), ("Downloads", f'{b["downloads"]:,}')]
    if b["scripts"]:
        rows.append(("Scripts", E(", ".join(b["scripts"]))))
    if b["sounds"]:
        rows.append(("Sounds", E(", ".join(b["sounds"]))))
    rows += [("Source", f'<a href="{E(b["source"], quote=True)}">{E(b["owner"])}/{E(b["repo"])}</a>'),
             ("SHA-256", f'<span class="hash">{b["sha256"]}</span>')]
    return layout(b["name"], f"""{wave_svg(b["owner"] + "/" + b["repo"], 64, "banner", 960, 150)}
<h1 class="name">{E(b["name"])}</h1>{about}
<h2>Install</h2>{command_slab(f"bag install {b['owner']}/{b['repo']}")}
<div class="actions"><a class="btn" href="{E(b["url"], quote=True)}">Download {E(b["name"])}.psbag</a>
<a class="btn alt" href="{E(b["source"], quote=True)}">View source on GitHub</a></div>
<h2>Details</h2><dl>{"".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)}</dl>""")


def unique_by_name(bags):
    """Two repositories can race for one name inside the same hour: the older repository keeps it."""
    kept, taken = [], set()
    for bag in sorted(bags, key=lambda x: (x["created"] or "9", x["owner"].lower())):
        key = bag["name"].lower()
        if key in taken:
            print(f"skipped {bag['owner']}/{bag['repo']}: the name {bag['name']} belongs to an older bag",
                  file=sys.stderr)
            continue
        taken.add(key)
        kept.append(bag)
    return kept


def write(path, text):
    path = os.path.join(OUT, *path.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    bags = []
    try:
        repos = find_repos()
    except (urllib.error.URLError, OSError, ValueError) as e:
        sys.exit(f"can't search GitHub: {e}")
    for repo in repos:
        try:
            bag = read_bag(repo)
        except (urllib.error.URLError, OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
            print(f"skipped {repo.get('full_name')}: {e}", file=sys.stderr)
            continue
        if bag:
            bags.append(bag)
    bags = unique_by_name(bags)
    bags.sort(key=lambda b: b["updated"], reverse=True)
    write("index.html", index_page(bags))
    for b in bags:
        write(f"bags/{b['owner']}/{b['repo']}/index.html", bag_page(b))
    write("bags.json", json.dumps([{k: b[k] for k in ("owner", "repo", "name", "version", "description",
                                                     "downloads", "updated", "url")} for b in bags], indent=1))
    write("404.html", layout("Not found", '<h1 class="name">Nothing here</h1>'
                             f'<p><a href="{BASE}/">Back to the bag list</a></p>'))
    write(".nojekyll", "")
    print(f"built {len(bags)} bag(s) into {OUT}/ (base path: '{BASE or '/'}')")


if __name__ == "__main__":
    main()
