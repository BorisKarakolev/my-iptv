#!/usr/bin/env python3
"""Build a personal M3U playlist from iptv-org lists.

Each source becomes its own group (folder) in the TV app.
Edit SOURCES to add or remove countries/categories.
"""
import re
import sys
import urllib.request

BASE = "https://iptv-org.github.io/iptv"

# (group name shown on TV, iptv-org playlist path)
SOURCES = [
    ("Bulgaria", "countries/bg.m3u"),
    ("Macedonia", "countries/mk.m3u"),
    ("Serbia", "countries/rs.m3u"),
    ("Denmark", "countries/dk.m3u"),
    ("UK", "countries/uk.m3u"),
    ("USA", "countries/us.m3u"),
    ("Russia", "countries/ru.m3u"),
    ("Spain", "countries/es.m3u"),
    ("Movies", "categories/movies.m3u"),
    ("Sports", "categories/sports.m3u"),
    ("Cartoons", "categories/animation.m3u"),
    ("Cartoons", "categories/kids.m3u"),
]

GROUP_RE = re.compile(r'group-title="[^"]*"')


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
    seen = set()  # (group, url) - same channel may appear in several groups
    lines = ["#EXTM3U"]
    counts = {}
    for group, path in SOURCES:
        try:
            text = fetch(path)
        except Exception as e:
            print(f"WARN: could not fetch {path}: {e}", file=sys.stderr)
            continue
        for extinf, extras, url in parse(text):
            if (group, url) in seen:
                continue
            seen.add((group, url))
            lines += [set_group(extinf, group), *extras, url]
            counts[group] = counts.get(group, 0) + 1
    if not counts:
        sys.exit("ERROR: no channels fetched, not overwriting playlist")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for g, n in counts.items():
        print(f"{g:10} {n:5} channels")
    print(f"{'TOTAL':10} {sum(counts.values()):5} -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
