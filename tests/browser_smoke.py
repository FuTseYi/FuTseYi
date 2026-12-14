"""Chromium and WebKit smoke tests for core site flows."""
import json
import re
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

SITE = Path(__file__).resolve().parents[1] / "_site"


def sample_articles():
    posts = json.loads((SITE / "blog/posts.json").read_text(encoding="utf-8"))
    selected = {}
    for post in posts:
        html = (SITE / "blog" / post["slug"] / "index.html").read_text(encoding="utf-8")
        article = html.split('<article class="article"', 1)[1].split("</article>", 1)[0]
        for feature, marker in (("code", "codehilite"), ("table", "article-table"), ("image", "<img")):
            if feature not in selected and marker in article:
                selected[feature] = post["slug"]
    assert len(selected) == 3, "Browser smoke requires articles with code, a table, and an image"
    return selected


def check_article(page, base_url, slug, width):
    page.goto(f"{base_url}/blog/{slug}/")
    assert page.locator("article.article").count() == 1
    assert page.locator("h1").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), f"Overflow at {width}px"
    code = page.locator(".article-code")
    if code.count():
        assert code.first.locator("button.code-copy").count() == 1
    if width < 1600:
        toc = page.locator(".article-toc-inline")
        if toc.count():
            toggle = toc.locator(".article-toc-toggle")
            assert toggle.get_attribute("aria-expanded") == "false"
            toggle.click()
            assert toggle.get_attribute("aria-expanded") == "true"
            assert toc.locator("nav a").first.is_visible()
            toggle.click()
            assert toggle.get_attribute("aria-expanded") == "false"


def check_navigation_and_theme(page, base_url, width, article_slug):
    page.goto(f"{base_url}/")
    assert page.locator("h1").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")

    theme = page.locator(".theme-control")
    assert theme.is_visible()
    initial = theme.get_attribute("data-mode")
    theme.click()
    selected = theme.get_attribute("data-mode")
    assert selected != initial
    assert page.evaluate("localStorage.getItem('site-theme')") == selected

    page.evaluate("window.__header = document.querySelector('#site-header')")
    if width <= 860:
        toggle = page.locator(".nav-toggle")
        toggle.click()
        assert toggle.get_attribute("aria-expanded") == "true"
        page.keyboard.press("Escape")
        assert toggle.get_attribute("aria-expanded") == "false"
        toggle.click()

    page.locator("#primary-navigation a[href='/blog/']").click()
    page.wait_for_url("**/blog/")
    page.locator(".blog-entry").first.wait_for()
    assert page.evaluate("Boolean(window.Swup) && document.querySelector('#site-header') === window.__header")

    article_path = f"/blog/{article_slug}/"
    page.locator(f'a[href="{article_path}"]').first.click()
    page.wait_for_url(f"**{article_path}")
    expect(page.locator("article.article")).to_be_visible()
    assert page.evaluate("document.querySelector('#site-header') === window.__header")

    page.go_back()
    page.wait_for_url("**/blog/")
    page.locator(".blog-entry").first.wait_for()
    page.go_back()
    page.wait_for_url(f"{base_url}/")
    page.locator("main h1").wait_for()


def check_contributions(page, base_url):
    page.goto(f"{base_url}/")
    entries = json.loads((SITE / "contributions.json").read_text(encoding="utf-8"))["entries"]
    assert page.locator("#contribution-list .project-item").count() == len(entries)
    if len(entries) <= 3:
        return
    toggle = page.locator("#contribution-list + .list-toggle")
    assert page.locator("#contribution-list .project-item:not([hidden])").count() == 3
    toggle.click()
    assert page.locator("#contribution-list .project-item:not([hidden])").count() > 3
    while toggle.get_attribute("data-has-more") == "true":
        toggle.click()
    assert page.locator("#contribution-list .project-item:not([hidden])").count() == len(entries)
    toggle.click()
    assert page.locator("#contribution-list .project-item:not([hidden])").count() == 3


def check_search(page, base_url):
    posts = json.loads((SITE / "blog/posts.json").read_text(encoding="utf-8"))
    post = next(p for p in posts if len(re.findall(r"[A-Za-z]{3,}", p["title"])) >= 2)
    terms = re.findall(r"[A-Za-z]{3,}", post["title"])[:2]
    page.goto(f"{base_url}/blog/")
    page.locator(".search-open").click()
    dialog = page.locator("#search-dialog")
    assert dialog.evaluate("(el) => el.open")
    search = page.locator("#blog-search")
    search.fill(" ".join(terms))
    result = page.locator(f'#search-results a[href="{post["url"]}"]')
    expect(result).to_be_visible(timeout=15000)
    page.keyboard.press("Escape")
    assert not dialog.evaluate("(el) => el.open")
    page.keyboard.press("Control+k")
    assert dialog.evaluate("(el) => el.open")
    dialog.locator(".search-close").click()
    assert not dialog.evaluate("(el) => el.open")


def check_rss(page, base_url):
    posts = json.loads((SITE / "blog/posts.json").read_text(encoding="utf-8"))
    page.goto(f"{base_url}/")
    link = page.locator('.hero-content .hero-links a[href="/rss.xml"]')
    with page.expect_popup() as popup_info:
        link.click()
    feed = popup_info.value
    feed.wait_for_url("**/rss.xml")
    assert feed.locator("rss channel item").count() == len(posts)
    feed.close()


def run_browser_suite(browser, base_url, articles, label):
    code_slug = articles["code"]
    for width in (390, 1280):
        context = browser.new_context(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        check_navigation_and_theme(page, base_url, width, code_slug)
        check_search(page, base_url)
        for slug in dict.fromkeys(articles.values()):
            check_article(page, base_url, slug, width)
        assert not errors, f"{label} {width}px page errors: {errors}"
        context.close()


def main():
    articles = sample_articles()
    code_slug = articles["code"]
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(SITE)))
    base_url = f"http://127.0.0.1:{server.server_address[1]}"
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            chromium = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
            try:
                run_browser_suite(chromium, base_url, articles, "Chromium")
                with chromium.new_context(viewport={"width": 1280, "height": 850}, permissions=["clipboard-read", "clipboard-write"]) as context:
                    page = context.new_page()
                    check_contributions(page, base_url)
                    check_rss(page, base_url)
                    page.goto(f"{base_url}/blog/{code_slug}/")
                    expected = page.locator(".article-code").first.locator("pre").inner_text()
                    page.locator(".code-copy").first.click()
                    actual = page.evaluate("navigator.clipboard.readText()")
                    assert actual.replace("\r\n", "\n").strip() == expected.strip()
            finally:
                chromium.close()

            safari = playwright.webkit.launch(headless=True)
            try:
                run_browser_suite(safari, base_url, articles, "WebKit")
            finally:
                safari.close()
            print("Chromium and WebKit smoke checks passed.")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
