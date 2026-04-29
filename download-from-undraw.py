#!/usr/bin/env python3
import os
import re
import time
import urllib.parse
import requests
from playwright.sync_api import sync_playwright


# pick your color
COLOR_HEX = "#F26A3F"

OUTPUT_DIR = "images"
DEBUG_DIR = "debug"
TOTAL_PAGES = 42
DELAY = 4
MAX_RETRIES = 3
HEADLESS = True


# derive rgb/rgba from the hex above
_r, _g, _b = (int(COLOR_HEX[i:i + 2], 16) for i in (1, 3, 5))
COLOR_RGB = f"rgb({_r}, {_g}, {_b})"
COLOR_RGBA_PREFIX = f"rgba({_r}, {_g}, {_b}"

# undraw's purple, in the forms it actually appears in their svgs
PURPLE_PATTERNS = [
    (re.compile(r"#6C63FF", re.I), COLOR_HEX),
    (re.compile(r"rgb\(\s*108\s*,\s*99\s*,\s*255\s*\)", re.I), COLOR_RGB),
    (re.compile(r"rgba\(\s*108\s*,\s*99\s*,\s*255", re.I), COLOR_RGBA_PREFIX),
]

# older illustrations use currentColor instead of a hardcoded purple.
# we only swap this on inline svgs (not on cdn ones — would break other things)
CURRENT_COLOR_RE = re.compile(r"currentColor", re.I)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")


# wait for cdn-hosted svg URLs to appear in the dom (server-rendered pages)
WAIT_FOR_URLS = """
(threshold) => new Promise(resolve => {
    const found = new Set();
    const re = /https?:\\/\\/cdn\\.undraw\\.co\\/illustration\\/[a-zA-Z0-9_-]+\\.svg(?:\\?[^\\s"'<>]*)?/gi;

    const scan = () => {
        const m = document.documentElement.outerHTML.match(re);
        if (m) m.forEach(u => found.add(u));
    };

    scan();
    if (found.size >= threshold) return resolve([...found]);

    const obs = new MutationObserver(() => {
        scan();
        if (found.size >= threshold) {
            obs.disconnect();
            resolve([...found]);
        }
    });
    obs.observe(document.body, {childList: true, subtree: true, attributes: true});

    setTimeout(() => {
        scan();
        obs.disconnect();
        resolve([...found]);
    }, 15000);
});
"""

# pull inline svgs from the card buttons (older illustrations, page 17+)
EXTRACT_INLINE = """
() => {
    const out = [];
    document.querySelectorAll('button').forEach(btn => {
        const svg = btn.querySelector('svg');
        if (!svg) return;
        // the title sits in a small text div inside the button
        const labelEl = btn.querySelector('div.text-sm, div[class*="text-center"]:last-child');
        const title = labelEl ? labelEl.textContent.trim() : '';
        if (!title) return;
        out.push({title, svg: svg.outerHTML});
    });
    return out;
}
"""


def slugify(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def recolor(svg_text, swap_current_color=False):
    n = 0
    for pat, repl in PURPLE_PATTERNS:
        svg_text, c = pat.subn(repl, svg_text)
        n += c
    if swap_current_color:
        svg_text, c = CURRENT_COLOR_RE.subn(COLOR_HEX, svg_text)
        n += c
    return svg_text, n


def save_svg(content, filename, swap_current_color=False):
    path = os.path.join(OUTPUT_DIR, filename)
    if os.path.exists(path):
        return False
    text = content.decode('utf-8', errors='ignore') if isinstance(content, bytes) else content
    text, n = recolor(text, swap_current_color)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f"  saved {filename}  ({n} replacements)")
    return True


def fetch_cdn(url):
    name = urllib.parse.unquote(url.split('/')[-1].split('?')[0])
    if os.path.exists(os.path.join(OUTPUT_DIR, name)):
        return False
    try:
        r = requests.get(url, headers={'User-Agent': UA}, timeout=30)
        if r.status_code != 200:
            print(f"  HTTP {r.status_code} on {url}")
            return False
        return save_svg(r.content, name, swap_current_color=False)
    except Exception as e:
        print(f"  failed to fetch: {e}")
        return False


def dump_debug(page, page_num, attempt):
    os.makedirs(DEBUG_DIR, exist_ok=True)
    h = f"{DEBUG_DIR}/page_{page_num}_attempt_{attempt}.html"
    p = f"{DEBUG_DIR}/page_{page_num}_attempt_{attempt}.png"
    with open(h, 'w', encoding='utf-8') as f:
        f.write(page.content())
    page.screenshot(path=p, full_page=True)
    print(f"  dumped: {h}, {p}")


def process_page(page, url, seen_cdn_urls):
    """Returns the number of new svgs saved from this page."""
    page.goto(url, timeout=90000, wait_until="domcontentloaded")

    # nudge any lazy-loaded content into rendering
    for _ in range(4):
        page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
        page.wait_for_timeout(600)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(400)

    saved = 0

    # newer illustrations are referenced as <img src="cdn.undraw.co/...">
    cdn_urls = set(page.evaluate(WAIT_FOR_URLS, 20))
    fresh = cdn_urls - seen_cdn_urls
    if fresh:
        for u in fresh:
            seen_cdn_urls.add(u)
            print(f"  cdn: {u}")
            if fetch_cdn(u):
                saved += 1
        return saved

    # older illustrations are inlined as <svg> inside button cards
    cards = page.evaluate(EXTRACT_INLINE)
    for card in cards:
        slug = slugify(card['title'])
        if not slug:
            continue
        if save_svg(card['svg'], f"{slug}.svg", swap_current_color=True):
            saved += 1
            print(f"  inline: {card['title']}")

    return saved


def main():
    print(f"undraw-recolor  target color: {COLOR_HEX}\n")
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    seen_cdn_urls = set()
    failed = []
    t0 = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=HEADLESS)
        ctx = browser.new_context(user_agent=UA, viewport={'width': 1920, 'height': 1080})
        page = ctx.new_page()

        for i in range(1, TOTAL_PAGES + 1):
            url = "https://undraw.co/illustrations" if i == 1 else f"https://undraw.co/illustrations/{i}"
            print(f"\npage {i}/{TOTAL_PAGES}")

            ok = False
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    if page.is_closed():
                        page = ctx.new_page()
                    saved = process_page(page, url, seen_cdn_urls)
                    if saved > 0:
                        print(f"  +{saved} new")
                        ok = True
                        break
                    print(f"  nothing new (attempt {attempt})")
                    dump_debug(page, i, attempt)
                    if attempt < MAX_RETRIES:
                        time.sleep(15)
                except Exception as e:
                    print(f"  error: {type(e).__name__}: {e}")
                    try:
                        page.close()
                    except Exception:
                        pass
                    page = ctx.new_page()
                    time.sleep(10)

            if not ok:
                failed.append(i)
            if i < TOTAL_PAGES:
                time.sleep(DELAY)

        elapsed = int(time.time() - t0)
        print(f"\ndone in {elapsed}s")
        if failed:
            print(f"failed pages: {failed}")
            print("check ./debug/ for what each failing page actually rendered")
        browser.close()


if __name__ == "__main__":
    main()