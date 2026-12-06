#!/usr/bin/env python3
"""Render every animated SVG card for the GitHub profile README.

Usage:
    python profile/render.py            # animated cards
    STATIC=1 python profile/render.py   # final frame only, no animation

Data: GitHub GraphQL API when GITHUB_TOKEN is set, otherwise profile/data.json
(a snapshot of the public profile), otherwise clearly labelled sample data.
"""
import base64, colorsys, datetime as dt, io, json, math, os, random, re, sys, urllib.request
from xml.sax.saxutils import escape as _esc

from fontTools.ttLib import TTFont
from fontTools import subset as ftsubset
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "cards")
STATIC = os.environ.get("STATIC") == "1"
USER = os.environ.get("GH_USER", "rasavsk9647-star")
TOKEN = os.environ.get("GITHUB_TOKEN", "")

# ----------------------------------------------------------------- profile facts
ME = {
    "name": "Golam Misba Uddin Sekh",
    "first": "Golam Misba",
    "last": "Uddin Sekh",
    "roles": ["Frontend Developer", "React & Next.js Developer", "React Native Developer", "Immediate Joiner"],
    "location": "Rajkot, Gujarat, India",
    "education": "Diploma in IT · Govt. of West Bengal",
    "learning": "Full-stack · AI features with Claude & Gemini",
    "experience": "~3 yrs",
    "client_projects": "50+",
    "portfolio": "https://misbaseikh.netlify.app",
    "linkedin": "https://www.linkedin.com/in/golam-misba-uddin-sekh",
    "email": "misbaseikh27@gmail.com",
}

# ----------------------------------------------------------------- palette
BG, BORDER, TEXT, MUTED = "#0F1012", "#26292E", "#F3EEE6", "#A29C94"
TANG, BUTTER, SAGE, BLUSH = "#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]
DARK = "#17181B"

def esc(s):
    return _esc(str(s), {'"': "&quot;"})

# ----------------------------------------------------------------- fonts
FONT_FILES = {
    "b500": "bricolage-grotesque-latin-500-normal.woff",
    "b700": "bricolage-grotesque-latin-700-normal.woff",
    "b800": "bricolage-grotesque-latin-800-normal.woff",
    "mono": "fragment-mono-latin-400-normal.woff",
}
FAMILY = {"b500": ("Brico", 500), "b700": ("Brico", 700), "b800": ("Brico", 800), "mono": ("FMono", 400)}
_FONTS = {}

def font(key):
    if key not in _FONTS:
        f = TTFont(os.path.join(HERE, "fonts", FONT_FILES[key]))
        _FONTS[key] = (f, f.getBestCmap(), f["hmtx"].metrics, f["head"].unitsPerEm)
    return _FONTS[key]

def text_width(s, key, size, spacing=0.0):
    f, cmap, hm, upm = font(key)
    w = 0
    for ch in s:
        g = cmap.get(ord(ch)) or cmap.get(ord("?"))
        w += hm.get(g, (upm // 2, 0))[0]
    return w * size / upm + spacing * max(len(s) - 1, 0)

def font_face(key, chars):
    """Subset the font to exactly `chars` and return an @font-face rule."""
    path = os.path.join(HERE, "fonts", FONT_FILES[key])
    opts = ftsubset.Options()
    opts.flavor = "woff"
    opts.layout_features = ["kern", "liga"]
    opts.name_IDs = []
    opts.notdef_outline = True
    f = TTFont(path)
    sub = ftsubset.Subsetter(opts)
    sub.populate(text="".join(sorted(set(chars))) or " ")
    sub.subset(f)
    buf = io.BytesIO()
    f.flavor = "woff"
    f.save(buf)
    fam, wt = FAMILY[key]
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:{fam};font-weight:{wt};src:url(data:font/woff;base64,{b64}) format('woff')}}"

# ----------------------------------------------------------------- icons
ICONS = json.load(open(os.path.join(HERE, "icons.json")))
LINKEDIN_PATH = ("M20.45 20.45h-3.56v-5.57c0-1.33-.03-3.04-1.85-3.04-1.85 0-2.14 1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05"
                 "c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28zM5.34 7.43a2.06 2.06 0 1 1 0-4.13 2.06 2.06 0 0 1 0 4.13z"
                 "M7.12 20.45H3.56V9h3.56v11.45zM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.73C24 .77 23.2 0 22.22 0z")
ICONS["icons"]["linkedin"] = {"title": "LinkedIn", "hex": "0A66C2", "path": LINKEDIN_PATH}

def icon(slug, x, y, size, fill=None, extra=""):
    ic = ICONS["icons"][slug]
    col = fill or ("#" + ic["hex"])
    s = size / 24.0
    return f'<path transform="translate({x:.1f} {y:.1f}) scale({s:.4f})" d="{ic["path"]}" fill="{col}" {extra}/>'

def brand_color(slug, on_light=True):
    """Brand colour, darkened when it would vanish on a light ball."""
    h = ICONS["icons"][slug]["hex"]
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    if on_light and l > 0.62:
        l = 0.38
    r, g, b = colorsys.hls_to_rgb(hh, l, s)
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))

# ----------------------------------------------------------------- card builder
class Card:
    def __init__(self, w, h, title=""):
        self.w, self.h, self.title = w, h, title
        self.parts, self.css, self.chars = [], [], {k: set() for k in FONT_FILES}

    def add(self, s):
        self.parts.append(s)
        return self

    def style(self, s):
        self.css.append(s)

    def text(self, x, y, s, key="b500", size=16, fill=TEXT, anchor="start", extra="", spacing=0):
        self.chars[key].update(s)
        fam, wt = FAMILY[key]
        ls = f' letter-spacing="{spacing}"' if spacing else ""
        return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-weight="{wt}" font-size="{size}" '
                f'fill="{fill}" text-anchor="{anchor}"{ls} {extra}>{esc(s)}</text>')

    def svg(self):
        faces = "".join(font_face(k, v) for k, v in self.chars.items() if v)
        reduce = "@media (prefers-reduced-motion: reduce){*{animation:none!important;transition:none!important}}"
        static = "*{animation:none!important}" if STATIC else ""
        css = faces + "".join(self.css) + reduce + static
        body = "".join(self.parts)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                f'width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{esc(self.title)}">'
                f'<title>{esc(self.title)}</title><style>{css}</style>'
                f'<rect x="0.5" y="0.5" width="{self.w - 1}" height="{self.h - 1}" rx="18" fill="{BG}" stroke="{BORDER}"/>'
                f'{body}</svg>')

    def save(self, name):
        os.makedirs(OUT, exist_ok=True)
        p = os.path.join(OUT, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(self.svg())
        return p

def smil(s):
    """SMIL animation element, dropped in STATIC mode."""
    return "" if STATIC else s

def heading(c, x, y, label, sub=None, color=TANG):
    out = c.text(x, y, "// " + label.lower(), "mono", 13, color, spacing=1)
    if sub:
        out += c.text(x, y + 30, sub, "b800", 26, TEXT)
    return out

def sample_note(c, data):
    if data["source"] == "sample":
        return c.text(c.w - 24, c.h - 16, "sample data", "mono", 11, MUTED, "end")
    return ""

# ----------------------------------------------------------------- data
def _get(url, headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-cards", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

GQL = """query($login:String!){user(login:$login){createdAt followers{totalCount}
 repositories(ownerAffiliations:OWNER,first:100,isFork:false){totalCount nodes{stargazerCount
  languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
 repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){totalCount}
 contributionsCollection{totalCommitContributions totalPullRequestContributions totalIssueContributions
  contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""

def scrape_achievements():
    html = _get(f"https://github.com/{USER}?tab=achievements").decode("utf-8", "ignore")
    names = re.findall(r'alt="Achievement: ([^"]+)"', html)
    tiers = {}
    for m in re.finditer(r'alt="Achievement: ([^"]+)".{0,1500}?achievement-tier-label[^>]*>\s*x(\d)', html, re.S):
        tiers[m.group(1)] = "x" + m.group(2)
    seen, out = set(), []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append({"name": n, "tier": tiers.get(n, "")})
    return out

def load_data():
    if TOKEN:
        try:
            body = json.dumps({"query": GQL, "variables": {"login": USER}}).encode()
            r = json.loads(_get("https://api.github.com/graphql", {"Authorization": f"bearer {TOKEN}"}, body))
            u = r["data"]["user"]
            cc = u["contributionsCollection"]
            days = [[d["date"], d["contributionCount"]] for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
            langs = {}
            for n in u["repositories"]["nodes"]:
                for e in n["languages"]["edges"]:
                    langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
            data = {"source": "live", "login": USER, "created_at": u["createdAt"],
                    "followers": u["followers"]["totalCount"], "public_repos": u["repositories"]["totalCount"],
                    "stars": sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
                    "commits": cc["totalCommitContributions"], "prs": cc["totalPullRequestContributions"],
                    "issues": cc["totalIssueContributions"], "contributed_to": u["repositoriesContributedTo"]["totalCount"],
                    "languages": langs, "calendar": days}
            try:
                data["achievements"] = scrape_achievements()
            except Exception:
                data["achievements"] = json.load(open(os.path.join(HERE, "data.json"))).get("achievements", [])
            json.dump(data, open(os.path.join(HERE, "data.json"), "w"))
            return data
        except Exception as e:
            print("GraphQL failed, falling back:", e, file=sys.stderr)
    p = os.path.join(HERE, "data.json")
    if os.path.exists(p):
        return json.load(open(p))
    # clearly labelled sample data
    rnd = random.Random(7)
    today = dt.date.today()
    days = [[(today - dt.timedelta(d)).isoformat(), max(0, int(rnd.gauss(2, 3)))] for d in range(370, -1, -1)]
    return {"source": "sample", "login": USER, "created_at": "2024-01-01T00:00:00Z", "followers": 10,
            "public_repos": 8, "stars": 12, "commits": 300, "prs": 20, "issues": 5, "contributed_to": 3,
            "languages": {"TypeScript": 60, "JavaScript": 30, "CSS": 10}, "achievements": [], "calendar": days}

def avatar_image():
    try:
        raw = _get(f"https://avatars.githubusercontent.com/{USER}?s=320")
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        p = os.path.join(HERE, "avatar_snapshot.png")
        if os.path.exists(p):
            return Image.open(p).convert("RGB")
        return Image.new("RGB", (320, 320), (60, 64, 72))

def calendar_grid(days):
    """Return the last 53 weeks as columns of 7 [date, count] (None for padding)."""
    days = sorted(days)[-371:]
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7  # Sunday first
    cells = [None] * pad + days
    cols = [cells[i:i + 7] for i in range(0, len(cells), 7)]
    cols = cols[-53:]
    if len(cols[-1]) < 7:
        cols[-1] = cols[-1] + [None] * (7 - len(cols[-1]))
    return cols

def level(n, mx):
    if n <= 0:
        return 0
    q = n / max(mx, 1)
    return 1 if q < .15 else 2 if q < .35 else 3 if q < .6 else 4 if q < .85 else 5

def streaks(days):
    days = sorted(days)
    best = cur = 0
    best_rng = cur_rng = (None, None)
    run_start = None
    for d, n in days:
        if n > 0:
            if cur == 0:
                run_start = d
            cur += 1
            if cur > best:
                best, best_rng = cur, (run_start, d)
        else:
            cur = 0
    # current streak counts back from today (or yesterday if today is empty)
    cur_len, end = 0, None
    rev = list(reversed(days))
    if rev and rev[0][1] == 0:
        rev = rev[1:]
    start = None
    for d, n in rev:
        if n > 0:
            cur_len += 1
            end = end or d
            start = d
        else:
            break
    return cur_len, (start, end), best, best_rng

def fmt_date(s):
    if not s:
        return "-"
    d = dt.date.fromisoformat(s)
    return d.strftime("%b %-d")

def fmt_num(n):
    if n is None:
        return "-"
    return f"{n/1000:.1f}k" if n >= 10000 else f"{n:,}"

# =============================================================== (1) header
def card_header(data, img):
    W, H = 1280, 460
    c = Card(W, H, f"{ME['name']} - Frontend Developer")
    cx, cy, R = 230, 230, 120
    rnd = random.Random(42)
    # --- avatar tiles sampled from the photo
    sq = img.resize((240, 240))
    t = 10
    tiles = []
    for gy in range(24):
        for gx in range(24):
            x, y = cx - R + gx * t, cy - R + gy * t
            if math.hypot(x + t / 2 - cx, y + t / 2 - cy) > R - 1:
                continue
            r, g, b = sq.getpixel((gx * 10 + 5, gy * 10 + 5))
            ang = rnd.uniform(0, 2 * math.pi)
            dist = rnd.uniform(140, 320)
            dx, dy = math.cos(ang) * dist, math.sin(ang) * dist
            rot = rnd.uniform(-180, 180)
            delay = rnd.uniform(0, 1.2)
            tiles.append(f'<rect class="tl" x="{x}" y="{y}" width="{t - 0.6}" height="{t - 0.6}" rx="1.5" fill="#{r:02x}{g:02x}{b:02x}" '
                         f'style="--dx:{dx:.0f}px;--dy:{dy:.0f}px;--r:{rot:.0f}deg;animation-delay:{delay:.2f}s"/>')
    buf = io.BytesIO()
    img.resize((240, 240)).save(buf, "JPEG", quality=78)
    photo = base64.b64encode(buf.getvalue()).decode()
    c.style(".tl{transform-box:fill-box;transform-origin:center;animation:tl 14s cubic-bezier(.2,.8,.2,1) infinite}"
            "@keyframes tl{0%{transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0}"
            "14%,84%{transform:none;opacity:1}100%{transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0}}"
            ".ph{animation:ph 14s ease-in-out infinite}"
            "@keyframes ph{0%,30%{opacity:0}40%,70%{opacity:1}78%,100%{opacity:0}}"
            ".scan{animation:scan 14s linear infinite}"
            "@keyframes scan{0%,44%{transform:translateY(-260px);opacity:0}46%{opacity:.9}60%{transform:translateY(260px);opacity:.9}61%,100%{opacity:0;transform:translateY(260px)}}"
            ".spin{transform-origin:230px 230px;animation:spin 9s linear infinite}"
            "@keyframes spin{to{transform:rotate(360deg)}}"
            ".orb{transform-origin:230px 230px;animation:spin 48s linear infinite}"
            ".orbi{transform-box:fill-box;transform-origin:center;animation:spin 48s linear infinite reverse}"
            ".bar{transform-box:fill-box;transform-origin:center bottom}")
    defs = (f'<defs><clipPath id="av"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>'
            f'<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{TANG}"/>'
            f'<stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>'
            f'<linearGradient id="sweep" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            f'<stop offset=".5" stop-color="#FFF6E8" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>')
    c.add(defs)
    # --- weekly contribution halo (52 bars)
    days = sorted(data["calendar"])[-364:]
    weeks = [sum(n for _, n in days[i:i + 7]) for i in range(0, 364, 7)]
    mx = max(weeks) or 1
    halo = []
    for i, v in enumerate(weeks):
        a = -math.pi / 2 + i * 2 * math.pi / 52
        ln = 6 + 30 * (v / mx) ** .7 if v else 4
        col = HEAT[level(v, mx)] if v else "#2A2D33"
        x1, y1 = cx + math.cos(a) * 150, cy + math.sin(a) * 150
        x2, y2 = cx + math.cos(a) * (150 + ln), cy + math.sin(a) * (150 + ln)
        halo.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" stroke-width="5" stroke-linecap="round"/>')
    c.add("".join(halo))
    # --- orbit with 8 tech logos
    c.add(f'<circle cx="{cx}" cy="{cy}" r="200" fill="none" stroke="{BORDER}" stroke-width="1.5" stroke-dasharray="4 7"/>')
    orbit = []
    orbit_slugs = ["react", "claude", "nextdotjs", "googlegemini", "typescript", "githubcopilot",
                   "reactnative", "cursor", "tailwindcss", "redux", "ionic", "firebase"]
    for i, slug in enumerate(orbit_slugs):
        a = i * 2 * math.pi / len(orbit_slugs) - math.pi / 2
        ox, oy = cx + math.cos(a) * 200, cy + math.sin(a) * 200
        col = "#" + ICONS["icons"][slug]["hex"]
        if slug in ("nextdotjs", "githubcopilot", "cursor"):
            col = TEXT
        orbit.append(f'<g class="orbi"><circle cx="{ox:.1f}" cy="{oy:.1f}" r="19" fill="{DARK}" stroke="{BORDER}"/>'
                     f'{icon(slug, ox - 10, oy - 10, 20, col)}</g>')
    c.add(f'<g class="orb">{"".join(orbit)}</g>')
    # --- gradient ring + avatar
    c.add(f'<circle class="spin" cx="{cx}" cy="{cy}" r="134" fill="none" stroke="url(#ring)" stroke-width="5" stroke-dasharray="560 280" stroke-linecap="round"/>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{R + 4}" fill="{DARK}"/>')
    c.add(f'<g clip-path="url(#av)">{"".join(tiles)}'
          f'<image class="ph" href="data:image/jpeg;base64,{photo}" x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}"/>'
          f'<rect class="scan" x="{cx - R}" y="{cy - 40}" width="{2 * R}" height="80" fill="url(#sweep)"/></g>')
    # status bubble
    c.add(f'<g><rect x="{cx + 52}" y="{cy + 92}" width="132" height="32" rx="16" fill="{DARK}" stroke="{BORDER}"/>'
          f'<circle cx="{cx + 70}" cy="{cy + 108}" r="5" fill="{SAGE}">{smil("<animate attributeName=\"opacity\" values=\"1;.3;1\" dur=\"2s\" repeatCount=\"indefinite\"/>")}</circle>'
          + c.text(cx + 82, cy + 113, "Open to work", "b700", 14, TEXT) + "</g>")
    # --- right column
    X = 480
    c.add(c.text(X, 80, "~/github $ ", "mono", 17, SAGE) + c.text(X + text_width("~/github $ ", "mono", 17), 80, "whoami", "mono", 17, TEXT))
    size = 70
    if text_width(ME["name"], "b800", size) <= W - X - 40:
        c.add(c.text(X, 160, ME["name"], "b800", size, TEXT))
        yb = 210
    else:
        size = 64
        c.add(c.text(X, 148, ME["first"], "b800", size, TEXT))
        c.add(c.text(X, 212, ME["last"], "b800", size, TANG))
        yb = 262
    # typewriter cycling 4 roles
    roles = ME["roles"]
    rs = 22
    widths = [text_width(r, "mono", rs) for r in roles]
    seg = 100 / len(roles)
    cov, kf_texts = [], []
    frames = ["0%{transform:translateX(0)}"]
    for i, (r, w) in enumerate(zip(roles, widths)):
        s = i * seg
        n = len(r)
        frames.append(f"{s:.2f}%{{transform:translateX(0);animation-timing-function:steps({n},end)}}"
                      f"{s + seg * .34:.2f}%{{transform:translateX({w:.1f}px)}}"
                      f"{s + seg * .80:.2f}%{{transform:translateX({w:.1f}px);animation-timing-function:steps({n},end)}}"
                      f"{s + seg * .97:.2f}%{{transform:translateX(0)}}")
        c.style(f".r{i}{{opacity:0;animation:r{i} 16s linear infinite}}@keyframes r{i}{{0%,{s:.2f}%{{opacity:0}}"
                f"{s + .01:.2f}%,{s + seg - .01:.2f}%{{opacity:1}}{s + seg:.2f}%,100%{{opacity:0}}}}")
        kf_texts.append(c.text(X, yb, r, "mono", rs, TANG, extra=f'class="r{i}"'))
    c.style("@keyframes tw{" + "".join(frames) + "}.tw{animation:tw 16s linear infinite}"
            ".cur{animation:tw 16s linear infinite,blink 1s steps(2) infinite}@keyframes blink{50%{opacity:0}}")
    if STATIC:
        c.add(c.text(X, yb, roles[0], "mono", rs, TANG))
        c.add(f'<rect x="{X + widths[0] + 4:.1f}" y="{yb - 18}" width="12" height="22" fill="{TANG}"/>')
    else:
        c.add("".join(kf_texts))
        c.add(f'<g class="tw"><rect x="{X}" y="{yb - 22}" width="560" height="30" fill="{BG}"/></g>')
        c.add(f'<rect class="cur" x="{X + 3}" y="{yb - 18}" width="12" height="22" fill="{TANG}"/>')
    # info lines with small drawn icons
    def pin(x, y):
        return f'<path d="M{x} {y-8}a6 6 0 0 1 6 6c0 4.5-6 10-6 10s-6-5.5-6-10a6 6 0 0 1 6-6z" fill="none" stroke="{BLUSH}" stroke-width="1.8"/><circle cx="{x}" cy="{y-2}" r="2" fill="{BLUSH}"/>'
    def cap(x, y):
        return f'<path d="M{x-8} {y-3}l8-4 8 4-8 4z" fill="none" stroke="{BUTTER}" stroke-width="1.8" stroke-linejoin="round"/><path d="M{x-4} {y-1}v4c2 2 6 2 8 0v-4" fill="none" stroke="{BUTTER}" stroke-width="1.8"/>'
    def spark(x, y):
        return f'<path d="M{x} {y-9}l2 6 6 2-6 2-2 6-2-6-6-2 6-2z" fill="none" stroke="{SAGE}" stroke-width="1.6" stroke-linejoin="round"/>'
    for k, (fn, s) in enumerate([(pin, ME["location"]), (cap, ME["education"]), (spark, "Learning: " + ME["learning"])]):
        y = yb + 42 + k * 28
        c.add(fn(X + 7, y - 4) + c.text(X + 26, y, s, "b500", 16, MUTED))
    # stats row
    total = sum(n for _, n in data["calendar"][-366:])
    stats = [(fmt_num(total), "contributions / yr"), (ME["client_projects"], "live client projects"),
             (ME["experience"], "experience"), (str(data.get("public_repos", "-")), "public repos")]
    sy = yb + 150
    for i, (v, l) in enumerate(stats):
        x = X + i * 186
        c.add(f'<rect x="{x}" y="{sy - 34}" width="172" height="58" rx="12" fill="{DARK}" stroke="{BORDER}"/>')
        c.add(c.text(x + 14, sy - 4, v, "b800", 24, [TANG, BUTTER, SAGE, BLUSH][i]) + c.text(x + 14, sy + 15, l, "mono", 11, MUTED))
    c.add(sample_note(c, data))
    return c

# =============================================================== (2) about chat
def card_about(img):
    qa = [("Hey! Who's this?", "Misba — a frontend developer from Rajkot, nearly 3 years in."),
          ("What do you build?", "SaaS dashboards, admin panels, e-commerce and mobile apps."),
          ("Favourite stack?", "React, Next.js, React Native and TypeScript, styled with Tailwind."),
          ("Can you join soon?", "Yes — immediately. Rajkot, remote or relocation all work.")]
    W, H = 1280, 640
    c = Card(W, H, "About me")
    buf = io.BytesIO()
    img.resize((72, 72)).save(buf, "JPEG", quality=80)
    mini = base64.b64encode(buf.getvalue()).decode()
    c.add(f'<defs><clipPath id="mini"><circle cx="58" cy="50" r="20"/></clipPath></defs>')
    c.add(f'<rect x="1" y="1" width="{W - 2}" height="98" rx="17" fill="{DARK}"/><rect x="1" y="80" width="{W - 2}" height="20" fill="{DARK}"/>')
    c.add(f'<line x1="0" y1="100" x2="{W}" y2="100" stroke="{BORDER}"/>')
    c.add(f'<image href="data:image/jpeg;base64,{mini}" x="38" y="30" width="40" height="40" clip-path="url(#mini)"/>')
    c.add(f'<circle cx="73" cy="65" r="6" fill="{SAGE}" stroke="{DARK}" stroke-width="2"/>')
    c.add(c.text(92, 47, "Misba", "b700", 19, TEXT) + c.text(92, 68, "online · usually replies in a commit", "mono", 12, SAGE))
    c.add(c.text(W - 40, 55, "about.chat", "mono", 13, MUTED, "end"))
    loop = 22.0
    bubbles = [b for pair in qa for b in pair]
    y = 130
    c.style(".dot{animation:dot 1s ease-in-out infinite}@keyframes dot{0%,60%,100%{transform:translateY(0)}30%{transform:translateY(-5px)}}")
    for i, s in enumerate(bubbles):
        q = i % 2 == 0
        tw = text_width(s, "b500", 17)
        bw, bh = tw + 40, 46
        x = 40 if q else W - 40 - bw
        t0 = i * 2.1
        p_type, p_show = t0 / loop * 100, (t0 + .9) / loop * 100
        p_end1, p_end2 = 19.6 / loop * 100, 21.2 / loop * 100
        fill, tc = ("#26292E", TEXT) if q else (TANG, DARK)
        c.style(f".b{i}{{transform-box:fill-box;transform-origin:{'left' if q else 'right'} bottom;animation:b{i} {loop}s ease-out infinite}}"
                f"@keyframes b{i}{{0%,{p_show:.2f}%{{opacity:0;transform:scale(.6) translateY(10px)}}"
                f"{p_show + 2:.2f}%,{p_end1:.2f}%{{opacity:1;transform:none}}{p_end2:.2f}%,100%{{opacity:0;transform:none}}}}"
                f".ty{i}{{opacity:0;animation:ty{i} {loop}s linear infinite}}@keyframes ty{i}{{0%,{p_type:.2f}%{{opacity:0}}"
                f"{p_type + .2:.2f}%,{p_show - .2:.2f}%{{opacity:1}}{p_show:.2f}%,100%{{opacity:0}}}}")
        tx = x if q else W - 40 - 74
        dots = "".join(f'<circle class="dot" cx="{tx + 22 + k * 15}" cy="{y + bh / 2}" r="4.5" fill="{MUTED if q else DARK}" style="animation-delay:{k * .15}s"/>' for k in range(3))
        if not STATIC:
            c.add(f'<g class="ty{i}"><rect x="{tx}" y="{y}" width="74" height="{bh}" rx="20" fill="{fill}"/>{dots}</g>')
        tail = (f'M{x + 6} {y + bh - 4} l-10 8 l18 -2z' if q else f'M{x + bw - 6} {y + bh - 4} l10 8 l-18 -2z')
        c.add(f'<g class="b{i}"><rect x="{x}" y="{y}" width="{bw:.1f}" height="{bh}" rx="20" fill="{fill}"/>'
              f'<path d="{tail}" fill="{fill}"/>' + c.text(x + 20, y + 29, s, "b500", 17, tc) + "</g>")
        y += bh + 15
    return c

# =============================================================== (3) stack rings
def card_stack():
    W, H = 1280, 560
    c = Card(W, H, "Tech stack")
    c.add(heading(c, 40, 50, "tech stack", "Tools I ship with"))
    rings = ICONS["rings"]
    names = list(rings.keys())
    cx, cy = 430, 300
    radii = [(100, 40), (165, 64), (226, 86)]
    cols = [TANG, BUTTER, SAGE]
    c.style(".rg{transform-origin:430px 300px}"
            ".rg0{animation:spin 40s linear infinite}.rg1{animation:spin 60s linear infinite reverse}.rg2{animation:spin 80s linear infinite}"
            "@keyframes spin{to{transform:rotate(360deg)}}"
            ".ib{transform-box:fill-box;transform-origin:center}"
            ".ib0{animation:spin 40s linear infinite reverse}.ib1{animation:spin 60s linear infinite}.ib2{animation:spin 80s linear infinite reverse}")
    for k, name in enumerate(names):
        rx, ry = radii[k]
        c.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx * 1.0}" ry="{rx * 1.0}" fill="none" stroke="{BORDER}" stroke-dasharray="3 6"/>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="46" fill="{DARK}" stroke="{TANG}" stroke-width="2"/>')
    c.add(icon("react", cx - 20, cy - 20, 40, "#61DAFB"))
    for k, name in enumerate(names):
        r = radii[k][0]
        slugs = rings[name]
        g = []
        for i, s in enumerate(slugs):
            a = i * 2 * math.pi / len(slugs) - math.pi / 2
            x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
            sz = 22 if k else 20
            col = "#" + ICONS["icons"][s]["hex"]
            if s in ("nextdotjs", "github", "vite", "threedotjs", "socketdotio", "framer", "xcode", "npm", "astro", "claude"):
                col = {"nextdotjs": TEXT, "github": TEXT, "threedotjs": TEXT, "socketdotio": TEXT, "framer": TEXT, "astro": TEXT}.get(s, col)
            lum = sum(int(col[j:j + 2], 16) for j in (1, 3, 5)) / 3
            if lum < 60:
                col = TEXT
            g.append(f'<g class="ib ib{k}"><circle cx="{x:.1f}" cy="{y:.1f}" r="{sz * .95:.1f}" fill="{DARK}" stroke="{BORDER}"/>'
                     f'{icon(s, x - sz / 2, y - sz / 2, sz, col)}</g>')
        c.add(f'<g class="rg rg{k}">{"".join(g)}</g>')
    # legend on the right
    X = 740
    for k, name in enumerate(names):
        y = 150 + k * 125
        c.add(f'<rect x="{X}" y="{y - 26}" width="12" height="12" rx="3" fill="{cols[k]}"/>')
        c.add(c.text(X + 22, y - 15, name, "b700", 19, TEXT))
        titles = [ICONS["icons"][s]["title"] if s != "reactnative" else "React Native" for s in rings[name]]
        line, lines = "", []
        for t in titles:
            cand = (line + " · " + t) if line else t
            if text_width(cand, "mono", 13) > 470:
                lines.append(line)
                line = t
            else:
                line = cand
        lines.append(line)
        for j, l in enumerate(lines):
            c.add(c.text(X + 22, y + 12 + j * 21, l, "mono", 13, MUTED))
    return c

# =============================================================== (4a) stats
def card_stats(data):
    W, H = 627, 400
    c = Card(W, H, "GitHub stats")
    c.add(heading(c, 32, 46, "github stats"))
    total = sum(n for _, n in data["calendar"][-366:])
    active = sum(1 for _, n in data["calendar"][-366:] if n > 0)
    rows = [("Contributions (1y)", total, TANG), ("Active days (1y)", active, BUTTER),
            ("Public repos", data.get("public_repos") or 0, SAGE),
            ("Busiest day", max(n for _, n in data["calendar"][-366:]), BLUSH)]
    rows = [(l, v if v is not None else None, col) for l, v, col in rows]
    mx = max([v for _, v, _ in rows if v] + [1])
    base_y = 330
    c.style(".gb{transform-box:fill-box;transform-origin:center bottom;animation:gb 1.4s cubic-bezier(.2,.8,.2,1) both}"
            "@keyframes gb{from{transform:scaleY(0)}}")
    for i, (l, v, col) in enumerate(rows):
        x = 40 + i * 100
        h = 20 + 190 * ((v or 0) / mx) ** .6 if v else 14
        top = base_y - h
        # isometric prism: front, side, top
        c.add(f'<g class="gb" style="animation-delay:{i * .15}s">'
              f'<path d="M{x} {base_y} v{-h} h44 v{h}z" fill="{col}"/>'
              f'<path d="M{x + 44} {base_y} v{-h} l16 -10 v{h}z" fill="{col}" opacity=".55"/>'
              f'<path d="M{x} {top} l16 -10 h44 l-16 10z" fill="#FFF6E8" opacity=".45"/></g>')
        c.add(c.text(x + 30, top - 20, fmt_num(v) if v is not None else "-", "b800", 20, TEXT, "middle"))
        for j, part in enumerate(l.split(" (")):
            c.add(c.text(x + 30, base_y + 22 + j * 16, part if j == 0 else "(" + part, "mono", 11, MUTED, "middle"))
    # rank coin based on a simple activity score
    score = min(100, total / 4 + active / 4)
    grade = "A+" if score >= 90 else "A" if score >= 70 else "B+" if score >= 50 else "B" if score >= 30 else "C"
    ccx, ccy = 530, 190
    c.style(".coin{transform-box:fill-box;transform-origin:center;animation:coin 6s ease-in-out infinite}"
            "@keyframes coin{0%,100%{transform:scaleX(1)}45%{transform:scaleX(1)}50%{transform:scaleX(.08)}55%{transform:scaleX(1)}}")
    circ = 2 * math.pi * 56
    c.add(f'<circle cx="{ccx}" cy="{ccy}" r="56" fill="none" stroke="{BORDER}" stroke-width="8"/>')
    c.add(f'<circle cx="{ccx}" cy="{ccy}" r="56" fill="none" stroke="{TANG}" stroke-width="8" stroke-linecap="round" '
          f'stroke-dasharray="{circ * score / 100:.1f} {circ:.1f}" transform="rotate(-90 {ccx} {ccy})"/>')
    c.add(f'<g class="coin"><circle cx="{ccx}" cy="{ccy}" r="42" fill="{BUTTER}"/><circle cx="{ccx}" cy="{ccy}" r="35" fill="none" stroke="{DARK}" stroke-opacity=".25" stroke-width="2"/>'
          + c.text(ccx, ccy + 11, grade, "b800", 30, DARK, "middle") + "</g>")
    c.add(c.text(ccx, ccy + 86, "activity rank", "mono", 12, MUTED, "middle"))
    c.add(sample_note(c, data))
    return c

# =============================================================== (4b) languages donut
LANG_COLORS = {"JavaScript": BUTTER, "TypeScript": TANG, "CSS": BLUSH, "HTML": SAGE, "SCSS": BLUSH, "Python": SAGE}

def card_languages(data):
    W, H = 627, 400
    c = Card(W, H, "Languages")
    c.add(heading(c, 32, 46, "languages"))
    langs = sorted(data["languages"].items(), key=lambda kv: -kv[1])[:6]
    tot = sum(v for _, v in langs) or 1
    cx, cy, R, r = 190, 215, 120, 70
    palette = [TANG, BUTTER, SAGE, BLUSH, "#C9B79C", "#6E747C"]
    a0 = -math.pi / 2
    c.style(".sl{animation:sl 1.2s ease-out both}@keyframes sl{from{opacity:0;transform:translateY(-14px)}}")
    depth = 18
    segs = []
    for i, (name, v) in enumerate(langs):
        col = LANG_COLORS.get(name, palette[i % len(palette)])
        frac = v / tot
        a1 = a0 + frac * 2 * math.pi
        large = 1 if frac > .5 else 0
        def P(a, rad, dy=0):
            return cx + math.cos(a) * rad, cy + math.sin(a) * rad * .62 + dy
        if frac >= .999:
            a1 = a0 + 2 * math.pi - 1e-3
        x0, y0 = P(a0, R); x1, y1 = P(a1, R); x2, y2 = P(a1, r); x3, y3 = P(a0, r)
        top = (f'M{x0:.1f} {y0:.1f} A{R} {R * .62:.1f} 0 {large} 1 {x1:.1f} {y1:.1f} L{x2:.1f} {y2:.1f} '
               f'A{r} {r * .62:.1f} 0 {large} 0 {x3:.1f} {y3:.1f}z')
        side = (f'M{x0:.1f} {y0:.1f} A{R} {R * .62:.1f} 0 {large} 1 {x1:.1f} {y1:.1f} v{depth} '
                f'A{R} {R * .62:.1f} 0 {large} 0 {x0:.1f} {y0 + depth:.1f}z')
        segs.append((side, top, col, i))
        a0 = a1
    for side, top, col, i in segs:
        c.add(f'<path class="sl" style="animation-delay:{i * .12}s" d="{side}" fill="{col}" opacity=".5"/>')
    for side, top, col, i in segs:
        c.add(f'<path class="sl" style="animation-delay:{i * .12}s" d="{top}" fill="{col}" stroke="{BG}" stroke-width="1.5"/>')
    c.add(c.text(cx, cy + 4, f"{len(langs)}", "b800", 26, TEXT, "middle") + c.text(cx, cy + 22, "languages", "mono", 11, MUTED, "middle"))
    for i, (name, v) in enumerate(langs):
        col = LANG_COLORS.get(name, palette[i % len(palette)])
        y = 120 + i * 44
        c.add(f'<rect x="370" y="{y - 13}" width="14" height="14" rx="4" fill="{col}"/>')
        c.add(c.text(394, y, name, "b700", 17, TEXT) + c.text(590, y, f"{v / tot * 100:.1f}%", "mono", 15, MUTED, "end"))
        c.add(f'<rect x="394" y="{y + 9}" width="196" height="5" rx="2.5" fill="{BORDER}"/>'
              f'<rect x="394" y="{y + 9}" width="{max(4, 196 * v / tot):.1f}" height="5" rx="2.5" fill="{col}"/>')
    c.add(c.text(32, H - 18, "by bytes across public repos · client work lives in private repos", "mono", 11, MUTED))
    return c

# =============================================================== (5) streak
def card_streak(data):
    W, H = 1280, 250
    c = Card(W, H, "Contribution streak")
    cur, (cs, ce), best, (bs, be) = streaks(data["calendar"])
    total = sum(n for _, n in data["calendar"][-366:])
    cols = [(fmt_num(total), "Total contributions", "last 12 months", TANG),
            (str(cur), "Current streak", f"{fmt_date(cs)} — {fmt_date(ce)}" if cur else "start one today", BUTTER),
            (str(best), "Longest streak", f"{fmt_date(bs)} — {fmt_date(be)}" if best else "-", SAGE)]
    c.style(".fl{transform-box:fill-box;transform-origin:center bottom;animation:fl 1.6s ease-in-out infinite alternate}"
            "@keyframes fl{to{transform:scale(1.08,.92)}}")
    for i, (v, l, sub, col) in enumerate(cols):
        x = 213 + i * 427
        if i:
            c.add(f'<line x1="{x - 213}" y1="50" x2="{x - 213}" y2="200" stroke="{BORDER}"/>')
        if i == 1:
            c.add(f'<circle cx="{x}" cy="105" r="52" fill="none" stroke="{BUTTER}" stroke-width="5"/>')
            c.add(f'<path class="fl" d="M{x} 36c8 10 14 16 14 24a14 14 0 0 1-28 0c0-8 6-14 14-24z" fill="{TANG}" stroke="{BG}" stroke-width="4"/>')
            c.add(c.text(x, 120, v, "b800", 40, TEXT, "middle"))
            c.add(c.text(x, 190, l, "b700", 18, col, "middle") + c.text(x, 214, sub, "mono", 12, MUTED, "middle"))
        else:
            c.add(c.text(x, 122, v, "b800", 46, TEXT, "middle"))
            c.add(c.text(x, 172, l, "b700", 18, col, "middle") + c.text(x, 196, sub, "mono", 12, MUTED, "middle"))
    c.add(sample_note(c, data))
    return c

# =============================================================== (6) contribution tetris
def card_tetris(data):
    W, H = 1280, 330
    c = Card(W, H, "Contribution calendar")
    cols = calendar_grid(data["calendar"])
    mx = max([d[1] for col in cols for d in col if d] + [1])
    total = sum(d[1] for col in cols for d in col if d)
    c.add(heading(c, 40, 48, "contribution graph") + c.text(W - 40, 48, f"{total} contributions in the last year", "mono", 13, MUTED, "end"))
    s, gap = 18, 4
    x0 = (W - len(cols) * (s + gap)) / 2
    y0 = 110
    loop = 12.0
    c.style(f".cb{{animation:cb {loop}s cubic-bezier(.5,0,.75,0) infinite;transform-box:fill-box}}"
            f"@keyframes cb{{0%{{transform:translateY(-260px);opacity:0}}"
            "6%{opacity:1}100%{transform:none;opacity:1}}"
            ".crane{animation:crane 12s ease-in-out infinite}"
            "@keyframes crane{0%{transform:translateX(0)}50%{transform:translateX(1100px)}100%{transform:translateX(0)}}")
    rnd = random.Random(3)
    months, last_m = [], None
    for i, col in enumerate(cols):
        for j, d in enumerate(col):
            if not d:
                continue
            x, y = x0 + i * (s + gap), y0 + j * (s + gap)
            lv = level(d[1], mx)
            fill = HEAT[lv]
            if lv and not STATIC:
                dur = (i / len(cols)) * 6 + rnd.uniform(0, .6)
                pct = dur / loop * 100
                c.style(f".c{i}_{j}{{animation:cd{i}_{j} {loop}s cubic-bezier(.55,0,.8,.3) infinite;transform-box:fill-box}}"
                        f"@keyframes cd{i}_{j}{{0%,{max(pct - 6, 0):.1f}%{{transform:translateY(-{y + 20:.0f}px);opacity:0}}"
                        f"{max(pct - 5.9, 0):.1f}%{{opacity:1}}{pct:.1f}%,92%{{transform:none;opacity:1}}100%{{transform:none;opacity:0}}}}")
                cls = f' class="c{i}_{j}"'
            else:
                cls = ""
            c.add(f'<rect{cls} x="{x:.1f}" y="{y:.1f}" width="{s}" height="{s}" rx="4" fill="{fill}"/>')
            m = d[0][:7]
            if j == 0 and m != last_m:
                months.append((x, dt.date.fromisoformat(d[0]).strftime("%b")))
                last_m = m
    for x, m in months[1:] if len(months) > 12 else months:
        c.add(c.text(x, y0 - 14, m, "mono", 12, MUTED))
    # crane track
    if not STATIC:
        c.add(f'<line x1="60" y1="76" x2="{W - 60}" y2="76" stroke="{BORDER}" stroke-width="2"/>')
        c.add(f'<g class="crane"><rect x="60" y="70" width="40" height="12" rx="3" fill="{BUTTER}"/>'
              f'<line x1="80" y1="82" x2="80" y2="96" stroke="{BUTTER}" stroke-width="2"/>'
              f'<path d="M72 96h16l-3 6h-10z" fill="{BUTTER}"/></g>')
    # legend
    lx = W - 40 - 6 * 22 - 90
    c.add(c.text(lx - 8, H - 24, "Less", "mono", 12, MUTED, "end"))
    for k, h in enumerate(HEAT):
        c.add(f'<rect x="{lx + k * 22}" y="{H - 36}" width="16" height="16" rx="4" fill="{h}"/>')
    c.add(c.text(lx + 6 * 22 + 4, H - 24, "More", "mono", 12, MUTED))
    c.add(sample_note(c, data))
    return c

# =============================================================== (7) 60-day ribbon
def card_ribbon(data):
    W, H = 1280, 260
    c = Card(W, H, "Last 60 days")
    days = sorted(data["calendar"])[-60:]
    mx = max([n for _, n in days] + [1])
    c.add(heading(c, 40, 48, "last 60 days") + c.text(W - 40, 48, f"{sum(n for _, n in days)} contributions · peak {mx} in a day", "mono", 13, MUTED, "end"))
    x0, x1, base, top = 50, W - 50, 210, 80
    step = (x1 - x0) / (len(days) - 1)
    pts = [(x0 + i * step, base - (n / mx) * (base - top)) for i, (_, n) in enumerate(days)]
    # smooth path (catmull-rom -> bezier)
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[i]; p1 = pts[i]; p2 = pts[i + 1]; p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}"
    area = d + f" L{x1} {base} L{x0} {base}z"
    c.add(f'<defs><linearGradient id="rib" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{TANG}" stop-opacity=".45"/>'
          f'<stop offset="1" stop-color="{TANG}" stop-opacity="0"/></linearGradient>'
          f'<linearGradient id="ribl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{SAGE}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{TANG}"/></linearGradient></defs>')
    for k in range(4):
        y = top + k * (base - top) / 3
        c.add(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="{BORDER}" stroke-dasharray="2 6"/>')
    c.style(".rl{stroke-dasharray:3000;animation:rl 3s ease-out both}@keyframes rl{from{stroke-dashoffset:3000}}"
            ".ra{animation:ra 3s ease-out both}@keyframes ra{0%,40%{opacity:0}100%{opacity:1}}")
    c.add(f'<path class="ra" d="{area}" fill="url(#rib)"/>')
    c.add(f'<path class="rl" d="{d}" fill="none" stroke="url(#ribl)" stroke-width="3.5" stroke-linecap="round"/>')
    pk = max(range(len(days)), key=lambda i: days[i][1])
    px, py = pts[pk]
    c.add(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{TANG}" stroke="{BG}" stroke-width="3"/>')
    c.add(c.text(px, py - 14, f"{days[pk][1]} on {fmt_date(days[pk][0])}", "mono", 12, TEXT, "middle"))
    for i in (0, 15, 30, 45, 59):
        c.add(c.text(pts[i][0], base + 26, fmt_date(days[i][0]), "mono", 11, MUTED, "middle"))
    c.add(sample_note(c, data))
    return c

# =============================================================== (8) trophies
def card_trophies(data):
    total = sum(n for _, n in data["calendar"][-366:])
    active = sum(1 for _, n in data["calendar"][-366:] if n > 0)
    _, _, best, _ = streaks(data["calendar"])
    created = dt.date.fromisoformat(data["created_at"][:10])
    years = (dt.date.today() - created).days / 365
    items = [("Contributor", total, [50, 150, 300, 600]), ("Active Days", active, [30, 90, 180, 270]),
             ("Streak", best, [7, 14, 30, 60]), ("Repositories", data.get("public_repos") or 0, [3, 10, 20, 40]),
             ("Followers", data.get("followers") or 0, [10, 50, 100, 500]), ("Stars", data.get("stars") or 0, [5, 25, 100, 500])]
    W, H = 1280, 300
    c = Card(W, H, "Trophies")
    c.add(heading(c, 40, 48, "trophies") + c.text(W - 40, 48, f"on GitHub for {years:.1f} yrs", "mono", 13, MUTED, "end"))
    tiers = ["C", "B", "A", "S"]
    tcol = ["#B07A4A", "#C9CED6", BUTTER, TANG]
    c.style(".tr{transform-box:fill-box;transform-origin:center;animation:tr 4s ease-in-out infinite}"
            "@keyframes tr{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}")
    for i, (name, v, th) in enumerate(items):
        t = sum(1 for x in th if v >= x)
        x = 40 + i * 203
        locked = t == 0
        col = MUTED if locked else tcol[t - 1]
        c.add(f'<rect x="{x}" y="76" width="187" height="196" rx="14" fill="{DARK}" stroke="{col if not locked else BORDER}"/>')
        cx = x + 93
        cup = (f'<path d="M{cx - 26} 104h52v20a26 26 0 0 1-52 0z" fill="{col}" opacity="{.35 if locked else 1}"/>'
               f'<path d="M{cx - 26} 110h-10a10 10 0 0 0 12 16M{cx + 26} 110h10a10 10 0 0 1-12 16" fill="none" stroke="{col}" stroke-width="4" opacity="{.35 if locked else 1}"/>'
               f'<rect x="{cx - 5}" y="148" width="10" height="12" fill="{col}" opacity="{.35 if locked else 1}"/>'
               f'<rect x="{cx - 20}" y="160" width="40" height="8" rx="3" fill="{col}" opacity="{.35 if locked else 1}"/>')
        if locked:
            cup += (f'<rect x="{cx - 9}" y="118" width="18" height="14" rx="3" fill="{BG}"/>'
                    f'<path d="M{cx - 5} 118v-4a5 5 0 0 1 10 0v4" fill="none" stroke="{BG}" stroke-width="3"/>')
            c.add(cup)
        else:
            c.add(f'<g class="tr" style="animation-delay:{i * .3}s">{cup}</g>')
            c.add(c.text(cx, 133, tiers[t - 1], "b800", 18, DARK, "middle"))
        c.add(c.text(cx, 200, name, "b700", 17, TEXT, "middle"))
        c.add(c.text(cx, 222, f"{fmt_num(v)}", "mono", 14, col if not locked else MUTED, "middle"))
        nxt = next((x2 for x2 in th if v < x2), None)
        c.add(c.text(cx, 248, f"next tier at {nxt}" if nxt else "max tier", "mono", 11, MUTED, "middle"))
    c.add(sample_note(c, data))
    return c

# =============================================================== (9) achievement hexes
ACH_DESC = {"Pull Shark": "merged pull requests", "Quickdraw": "closed fast", "Pair Extraordinaire": "co-authored commits",
            "YOLO": "merged without review", "Starstruck": "repo got stars", "Galaxy Brain": "accepted answers",
            "Arctic Code Vault Contributor": "2020 archive", "Public Sponsor": "sponsored someone"}

def card_achievements(data):
    ach = data.get("achievements") or []
    W, H = 1280, 250
    c = Card(W, H, "GitHub achievements")
    c.add(heading(c, 40, 48, "github achievements"))
    if not ach:
        c.add(c.text(W / 2, 140, "No public achievements yet", "b700", 20, MUTED, "middle"))
        return c
    n = len(ach)
    gap = 300
    x0 = W / 2 - (n - 1) * gap / 2
    cols = [TANG, BUTTER, SAGE, BLUSH]
    c.style(".hx{transform-box:fill-box;transform-origin:center;animation:hx 8s ease-in-out infinite}"
            "@keyframes hx{0%,80%,100%{transform:rotate(0)}88%{transform:rotate(60deg)}}")
    for i, a in enumerate(ach):
        cx, cy, r = x0 + i * gap - 70, 145, 46
        pts = " ".join(f"{cx + math.cos(math.pi / 6 + k * math.pi / 3) * r:.1f},{cy + math.sin(math.pi / 6 + k * math.pi / 3) * r:.1f}" for k in range(6))
        pts2 = " ".join(f"{cx + math.cos(math.pi / 6 + k * math.pi / 3) * (r - 9):.1f},{cy + math.sin(math.pi / 6 + k * math.pi / 3) * (r - 9):.1f}" for k in range(6))
        col = cols[i % 4]
        initials = "".join(w[0] for w in a["name"].split()[:2]).upper()
        c.add(f'<g class="hx" style="animation-delay:{i * 1.2}s"><polygon points="{pts}" fill="{col}"/>'
              f'<polygon points="{pts2}" fill="none" stroke="{DARK}" stroke-opacity=".3" stroke-width="2"/></g>')
        c.add(c.text(cx, cy + 9, initials, "b800", 24, DARK, "middle"))
        c.add(c.text(cx + 62, cy - 4, a["name"], "b700", 18, TEXT))
        c.add(c.text(cx + 62, cy + 18, (a.get("tier") + " · " if a.get("tier") else "") + ACH_DESC.get(a["name"], "achievement"), "mono", 12, MUTED))
    return c

# =============================================================== (10) highlights
def card_highlights():
    W, H = 1280, 230
    c = Card(W, H, "Highlights")
    items = [("~3 yrs", "Experience", "React · Next.js · React Native, incl. a 9-month internship", TANG),
             ("50+", "Live client projects", "SaaS, e-commerce, booking, ERP and mobile apps", BUTTER),
             ("4", "Countries served", "India, Australia, New Zealand and the UAE", SAGE),
             ("0 days", "Notice period", "Available to join immediately", BLUSH)]
    c.add(heading(c, 40, 48, "highlights"))
    c.style(".hl{animation:hl .9s cubic-bezier(.2,.8,.2,1) both}@keyframes hl{from{opacity:0;transform:translateY(16px)}}")
    for i, (v, l, sub, col) in enumerate(items):
        x = 40 + i * 302
        c.add(f'<g class="hl" style="animation-delay:{i * .15}s"><rect x="{x}" y="72" width="286" height="132" rx="14" fill="{DARK}" stroke="{BORDER}"/>'
              f'<rect x="{x}" y="72" width="6" height="132" rx="3" fill="{col}"/>'
              + c.text(x + 26, 122, v, "b800", 34, col) + c.text(x + 26, 152, l, "b700", 17, TEXT))
        words, line, lines = sub.split(" "), "", []
        for w in words:
            cand = (line + " " + w).strip()
            if text_width(cand, "mono", 11.5) > 240:
                lines.append(line); line = w
            else:
                line = cand
        lines.append(line)
        for j, ln in enumerate(lines[:2]):
            c.add(c.text(x + 26, 174 + j * 16, ln, "mono", 11.5, MUTED))
        c.add("</g>")
    return c

# =============================================================== (11) projects
PROJECTS = [
    ("patient-pulse", "Patient Pulse", "Multi-hospital feedback & complaint SaaS",
     "Web app, admin panel and mobile app for OPD, IPD, staff and consultant feedback, with complaints split role-wise, live ticket status and AI weekly summaries.",
     ["react", "redux", "socketdotio", "firebase"], TANG),
    ("fizzyfox", "FizzyFox", "Indoor entertainment centre platform",
     "Cinematic scroll website plus an admin console for 10+ attractions, slots, pricing, offers and RFID card balance.",
     ["react", "greensock", "tailwindcss", "ionic"], BUTTER),
    ("goodguilt", "GoodGuilt", "Interactive 3D snack store",
     "3D product models that rotate and switch flavours, with shop, nutrition and cart flows and scroll animations.",
     ["nextdotjs", "threedotjs", "tailwindcss"], SAGE),
    ("escape-stays", "Escape Stays", "Luxury resort & villa booking",
     "Villas, rooms, amenities, dining, gallery, location guide, testimonials and a reservation enquiry flow.",
     ["react", "tailwindcss"], BLUSH),
    ("event-pass", "Event Pass \u00b7 Kala Collective", "Cultural event pass booking",
     "OTP login, multi-day passes, promo codes, Razorpay checkout, QR passes with PDF download and an admin panel for scan entry.",
     ["react", "ionic", "razorpay", "firebase"], TANG),
    ("fancyla", "Fancyla", "Luxury jewellery e-commerce",
     "Storefront with shoppable video reels, wishlist, coupons and Razorpay checkout, plus an admin panel and a billing app.",
     ["react", "reactquery", "razorpay", "reactnative"], BUTTER),
    ("industrial-erp", "Industrial ERP", "Factory admin panel & mobile app",
     "Stock in/out, workers, production reports and delivery tracking for a manufacturing unit.",
     ["ionic", "reactnative", "typescript", "reactquery"], SAGE),
    ("dental", "Dental Hospital Software", "Clinic management for 3 countries",
     "Appointment booking, doctor scheduling and patient records, with versions for Australia, New Zealand and the UAE.",
     ["react", "vite"], BLUSH),
]

def card_project(p, idx):
    key, name, kind, desc, stack, col = p
    W, H = 627, 260
    c = Card(W, H, name)
    c.style(".pg{animation:pg 6s ease-in-out infinite}@keyframes pg{0%,100%{opacity:.25}50%{opacity:.6}}")
    c.add(f'<defs><radialGradient id="pg{idx}" cx="1" cy="0" r="1"><stop offset="0" stop-color="{col}" stop-opacity=".35"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></radialGradient></defs>')
    c.add(f'<rect class="pg" x="1" y="1" width="{W - 2}" height="{H - 2}" rx="17" fill="url(#pg{idx})"/>')
    c.add(c.text(32, 46, f"// project {idx + 1:02d}", "mono", 12, col, spacing=1))
    size = 26
    while text_width(name, "b800", size) > W - 64 and size > 18:
        size -= 1
    c.add(c.text(32, 84, name, "b800", size, TEXT))
    c.add(c.text(32, 110, kind, "b700", 15, col))
    words, line, lines = desc.split(" "), "", []
    for w in words:
        cand = (line + " " + w).strip()
        if text_width(cand, "b500", 14.5) > W - 64:
            lines.append(line); line = w
        else:
            line = cand
    lines.append(line)
    for j, ln in enumerate(lines[:3]):
        c.add(c.text(32, 140 + j * 21, ln, "b500", 14.5, MUTED))
    x = 32
    for s in stack:
        t = "React Native" if s == "reactnative" else ICONS["icons"][s]["title"]
        tw = text_width(t, "mono", 12)
        colr = "#" + ICONS["icons"][s]["hex"]
        lum = sum(int(colr[j:j + 2], 16) for j in (1, 3, 5)) / 3
        if lum < 60:
            colr = TEXT
        c.add(f'<rect x="{x}" y="206" width="{tw + 40:.1f}" height="30" rx="15" fill="{DARK}" stroke="{BORDER}"/>'
              + icon(s, x + 10, 214, 14, colr) + c.text(x + 30, 225, t, "mono", 12, TEXT))
        x += tw + 50
    return c

# =============================================================== (11b) AI card
def card_ai():
    W, H = 1280, 360
    c = Card(W, H, "AI News & Jobs Engine")
    c.add(f'<defs><radialGradient id="aig" cx=".85" cy=".1" r=".9"><stop offset="0" stop-color="{TANG}" stop-opacity=".28"/>'
          f'<stop offset="1" stop-color="{TANG}" stop-opacity="0"/></radialGradient></defs>')
    c.add(f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="17" fill="url(#aig)"/>')
    c.add(c.text(40, 50, "// ai project", "mono", 13, TANG, spacing=1))
    c.add(c.text(40, 92, "AI News & Jobs Engine", "b800", 34, TEXT))
    c.add(c.text(40, 122, "Personal project \u00b7 built with the Claude API and Gemini API", "b700", 16, BUTTER))
    # pipeline: 4 stages
    stages = [("Collect", "news & jobs from Google", None, SAGE),
              ("Rewrite", "SEO-friendly articles", "claude", TANG),
              ("Redesign", "images regenerated by AI", "googlegemini", BUTTER),
              ("Publish", "in every language", None, BLUSH)]
    bw, gap, y = 262, 50, 168
    x0 = 40
    c.style(".pf{stroke-dasharray:6 8;animation:pf 1.2s linear infinite}@keyframes pf{to{stroke-dashoffset:-14}}"
            ".pk{animation:pk 4.8s ease-in-out infinite}@keyframes pk{0%,100%{opacity:.35}12%,30%{opacity:1}}"
            ".pt{animation:pt 4.8s linear infinite}@keyframes pt{0%{transform:translateX(0);opacity:0}5%{opacity:1}95%{opacity:1}100%{transform:translateX(936px);opacity:0}}")
    for i, (t, sub, ic, col) in enumerate(stages):
        x = x0 + i * (bw + gap)
        c.add(f'<g class="pk" style="animation-delay:{i * 1.2}s"><rect x="{x}" y="{y}" width="{bw}" height="96" rx="14" fill="{DARK}" stroke="{col}" stroke-opacity=".8"/></g>')
        c.add(f'<circle cx="{x + 34}" cy="{y + 48}" r="20" fill="{BG}" stroke="{BORDER}"/>')
        if ic:
            c.add(icon(ic, x + 23, y + 37, 22))
        elif i == 0:
            c.add(f'<circle cx="{x + 32}" cy="{y + 46}" r="7" fill="none" stroke="{col}" stroke-width="2.4"/><path d="M{x + 37} {y + 51}l6 6" stroke="{col}" stroke-width="2.4" stroke-linecap="round"/>')
        else:
            c.add(f'<circle cx="{x + 34}" cy="{y + 48}" r="9" fill="none" stroke="{col}" stroke-width="2"/><path d="M{x + 25} {y + 48}h18M{x + 34} {y + 39}c4 4 4 14 0 18c-4-4-4-14 0-18" fill="none" stroke="{col}" stroke-width="1.6"/>')
        c.add(c.text(x + 66, y + 44, t, "b800", 20, TEXT) + c.text(x + 66, y + 68, sub, "mono", 12, MUTED))
        if i < 3:
            ax = x + bw
            c.add(f'<line class="pf" x1="{ax + 6}" y1="{y + 48}" x2="{ax + gap - 10}" y2="{y + 48}" stroke="{col}" stroke-width="2"/>'
                  f'<path d="M{ax + gap - 12} {y + 42}l7 6-7 6" fill="none" stroke="{col}" stroke-width="2" stroke-linecap="round"/>')
    if not STATIC:
        c.add(f'<circle class="pt" cx="{x0 + bw}" cy="{y + 48}" r="4" fill="{TEXT}"/>')
    tags = [("claude", "Claude API"), ("googlegemini", "Gemini API")]
    x = 40
    for s_, t in tags:
        tw = text_width(t, "mono", 12)
        c.add(f'<rect x="{x}" y="296" width="{tw + 40:.1f}" height="30" rx="15" fill="{DARK}" stroke="{BORDER}"/>'
              + icon(s_, x + 10, 304, 14) + c.text(x + 30, 315, t, "mono", 12, TEXT))
        x += tw + 50
    for t in ["Multilingual", "SEO", "AI images"]:
        tw = text_width(t, "mono", 12)
        c.add(f'<rect x="{x}" y="296" width="{tw + 24:.1f}" height="30" rx="15" fill="{DARK}" stroke="{BORDER}"/>' + c.text(x + 12, 315, t, "mono", 12, MUTED))
        x += tw + 34
    return c

# =============================================================== (12) buttons + footer
BUTTONS = [("portfolio", "Portfolio", "netlify", TANG), ("linkedin", "LinkedIn", "linkedin", "#0A66C2"),
           ("email", "Email", "gmail", BUTTER), ("github", "GitHub", "github", SAGE)]

def card_button(key, label, slug, col):
    tw = text_width(label, "b700", 18)
    W, H = int(tw + 92), 56
    c = Card(W, H, label)
    c.parts.append("")
    ic_col = TEXT if slug == "github" else ("#" + ICONS["icons"][slug]["hex"])
    c.style(".sh{animation:sh 4s ease-in-out infinite}@keyframes sh{0%,70%{transform:translateX(-120px)}100%{transform:translateX(" + str(W + 40) + "px)}}")
    c.add(f'<defs><clipPath id="bc"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="17"/></clipPath>'
          f'<linearGradient id="shg" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".12"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>')
    c.add(f'<rect x="1" y="{H - 5}" width="{W - 2}" height="4" fill="{col}" clip-path="url(#bc)"/>')
    c.add(icon(slug, 24, 17, 22, ic_col) + c.text(58, 35, label, "b700", 18, TEXT))
    c.add(f'<g clip-path="url(#bc)"><rect class="sh" x="0" y="0" width="80" height="{H}" fill="url(#shg)"/></g>')
    return c

def card_footer():
    W, H = 1280, 120
    c = Card(W, H, "Footer")
    line = "Thanks for stopping by — open to frontend roles, remote or on-site."
    tw = text_width(line, "mono", 18)
    x = (W - tw) / 2
    n = len(line)
    c.style(f".ft{{animation:ft 9s steps({n},end) infinite}}@keyframes ft{{0%{{transform:translateX(0)}}55%,100%{{transform:translateX({tw:.1f}px)}}}}"
            f".fc{{animation:ft 9s steps({n},end) infinite,blink 1s steps(2) infinite}}@keyframes blink{{50%{{opacity:0}}}}")
    c.add(c.text(x, 66, line, "mono", 18, TEXT))
    if not STATIC:
        c.add(f'<g class="ft"><rect x="{x - 2:.1f}" y="40" width="{tw + 24:.1f}" height="36" fill="{BG}"/></g>')
        c.add(f'<rect class="fc" x="{x:.1f}" y="48" width="10" height="22" fill="{TANG}"/>')
    c.add(c.text(W / 2, 96, "misbaseikh.netlify.app · misbaseikh27@gmail.com", "mono", 12, MUTED, "middle"))
    return c

# =============================================================== main
def main():
    data = load_data()
    img = avatar_image()
    os.makedirs(OUT, exist_ok=True)
    cards = {
        "header.svg": card_header(data, img), "about.svg": card_about(img), "stack.svg": card_stack(),
        "stats.svg": card_stats(data), "languages.svg": card_languages(data), "streak.svg": card_streak(data),
        "contributions.svg": card_tetris(data), "ribbon.svg": card_ribbon(data), "trophies.svg": card_trophies(data),
        "achievements.svg": card_achievements(data), "highlights.svg": card_highlights(), "ai-project.svg": card_ai(), "footer.svg": card_footer(),
    }
    for i, p in enumerate(PROJECTS):
        cards[f"project-{p[0]}.svg"] = card_project(p, i)
    for b in BUTTONS:
        cards[f"btn-{b[0]}.svg"] = card_button(*b)
    for name, card in cards.items():
        card.save(name)
    sizes = {n: os.path.getsize(os.path.join(OUT, n)) for n in cards}
    print(f"rendered {len(cards)} cards from {data['source']} data")
    for n, s in sizes.items():
        print(f"  {n:34s} {s / 1024:7.1f} KB")

if __name__ == "__main__":
    main()
