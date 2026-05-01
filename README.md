# Selecta

Find tracks by an artist on TIDAL whose BPM fits a target tempo — including
half-time, double-time, and 3:2 ratios so you can spot tracks that are
mixable even when their nominal BPM is far from your set's tempo.

## Setup

```sh
pip install tidalapi
```

First run prints a `tidal.com` link — log in once with any TIDAL account
(free tier is fine; only metadata is read). The OAuth token is cached at
`~/.tidal-session.json` (chmod 600) and refreshed automatically afterwards.

## Usage

```sh
# default: 160–180 BPM (jungle / DnB)
python3 selecta.py "Goldie"

# any target tempo, ±5 BPM by default
python3 selecta.py "Pendulum" --bpm 174

# wider tolerance
python3 selecta.py "Aphex Twin" --bpm 130 --tolerance 10

# explicit bounds — overrides --bpm/--tolerance
python3 selecta.py "DJ Shadow" --min-bpm 85 --max-bpm 95

# show every track, mark those that match
python3 selecta.py "Sub Focus" --bpm 170 --all

# scan deeper into the artist's catalog (default 300)
python3 selecta.py "Andy C" --bpm 175 --limit 500
```

### Options

| flag | default | description |
|------|---------|-------------|
| `--bpm`        | —    | target BPM; range becomes `[bpm − tolerance, bpm + tolerance]` |
| `--tolerance`  | `5`  | ± BPM around `--bpm` |
| `--min-bpm`    | —    | explicit lower bound (overrides `--bpm`/`--tolerance`) |
| `--max-bpm`    | —    | explicit upper bound (overrides `--bpm`/`--tolerance`) |
| `--all`        | off  | print every track, not only matches |
| `--limit`      | `300`| max tracks to scan per artist |

If neither `--bpm` nor `--min-bpm`/`--max-bpm` is given, the script defaults
to the original 160–180 BPM jungle range.

## Mixability ratios

A track at BPM `B` matches the target range if **any** of these falls inside
the window:

| ratio  | meaning |
|--------|---------|
| `=`    | the track's BPM itself |
| `x2`   | double-time — e.g. an 85 BPM hip-hop track plays naturally over a 170 BPM jungle set |
| `/2`   | half-time — e.g. a 340 BPM gabber track at half-time = 170 BPM |
| `x3/2` | 3:2 polyrhythm / pitched mix — e.g. 110 BPM × 1.5 = 165 BPM |
| `x2/3` | 2:3 polyrhythm — e.g. 255 BPM × 2/3 = 170 BPM |

The output's `MIX` column shows which ratio matched and `EFFECT` shows the
resulting effective BPM in your target range.

## Output

```
 BPM  MIX    EFFECT  KEY         ISRC            TITLE
 174  =         174  F#m         GBABC1234567    Inner City Life
  87  x2        174  Am          GBXYZ9876543    Some Half-Time Cut
 ...
# 12/300 tracks mixable into [165, 175] BPM via =, x2, /2, x3/2, x2/3  (unknown BPM: 4)
```

`BPM` is the track's nominal BPM as TIDAL reports it. `KEY` uses sharp
notation (`F#m`) and falls back to `?` when missing. Tracks with no BPM
metadata are counted in the `unknown` tally and only shown with `--all`.

## Notes

- Only the **top match** per track is shown — ratios are tried in the order
  `=`, `x2`, `/2`, `x3/2`, `x2/3`, so the most natural relationship wins.
- The artist lookup uses TIDAL's search and picks the **first hit**. For
  ambiguous names, double-check the `# artist: ... (id=...)` line on stderr.
- TIDAL's BPM values are sometimes wrong or missing; this is upstream data
  quality, not the script.
