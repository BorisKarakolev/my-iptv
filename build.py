#!/usr/bin/env python3
"""Build a personal M3U playlist from free, legal channel lists.

Sources:
  - iptv-org      https://github.com/iptv-org/iptv   (big, community list)
  - Free-TV/IPTV  https://github.com/Free-TV/IPTV    (smaller, curated, HD-focused)

Each folder on the TV is filled from both sources; when the same channel is in
several places, only the best stream is kept. Edit the settings below.
"""
import re
import sys
from pathlib import Path
import urllib.request

IPTV_ORG = "https://iptv-org.github.io/iptv"
FREE_TV = "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"

# Country folders: folder name -> (iptv-org country code, Free-TV group name)
COUNTRIES = {
    "Macedonia": ("mk", "North Macedonia"),
    "Serbia": ("rs", "Serbia"),
    "Denmark": ("dk", "Denmark"),
    "UK": ("uk", "UK"),
    "USA": ("us", "USA"),
    "Russia": ("ru", "Russia"),
    "Spain": ("es", "Spain"),
}

# Category folders: (folder name, iptv-org category). Only channels from
# CATEGORY_COUNTRIES are kept in these.
CATEGORIES = [
    ("Movies", "movies"),
    ("Sports", "sports"),
    ("Cartoons", "animation"),
    ("Cartoons", "kids"),
]
CATEGORY_COUNTRIES = {"mk", "us", "uk", "dk", "rs", "ru"}
# Extra channels kept in the category folders whatever their country (tvg-id).
EXTRA_CHANNELS = {
    # Sports
    "Africa24Sport.fr@SD",  # Africa 24 Sport (1080p)
    "CricketGold.au@SD",  # Cricket Gold (1080p)
    "DAZNDartsxPlutoTV.de@DACH",  # DAZN Darts x Pluto TV
    "DAZNHeldinnenxPlutoTV.de@DACH",  # DAZN Heldinnen x Pluto TV
    "ITVDeportes.mx@SD",  # ITV Deportes (720p)
    "InTrouble.nl@SD",  # InTrouble (1080p)
    "KTVSport.kw@SD",  # KTV Sport (1080p)
    "KTVSportPlus.kw@SD",  # KTV Sport Plus (1080p)
    "PlutoTVHandbollHighlights.se@SE",  # Pluto TV Handboll Highlights
    "PlutoTVHandbollLive.se@SE",  # Pluto TV Handboll Live
    "PlutoTVSport.de@IT",  # Pluto TV Sport (Germany)
    "WorldofFreesports.de@SD",  # World of Freesports (1080p)
    # Movies
    "PlutoTVKomedi.se@SE",  # Pluto TV Komedi
    "PlutoTVKomedie.se@NO",  # Pluto TV Komedie
    "PlutoTVKultfilmer.se@NO",  # Pluto TV Kultfilmer NO
    "PlutoTVKultfilmer.se@SE",  # Pluto TV Kultfilmer
    "PlutoTVRomantikk.se@NO",  # Pluto TV Romantikk
    # Cartoons
    "DrakeJosh.de@DACH",  # Drake & Josh
    "ETV2.ee@SD",  # ETV 2 (720p)
    "KiKA.de@SD",  # KiKA (1080p) [Not 24/7]
    "NickJrClub.de@DACH",  # Nick Jr. Club (Germany) (720p)
    "NickelodeonClassics.de@DACH",  # Nickelodeon Classics (720p)
    "PlutoTVKlassisketegnefilmer.se@NO",  # Pluto TV Klassiske tegnefilmer (720p)
    "PlutoTVStarTrekAnimation.de@DACH",  # Pluto TV Star Trek: Animation
    "PlutoTVSuperKids.de@FR",  # Pluto TV Super Kids
    "PlutoTVTecknadeklassiker.se@SE",  # Pluto TV Tecknade klassiker (720p)
    "PlutoTVTecknat.se@SE",  # Pluto TV Tecknat (720p)
    "PlutoTVToons.de@FR",  # Pluto TV Toons FR (720p)
    "SpongeBobSchwammkopf.de@DACH",  # SpongeBob Schwammkopf (720p)
    "SvampBobFyrkant.se@SE",  # SvampBob Fyrkant (720p)
    "TeenageMutantNinjaTurtles.de@IT",  # Teenage Mutant Ninja Turtles (720p)
    "ZooMoo.sg@SD",  # ZooMoo (1080p)
    "ducktv.sk@SD",  # ducktv (720p)
}

# Streams that don't work, one URL per line. Delete a line to bring one back.
# (The channel stays if another source has a different stream for it.)
DEAD_URLS_FILE = Path(__file__).with_name("dead_urls.txt")

# Quality: drop streams below this height (e.g. 576p). Unknown resolution is kept.
MIN_HEIGHT = 720
# Geo-blocked channels only work from (or with a VPN in) the channel's country.
# True = remove them, except channels from GEO_KEEP_COUNTRIES.
SKIP_GEO_BLOCKED = False
GEO_KEEP_COUNTRIES = {"dk", "mk"}  # Denmark: you live there; Macedonia: with VPN

GROUP_RE = re.compile(r'group-title="[^"]*"')
TVG_ID_RE = re.compile(r'tvg-id="([^"@]*)')
COUNTRY_RE = re.compile(r'tvg-id="[^"]*\.([a-z]{2})(?:@[^"]*)?"', re.I)
USER_AGENT_RE = re.compile(r'\s*(?:http-)?user-agent="([^"]*)"', re.I)
HEIGHT_RE = re.compile(r"\((\d{3,4})[pi]\)")
TAGS_RE = re.compile(r"\s*(\(\d{3,4}[pi]\)|\[[^\]]*\])")
CIRCLED_RE = re.compile(r"\s*[Ⓐ-Ⓩ]")  # Free-TV markers like Ⓢ Ⓖ Ⓨ
FREE_TV_HD_HEIGHT = 720  # Free-TV marks non-HD channels with Ⓢ; others are HD


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "playlist-builder"})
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


def attr(extinf, name):
    m = re.search(rf'{name}="([^"]*)"', extinf)
    return m.group(1) if m else ""


def set_group(extinf, group):
    tag = f'group-title="{group}"'
    if GROUP_RE.search(extinf):
        return GROUP_RE.sub(tag, extinf, count=1)
    head, sep, name = extinf.partition(",")
    return f"{head} {tag}{sep}{name}"


def move_user_agent(extinf, extras):
    """Keep the user agent only as #EXTVLCOPT: its comma ("KHTML, like Gecko")
    makes TV apps misread the name and group."""
    m = USER_AGENT_RE.search(extinf)
    if not m:
        return extinf, extras
    if not any(e.startswith("#EXTVLCOPT:http-user-agent=") for e in extras):
        extras = [*extras, f"#EXTVLCOPT:http-user-agent={m.group(1)}"]
    return USER_AGENT_RE.sub("", extinf), extras


def channel(extinf, extras, url, height, geo, part_time):
    extinf, extras = move_user_agent(extinf, extras)
    head, _, name = extinf.rpartition(",")
    return {"head": head, "name": name, "extras": extras, "url": url,
            "height": height, "geo": geo, "part_time": part_time}


def from_iptv_org(path):
    for extinf, extras, url in parse(fetch(f"{IPTV_ORG}/{path}")):
        name = extinf.rpartition(",")[2]
        m = HEIGHT_RE.search(name)
        yield channel(extinf, extras, url, int(m.group(1)) if m else 0,
                      "[Geo-blocked]" in name, "[Not 24/7]" in name)


def from_free_tv():
    """Return {Free-TV group: [channels]}; markers turned into iptv-org style."""
    groups = {}
    for extinf, extras, url in parse(fetch(FREE_TV)):
        if "youtube.com" in url or "youtu.be" in url:
            continue  # TV IPTV apps can't play YouTube pages
        head, _, name = extinf.rpartition(",")
        head = CIRCLED_RE.sub("", head)  # also in tvg-name
        geo = "Ⓖ" in name
        height = 0 if "Ⓢ" in name else FREE_TV_HD_HEIGHT
        clean = CIRCLED_RE.sub("", name).strip() + (" [Geo-blocked]" if geo else "")
        groups.setdefault(attr(extinf, "group-title"), []).append(
            channel(f"{head},{clean}", extras, url, height, geo, False))
    return groups


def key(ch):
    """Same channel = same tvg-id (ignoring @SD/@HD feed), else same cleaned name."""
    m = TVG_ID_RE.search(ch["head"])
    if m and m.group(1):
        return m.group(1).lower()
    return TAGS_RE.sub("", ch["name"]).strip().lower()


def score(ch):
    # higher resolution first, then 24/7 streams, then not geo-blocked
    return (ch["height"], not ch["part_time"], not ch["geo"])


def safe(label, fn, *args):
    try:
        return list(fn(*args))
    except Exception as e:
        print(f"WARN: could not fetch {label}: {e}", file=sys.stderr)
        return []


def main(out="playlist.m3u"):
    dead = set(DEAD_URLS_FILE.read_text().split()) if DEAD_URLS_FILE.exists() else set()
    dropped = {"not working": 0, "low quality": 0, "geo-blocked": 0, "duplicate": 0, "other country": 0}
    sources = {"iptv-org": 0, "Free-TV": 0}
    folders = {}  # folder -> {channel key: (channel, source)}

    def add(folder, channels, source, countries=None):
        best = folders.setdefault(folder, {})
        for ch in channels:
            m = COUNTRY_RE.search(ch["head"])
            country = m.group(1).lower() if m else ""
            wanted = attr(ch["head"], "tvg-id") in EXTRA_CHANNELS
            if countries and country not in countries and not wanted:
                dropped["other country"] += 1
                continue
            if ch["url"] in dead:
                dropped["not working"] += 1
                continue
            if ch["height"] and ch["height"] < MIN_HEIGHT:
                dropped["low quality"] += 1
                continue
            if SKIP_GEO_BLOCKED and ch["geo"] and country not in GEO_KEEP_COUNTRIES:
                dropped["geo-blocked"] += 1
                continue
            k = key(ch)
            if k in best:
                dropped["duplicate"] += 1
                if score(ch) <= score(best[k][0]):
                    continue  # ties keep the first one (Free-TV, it's curated)
            best[k] = (ch, source)

    free_tv = safe("Free-TV", lambda: from_free_tv().items())
    free_tv = dict(free_tv)
    for folder, (code, ft_group) in COUNTRIES.items():
        add(folder, free_tv.get(ft_group, []), "Free-TV")
        add(folder, safe(code, from_iptv_org, f"countries/{code}.m3u"), "iptv-org")
    for folder, cat in CATEGORIES:
        add(folder, safe(cat, from_iptv_org, f"categories/{cat}.m3u"), "iptv-org",
            CATEGORY_COUNTRIES)

    lines = ["#EXTM3U"]
    counts = {}
    for folder, best in folders.items():
        for ch, source in sorted(best.values(), key=lambda e: e[0]["name"].lower()):
            lines += [set_group(f"{ch['head']},{ch['name']}", folder), *ch["extras"], ch["url"]]
            sources[source] += 1
        if best:
            counts[folder] = len(best)
    if not counts:
        sys.exit("ERROR: no channels fetched, not overwriting playlist")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("Dropped:", ", ".join(f"{n} {k}" for k, n in dropped.items()))
    print("From:   ", ", ".join(f"{n} {k}" for k, n in sources.items()))
    for g, n in counts.items():
        print(f"{g:10} {n:5} channels")
    print(f"{'TOTAL':10} {sum(counts.values()):5} -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
