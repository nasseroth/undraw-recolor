# undraw-recolor

Bulk download all illustrations from [unDraw](https://undraw.co/illustrations) in a custom color.

unDraw's color picker on their site only changes the preview — when you actually click download, you get the default purple SVG back. If you want a few hundred illustrations in your brand color, the only way is to download them one by one with the picker active. This script does it in a loop instead: grabs every SVG and replaces the color directly inside the file.

## Setup

```bash
pip install playwright requests
playwright install chromium
```

## Run it

Open `download-from-undraw.py` and set your color at the top:

```python
COLOR_HEX = "#F26A3F"
```

Then:

```bash
python download-from-undraw.py
```

SVGs land in `./images/`, already recolored. If a page fails for whatever reason, the HTML and a screenshot get dumped to `./debug/` so you can see what happened.

Re-running is safe — files that already exist get skipped, so you can stop and restart whenever.

## How the color swap works

unDraw's purple is `#6C63FF`. The script does a plain find-and-replace on the SVG content for the hex, the `rgb(108, 99, 255)`, and the `rgba(108, 99, 255, ...)` forms. For older illustrations that use `currentColor`, it swaps that too. No `currentColor` injection trickery, no CSS overrides — the output SVGs have hardcoded values, so they work the same anywhere you drop them.

## Why the script handles two different cases

unDraw's catalog spans years, and they didn't migrate everything to the same delivery method. Newer illustrations are served as separate files from `cdn.undraw.co`, referenced by URL on the page. Older ones (Reading, Vintage, Flying drone, etc.) are inlined directly into the page HTML as `<svg>` blocks.

The script handles both:

- For pages with CDN URLs, it grabs the URL and downloads the file.
- For pages with inline SVGs, it pulls the `outerHTML` of each `<svg>` along with the card's label text, then writes that out as `<slug>.svg`.

This split is the whole reason the first version of this script only got the newer ~600 illustrations — it was looking for URLs that weren't there.

## Settings

At the top of the script:

- `DELAY` — seconds between pages, default 4. Bump it up if you start hitting empty pages.
- `HEADLESS` — flip to `False` if you want to see what's happening, useful when debugging.
- `TOTAL_PAGES` — set higher if unDraw adds more pages.

## License

MIT.

unDraw illustrations themselves are MIT+0, no attribution needed for personal or commercial use. Be reasonable with the script — don't run it in tight loops or with zero delay.
