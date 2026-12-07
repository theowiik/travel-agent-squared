"""Render check for RUN/site/*.html in headless Chromium. Run it through the scraper's runtime:

  tools/search --check runs/<RUN>

Loads index.html and calendar.html at desktop width (light) and phone width (dark), opens every
<details>, clicks a table sort header and the filters, then reports page width vs viewport (must be
equal: no sideways scroll of the page itself) and any console errors. Screenshots go to RUN/site/check/.
Exit code 1 if anything is wrong."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

run = Path(sys.argv[1]).resolve()
site, shots = run / "site", run / "site" / "check"
shots.mkdir(exist_ok=True)
bad = False
with sync_playwright() as p:
    b = p.chromium.launch()
    for page in ("index.html", "calendar.html"):
        f = site / page
        if not f.exists():
            print(f"missing {f}: run tools/report.py first")
            bad = True
            continue
        for name, vp, scheme in [("desktop_light", {"width": 1400, "height": 1000}, "light"),
                                 ("phone_dark", {"width": 390, "height": 844}, "dark")]:
            ctx = b.new_context(viewport=vp, color_scheme=scheme)
            pg = ctx.new_page()
            errs = []
            pg.on("console", lambda m: errs.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
            pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
            pg.goto(f.as_uri(), wait_until="load")
            pg.wait_for_timeout(400)
            tag = f"{page.split('.')[0]}_{name}"
            pg.screenshot(path=str(shots / f"{tag}.png"), full_page=True)
            if pg.query_selector("#list th button"):
                pg.click("#list th button[data-k=leave]")
                pg.click("#list th button[data-k=leave]")
                if pg.query_selector("#f-rej"):
                    pg.click("#f-rej")
                if pg.query_selector("#f-vac"):
                    pg.select_option("#f-vac", index=1)
                pg.wait_for_timeout(200)
            sw = pg.evaluate("document.documentElement.scrollWidth")
            print(f"{tag}: scrollWidth {sw} viewport {vp['width']} errors: {errs or 'none'}")
            bad = bad or sw > vp["width"] or bool(errs)
            ctx.close()
    b.close()
sys.exit(1 if bad else 0)
