# Around Duluth

A one-page list and calendar of things to do around Duluth.

| File | What it is |
|---|---|
| `index.html` | The page. Loads `events.json` from the same folder. |
| `events.json` | Built by `update.py`. Do not edit by hand. |
| `curated.json` | Hand-kept events, drop-in places and volunteer listings. Edit this. |
| `update.py` | Pulls live calendar feeds, filters them, merges with `curated.json`. |
| `.github/workflows/update.yml` | Runs `update.py` every day and commits the result. |

## Hosting

Served by GitHub Pages at local.northland.eco (see `CNAME`). The workflow
refreshes `events.json` every day with no machine left running.
To refresh by hand: `python update.py` (Python 3.9+, no packages needed).

## What updates itself and what does not

Automatic: Duluth Folk School, Sacred Heart Music Center, Duluth Art Institute,
Whole Foods Co-op.
These sites publish a JSON calendar the script can read.

By hand, in `curated.json`: the library, Duluth Playhouse, the symphony,
Zeitgeist, Glensheen, Spirit of the Lake, and all
volunteer listings. Their sites either block scripts or have no feed.
Past dates drop off the page on their own, so stale entries disappear,
but new ones only appear when someone adds them.

## Keeping things off the page

`update.py` drops any feed event whose title mentions alcohol, kids-only
programs, cancellations and similar (see `BLOCK`). To hide one more, add a
word or phrase from its title to `"hide"` in `curated.json`.

## Visit counting

`index.html` loads GoatCounter (site code `northland`, dashboard at
northland.goatcounter.com). It counts page loads, tab changes
(`/list`, `/calendar`, `/lend-a-hand`), filter choices, and taps on
Directions, Website and Call, each named with the card's title. No cookies.
Visits that arrive through `https://local.northland.eco/?from=home` are
labelled with the referrer `home-screen-icon`.
