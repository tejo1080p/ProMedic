"""Click-through tests in a real browser. Run against a running app:

    E2E_BASE_URL=http://localhost:8000 pytest tests/e2e -q

Skipped when E2E_BASE_URL is not set (CI has no database or Gemini key).
"""

import os

import pytest

BASE = os.environ.get("E2E_BASE_URL")
pytestmark = pytest.mark.skipif(not BASE, reason="set E2E_BASE_URL to run browser tests")


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    pg.set_default_timeout(90_000)
    yield pg
    ctx.close()


def test_every_page_loads_with_banner(page):
    for path in ["/", "/scan", "/documents", "/pharmacies", "/accuracy"]:
        page.goto(BASE + path, wait_until="networkidle")
        assert page.get_by_text("Not medical advice").first.is_visible(), path


def test_theme_toggle_and_about(page):
    page.goto(BASE + "/", wait_until="networkidle")
    page.get_by_label("Switch between light and dark theme").click()
    page.wait_for_timeout(400)
    assert page.locator("body.body--dark").count() == 1
    page.get_by_label("About this project").click()
    page.get_by_text("Tech stack").wait_for(state="visible")


def test_sample_to_saved_label(page):
    page.goto(BASE + "/scan", wait_until="networkidle")
    page.get_by_role("button", name="Clear handwriting").click()
    page.wait_for_selector("text=From the printed header")
    for _ in range(8):
        btns = page.get_by_role("button", name="This is correct")
        if btns.count() == 0:
            break
        btns.first.click()
        page.wait_for_timeout(400)
    page.get_by_role("button", name="Review and confirm").click()
    page.get_by_role("button", name="Save record").click()
    page.wait_for_selector("text=Your medicines")
    assert page.get_by_role("button", name="Print").is_visible()


def test_accuracy_page_shows_numbers(page):
    page.goto(BASE + "/accuracy", wait_until="networkidle")
    page.get_by_text("Word accuracy on handwritten medicine names").wait_for(state="visible")
    assert page.locator("canvas").count() >= 1


def test_pharmacy_page_has_search(page):
    page.goto(BASE + "/pharmacies", wait_until="networkidle")
    assert page.locator("input").first.is_visible()
