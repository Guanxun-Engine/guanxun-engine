import html
import json
from pathlib import Path


LOGO_DIR = Path("static/platform-logos")


def logo_key(domain: str) -> str:
    key = (domain or "").lower().strip()
    if key.startswith("www."):
        key = key[4:]
    if key.startswith("m."):
        key = key[2:]
    key = key.split("/")[0].split("?")[0].split("#")[0].split(":")[0]
    out = []
    prev_dash = False
    for ch in key:
        if ch.isalnum():
            out.append(ch)
            prev_dash = False
        elif not prev_dash:
            out.append("-")
            prev_dash = True
    return "".join(out).strip("-") or "default"


def initials(domain: str) -> str:
    base = domain.lower().strip()
    for prefix in ("www.", "m.", "news.", "press.", "help."):
        if base.startswith(prefix):
            base = base[len(prefix):]
    first = base.split(".")[0]
    parts = [p for p in first.replace("-", ".").split(".") if p]
    if len(parts) >= 2:
        text = "".join(p[0] for p in parts[:3])
    else:
        text = first[:3]
    return text.upper() or "WEB"


def color_for(text: str) -> str:
    palette = ["#1557a8", "#0f766e", "#b42318", "#7c3aed", "#b7791f", "#344054", "#006d77", "#c2410c"]
    return palette[sum(ord(ch) for ch in text) % len(palette)]


def svg(domain: str) -> str:
    text = initials(domain)
    fill = color_for(domain)
    size = 21 if len(text) <= 2 else 17
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#ffffff"/>
  <rect x="10" y="14" width="44" height="36" rx="8" fill="{fill}"/>
  <text x="32" y="38" text-anchor="middle" font-family="Arial, sans-serif" font-size="{size}" font-weight="800" fill="#ffffff">{html.escape(text)}</text>
</svg>
'''


domains = set()
for path in Path("country_data").glob("*/extra_sources.json"):
    data = json.loads(path.read_text(encoding="utf-8"))
    for item in data:
        domain = (item.get("domain") or "").lower().strip()
        if domain:
            domains.add(domain)

created = []
for domain in sorted(domains):
    key = logo_key(domain)
    target = LOGO_DIR / f"{key}.svg"
    if target.exists():
        continue
    target.write_text(svg(domain), encoding="utf-8")
    created.append(target.name)

print("created", len(created))
for name in created:
    print(name)
