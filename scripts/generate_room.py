#!/usr/bin/env python3
"""
Generate an animated pure SVG + CSS pixel-art "tiny room" for Shounak Saha's
GitHub profile README (ShounaksHub/ShounaksHub).

Zero external dependencies — Python 3.11+ standard library only.
Live data sources:
  - Open-Meteo (free, no API key): Guwahati current weather & day/night state
  - GitHub REST API (uses GITHUB_TOKEN inside Actions): latest public commits
    and aggregated public repository languages for the pixel bookshelf
  - Local time converted to Asia/Kolkata (IST)

No JavaScript is embedded inside the generated SVG.
"""
from __future__ import annotations

import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]


ROOT = Path(__file__).resolve().parents[1]
OUT_SVG = ROOT / "assets" / "room.svg"

GITHUB_USER = os.environ.get("GITHUB_USERNAME", "ShounaksHub").strip()
CITY = os.environ.get("ROOM_CITY", "Guwahati").strip()
LAT = float(os.environ.get("ROOM_LAT", "26.1445"))
LON = float(os.environ.get("ROOM_LON", "91.7362"))
TZ_NAME = os.environ.get("ROOM_TZ", "Asia/Kolkata").strip()
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()

LANG_COLORS: dict[str, str] = {
    "TypeScript": "#3178C6",
    "Python": "#3572A5",
    "JavaScript": "#F1E05A",
    "HTML": "#E34C26",
    "CSS": "#663399",
    "GDScript": "#355570",
    "Java": "#B07219",
    "Solidity": "#AA6746",
    "C++": "#F34B7D",
    "C": "#555555",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
    "Shell": "#89E051",
    "Dart": "#00B4AB",
    "Jupyter Notebook": "#DA5B0B",
    "PowerShell": "#012456",
    "Mermaid": "#FF3670",
}

LANG_SHORT: dict[str, str] = {
    "TypeScript": "TS",
    "Python": "PY",
    "JavaScript": "JS",
    "HTML": "HT",
    "CSS": "CS",
    "GDScript": "GD",
    "Java": "JV",
    "Solidity": "SL",
    "C++": "C+",
    "Shell": "SH",
    "Dart": "DT",
    "Jupyter Notebook": "NB",
    "Mermaid": "MM",
}

WMO_WEATHER: dict[int, tuple[str, str]] = {
    0: ("Clear", "clear"),
    1: ("Mostly Clear", "clear"),
    2: ("Partly Cloudy", "cloudy"),
    3: ("Overcast", "cloudy"),
    45: ("Fog", "fog"),
    48: ("Rime Fog", "fog"),
    51: ("Light Drizzle", "rain"),
    53: ("Drizzle", "rain"),
    55: ("Heavy Drizzle", "rain"),
    56: ("Frz Drizzle", "rain"),
    57: ("Frz Drizzle", "rain"),
    61: ("Light Rain", "rain"),
    63: ("Rain", "rain"),
    65: ("Heavy Rain", "rain"),
    66: ("Freezing Rain", "rain"),
    67: ("Freezing Rain", "rain"),
    71: ("Snow", "cloudy"),
    73: ("Snow", "cloudy"),
    75: ("Heavy Snow", "cloudy"),
    80: ("Showers", "rain"),
    81: ("Rain Showers", "rain"),
    82: ("Heavy Showers", "rain"),
    95: ("Thunderstorm", "storm"),
    96: ("T-Storm Hail", "storm"),
    99: ("T-Storm Hail", "storm"),
}


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def trunc(text: str, n: int) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    return clean if len(clean) <= n else clean[: n - 1] + "…"


def http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> Any:
    hdrs = {"User-Agent": f"tiny-room-readme-generator/1.0 (+https://github.com/{GITHUB_USER})"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_local_now() -> datetime:
    if ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo(TZ_NAME))
        except Exception:
            pass
    # Fallback for IST (UTC+05:30) when system tzdata is unavailable
    return datetime.now(timezone(timedelta(hours=5, minutes=30)))


def fetch_weather(local_now: datetime) -> dict[str, Any]:
    try:
        url = (
            f"https://api.open-meteo.com/v1/forecast"
            f"?latitude={LAT}&longitude={LON}"
            f"&current=temperature_2m,weather_code,is_day"
            f"&timezone={urllib.parse.quote(TZ_NAME)}"
        )
        data = http_get_json(url)
        cur = data["current"]
        code = int(cur.get("weather_code", 0))
        label, kind = WMO_WEATHER.get(code, ("Clear", "clear"))
        return {
            "temp_c": round(float(cur.get("temperature_2m", 20.0))),
            "label": label,
            "kind": kind,
            "is_day": bool(int(cur.get("is_day", 0))),
            "live": True,
        }
    except Exception as exc:
        print(f"[warn] Open-Meteo fetch failed ({exc}); using time-based fallback.", file=sys.stderr)
        is_day = 6 <= local_now.hour < 18
        return {
            "temp_c": 22 if is_day else 17,
            "label": "Clear" if is_day else "Clear Night",
            "kind": "clear",
            "is_day": is_day,
            "live": False,
        }


def fetch_github_data() -> dict[str, Any]:
    headers = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    fallback_commits = [
        {"sha": "a1b2c3d", "repo": "CredChain", "msg": "feat: W3C VC 2.0 verifier"},
        {"sha": "4e5f6a7", "repo": "pravah", "msg": "fix: leaflet flood contour"},
        {"sha": "8c9d0e1", "repo": "Cricket-Game", "msg": "perf: SplitMix64 sim loop"},
        {"sha": "2f3a4b5", "repo": "viralcut-ai", "msg": "chore: whisper caption sync"},
        {"sha": "6d7e8f9", "repo": "deepfake-lab", "msg": "test: PRNU spectrum checks"},
        {"sha": "0a1b2c3", "repo": "touchline-xi", "msg": "feat: pressing block logic"},
    ]
    fallback_langs = [
        ("TypeScript", 38.0),
        ("Python", 31.0),
        ("JavaScript", 11.0),
        ("HTML", 7.0),
        ("GDScript", 5.0),
        ("Java", 4.0),
        ("Solidity", 2.5),
        ("CSS", 1.5),
    ]

    try:
        repos = http_get_json(
            f"https://api.github.com/users/{GITHUB_USER}/repos?type=owner&sort=pushed&per_page=50",
            headers=headers,
        )
        public_repos = [r for r in repos if not r.get("private") and not r.get("fork")]
        public_count = len(public_repos)

        # 1. Aggregate top languages across non-fork public repos
        lang_bytes: dict[str, int] = {}
        repo_cap = 20 if GITHUB_TOKEN else 10
        for r in public_repos[:repo_cap]:
            lang_url = r.get("languages_url")
            if not lang_url:
                continue
            try:
                lb = http_get_json(lang_url, headers=headers)
                for lname, count in lb.items():
                    lang_bytes[lname] = lang_bytes.get(lname, 0) + int(count)
            except Exception:
                continue

        if lang_bytes:
            total = max(sum(lang_bytes.values()), 1)
            langs = [
                (name, round(100.0 * b / total, 1))
                for name, b in sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:8]
            ]
        else:
            # Fallback to primaryLanguage counts
            counts: dict[str, int] = {}
            for r in public_repos:
                p = r.get("language")
                if p:
                    counts[p] = counts.get(p, 0) + 1
            total = max(sum(counts.values()), 1)
            langs = [
                (name, round(100.0 * c / total, 1))
                for name, c in sorted(counts.items(), key=lambda x: x[1], reverse=True)[:8]
            ] or fallback_langs

        # 2. Fetch latest public commits from recently pushed repos
        commits: list[dict[str, str]] = []
        check_cap = 6 if GITHUB_TOKEN else 4
        for r in public_repos[:check_cap]:
            rname = r["name"]
            if rname.lower() == GITHUB_USER.lower():
                continue  # Keep profile auto-update commits from crowding code commits
            try:
                c_list = http_get_json(
                    f"https://api.github.com/repos/{GITHUB_USER}/{rname}/commits?per_page=3",
                    headers=headers,
                )
                for c in c_list:
                    msg = (c.get("commit", {}).get("message") or "").splitlines()[0]
                    date_str = (c.get("commit", {}).get("committer") or {}).get("date", "")
                    sha = (c.get("sha") or "")[:7]
                    if sha and msg:
                        commits.append({"sha": sha, "repo": rname, "msg": msg, "date": date_str})
            except Exception:
                continue

        if commits:
            commits.sort(key=lambda x: x.get("date", ""), reverse=True)
            commits = commits[:6]
        else:
            commits = fallback_commits

        return {
            "commits": commits,
            "langs": langs,
            "public_repos": public_count,
            "live": True,
        }
    except Exception as exc:
        print(f"[warn] GitHub API fetch failed ({exc}); using fallback snapshot.", file=sys.stderr)
        return {
            "commits": fallback_commits,
            "langs": fallback_langs,
            "public_repos": 13,
            "live": False,
        }


def build_window_scene(weather: dict[str, Any]) -> str:
    is_day = weather["is_day"]
    kind = weather["kind"]
    temp_c = weather["temp_c"]
    label = weather["label"].upper()

    wx, wy, ww, wh = 676, 40, 248, 152
    parts: list[str] = []

    if is_day:
        sky_top, sky_bot = ("#2B6CB0", "#7EC8E3") if kind == "clear" else ("#43536B", "#7E8FA6")
        if kind in ("rain", "storm"):
            sky_top, sky_bot = "#253244", "#465870"
        hill1, hill2 = "#23493B", "#18332B"
    else:
        sky_top, sky_bot = "#070D1F", "#162447"
        if kind in ("rain", "storm"):
            sky_top, sky_bot = "#070A14", "#182032"
        hill1, hill2 = "#0F1D28", "#0A141D"

    parts.append(f'<defs><linearGradient id="skyGrad" x1="0" y1="0" x2="0" y2="1">'
                 f'<stop offset="0%" stop-color="{sky_top}"/>'
                 f'<stop offset="100%" stop-color="{sky_bot}"/></linearGradient>'
                 f'<clipPath id="winClip"><rect x="{wx}" y="{wy}" width="{ww}" height="{wh}"/></clipPath></defs>')

    parts.append(f'<rect x="{wx - 6}" y="{wy - 6}" width="{ww + 12}" height="{wh + 12}" fill="#261D1C" stroke="#3B3030" stroke-width="2"/>')
    parts.append('<g clip-path="url(#winClip)">')
    parts.append(f'<rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" fill="url(#skyGrad)"/>')

    if is_day and kind == "clear":
        # Glowing pixel sun
        parts.append(
            f'<g class="sun-pulse">'
            f'<circle cx="{wx + 196}" cy="{wy + 40}" r="22" fill="#FFE066" opacity="0.22"/>'
            f'<rect x="{wx + 184}" y="{wy + 28}" width="24" height="24" fill="#FFD166"/>'
            f'<rect x="{wx + 188}" y="{wy + 24}" width="16" height="32" fill="#FFD166"/>'
            f'<rect x="{wx + 180}" y="{wy + 32}" width="32" height="16" fill="#FFD166"/>'
            f'<rect x="{wx + 188}" y="{wy + 32}" width="16" height="16" fill="#FFF3B0"/>'
            f'</g>'
        )
    elif not is_day:
        # Pixel crescent moon + twinkling stars
        parts.append(
            f'<g>'
            f'<circle cx="{wx + 198}" cy="{wy + 38}" r="18" fill="#E6EDF3" opacity="0.12"/>'
            f'<rect x="{wx + 188}" y="{wy + 26}" width="20" height="24" fill="#F6E5A4"/>'
            f'<rect x="{wx + 184}" y="{wy + 30}" width="28" height="16" fill="#F6E5A4"/>'
            f'<rect x="{wx + 196}" y="{wy + 28}" width="16" height="18" fill="{sky_top}"/>'
            f'<rect x="{wx + 200}" y="{wy + 24}" width="14" height="16" fill="{sky_top}"/>'
            f'</g>'
        )
        stars = [
            (22, 22, "star-a"), (58, 18, "star-b"), (94, 34, "star-c"),
            (132, 16, "star-a"), (156, 48, "star-b"), (40, 56, "star-c"),
            (116, 62, "star-a"), (224, 62, "star-b"), (76, 76, "star-c"),
            (168, 22, "star-a"), (28, 86, "star-b"), (234, 24, "star-c"),
        ]
        for sx, sy, cls in stars:
            parts.append(f'<rect class="{cls}" x="{wx + sx}" y="{wy + sy}" width="3" height="3" fill="#FFF8D6"/>')

    # Clouds (always subtle drifting clouds on clear day too, denser on cloudy/rain/storm)
    cloud_fill = "#CBD5E1" if is_day else "#3B4B66"
    if kind in ("rain", "storm"):
        cloud_fill = "#64748B" if is_day else "#2B364C"
    if is_day or kind != "clear":
        parts.append(
            f'<g class="cloud-slow">'
            f'<rect x="{wx + 20}" y="{wy + 36}" width="56" height="12" fill="{cloud_fill}" opacity="0.92"/>'
            f'<rect x="{wx + 32}" y="{wy + 26}" width="32" height="12" fill="{cloud_fill}" opacity="0.92"/>'
            f'<rect x="{wx + 26}" y="{wy + 32}" width="44" height="6" fill="{cloud_fill}" opacity="0.92"/>'
            f'</g>'
        )
    if kind in ("cloudy", "rain", "storm", "fog"):
        parts.append(
            f'<g class="cloud-fast">'
            f'<rect x="{wx + 128}" y="{wy + 46}" width="72" height="14" fill="{cloud_fill}" opacity="0.9"/>'
            f'<rect x="{wx + 144}" y="{wy + 34}" width="40" height="14" fill="{cloud_fill}" opacity="0.9"/>'
            f'</g>'
        )

    # Distant Assam / Brahmaputra hills & subtle city lights at night
    parts.append(
        f'<polygon points="{wx},{wy + 126} {wx + 34},{wy + 104} {wx + 76},{wy + 118} '
        f'{wx + 116},{wy + 94} {wx + 168},{wy + 114} {wx + 210},{wy + 98} {wx + ww},{wy + 118} '
        f'{wx + ww},{wy + wh} {wx},{wy + wh}" fill="{hill1}"/>'
    )
    # River shimmer strip
    river_col = "#4FA3D1" if is_day else "#1B3B5F"
    parts.append(f'<rect x="{wx}" y="{wy + 126}" width="{ww}" height="12" fill="{river_col}" opacity="0.65"/>')
    parts.append(f'<rect class="star-b" x="{wx + 178}" y="{wy + 130}" width="24" height="2" fill="#FFF3B0" opacity="0.55"/>')
    parts.append(f'<rect class="star-a" x="{wx + 60}" y="{wy + 132}" width="18" height="2" fill="#FFF3B0" opacity="0.4"/>')
    parts.append(
        f'<polygon points="{wx},{wy + 138} {wx + 48},{wy + 130} {wx + 112},{wy + 136} '
        f'{wx + 188},{wy + 128} {wx + ww},{wy + 136} {wx + ww},{wy + wh} {wx},{wy + wh}" fill="{hill2}"/>'
    )
    if not is_day:
        for lx, ly in [(18, 142), (34, 140), (74, 144), (118, 142), (160, 140), (206, 143), (222, 141)]:
            parts.append(f'<rect x="{wx + lx}" y="{wy + ly}" width="3" height="3" fill="#FFB454" opacity="0.85"/>')

    # Weather effects: fog / rain / thunderstorm
    if kind == "fog":
        parts.append(f'<rect class="cloud-slow" x="{wx - 20}" y="{wy + 92}" width="220" height="10" fill="#CBD5E1" opacity="0.32"/>')
        parts.append(f'<rect class="cloud-fast" x="{wx + 20}" y="{wy + 112}" width="240" height="12" fill="#CBD5E1" opacity="0.28"/>')
    if kind in ("rain", "storm"):
        for idx in range(14):
            rx = wx + 8 + (idx * 18) % (ww - 12)
            ry = wy + (idx * 23) % 90
            cls = "rain-a" if idx % 2 == 0 else "rain-b"
            parts.append(f'<rect class="{cls}" x="{rx}" y="{ry}" width="2" height="10" fill="#7DD3FC" opacity="0.78"/>')
    if kind == "storm":
        parts.append(f'<rect class="flash" x="{wx}" y="{wy}" width="{ww}" height="{wh}" fill="#FFFFFF" opacity="0"/>')

    # Weather pill badge in top-left corner inside window
    parts.append(f'<rect x="{wx + 8}" y="{wy + 8}" width="126" height="19" rx="3" fill="#090D16" opacity="0.82"/>')
    parts.append(f'<text shape-rendering="geometricPrecision" x="{wx + 14}" y="{wy + 21}" fill="#E6EDF3" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="9.5" font-weight="700">{temp_c}°C · {esc(trunc(label, 11))}</text>')

    parts.append("</g>")

    # Window cross mullions + wooden sill
    parts.append(f'<rect x="{wx + ww // 2 - 2}" y="{wy}" width="4" height="{wh}" fill="#2C2221"/>')
    parts.append(f'<rect x="{wx}" y="{wy + wh // 2}" width="{ww}" height="4" fill="#2C2221"/>')
    parts.append(f'<rect x="{wx - 12}" y="{wy + wh + 2}" width="{ww + 24}" height="10" fill="#3A2A27" stroke="#1E1514" stroke-width="1"/>')
    parts.append(f'<rect x="{wx - 10}" y="{wy + wh + 2}" width="{ww + 20}" height="2" fill="#5A433E"/>')
    return "\n  ".join(parts)


def build_bookshelf(langs: list[tuple[str, float]]) -> str:
    sx, sy, sw = 310, 170, 312
    parts = [
        # Trophy shelf above
        f'<rect x="{sx}" y="76" width="{sw}" height="7" fill="#4A352D"/>',
        f'<rect x="{sx}" y="76" width="{sw}" height="2" fill="#6D4F44"/>',
        f'<rect x="{sx + 24}" y="83" width="6" height="8" fill="#2D1F1A"/>',
        f'<rect x="{sx + sw - 30}" y="83" width="6" height="8" fill="#2D1F1A"/>',

        # Trophy 1: WebChain Hackathon '26 Gold Cup
        f'<rect x="{sx + 28}" y="68" width="22" height="8" fill="#261C1A"/>',
        f'<rect x="{sx + 36}" y="60" width="6" height="8" fill="#C9972E"/>',
        f'<rect x="{sx + 28}" y="44" width="22" height="16" fill="#E6B84C"/>',
        f'<rect x="{sx + 24}" y="46" width="4" height="8" fill="#C9972E"/>',
        f'<rect x="{sx + 50}" y="46" width="4" height="8" fill="#C9972E"/>',
        f'<rect x="{sx + 30}" y="46" width="4" height="10" fill="#FFF0A8"/>',
        f'<rect x="{sx + 24}" y="70" width="30" height="8" rx="1" fill="#0D1117" stroke="#E6B84C" stroke-width="0.6"/>',
        f'<text shape-rendering="geometricPrecision" x="{sx + 39}" y="76" text-anchor="middle" fill="#E6B84C" font-family="ui-monospace, Menlo, monospace" font-size="6.0" font-weight="700">WC26</text>',

        # Trophy 2: Mini TT Paddle Trophy
        f'<rect x="{sx + 84}" y="69" width="20" height="7" fill="#261C1A"/>',
        f'<rect x="{sx + 92}" y="58" width="4" height="11" fill="#C9A276"/>',
        f'<rect x="{sx + 86}" y="44" width="16" height="15" rx="6" fill="#D61F26" stroke="#94A3B8" stroke-width="1"/>',
        f'<rect x="{sx + 89}" y="46" width="4" height="6" fill="#FF6B6B" opacity="0.6"/>',
        f'<rect x="{sx + 82}" y="70" width="24" height="8" rx="1" fill="#0D1117" stroke="#94A3B8" stroke-width="0.6"/>',
        f'<text shape-rendering="geometricPrecision" x="{sx + 94}" y="76" text-anchor="middle" fill="#E2E8F0" font-family="ui-monospace, Menlo, monospace" font-size="6.0" font-weight="700">TT</text>',

        # Trophy 3: Mini Cricket Cup
        f'<rect x="{sx + 138}" y="69" width="18" height="7" fill="#261C1A"/>',
        f'<rect x="{sx + 145}" y="60" width="4" height="9" fill="#C9972E"/>',
        f'<rect x="{sx + 139}" y="48" width="16" height="12" fill="#E6B84C"/>',
        f'<rect x="{sx + 143}" y="40" width="8" height="8" rx="4" fill="#B81D24"/>',
        f'<rect x="{sx + 135}" y="70" width="24" height="8" rx="1" fill="#0D1117" stroke="#E6B84C" stroke-width="0.6"/>',
        f'<text shape-rendering="geometricPrecision" x="{sx + 147}" y="76" text-anchor="middle" fill="#E6B84C" font-family="ui-monospace, Menlo, monospace" font-size="6.0" font-weight="700">ODI</text>',

        # Mini Swampfire figurine (Ben 10 Easter egg!)
        f'<g transform="translate({sx + 194}, 42)">'
        f'<rect class="flame-flicker" x="4" y="0" width="10" height="6" fill="#FF6B22"/>'
        f'<rect class="flame-flicker" x="6" y="-2" width="6" height="4" fill="#FFD166"/>'
        f'<rect x="3" y="6" width="12" height="10" fill="#2D7D32"/>'
        f'<rect x="5" y="9" width="2" height="2" fill="#FFDE59"/>'
        f'<rect x="11" y="9" width="2" height="2" fill="#FFDE59"/>'
        f'<rect x="1" y="16" width="16" height="12" fill="#1E5631"/>'
        f'<rect x="6" y="19" width="6" height="6" fill="#39FF14"/>'
        f'<rect x="3" y="28" width="4" height="6" fill="#111827"/>'
        f'<rect x="11" y="28" width="4" height="6" fill="#111827"/>'
        f'</g>',

        # Tiny Omnitrix mini plaque on far right of trophy shelf
        f'<g transform="translate({sx + 252}, 44)">'
        f'<rect x="0" y="0" width="32" height="32" rx="4" fill="#111827" stroke="#2D3748" stroke-width="1"/>'
        f'<circle class="omni-pulse" cx="16" cy="16" r="11" fill="#0B1610" stroke="#39FF14" stroke-width="2"/>'
        f'<polygon points="10,9 22,9 16,16" fill="#39FF14"/>'
        f'<polygon points="10,23 22,23 16,16" fill="#39FF14"/>'
        f'<polygon points="8,11 14,16 8,21" fill="#0B1610"/>'
        f'<polygon points="24,11 18,16 24,21" fill="#0B1610"/>'
        f'</g>',

        # Language Bookshelf plank
        f'<rect x="{sx}" y="{sy}" width="{sw}" height="8" fill="#4A352D"/>',
        f'<rect x="{sx}" y="{sy}" width="{sw}" height="2" fill="#6D4F44"/>',
        f'<rect x="{sx + 24}" y="{sy + 8}" width="6" height="7" fill="#2D1F1A"/>',
        f'<rect x="{sx + sw - 30}" y="{sy + 8}" width="6" height="7" fill="#2D1F1A"/>',
    ]

    # Dynamic language books scaled by share
    shown = langs[:8]
    max_pct = max((pct for _, pct in shown), default=1.0)
    bx = sx + 12
    for idx, (name, pct) in enumerate(shown):
        ratio = max(0.28, min(1.0, math.sqrt(pct / max(max_pct, 1.0))))
        bw = max(24, min(40, int(22 + 18 * (pct / max(max_pct, 1.0)))))
        bh = int(34 + 34 * ratio)
        by = sy - bh
        if bx + bw > sx + sw - 10:
            break
        col = LANG_COLORS.get(name, "#64748B")
        short = LANG_SHORT.get(name, name[:2].upper())
        text_col = "#111827" if col in ("#F1E05A", "#89E051", "#DEA584") else "#F8FAFC"
        parts.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="{col}" stroke="#0D1117" stroke-width="1"/>')
        parts.append(f'<rect x="{bx + 2}" y="{by + 2}" width="3" height="{bh - 4}" fill="#FFFFFF" opacity="0.22"/>')
        parts.append(f'<rect x="{bx + 2}" y="{by + 7}" width="{bw - 4}" height="2" fill="#FFFFFF" opacity="0.35"/>')
        parts.append(f'<rect x="{bx + 2}" y="{sy - 9}" width="{bw - 4}" height="2" fill="#000000" opacity="0.25"/>')
        parts.append(
            f'<text x="{bx + bw / 2:.1f}" y="{by + bh / 2 + 2:.1f}" text-anchor="middle" '
            f'fill="{text_col}" font-family="ui-monospace, Menlo, monospace" font-size="8.5" font-weight="800">{esc(short)}</text>'
        )
        bx += bw + 4

    # Compact legend strip underneath shelf
    legend = " · ".join(f"{LANG_SHORT.get(n, n[:2].upper())} {p:.0f}%" for n, p in shown[:5])
    parts.append(
        f'<text shape-rendering="geometricPrecision" x="{sx + sw / 2:.0f}" y="{sy + 20}" text-anchor="middle" fill="#9FB0C4" '
        f'font-family="ui-monospace, Menlo, monospace" font-size="8.0" font-weight="600">{esc(legend)}</text>'
    )
    return "\n  ".join(parts)


def build_monitor_terminal(commits: list[dict[str, str]]) -> str:
    mx, my, mw, mh = 352, 196, 232, 92
    screen_x, screen_y, screen_w, screen_h = mx + 6, my + 6, mw - 12, mh - 14
    header_h = 13
    clip_y = screen_y + header_h + 1
    clip_h = screen_h - header_h - 11

    rows_svg: list[str] = []
    # Repeat commits twice so the vertical marquee loops cleanly
    line_h = 11
    doubled = commits + commits
    for idx, c in enumerate(doubled):
        ry = clip_y + 10 + idx * line_h
        sha = esc(c["sha"][:6])
        repo = esc(trunc(c["repo"], 9))
        msg = esc(trunc(c["msg"], 19))
        rows_svg.append(
            f'<text x="{screen_x + 5}" y="{ry}" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="7.2">'
            f'<tspan fill="#E6B84C">{sha}</tspan> '
            f'<tspan fill="#00F5D4">{repo}</tspan> '
            f'<tspan fill="#E6EDF3">{msg}</tspan></text>'
        )
    scroll_dist = len(commits) * line_h

    return f"""<defs>
    <clipPath id="termClip">
      <rect x="{screen_x}" y="{clip_y}" width="{screen_w}" height="{clip_h}"/>
    </clipPath>
    <style>
      @keyframes logScroll {{
        0%, 8%   {{ transform: translateY(0px); }}
        100%     {{ transform: translateY(-{scroll_dist}px); }}
      }}
    </style>
  </defs>
  <!-- Ambient screen glow -->
  <rect x="{mx - 8}" y="{my - 6}" width="{mw + 16}" height="{mh + 12}" rx="8" fill="#00F5D4" opacity="0.06"/>
  <!-- Monitor bezel & stand -->
  <rect x="{mx}" y="{my}" width="{mw}" height="{mh}" rx="4" fill="#1F2430" stroke="#3B4252" stroke-width="2"/>
  <rect x="{mx + mw // 2 - 14}" y="{my + mh}" width="28" height="8" fill="#252B38"/>
  <rect x="{mx + mw // 2 - 28}" y="{my + mh + 6}" width="56" height="4" fill="#3B4252"/>
  <!-- Terminal screen -->
  <rect x="{screen_x}" y="{screen_y}" width="{screen_w}" height="{screen_h}" fill="#090D16"/>
  <rect x="{screen_x}" y="{screen_y}" width="{screen_w}" height="{header_h}" fill="#141C2B"/>
  <rect x="{screen_x + 5}" y="{screen_y + 4}" width="5" height="5" fill="#FF5F56"/>
  <rect x="{screen_x + 13}" y="{screen_y + 4}" width="5" height="5" fill="#FFBD2E"/>
  <rect x="{screen_x + 21}" y="{screen_y + 4}" width="5" height="5" fill="#27C93F"/>
  <text x="{screen_x + 32}" y="{screen_y + 9.5}" fill="#8B949E" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="7.2">git log --oneline ({esc(GITHUB_USER)})</text>
  <g clip-path="url(#termClip)">
    <g style="animation: logScroll {max(12, len(commits) * 3)}s linear infinite;">
      {''.join(rows_svg)}
    </g>
  </g>
  <!-- Bottom prompt with blinking cursor -->
  <rect x="{screen_x}" y="{screen_y + screen_h - 10}" width="{screen_w}" height="10" fill="#0E1525"/>
  <text shape-rendering="geometricPrecision" x="{screen_x + 5}" y="{screen_y + screen_h - 2.5}" fill="#39FF14" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="7.2">$ git status — clean</text>
  <rect class="cursor-blink" x="{screen_x + 104}" y="{screen_y + screen_h - 8}" width="4.5" height="6.5" fill="#39FF14"/>
  <!-- Subtle CRT scanlines -->
  <rect x="{screen_x}" y="{screen_y + 18}" width="{screen_w}" height="1" fill="#FFFFFF" opacity="0.035"/>
  <rect x="{screen_x}" y="{screen_y + 34}" width="{screen_w}" height="1" fill="#FFFFFF" opacity="0.035"/>
  <rect x="{screen_x}" y="{screen_y + 50}" width="{screen_w}" height="1" fill="#FFFFFF" opacity="0.035"/>
  <rect x="{screen_x}" y="{screen_y + 66}" width="{screen_w}" height="1" fill="#FFFFFF" opacity="0.035"/>"""


def build_svg(weather: dict[str, Any], gh: dict[str, Any], local_now: datetime) -> str:
    hh = local_now.strftime("%H")
    mm = local_now.strftime("%M")
    updated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    status_cond = f"{weather['temp_c']}°C {weather['label']}"
    status_right = f"{len(gh['commits'])} commits · {gh['public_repos']} repos · {updated_utc}"

    window_svg = build_window_scene(weather)
    shelf_svg = build_bookshelf(gh["langs"])
    monitor_svg = build_monitor_terminal(gh["commits"])

    return f"""<svg width="960" height="440" viewBox="0 0 960 440" fill="none" xmlns="http://www.w3.org/2000/svg">
  <title>{esc(GITHUB_USER)} — Animated Pixel-Art Tiny Room</title>
  <defs>
    <clipPath id="frameClip">
      <rect x="1" y="1" width="958" height="438" rx="13"/>
    </clipPath>
    <radialGradient id="lampCone" cx="0.5" cy="0.2" r="0.8">
      <stop offset="0%" stop-color="#FFB454" stop-opacity="0.30"/>
      <stop offset="65%" stop-color="#FFB454" stop-opacity="0.07"/>
      <stop offset="100%" stop-color="#FFB454" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="topAccent" x1="0" y1="0" x2="960" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#D61F26"/>
      <stop offset="35%" stop-color="#E6B84C"/>
      <stop offset="65%" stop-color="#39FF14"/>
      <stop offset="100%" stop-color="#00F5D4"/>
    </linearGradient>
    <style>
      .cursor-blink {{ animation: blink 1.05s steps(1) infinite; }}
      .colon-blink  {{ animation: blink 1.4s steps(1) infinite; }}
      .led-a        {{ animation: ledBlink 1.3s steps(1) infinite; }}
      .led-b        {{ animation: ledBlink 2.1s steps(1) 0.5s infinite; }}
      .led-c        {{ animation: ledBlink 0.9s steps(1) 0.2s infinite; }}
      .lamp-pulse   {{ animation: lampGlow 3.6s ease-in-out infinite; }}
      .omni-pulse   {{ animation: omniGlow 2.4s ease-in-out infinite; }}
      .flame-flicker {{ animation: flicker 0.9s ease-in-out infinite alternate; transform-box: fill-box; transform-origin: center bottom; }}
      .steam-1      {{ animation: steamRise 3.2s ease-out infinite; transform-box: fill-box; }}
      .steam-2      {{ animation: steamRise 3.2s ease-out 1.0s infinite; transform-box: fill-box; }}
      .steam-3      {{ animation: steamRise 3.2s ease-out 2.0s infinite; transform-box: fill-box; }}
      .plant-sway   {{ animation: sway 4.5s ease-in-out infinite; transform-box: fill-box; transform-origin: center bottom; }}
      .star-a       {{ animation: twinkle 2.8s ease-in-out infinite; }}
      .star-b       {{ animation: twinkle 3.6s ease-in-out 0.9s infinite; }}
      .star-c       {{ animation: twinkle 2.3s ease-in-out 1.5s infinite; }}
      .sun-pulse    {{ animation: omniGlow 4.2s ease-in-out infinite; }}
      .cloud-slow   {{ animation: cloudDrift 18s ease-in-out infinite alternate; }}
      .cloud-fast   {{ animation: cloudDrift 11s ease-in-out infinite alternate-reverse; }}
      .rain-a       {{ animation: rainFall 0.9s linear infinite; }}
      .rain-b       {{ animation: rainFall 1.05s linear 0.4s infinite; }}
      .flash        {{ animation: lightning 7s linear infinite; }}
      .tt-ball      {{ animation: ttBounce 1.9s linear infinite; }}
      .tt-shadow    {{ animation: ttShadow 1.9s linear infinite; transform-box: fill-box; transform-origin: center center; }}
      .seam-spin    {{ animation: seamGlint 2.6s ease-in-out infinite; }}

      @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0.1; }} }}
      @keyframes ledBlink {{ 0%, 60% {{ opacity: 1; }} 61%, 100% {{ opacity: 0.22; }} }}
      @keyframes lampGlow {{ 0%, 100% {{ opacity: 0.82; }} 50% {{ opacity: 1.0; }} }}
      @keyframes omniGlow {{ 0%, 100% {{ opacity: 0.72; }} 50% {{ opacity: 1.0; }} }}
      @keyframes flicker {{ 0% {{ transform: translateY(0px) scaleY(1); }} 100% {{ transform: translateY(-1px) scaleY(1.12); }} }}
      @keyframes steamRise {{
        0%   {{ transform: translateY(0px); opacity: 0; }}
        20%  {{ opacity: 0.65; }}
        100% {{ transform: translateY(-18px) translateX(3px); opacity: 0; }}
      }}
      @keyframes sway {{ 0%, 100% {{ transform: rotate(-1.5deg); }} 50% {{ transform: rotate(1.5deg); }} }}
      @keyframes twinkle {{ 0%, 100% {{ opacity: 0.95; }} 50% {{ opacity: 0.2; }} }}
      @keyframes cloudDrift {{ 0% {{ transform: translateX(-8px); }} 100% {{ transform: translateX(18px); }} }}
      @keyframes rainFall {{ 0% {{ transform: translateY(-10px); opacity: 0; }} 15% {{ opacity: 0.8; }} 100% {{ transform: translateY(68px) translateX(-12px); opacity: 0; }} }}
      @keyframes lightning {{ 0%, 92%, 96%, 100% {{ opacity: 0; }} 93% {{ opacity: 0.5; }} 94.5% {{ opacity: 0.15; }} }}
      @keyframes ttBounce {{
        0%   {{ transform: translate(0px, -18px); }}
        22%  {{ transform: translate(42px, 0px); }}
        50%  {{ transform: translate(96px, -32px); }}
        76%  {{ transform: translate(152px, 0px); }}
        100% {{ transform: translate(178px, -18px); }}
      }}
      @keyframes ttShadow {{
        0%, 100% {{ transform: translate(0px, 0px) scaleX(0.65); opacity: 0.25; }}
        22%      {{ transform: translate(42px, 0px) scaleX(1.1); opacity: 0.62; }}
        50%      {{ transform: translate(96px, 0px) scaleX(0.45); opacity: 0.18; }}
        76%      {{ transform: translate(152px, 0px) scaleX(1.1); opacity: 0.62; }}
      }}
      @keyframes seamGlint {{ 0%, 100% {{ opacity: 0.95; }} 50% {{ opacity: 0.35; }} }}
    </style>
  </defs>

  <!-- Outer GitHub-safe frame (crisp in both Light & Dark mode) -->
  <g clip-path="url(#frameClip)">
  <rect width="960" height="440" rx="14" fill="#0D1117"/>
  <rect x="0" y="1" width="960" height="4" fill="url(#topAccent)"/>

  <!-- Back wall & wainscoting -->
  <rect x="14" y="14" width="932" height="292" fill="#141925"/>
  <!-- Subtle pixel wall brick/panel pattern -->
  <rect x="14" y="14" width="932" height="220" fill="#161C2B" opacity="0.55"/>
  <rect x="14" y="234" width="932" height="4" fill="#232B3E"/>
  <rect x="14" y="238" width="932" height="68" fill="#111622"/>
  <rect x="14" y="300" width="932" height="6" fill="#2A201E"/>

  <!-- Warm wood floorboards -->
  <rect x="14" y="306" width="932" height="98" fill="#241B19"/>
  <rect x="14" y="324" width="932" height="2" fill="#1A1312"/>
  <rect x="14" y="346" width="932" height="2" fill="#1A1312"/>
  <rect x="14" y="368" width="932" height="2" fill="#1A1312"/>
  <rect x="14" y="390" width="932" height="2" fill="#1A1312"/>
  <rect x="120" y="306" width="2" height="18" fill="#1A1312"/>
  <rect x="340" y="306" width="2" height="18" fill="#1A1312"/>
  <rect x="590" y="306" width="2" height="18" fill="#1A1312"/>
  <rect x="810" y="306" width="2" height="18" fill="#1A1312"/>
  <rect x="210" y="326" width="2" height="20" fill="#1A1312"/>
  <rect x="460" y="326" width="2" height="20" fill="#1A1312"/>
  <rect x="720" y="326" width="2" height="20" fill="#1A1312"/>

  <!-- Rug with RCB Red & Gold trim -->
  <rect x="276" y="352" width="388" height="44" fill="#1A1D29"/>
  <rect x="280" y="356" width="380" height="36" fill="none" stroke="#D61F26" stroke-width="2"/>
  <rect x="284" y="360" width="372" height="28" fill="none" stroke="#E6B84C" stroke-width="1" opacity="0.8"/>

  <!-- ==================== 1. WALL CLOCK (IST) ==================== -->
  <rect x="38" y="34" width="128" height="44" rx="4" fill="#0B0F17" stroke="#30363D" stroke-width="2"/>
  <rect x="42" y="38" width="120" height="36" fill="#060A10"/>
  <text x="53" y="65" fill="#39FF14" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="22" font-weight="800">{hh}</text>
  <text class="colon-blink" x="81" y="64" fill="#00F5D4" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="21" font-weight="800">:</text>
  <text x="92" y="65" fill="#39FF14" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="22" font-weight="800">{mm}</text>
  <text x="129" y="54" fill="#8B949E" font-family="ui-monospace, Menlo, monospace" font-size="8.5" font-weight="700">IST</text>
  <text x="129" y="65" fill="#E6B84C" font-family="ui-monospace, Menlo, monospace" font-size="6.8">UTC+5:30</text>

  <!-- ==================== 2. RCB #18 JERSEY & POSTER ==================== -->
  <!-- Wooden wall peg & hanger -->
  <rect x="97" y="92" width="6" height="8" fill="#6D4F44"/>
  <polygon points="100,98 70,114 130,114" fill="none" stroke="#9C7A63" stroke-width="2"/>
  <!-- Jersey shadow -->
  <rect x="64" y="114" width="80" height="106" fill="#070A10" opacity="0.45"/>
  <!-- Jersey body (RCB Red + Matte Black sleeves/sides + Gold #18) -->
  <rect x="50" y="116" width="22" height="38" fill="#111318"/>
  <rect x="128" y="116" width="22" height="38" fill="#111318"/>
  <rect x="50" y="150" width="22" height="4" fill="#E6B84C"/>
  <rect x="128" y="150" width="22" height="4" fill="#E6B84C"/>
  <rect x="66" y="114" width="68" height="102" fill="#D61F26"/>
  <!-- Black shoulder yoke & side stripes -->
  <rect x="66" y="114" width="68" height="18" fill="#111318"/>
  <rect x="66" y="132" width="8" height="84" fill="#111318"/>
  <rect x="126" y="132" width="8" height="84" fill="#111318"/>
  <rect x="74" y="132" width="2" height="84" fill="#E6B84C"/>
  <rect x="124" y="132" width="2" height="84" fill="#E6B84C"/>
  <!-- Gold collar & hem -->
  <rect x="86" y="114" width="28" height="6" fill="#E6B84C"/>
  <rect x="90" y="114" width="20" height="4" fill="#141925"/>
  <rect x="66" y="212" width="68" height="4" fill="#E6B84C"/>
  <text x="100" y="148" text-anchor="middle" fill="#FFE082" font-family="ui-monospace, Menlo, monospace" font-size="8.5" font-weight="800" letter-spacing="1">KOHLI</text>
  <text x="100" y="191" text-anchor="middle" fill="#E6B84C" font-family="ui-monospace, Menlo, monospace" font-size="38" font-weight="900">18</text>
  <text x="100" y="206" text-anchor="middle" fill="#FFFFFF" font-family="ui-monospace, Menlo, monospace" font-size="6.8" letter-spacing="1" opacity="0.88">RCB</text>

  <!-- Mini Cricket Scoreboard / Poster -->
  <rect x="180" y="38" width="110" height="68" fill="#0B0F17" stroke="#E6B84C" stroke-width="2"/>
  <rect x="184" y="42" width="102" height="16" fill="#D61F26"/>
  <text x="235" y="53" text-anchor="middle" fill="#FFF3B0" font-family="ui-monospace, Menlo, monospace" font-size="9" font-weight="800">RCB  •  #18</text>
  <text x="235" y="72" text-anchor="middle" fill="#E6EDF3" font-family="ui-monospace, Menlo, monospace" font-size="8.5" font-weight="700">SPIN ALL-RNDR</text>
  <line x1="190" y1="80" x2="280" y2="80" stroke="#30363D" stroke-width="1"/>
  <text x="235" y="92" text-anchor="middle" fill="#39FF14" font-family="ui-monospace, Menlo, monospace" font-size="7.5">18.0 OV  ·  0 WKT</text>
  <text x="235" y="102" text-anchor="middle" fill="#8B949E" font-family="ui-monospace, Menlo, monospace" font-size="6.2">EE SALA CUP NAMDE</text>

  <!-- ==================== 3. TROPHY SHELF & LANGUAGE BOOKSHELF ==================== -->
  {shelf_svg}

  <!-- ==================== 4. LIVE WEATHER WINDOW (GUWAHATI) ==================== -->
  {window_svg}

  <!-- ==================== 5. DESK & SETUP ==================== -->
  <!-- Lamp warm cone (behind monitor edge / over desk left) -->
  <polygon class="lamp-pulse" points="308,224 342,224 378,292 276,292" fill="url(#lampCone)"/>

  <!-- Desk surface & legs -->
  <rect x="282" y="294" width="376" height="10" fill="#4E362C" stroke="#221713" stroke-width="1"/>
  <rect x="284" y="294" width="372" height="2" fill="#785647"/>
  <rect x="292" y="304" width="12" height="72" fill="#2F211B"/>
  <rect x="636" y="304" width="12" height="72" fill="#2F211B"/>
  <rect x="304" y="304" width="332" height="8" fill="#1E1512" opacity="0.65"/>

  <!-- Mini ITX PC tower under desk right -->
  <rect x="594" y="316" width="38" height="58" fill="#141923" stroke="#30363D" stroke-width="1.5"/>
  <rect x="600" y="324" width="26" height="20" fill="#0B0F17"/>
  <rect class="led-b" x="604" y="328" width="18" height="2" fill="#39FF14"/>
  <rect class="led-a" x="604" y="334" width="18" height="2" fill="#00F5D4"/>
  <rect x="602" y="358" width="4" height="4" fill="#D61F26"/>

  <!-- Desk Lamp (left) -->
  <rect x="294" y="286" width="26" height="8" fill="#2B3242"/>
  <rect x="304" y="232" width="4" height="54" fill="#64748B"/>
  <polygon points="300,224 334,218 338,232 296,234" fill="#334155"/>
  <rect x="306" y="232" width="24" height="4" fill="#FFB454"/>

  <!-- Steaming coffee / chai mug -->
  <g>
    <rect x="326" y="274" width="16" height="20" fill="#E6EDF3"/>
    <rect x="326" y="281" width="16" height="4" fill="#D61F26"/>
    <rect x="342" y="278" width="5" height="10" fill="none" stroke="#E6EDF3" stroke-width="2"/>
    <rect x="328" y="275" width="12" height="3" fill="#5A3921"/>
    <rect class="steam-1" x="329" y="266" width="3" height="6" fill="#CBD5E1"/>
    <rect class="steam-2" x="334" y="263" width="3" height="7" fill="#CBD5E1"/>
    <rect class="steam-3" x="339" y="266" width="3" height="6" fill="#CBD5E1"/>
  </g>

  <!-- Monitor Terminal (live git log commits) -->
  {monitor_svg}

  <!-- Glowing Omnitrix watch / coaster on desk -->
  <g transform="translate(588, 274)">
    <rect x="0" y="14" width="24" height="6" fill="#111827"/>
    <circle class="omni-pulse" cx="12" cy="10" r="10" fill="#0B1610" stroke="#39FF14" stroke-width="1.8"/>
    <polygon points="7,5 17,5 12,10" fill="#39FF14"/>
    <polygon points="7,15 17,15 12,10" fill="#39FF14"/>
    <polygon points="5,6 10,10 5,14" fill="#0B1610"/>
    <polygon points="19,6 14,10 19,14" fill="#0B1610"/>
  </g>

  <!-- Cyber Router (blinking LEDs) -->
  <rect x="556" y="280" width="30" height="14" fill="#1E2433" stroke="#334155" stroke-width="1"/>
  <rect x="562" y="268" width="2" height="12" fill="#475569"/>
  <rect x="578" y="268" width="2" height="12" fill="#475569"/>
  <rect class="led-a" x="560" y="285" width="3" height="3" fill="#39FF14"/>
  <rect class="led-b" x="566" y="285" width="3" height="3" fill="#00F5D4"/>
  <rect class="led-c" x="572" y="285" width="3" height="3" fill="#FFB454"/>
  <rect x="578" y="285" width="3" height="3" fill="#D61F26"/>

  <!-- Potted Pixel Plant -->
  <g class="plant-sway">
    <rect x="628" y="254" width="8" height="16" fill="#22C55E"/>
    <rect x="620" y="258" width="8" height="8" fill="#16A34A"/>
    <rect x="636" y="256" width="8" height="10" fill="#15803D"/>
    <rect x="624" y="248" width="6" height="8" fill="#4ADE80"/>
    <rect x="634" y="246" width="6" height="10" fill="#22C55E"/>
  </g>
  <polygon points="620,274 644,274 640,294 624,294" fill="#B85A3A"/>
  <rect x="618" y="272" width="28" height="4" fill="#C96B49"/>

  <!-- Keyboard & Mouse -->
  <rect x="404" y="290" width="106" height="5" fill="#1F2430" stroke="#3B4252" stroke-width="1"/>
  <rect x="410" y="291" width="94" height="2" fill="#00F5D4" opacity="0.55"/>
  <rect x="520" y="290" width="12" height="5" rx="2" fill="#252B38" stroke="#475569" stroke-width="1"/>

  <!-- Office / Gaming Chair -->
  <rect x="436" y="308" width="56" height="44" rx="5" fill="#202636" stroke="#334155" stroke-width="1.5"/>
  <rect x="442" y="314" width="44" height="32" fill="#181D2B"/>
  <rect x="446" y="318" width="4" height="24" fill="#D61F26"/>
  <rect x="478" y="318" width="4" height="24" fill="#D61F26"/>
  <rect x="428" y="352" width="72" height="10" rx="2" fill="#252C3E"/>
  <rect x="460" y="362" width="8" height="18" fill="#475569"/>
  <rect x="440" y="378" width="48" height="4" fill="#334155"/>
  <rect x="438" y="382" width="6" height="5" fill="#111827"/>
  <rect x="484" y="382" width="6" height="5" fill="#111827"/>

  <!-- ==================== 6. CRICKET CORNER (FLOOR) ==================== -->
  <!-- 3 Wooden Stumps + Bails -->
  <rect x="92" y="248" width="7" height="96" fill="#D6B07B" stroke="#7A5A34" stroke-width="1"/>
  <rect x="108" y="248" width="7" height="96" fill="#E0BC88" stroke="#7A5A34" stroke-width="1"/>
  <rect x="124" y="248" width="7" height="96" fill="#D6B07B" stroke="#7A5A34" stroke-width="1"/>
  <rect x="92" y="244" width="19" height="4" fill="#F2D09B"/>
  <rect x="112" y="244" width="19" height="4" fill="#F2D09B"/>
  <ellipse cx="111" cy="346" rx="26" ry="4" fill="#0A0E14" opacity="0.55"/>

  <!-- Batting Gloves on floor -->
  <rect x="34" y="324" width="24" height="22" rx="4" fill="#F1F5F9" stroke="#94A3B8" stroke-width="1"/>
  <rect x="34" y="324" width="24" height="6" fill="#D61F26"/>
  <rect x="38" y="330" width="4" height="12" fill="#E6B84C"/>
  <rect x="60" y="328" width="22" height="20" rx="4" fill="#F1F5F9" stroke="#94A3B8" stroke-width="1"/>
  <rect x="60" y="328" width="22" height="5" fill="#D61F26"/>

  <!-- Cricket Helmet (RCB matte black/red + steel grille) -->
  <g transform="translate(148, 306)">
    <ellipse cx="22" cy="40" rx="22" ry="3.5" fill="#0A0E14" opacity="0.55"/>
    <rect x="4" y="4" width="38" height="30" rx="12" fill="#141821" stroke="#D61F26" stroke-width="2"/>
    <rect x="2" y="20" width="44" height="5" fill="#D61F26"/>
    <rect x="20" y="19" width="20" height="19" fill="none" stroke="#94A3B8" stroke-width="1.5"/>
    <line x1="20" y1="26" x2="40" y2="26" stroke="#94A3B8" stroke-width="1.2"/>
    <line x1="20" y1="32" x2="40" y2="32" stroke="#94A3B8" stroke-width="1.2"/>
    <line x1="28" y1="19" x2="28" y2="38" stroke="#94A3B8" stroke-width="1.2"/>
    <rect x="11" y="10" width="10" height="4" fill="#E6B84C" opacity="0.85"/>
  </g>

  <!-- Red Leather Cricket Ball (spin seam highlight!) -->
  <g transform="translate(204, 330)">
    <ellipse cx="11" cy="24" rx="12" ry="3" fill="#0A0E14" opacity="0.6"/>
    <circle cx="11" cy="11" r="11" fill="#B81D24" stroke="#7F1016" stroke-width="1"/>
    <path class="seam-spin" d="M 3 16 Q 11 8 19 4" stroke="#F8FAFC" stroke-width="1.6" stroke-dasharray="2,2" fill="none"/>
    <rect x="6" y="4" width="4" height="3" fill="#FF8A8E" opacity="0.55"/>
  </g>

  <!-- Cricket Bat leaning against desk (English willow + RCB red/gold grip) -->
  <g transform="translate(0, 14) rotate(13 268 332)">
    <ellipse cx="264" cy="336" rx="16" ry="3" fill="#0A0E14" opacity="0.55"/>
    <rect x="260" y="196" width="8" height="42" fill="#D61F26"/>
    <rect x="260" y="196" width="8" height="6" fill="#E6B84C"/>
    <rect x="260" y="210" width="8" height="3" fill="#111318"/>
    <rect x="260" y="220" width="8" height="3" fill="#111318"/>
    <rect x="260" y="230" width="8" height="3" fill="#E6B84C"/>
    <rect x="251" y="238" width="26" height="96" rx="2" fill="#E6C38A" stroke="#9E7642" stroke-width="1.2"/>
    <rect x="262" y="238" width="4" height="90" fill="#F0D4A3" opacity="0.8"/>
    <rect x="251" y="280" width="26" height="10" fill="#111318"/>
    <text x="264" y="288" text-anchor="middle" fill="#E6B84C" font-family="ui-monospace, Menlo, monospace" font-size="7.0" font-weight="800">18</text>
  </g>

  <!-- ==================== 7. MINI TABLE TENNIS TABLE (REPLACES CAT) ==================== -->
  <!-- Floor shadow -->
  <ellipse cx="800" cy="368" rx="116" ry="9" fill="#090D14" opacity="0.6"/>
  <!-- Legs -->
  <rect x="694" y="302" width="8" height="62" fill="#1E293B"/>
  <rect x="724" y="302" width="6" height="52" fill="#111827"/>
  <rect x="894" y="302" width="8" height="62" fill="#1E293B"/>
  <rect x="866" y="302" width="6" height="52" fill="#111827"/>
  <rect x="694" y="340" width="208" height="4" fill="#334155"/>

  <!-- Tabletop (tournament blue, slight 3/4 view) -->
  <polygon points="704,250 896,250 924,300 676,300" fill="#1D5FA8" stroke="#E6EDF3" stroke-width="2.5"/>
  <!-- Center white line -->
  <line x1="704" y1="275" x2="896" y2="275" stroke="#E6EDF3" stroke-width="1.8" opacity="0.9"/>
  <!-- Table side apron -->
  <rect x="676" y="300" width="248" height="8" fill="#0F3560"/>
  <rect x="676" y="306" width="248" height="2" fill="#E6B84C" opacity="0.65"/>

  <!-- Mesh Net across center -->
  <rect x="798" y="232" width="4" height="68" fill="#475569"/>
  <rect x="794" y="234" width="12" height="64" fill="#E2E8F0" opacity="0.22"/>
  <line x1="800" y1="232" x2="800" y2="300" stroke="#F8FAFC" stroke-width="1.5"/>
  <line x1="794" y1="242" x2="806" y2="242" stroke="#CBD5E1" stroke-width="0.8"/>
  <line x1="794" y1="254" x2="806" y2="254" stroke="#CBD5E1" stroke-width="0.8"/>
  <line x1="794" y1="266" x2="806" y2="266" stroke="#CBD5E1" stroke-width="0.8"/>
  <line x1="794" y1="278" x2="806" y2="278" stroke="#CBD5E1" stroke-width="0.8"/>
  <line x1="794" y1="290" x2="806" y2="290" stroke="#CBD5E1" stroke-width="0.8"/>
  <rect x="796" y="228" width="8" height="5" fill="#94A3B8"/>

  <!-- Red & Black Shakehand TT Paddle resting on left edge -->
  <g transform="rotate(-24 720 278)">
    <rect x="716" y="282" width="6" height="18" fill="#D4A373" stroke="#7F5539" stroke-width="1"/>
    <ellipse cx="719" cy="272" rx="13" ry="12" fill="#D61F26" stroke="#111318" stroke-width="2"/>
    <rect x="711" y="266" width="6" height="3" fill="#FF8A8E" opacity="0.6"/>
  </g>

  <!-- Animated bouncing orange TT ball + shadow -->
  <ellipse class="tt-shadow" cx="712" cy="278" rx="6" ry="2.2" fill="#090D14"/>
  <g class="tt-ball">
    <circle cx="712" cy="272" r="5" fill="#FF922B" stroke="#D9480F" stroke-width="0.8"/>
    <rect x="709" y="269" width="3" height="2" fill="#FFE8CC"/>
  </g>

  <!-- Small label plaque under TT table -->
  <rect x="752" y="376" width="96" height="15" rx="3" fill="#0B0F17" stroke="#30363D" stroke-width="1"/>
  <text x="800" y="386.5" text-anchor="middle" fill="#7DD3FC" font-family="ui-monospace, Menlo, monospace" font-size="7.5" font-weight="700">@shounak_TT</text>

  <!-- ==================== 8. BOTTOM LIVE STATUS BAR ==================== -->
  <rect x="1" y="405" width="958" height="34" rx="0" fill="#090D13"/>
  <line x1="1" y1="405" x2="959" y2="405" stroke="#30363D" stroke-width="1"/>
  <rect class="led-a" x="22" y="418" width="8" height="8" rx="4" fill="#39FF14"/>
  <text x="38" y="426" fill="#E6EDF3" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="10.5" font-weight="700">{esc(CITY.upper())} · {esc(status_cond)}</text>
  <text x="275" y="426" fill="#30363D" font-family="ui-monospace, Menlo, monospace" font-size="11">|</text>
  <text x="292" y="426" fill="#00F5D4" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="10.5" font-weight="700">IST {hh}:{mm}</text>
  <text x="378" y="426" fill="#30363D" font-family="ui-monospace, Menlo, monospace" font-size="11">|</text>
  <text x="395" y="426" fill="#E6B84C" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="10">RCB #18 · TT · OMNITRIX</text>
  <text x="938" y="426" text-anchor="end" fill="#8B949E" font-family="ui-monospace, Menlo, Consolas, monospace" font-size="9.5">{esc(status_right)}</text>
  </g>
  <rect x="1" y="1" width="958" height="438" rx="13" fill="none" stroke="#30363D" stroke-width="2"/>
</svg>
"""


def main() -> None:
    local_now = get_local_now()
    weather = fetch_weather(local_now)
    gh = fetch_github_data()
    svg = build_svg(weather, gh, local_now)
    OUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    OUT_SVG.write_text(svg, encoding="utf-8")
    print(
        f"Generated {OUT_SVG} ({len(svg):,} bytes) | "
        f"Weather: {CITY} {weather['temp_c']}C {weather['label']} (day={weather['is_day']}, live={weather['live']}) | "
        f"IST: {local_now.strftime('%H:%M')} | "
        f"GitHub: {len(gh['commits'])} commits, {len(gh['langs'])} langs, live={gh['live']}"
    )


if __name__ == "__main__":
    main()
