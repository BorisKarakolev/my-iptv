#!/usr/bin/env python3
"""Build a personal M3U playlist from iptv-org lists.

Each source becomes its own group (folder) in the TV app.
Edit SOURCES to add or remove countries/categories.
"""
import re
import sys
import urllib.request

BASE = "https://iptv-org.github.io/iptv"

# (group name shown on TV, iptv-org playlist path[, only these channel countries])
CATEGORY_COUNTRIES = {"mk", "us", "uk", "dk", "rs", "ru"}
SOURCES = [
    ("Bulgaria", "countries/bg.m3u"),
    ("Macedonia", "countries/mk.m3u"),
    ("Serbia", "countries/rs.m3u"),
    ("Denmark", "countries/dk.m3u"),
    ("UK", "countries/uk.m3u"),
    ("USA", "countries/us.m3u"),
    ("Russia", "countries/ru.m3u"),
    ("Spain", "countries/es.m3u"),
    ("Movies", "categories/movies.m3u", CATEGORY_COUNTRIES),
    ("Sports", "categories/sports.m3u", CATEGORY_COUNTRIES),
    ("Cartoons", "categories/animation.m3u", CATEGORY_COUNTRIES),
    ("Cartoons", "categories/kids.m3u", CATEGORY_COUNTRIES),
]

# Quality: drop streams below this height (e.g. 360p). Unknown resolution is kept.
MIN_HEIGHT = 480
# Geo-blocked channels (marked "[Geo-blocked]" by iptv-org) only work with a VPN
# in the channel's country. True = remove them, False = keep them.
SKIP_GEO_BLOCKED = False

GROUP_RE = re.compile(r'group-title="[^"]*"')
TVG_ID_RE = re.compile(r'tvg-id="([^"@]*)')
COUNTRY_RE = re.compile(r'tvg-id="[^"]*\.([a-z]{2})(?:@[^"]*)?"')
HEIGHT_RE = re.compile(r"\((\d{3,4})[pi]\)")
TAGS_RE = re.compile(r"\s*(\(\d{3,4}[pi]\)|\[[^\]]*\])")


def height(name):
    m = HEIGHT_RE.search(name)
    return int(m.group(1)) if m else 0


def channel_key(extinf, name):
    """Same channel = same tvg-id (ignoring @SD/@HD feed), else same cleaned name."""
    m = TVG_ID_RE.search(extinf)
    if m and m.group(1):
        return m.group(1).lower()
    return TAGS_RE.sub("", name).strip().lower()


def fetch(path):
    req = urllib.request.Request(f"{BASE}/{path}", headers={"User-Agent": "playlist-builder"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def parse(text):
    """Yield (extinf_line, extra_option_lines, url) for each channel."""
    extinf, extras = None, []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#EXTM3U"):
            continue
        if line.startswith("#EXTINF"):
            extinf, extras = line, []
        elif line.startswith("#"):
            if extinf:
                extras.append(line)
        elif extinf:
            yield extinf, extras, line
            extinf, extras = None, []


def set_group(extinf, group):
    tag = f'group-title="{group}"'
    if GROUP_RE.search(extinf):
        return GROUP_RE.sub(tag, extinf, count=1)
    # insert before the ",Channel Name" part
    head, sep, name = extinf.partition(",")
    return f"{head} {tag}{sep}{name}"


def main(out="playlist.m3u"):
    # group -> channel key -> best entry; a channel may appear in several groups
    groups = {}
    dropped = {"low quality": 0, "geo-blocked": 0, "duplicate": 0, "other country": 0}
    for group, path, *only in SOURCES:
        countries = only[0] if only else None
        try:
            text = fetch(path)
        except Exception as e:
            print(f"WARN: could not fetch {path}: {e}", file=sys.stderr)
            continue
        best = groups.setdefault(group, {})
        for extinf, extras, url in parse(text):
            name = extinf.rpartition(",")[2]
            if countries:
                m = COUNTRY_RE.search(extinf)
                if not m or m.group(1) not in countries:
                    dropped["other country"] += 1
                    continue
            h = height(name)
            if h and h < MIN_HEIGHT:
                dropped["low quality"] += 1
                continue
            if SKIP_GEO_BLOCKED and "[Geo-blocked]" in name:
                dropped["geo-blocked"] += 1
                continue
            key = channel_key(extinf, name)
            # prefer higher resolution, then streams that are 24/7 and not geo-blocked
            score = (h, "[Not 24/7]" not in name, "[Geo-blocked]" not in name)
            if key in best:
                dropped["duplicate"] += 1
                if score <= best[key][0]:
                    continue
            best[key] = (score, name, [set_group(extinf, group), *extras, url])

    lines = ["#EXTM3U"]
    counts = {}
    for group, best in groups.items():
        for _, _, entry in sorted(best.values(), key=lambda e: e[1].lower()):
            lines += entry
        if best:
            counts[group] = len(best)
    print("Dropped:", ", ".join(f"{n} {k}" for k, n in dropped.items()))
    if not counts:
        sys.exit("ERROR: no channels fetched, not overwriting playlist")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for g, n in counts.items():
        print(f"{g:10} {n:5} channels")
    print(f"{'TOTAL':10} {sum(counts.values()):5} -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
