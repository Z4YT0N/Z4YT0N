#!/usr/bin/env python3
"""Builds the animated terminal SVGs for the profile README.

Live data (public repos, stars, recent commits) comes from the GitHub API.
Run by .github/workflows/build.yml every 6 hours. Standard library only.

    GITHUB_TOKEN=... python scripts/build.py
"""
import json
import os
import random
import re
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

USER = "Z4YT0N"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")
DATA = os.path.join(OUT, "data.json")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

HIDE_REPOS = {USER, "notzaytona", "zaytontk", "mal-analysis-tool", "database", "VulnLab"}
HIDE_MSG = re.compile(r"polinrider|payload|client|security:", re.I)
LANG = {"JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Python": "#3572A5", "HTML": "#e34c26", "Rust": "#dea584"}

MONO = "ui-monospace,SFMono-Regular,'Cascadia Mono',Menlo,Consolas,'Liberation Mono',monospace"
SANS = "'Segoe UI',system-ui,-apple-system,Roboto,Arial,sans-serif"
CW, FS, LH = 8.4, 14, 22  # char width, font size, line height of the terminal text

THEMES = {
    "dark": dict(bg="#0d1117", bar="#161b22", line="#30363d", fg="#c9d1d9", dim="#8b949e", green="#7ee787",
                 blue="#79c0ff", magenta="#d2a8ff", orange="#ffa657", red="#ff7b72", rain="#3fb950", glow=0.9),
    "light": dict(bg="#ffffff", bar="#f6f8fa", line="#d0d7de", fg="#24292f", dim="#57606a", green="#1a7f37",
                  blue="#0969da", magenta="#8250df", orange="#bc4c00", red="#cf222e", rain="#1a7f37", glow=0.55),
}


# ---------------------------------------------------------------- data
def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-build"})
    if TOKEN:
        req.add_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch():
    user = api(f"/users/{USER}")
    repos = api(f"/users/{USER}/repos?per_page=100&type=owner")
    repos = [r for r in repos if not r["private"]]
    shown = [r for r in repos if r["name"] not in HIDE_REPOS and r["size"] > 0]
    shown.sort(key=lambda r: r["pushed_at"], reverse=True)
    log = []
    for r in shown[:3]:
        try:
            for c in api(f"/repos/{USER}/{r['name']}/commits?per_page=8"):
                msg = c["commit"]["message"].split("\n")[0]
                if HIDE_MSG.search(msg):
                    continue
                log.append(dict(sha=c["sha"][:7], msg=msg, date=c["commit"]["author"]["date"], repo=r["name"]))
        except Exception:
            pass
    log.sort(key=lambda c: c["date"], reverse=True)
    return dict(
        followers=user["followers"],
        public_repos=len(repos),
        stars=sum(r["stargazers_count"] for r in repos),
        repos=[dict(name=r["name"], lang=r["language"], stars=r["stargazers_count"], size=r["size"],
                    pushed=r["pushed_at"], desc=r["description"] or "", fork=r["fork"]) for r in shown[:8]],
        log=log[:6],
        built=datetime.now(timezone.utc).isoformat(),
    )


def load():
    try:
        d = fetch()
        os.makedirs(OUT, exist_ok=True)
        with open(DATA, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        return d
    except Exception as e:  # network or rate limit: keep the last good data
        print("fetch failed, using cached data:", e)
        with open(DATA, encoding="utf-8") as f:
            return json.load(f)


def ago(iso):
    s = (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()
    for n, u in ((86400 * 365, "y"), (86400 * 30, "mo"), (86400 * 7, "w"), (86400, "d"), (3600, "h"), (60, "m")):
        if s >= n:
            return f"{int(s // n)}{u} ago"
    return "just now"


def cut(t, n):
    return t if len(t) <= n else t[: n - 1] + "…"


# ---------------------------------------------------------------- terminal window
class Term:
    """A terminal window. Lines are revealed one after another, once, then freeze."""

    def __init__(self, th, title, width=860):
        self.t, self.title, self.w = th, title, width
        self.parts, self.y, self.clock = [], 74, 0.3

    def _at(self, tag, begin):
        return f'<animate attributeName="opacity" from="0" to="1" dur="0.01s" begin="{begin:.2f}s" fill="freeze"/>'

    def type(self, segs, speed=0.035, gap=0.35):
        """segs: [(text, colorkey)]. Types the whole line left to right."""
        full = "".join(s for s, _ in segs)
        dur = max(len(full) * speed, 0.2)
        cid = f"c{len(self.parts)}"
        tw = len(full) * CW + 4
        tsp = "".join(f'<tspan fill="{self.t[c]}">{escape(s)}</tspan>' for s, c in segs)
        self.parts.append(
            f'<clipPath id="{cid}"><rect x="24" y="{self.y-LH+6}" height="{LH}" width="0"><animate attributeName="width" from="0" to="{tw:.0f}" dur="{dur:.2f}s" begin="{self.clock:.2f}s" fill="freeze"/></rect></clipPath>'
            f'<text x="24" y="{self.y}" clip-path="url(#{cid})" xml:space="preserve">{tsp}</text>'
        )
        self.clock += dur + gap
        self.y += LH

    def out(self, segs, x=24, step=0.07, advance=True):
        """An output line that appears at once."""
        tsp = "".join(f'<tspan fill="{self.t[c]}">{escape(s)}</tspan>' for s, c in segs)
        self.parts.append(f'<text x="{x}" y="{self.y}" opacity="0" xml:space="preserve">{tsp}{self._at("", self.clock)}</text>')
        if advance:
            self.clock += step
            self.y += LH

    def gap(self, n=0.5):
        self.y += int(LH * n)

    def prompt(self, cmd, color="fg", **kw):
        self.type([("z4yt0n", "green"), ("@", "dim"), ("fortune", "blue"), (":~$ ", "dim"), (cmd, color)], **kw)

    def render(self):
        t, w = self.t, self.w
        h = self.y + 30
        cx = 24 + len("z4yt0n@fortune:~$ ") * CW
        cursor = (
            f'<rect x="{cx:.0f}" y="{self.y-LH+6}" width="9" height="{LH-6}" fill="{t["green"]}" opacity="0">'
            f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;0.01;0.5;0.51;1" dur="1.1s" begin="{self.clock:.2f}s" repeatCount="indefinite"/></rect>'
        )
        prompt_line = (
            f'<text x="24" y="{self.y}" opacity="0" xml:space="preserve"><tspan fill="{t["green"]}">z4yt0n</tspan><tspan fill="{t["dim"]}">@</tspan><tspan fill="{t["blue"]}">fortune</tspan><tspan fill="{t["dim"]}">:~$ </tspan>{self._at("", self.clock)}</text>'
        )
        return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(self.title)}">
<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="12" fill="{t["bg"]}" stroke="{t["line"]}" stroke-width="2"/>
<path d="M1 13a12 12 0 0 1 12-12h{w-26}a12 12 0 0 1 12 12v31H1z" fill="{t["bar"]}"/>
<line x1="1" y1="44" x2="{w-1}" y2="44" stroke="{t["line"]}"/>
<circle cx="26" cy="23" r="6" fill="#ff5f56"/><circle cx="46" cy="23" r="6" fill="#ffbd2e"/><circle cx="66" cy="23" r="6" fill="#27c93f"/>
<text x="{w/2}" y="28" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{t["dim"]}">{escape(self.title)}</text>
<g font-family="{MONO}" font-size="{FS}" fill="{t["fg"]}">
{"".join(self.parts)}
{prompt_line}{cursor}
</g></svg>'''


# ---------------------------------------------------------------- hero (matrix rain + glitch name)
def hero(th, seed=11):
    rnd = random.Random(seed)
    W, H = 860, 250
    glyphs = "01{}<>/;=#$%&*+ءابتثجحخدذرزسشصضطظعغفقكلمنهوي"
    cols = []
    for i in range(0, W, 17):
        n = rnd.randint(8, 15)
        x = i + 8
        dur = rnd.uniform(5, 11)
        begin = -rnd.uniform(0, 11)
        top = -n * 17
        tsp = "".join(
            f'<tspan x="{x}" dy="17" fill-opacity="{0.08 + 0.92 * (k / n) ** 2:.2f}">{escape(rnd.choice(glyphs))}</tspan>' for k in range(n)
        )
        cols.append(
            f'<text y="{top}" font-family="{MONO}" font-size="15" fill="{th["rain"]}">{tsp}'
            f'<animateTransform attributeName="transform" type="translate" values="0 0;0 {H - top + 20}" dur="{dur:.1f}s" begin="{begin:.1f}s" repeatCount="indefinite"/></text>'
        )
    cyan, pink = th["blue"], th["red"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Mahmoud Amr - Z4YT0N. Creative developer, founder of FortuneCode.">
<defs>
<radialGradient id="v" cx="0.5" cy="0.5" r="0.55"><stop offset="0" stop-color="{th["bg"]}" stop-opacity="0.96"/><stop offset="0.65" stop-color="{th["bg"]}" stop-opacity="0.78"/><stop offset="1" stop-color="{th["bg"]}" stop-opacity="0"/></radialGradient>
<clipPath id="r"><rect width="{W}" height="{H}" rx="12"/></clipPath>
</defs>
<g clip-path="url(#r)">
<rect width="{W}" height="{H}" fill="{th["bg"]}"/>
<g opacity="{th["glow"]}">{"".join(cols)}</g>
<rect width="{W}" height="{H}" fill="url(#v)"/>
<g font-family="{SANS}" font-weight="800" font-size="66" text-anchor="middle" letter-spacing="2">
<text x="430" y="132" fill="{cyan}" opacity="0.8"><tspan>MAHMOUD AMR</tspan><animate attributeName="x" values="430;430;425;436;430;430;432;430" keyTimes="0;0.86;0.875;0.89;0.905;0.95;0.96;1" dur="6s" repeatCount="indefinite"/></text>
<text x="430" y="132" fill="{pink}" opacity="0.8"><tspan>MAHMOUD AMR</tspan><animate attributeName="x" values="430;430;436;424;430;430;428;430" keyTimes="0;0.86;0.875;0.89;0.905;0.95;0.96;1" dur="6s" repeatCount="indefinite"/></text>
<text x="430" y="132" fill="{th["fg"]}">MAHMOUD AMR</text>
</g>
<text x="430" y="172" text-anchor="middle" font-family="{MONO}" font-size="16" fill="{th["dim"]}" letter-spacing="1"><tspan fill="{th["green"]}">$</tspan> creative developer <tspan fill="{th["magenta"]}">/</tspan> founder of FortuneCode</text>
<text x="430" y="204" text-anchor="middle" font-family="{SANS}" font-size="17" fill="{th["dim"]}" direction="rtl">أبني مواقع وبرامج وتطبيقات</text>
</g>
<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="12" fill="none" stroke="{th["line"]}" stroke-width="2"/>
</svg>'''


# ---------------------------------------------------------------- windows
LOGO = [
    " _____ ____ ",
    "|  ___/ ___|",
    "| |_ | |    ",
    "|  _|| |___ ",
    "|_|   \\____|",
    "            ",
]


def neofetch(th, d):
    t = Term(th, "z4yt0n@fortune: ~")
    t.prompt("neofetch")
    t.gap(0.3)
    info = [
        [("z4yt0n", "green"), ("@", "dim"), ("fortune", "blue")],
        [("-----------------", "dim")],
        [("Name     ", "orange"), ("Mahmoud Amr", "fg")],
        [("Role     ", "orange"), ("Full-stack / creative developer", "fg")],
        [("Agency   ", "orange"), ("FortuneCode", "magenta")],
        [("Stack    ", "orange"), ("TypeScript, React, Next.js, Node", "fg")],
        [("Data     ", "orange"), ("Postgres, SQLite, Drizzle, Supabase", "fg")],
        [("Craft    ", "orange"), ("motion, 3D, RTL / Arabic UI, ERP", "fg")],
        [("Based    ", "orange"), ("Egypt", "fg")],
        [("Speaks   ", "orange"), ("English, العربية", "fg")],
        [("Repos    ", "orange"), (f'{d["public_repos"]} public, {d["stars"]} stars, {d["followers"]} followers', "fg")],
    ]
    y0 = t.y
    for i, row in enumerate(info):
        t.y = y0 + i * LH
        t.out(row, x=24 + 15 * CW, step=0.18, advance=False)
        t.clock += 0.18
    t.y = y0
    t.clock -= 0.18 * len(info)
    for i, l in enumerate(LOGO):
        t.out([(l, "magenta" if i % 2 == 0 else "blue")], x=24 + 2 * CW, step=0.18)
    t.y = y0 + len(info) * LH
    t.clock += 0.18 * len(info) - 0.18 * len(LOGO)
    # color blocks
    sw = "".join(f'<rect x="{24 + 15 * CW + i * 26:.0f}" y="{t.y - LH + 8}" width="22" height="12" fill="{th[c]}"/>' for i, c in enumerate(["red", "orange", "green", "blue", "magenta", "dim"]))
    t.parts.append(f'<g opacity="0">{sw}{t._at("", t.clock)}</g>')
    t.y += LH
    return t.render()


def ls_projects(th, d):
    t = Term(th, "z4yt0n@fortune: ~/projects")
    t.prompt("ls -lh --sort=time ~/projects")
    t.out([(f"total {len(d['repos'])}", "dim")])
    for r in d["repos"]:
        col = LANG.get(r["lang"], th["dim"])
        size = f'{r["size"]/1024:.1f}M' if r["size"] >= 1024 else f'{r["size"]}K'
        perm = "lrwxr-xr-x" if r["fork"] else "drwxr-xr-x"
        star = f'★ {r["stars"]}'.ljust(6) if r["stars"] else "".ljust(6)
        t.parts.append(f'<circle cx="{24 + 29 * CW + 4:.0f}" cy="{t.y - 5}" r="4.5" fill="{col}" opacity="0"><animate attributeName="opacity" from="0" to="1" dur="0.01s" begin="{t.clock:.2f}s" fill="freeze"/></circle>')
        t.out([(perm + " ", "dim"), (size.rjust(6) + "  ", "dim"), (ago(r["pushed"]).ljust(9), "dim")], step=0.0, advance=False)
        t.out([(r["name"].ljust(24), "blue"), (star, "orange"), (cut(re.sub(r"[^\x20-\x7e]", "", r["desc"]).strip(), 30), "dim")], x=24 + 31 * CW, step=0.16)
    return t.render()


def git_log(th, d):
    t = Term(th, "z4yt0n@fortune: ~/work")
    t.prompt("git log --oneline --all -n 6")
    for c in d["log"]:
        t.out([(c["sha"] + " ", "orange"), (cut(c["msg"], 58).ljust(59), "fg"), (c["repo"] + " ", "magenta"), (ago(c["date"]), "dim")], step=0.2)
    return t.render()


def stack(th, d):
    t = Term(th, "z4yt0n@fortune: ~/.stack")
    t.prompt("cat ~/.stack")
    rows = [
        ("frontend", "React, Next.js, Vite, Tailwind, Ant Design, shadcn/ui"),
        ("motion/3D", "GSAP, Framer Motion, Three.js, HyperFrames, Remotion"),
        ("backend", "Node, Express, Drizzle ORM, REST, WebSockets"),
        ("data", "Postgres, Supabase, SQLite, Litestream"),
        ("devops", "Docker, VPS + Nginx, Vercel, GitHub Actions"),
        ("ship", "ERP, quotations & contracts, dashboards, mobile apps"),
        ("locale", "RTL-first, Arabic typography, ZATCA-aware"),
    ]
    for k, v in rows:
        t.out([(k.ljust(10), "orange"), ("= ", "dim"), (v, "fg")], step=0.2)
    return t.render()


def contact(th, d):
    t = Term(th, "z4yt0n@fortune: ~")
    t.prompt("./hire-me.sh --project 'something unforgettable'")
    t.out([("[ok] ", "green"), ("studio open, taking new projects", "fg")], step=0.3)
    t.out([("[->] ", "blue"), ("https://fortunecode.org", "magenta")], step=0.3)
    t.out([("[--] ", "dim"), ("خلّينا نبني حاجة الناس تتفرّج عليها", "fg")], step=0.3)
    return t.render()


def main():
    d = load()
    os.makedirs(OUT, exist_ok=True)
    jobs = dict(hero=hero, neofetch=neofetch, projects=ls_projects, log=git_log, stack=stack, contact=contact)
    for name, fn in jobs.items():
        for mode, th in THEMES.items():
            svg = fn(th) if name == "hero" else fn(th, d)
            with open(os.path.join(OUT, f"{name}-{mode}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(svg)
    print("built", len(jobs) * 2, "svgs;", d["public_repos"], "repos,", d["stars"], "stars")


if __name__ == "__main__":
    main()
