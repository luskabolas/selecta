#!/usr/bin/env python3
"""
Selecta — find tracks by an artist whose BPM is within a chosen range.

Uses the third-party `tidalapi` library, which talks to TIDAL's internal API
and exposes BPM / key / keyScale (the public openapi.tidal.com strips these).

Setup:
    pip install tidalapi

First run prints a tidal.com link — log in once with any TIDAL account
(free tier is fine for metadata). Token is cached at ~/.tidal-session.json
and refreshed automatically.

Usage:
    python3 selecta.py "Goldie" --bpm 170                 # default ±5 BPM
    python3 selecta.py "Pendulum" --bpm 174 --tolerance 8 # 166–182 BPM
    python3 selecta.py "Aphex Twin" --min-bpm 120 --max-bpm 135
    python3 selecta.py "Sub Focus" --bpm 170 --all        # show every track
    python3 selecta.py "Andy C" --bpm 175 --limit 500     # scan more deeply
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import tidalapi

SESSION_FILE = Path.home() / ".tidal-session.json"


def get_session() -> tidalapi.Session:
    s = tidalapi.Session()
    if SESSION_FILE.exists():
        try:
            data = json.loads(SESSION_FILE.read_text())
            expiry = (
                datetime.fromisoformat(data["expiry_time"])
                if data.get("expiry_time")
                else None
            )
            s.load_oauth_session(
                token_type=data["token_type"],
                access_token=data["access_token"],
                refresh_token=data.get("refresh_token"),
                expiry_time=expiry,
            )
            if s.check_login():
                return s
        except (KeyError, ValueError, json.JSONDecodeError):
            pass  # fall through to interactive login

    print("# logging into TIDAL — open the URL below in a browser", file=sys.stderr)
    s.login_oauth_simple()
    SESSION_FILE.write_text(
        json.dumps(
            {
                "token_type": s.token_type,
                "access_token": s.access_token,
                "refresh_token": s.refresh_token,
                "expiry_time": s.expiry_time.isoformat() if s.expiry_time else None,
            }
        )
    )
    SESSION_FILE.chmod(0o600)
    return s


def fetch_artist_tracks(
    artist: tidalapi.artist.Artist, max_total: int
) -> list[tidalapi.media.Track]:
    """Page through the artist's top tracks until exhausted or max_total reached."""
    tracks: list[tidalapi.media.Track] = []
    page_size = 100
    offset = 0
    while len(tracks) < max_total:
        want = min(page_size, max_total - len(tracks))
        chunk = artist.get_top_tracks(limit=want, offset=offset)
        if not chunk:
            break
        tracks.extend(chunk)
        if len(chunk) < want:
            break
        offset += len(chunk)
    return tracks


def fmt_key(key: str | None, scale: str | None) -> str:
    if not key or key == "UNKNOWN":
        return "?"
    pretty = key.replace("Sharp", "#")
    if scale == "MINOR":
        return pretty + "m"
    if scale and scale not in ("UNKNOWN", "MAJOR"):
        return f"{pretty} {scale.lower()}"
    return pretty


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("artist", help="Artist name to search for")
    p.add_argument(
        "--bpm",
        type=float,
        help="Target BPM. Range becomes [bpm - tolerance, bpm + tolerance].",
    )
    p.add_argument(
        "--tolerance",
        type=float,
        default=5.0,
        help="± BPM around --bpm (default: 5)",
    )
    p.add_argument(
        "--min-bpm",
        type=float,
        help="Explicit lower bound (overrides --bpm/--tolerance)",
    )
    p.add_argument(
        "--max-bpm",
        type=float,
        help="Explicit upper bound (overrides --bpm/--tolerance)",
    )
    p.add_argument(
        "--all", action="store_true", help="Print every track; mark BPM hits"
    )
    p.add_argument(
        "--limit",
        type=int,
        default=300,
        help="Max tracks to scan per artist (default: 300)",
    )
    args = p.parse_args()

    if args.bpm is not None:
        min_bpm = args.bpm - args.tolerance
        max_bpm = args.bpm + args.tolerance
    else:
        min_bpm = 160.0
        max_bpm = 180.0
    if args.min_bpm is not None:
        min_bpm = args.min_bpm
    if args.max_bpm is not None:
        max_bpm = args.max_bpm
    if min_bpm > max_bpm:
        print(
            f"error: min-bpm ({min_bpm}) > max-bpm ({max_bpm})", file=sys.stderr
        )
        sys.exit(2)

    session = get_session()

    results = session.search(args.artist, models=[tidalapi.artist.Artist], limit=10)
    artists = results.get("artists") or []
    if not artists:
        print(f"error: no artist found for {args.artist!r}", file=sys.stderr)
        sys.exit(1)
    artist = artists[0]
    print(f"# artist: {artist.name}  (id={artist.id})", file=sys.stderr)

    tracks = fetch_artist_tracks(artist, args.limit)
    print(f"# fetched {len(tracks)} tracks", file=sys.stderr)

    # Mixability ratios: a track at bpm B "fits" target range [lo, hi] if any of
    # B, B*2, B/2, B*3/2, B*2/3 lands inside the range. These are the standard
    # half/double-time and 3:2 polyrhythm relationships DJs use to mix between
    # tempos (e.g. 85 BPM hip-hop over 170 BPM jungle).
    ratios = [
        ("=", 1.0),
        ("x2", 2.0),
        ("/2", 0.5),
        ("x3/2", 1.5),
        ("x2/3", 2.0 / 3.0),
    ]

    def match_ratio(bpm: float) -> tuple[str, float] | None:
        for label, r in ratios:
            scaled = bpm * r
            if min_bpm <= scaled <= max_bpm:
                return label, scaled
        return None

    rows: list[tuple[int, str, str, str, str, str]] = []
    hits = 0
    unknown = 0
    for t in tracks:
        bpm = t.bpm or 0  # tidalapi defaults missing bpm to 0
        if not bpm:
            unknown += 1
        match = match_ratio(bpm) if bpm else None
        if match:
            hits += 1
        if args.all or match:
            label, scaled = match if match else ("", 0.0)
            rows.append(
                (
                    bpm,
                    t.name,
                    fmt_key(t.key, t.key_scale),
                    t.isrc or "",
                    label,
                    f"{scaled:.0f}" if scaled else "",
                )
            )

    rows.sort(key=lambda r: (r[0] == 0, r[0]))

    print(
        f"{'BPM':>4}  {'MIX':<5}  {'EFFECT':>6}  {'KEY':<10}  {'ISRC':<14}  TITLE"
    )
    for bpm, title, key, isrc, label, scaled in rows:
        print(
            f"{(bpm or '-'):>4}  {label:<5}  {scaled:>6}  "
            f"{key:<10}  {isrc:<14}  {title}"
        )

    print(
        f"\n# {hits}/{len(tracks)} tracks mixable into [{min_bpm:.0f}, "
        f"{max_bpm:.0f}] BPM via =, x2, /2, x3/2, x2/3  "
        f"(unknown BPM: {unknown})",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
