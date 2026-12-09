"""Screenshots of the main pages (and the review flow) at 1440x900 and 390x844, light and dark, into docs/screenshots/.

Usage: python -m scripts.screenshots [base_url] [--only=home,scan]
"""

import pathlib
import sys

from playwright.sync_api import Page, sync_playwright

BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://localhost:8000")
ONLY = next((a.split("=", 1)[1].split(",") for a in sys.argv[1:] if a.startswith("--only=")), None)
OUT = pathlib.Path("docs/screenshots")
SIZES = {"desktop": (1440, 900), "mobile": (390, 844)}
PAGES = {
    "home": "/",
    "scan": "/scan",
    "review": "/scan",
    "documents": "/documents",
    "pharmacies": "/pharmacies",
    "accuracy": "/accuracy",
}


def prepare(page: Page, name: str) -> None:
    if name == "review":
        page.get_by_role("button", name="Messy, tilted photo").click()
        page.wait_for_selector("text=From the printed header", timeout=120_000)
        page.wait_for_timeout(1500)
    elif name == "scan":
        page.wait_for_timeout(800)
    else:
        page.wait_for_timeout(1500)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("light", "dark"):
            for size, (w, h) in SIZES.items():
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                page.goto(BASE + "/", wait_until="networkidle")
                if theme == "dark":
                    page.get_by_label("Toggle dark or light theme").click()
                    page.wait_for_timeout(500)
                for name, path in PAGES.items():
                    if ONLY and name not in ONLY:
                        continue
                    page.goto(BASE + path, wait_until="networkidle")
                    prepare(page, name)
                    file = OUT / f"{name}-{size}-{theme}.png"
                    page.screenshot(path=str(file), full_page=(name in ("review",) and size == "desktop"))
                    print("saved", file)
                ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
