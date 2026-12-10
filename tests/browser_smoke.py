"""Chromium and WebKit regressions for generated content and navigation."""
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


def check(page, name, width):
    page.goto(f"http://127.0.0.1:8766/blog/{name}/")
    assert page.locator("article.article").count() == 1
    assert page.locator("h1").count() == 1
    atmosphere = page.locator(".atmosphere")
    if atmosphere.count():
        canvases = atmosphere.locator("canvas")
        assert canvases.count() == 2, "Atmosphere requires WebGL and ASCII canvases"
        canvases.first.wait_for(state="visible", timeout=5000)
        canvases.nth(1).wait_for(state="visible", timeout=5000)
        assert atmosphere.evaluate("(el) => el.classList.contains('is-ready')"), "WebGL atmosphere failed to render"
        assert atmosphere.evaluate("(el) => Math.abs(Number(getComputedStyle(el).opacity) - (document.documentElement.dataset.theme === 'dark' ? 0.68 : 1)) < 0.02"), "Atmosphere must match intended theme opacity"
        assert atmosphere.evaluate("(el) => getComputedStyle(el).pointerEvents === 'none'")

    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), f"Page overflow at {width}px"
    code = page.locator(".article-code")
    if code.count():
        assert code.first.locator("button.code-copy").count() == 1
        assert code.first.locator("pre").evaluate("(e) => e.scrollWidth >= e.clientWidth")
    if width < 1600:
        contents = page.locator(".article-toc-inline")
        if contents.count():
            assert contents.is_visible()
            toggle = contents.locator(".article-toc-toggle")
            panel = contents.locator(".article-toc-panel")
            assert toggle.get_attribute("aria-expanded") == "false"
            assert panel.get_attribute("inert") is not None
            toggle.click()
            assert toggle.get_attribute("aria-expanded") == "true"
            assert panel.get_attribute("inert") is None
            assert contents.locator("nav a").first.is_visible()
            toggle.click()
            assert toggle.get_attribute("aria-expanded") == "false"
            assert panel.get_attribute("inert") is not None
    images = page.locator("article.article img")
    if images.count():
        img = images.first
        img.scroll_into_view_if_needed()
        img.click()
        assert page.locator(".medium-zoom-overlay, .image-zoom-overlay, .image-lightbox").count() == 0
        assert img.evaluate("(e) => !e.hasAttribute('data-zoom') && getComputedStyle(e).cursor !== 'zoom-in'")
    tables = page.locator(".article-table")
    if tables.count():
        assert tables.first.evaluate("(e) => getComputedStyle(e).overflowX === 'auto'")



def check_site_navigation(page, width):
    page.goto("http://127.0.0.1:8766/")
    assert page.locator("h1").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")

    theme = page.locator(".theme-control")
    assert theme.is_visible()
    initial = theme.get_attribute("data-mode")
    theme.click()
    assert theme.get_attribute("data-mode") != initial
    selected = theme.get_attribute("data-mode")
    assert page.evaluate("localStorage.getItem('site-theme')") == selected

    page.evaluate("""() => {
        window.__persistentHeader = document.querySelector('#site-header');
        window.__persistentCanvas = document.querySelector('.atmosphere canvas');
        window.__scrollHistory = [];
        window.addEventListener('scroll', () => window.__scrollHistory.push(window.scrollY), {passive: true});
    }""")
    page.evaluate("window.scrollTo({top: 700, behavior: 'instant'})")
    assert page.evaluate("window.scrollY > 100")
    page.locator('#site-header .brand').click()
    page.wait_for_function('window.scrollY < 2')
    assert page.evaluate("document.querySelector('#site-header') === window.__persistentHeader")
    if page.evaluate("!matchMedia('(prefers-reduced-motion: reduce)').matches"):
        assert page.evaluate("(window.__scrollHistory || []).some(y => y > 15 && y < 600)"), "Homepage logo must scroll smoothly instead of being overridden by navigation"
    def open_blog():
        page.evaluate("window.scrollTo({top: 700, behavior: 'instant'})")
        page.wait_for_function("window.scrollY > 100")
        page.evaluate("window.__scrollHistory = []")
        if width <= 860:
            page.locator(".nav-toggle").click()
        page.locator("#primary-navigation a[href='/blog/']").click()
        page.wait_for_url("**/blog/")
        page.locator(".blog-entry").first.wait_for()
        page.wait_for_function("window.scrollY < 2")
        assert page.evaluate("!window.__scrollHistory.some(y => y > 15 && y < 600)"), "Cross-page navigation animated the scroll position"

    if width <= 860:
        toggle = page.locator(".nav-toggle")
        assert toggle.is_visible()
        assert toggle.get_attribute("aria-expanded") == "false"
        toggle.click()
        assert toggle.get_attribute("aria-expanded") == "true"
        assert page.locator("#primary-navigation").evaluate("(el) => !el.inert")
        page.keyboard.press("Escape")
        assert toggle.get_attribute("aria-expanded") == "false"
        assert page.locator("#primary-navigation").evaluate("(el) => el.inert")
    open_blog()
    page.wait_for_function("""() => {
        const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
        return !document.documentElement.classList.contains('is-navigating') &&
            getComputedStyle(document.documentElement).scrollBehavior === (reduced ? 'auto' : 'smooth');
    }""")
    assert page.evaluate("""() => Boolean(window.Swup) &&
        document.querySelector('#site-header') === window.__persistentHeader &&
        document.querySelector('.atmosphere canvas') === window.__persistentCanvas
    """)
    if width <= 860:
        assert page.locator(".nav-toggle").get_attribute("aria-expanded") == "false"
    page.go_back()
    page.wait_for_url("http://127.0.0.1:8766/")
    page.locator("main h1").wait_for()
    assert page.evaluate("""() => (
        document.querySelector('#site-header') === window.__persistentHeader &&
        document.querySelector('.atmosphere canvas') === window.__persistentCanvas
    )""")
    page.go_forward()
    page.wait_for_url("**/blog/")
    page.locator(".blog-entry").first.wait_for()
    assert page.evaluate("document.querySelector('#site-header') === window.__persistentHeader")
    for _ in range(2):
        page.locator("#site-header .brand").click()
        page.wait_for_url("http://127.0.0.1:8766/")
        page.locator("main h1").wait_for()
        open_blog()


def check_contribution_year_expansion(page):
    page.goto("http://127.0.0.1:8766/")
    items = page.locator("#contribution-list .project-item")
    entries = json.loads((SITE / "contributions.json").read_text(encoding="utf-8"))["entries"]
    assert items.count() == len(entries)
    toggle = page.locator("#contribution-list + .list-toggle")
    if len(entries) <= 3:
        assert toggle.count() == 0
        return

    remaining = entries[3:]
    years = list(dict.fromkeys(entry["date"][:4] for entry in remaining))
    assert toggle.count() == 1
    assert toggle.get_attribute("aria-expanded") == "false"
    assert toggle.inner_text() == f"Show more · {years[0]}"
    assert page.locator("#contribution-list .project-item:not([hidden])").count() == 3

    for index, year in enumerate(years):
        toggle.click()
        expected = 3 + sum(entry["date"].startswith(tuple(years[:index + 1])) for entry in remaining)
        assert page.locator("#contribution-list .project-item:not([hidden])").count() == expected
        more = index + 1 < len(years)
        assert toggle.get_attribute("aria-expanded") == "true"
        assert toggle.get_attribute("data-has-more") == str(more).lower()
        assert toggle.inner_text() == (f"Show more · {years[index + 1]}" if more else "Show less")

    toggle.click()
    assert toggle.get_attribute("aria-expanded") == "false"
    assert toggle.inner_text() == f"Show more · {years[0]}"
    assert page.locator("#contribution-list .project-item:not([hidden])").count() == 3


def check_search(page):
    viewport = page.viewport_size
    posts = json.loads((SITE / "blog/posts.json").read_text(encoding="utf-8"))
    post = next(post for post in posts if len(re.findall(r"[A-Za-z]{3,}", post["title"])) >= 2)
    terms = re.findall(r"[A-Za-z]{3,}", post["title"])[:2]
    page.goto("http://127.0.0.1:8766/blog/")
    page.locator(".search-open").click()
    dialog = page.locator("#search-dialog")
    assert dialog.evaluate("(el) => el.open")
    search = page.locator("#blog-search")
    assert search.evaluate("(el) => document.activeElement === el")
    assert not page.locator("#search-results").is_visible()
    assert not dialog.locator(".scroll-hint").is_visible()
    assert dialog.locator(".search-field").bounding_box()["height"] <= 58
    result = page.locator(f'#search-results a[href="{post["url"]}"]')
    search.fill(terms[0])
    marks = result.locator(".link-label mark")
    expect(marks.first).to_have_text(terms[0], ignore_case=True, timeout=15000)
    expect(page.locator("#search-results")).to_be_visible()
    expect(page.locator(".search-summary")).to_be_visible()
    search.fill(" ".join(terms))
    expect(marks).to_have_text(terms, ignore_case=True, timeout=15000)
    page.keyboard.press("Escape")
    assert not dialog.evaluate("(el) => el.open")
    page.wait_for_function("document.querySelector('#blog-search').value === ''")
    assert not page.locator("#search-results").is_visible()
    page.keyboard.press("Control+k")
    assert dialog.evaluate("(el) => el.open")
    assert dialog.locator(".search-field").bounding_box()["height"] <= 58
    page.set_viewport_size({"width": 850, "height": 390})
    search.fill(terms[0])
    expect(marks.first).to_be_visible(timeout=15000)
    assert dialog.evaluate("(el) => { const r = el.getBoundingClientRect(); return r.top === 0 && r.bottom === innerHeight && r.left === 0 && r.right === innerWidth; }")
    assert not page.locator("#site-header").is_visible()
    scroll_y = page.evaluate("scrollY")
    dialog.locator(".search-field").hover()
    page.mouse.wheel(0, 240)
    dialog.locator(".search-close").click()
    assert not dialog.evaluate("(el) => el.open")
    assert page.evaluate("scrollY") == scroll_y
    expect(page.locator("#site-header")).to_be_visible()
    page.set_viewport_size(viewport)

def check_rss_links(page):
    for route, selector in (("/", '.hero-content .hero-links a[href="/rss.xml"]'),
                            ("/blog/", '.footer-social a[href="/rss.xml"]')):
        page.goto("http://127.0.0.1:8766" + route)
        link = page.locator(selector)
        assert link.count() == 1
        assert link.get_attribute("data-no-swup") == ""
        assert link.get_attribute("target") == "_blank"
        with page.expect_popup() as popup_info:
            link.click()
        feed = popup_info.value
        feed.wait_for_url("**/rss.xml")
        assert feed.locator("rss channel item").count() == len(json.loads((SITE / "blog/posts.json").read_text(encoding="utf-8")))
        assert page.url.endswith(route)
        feed.close()


def check_toc_transitions(page, article_slug):
    home = "http://127.0.0.1:8766/"
    page.goto(home)
    canonical = page.locator('link[rel="canonical"]')
    origin = canonical.get_attribute("href").rstrip("/")

    def check_route(path, toc, article=False):
        page.wait_for_url(home.rstrip("/") + path)
        expect(page.locator(f"#main {toc}")).to_be_attached()
        expect(page.locator(".page-toc")).to_have_count(1)
        page.wait_for_function("article => document.querySelectorAll('.reading-progress').length === Number(article)", arg=article)
        expect(canonical).to_have_attribute("href", origin + path)
        expect(page.locator('meta[property="og:url"]')).to_have_attribute("content", origin + path)
        assert page.locator('meta[property="og:type"]').get_attribute('content') == ('article' if article else 'website')
        assert page.locator('meta[name="twitter:title"]').get_attribute('content') == page.locator('meta[property="og:title"]').get_attribute('content')
        assert (page.locator('meta[property="article:tag"]').count() > 0) == article
        assert page.locator('#site-header').count() == 1
        assert page.locator('.atmosphere').count() <= 1

    article_path = f"/blog/{article_slug}/"
    check_route("/", ".page-toc")
    for _ in range(2):
        page.evaluate("window.scrollTo({top: 700, behavior: 'instant'})")
        page.locator('#main > .page-toc.is-visible').wait_for()
        page.locator('#primary-navigation a[href="/blog/"]').click()
        check_route("/blog/", ".archive-toc")
        page.locator(f'a[href="{article_path}"]').first.click()
        check_route(article_path, ".article-toc", article=True)
        page.go_back()
        check_route("/blog/", ".archive-toc")
        page.go_forward()
        check_route(article_path, ".article-toc", article=True)
        page.locator('.back-link[href="/blog/"]').click()
        check_route("/blog/", ".archive-toc")
        page.locator('#site-header .brand').click()
        check_route("/", ".page-toc")


def main():
    articles = sample_articles()
    code_slug = articles["code"]
    server = ThreadingHTTPServer(("127.0.0.1", 8766), partial(SimpleHTTPRequestHandler, directory=str(SITE)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
            for width in (390, 1024, 1700):
                for theme in ("light", "dark"):
                    context = browser.new_context(viewport={"width": width, "height": 850}, reduced_motion="reduce")
                    context.add_init_script(f"localStorage.setItem('site-theme', '{theme}')")
                    page = context.new_page()
                    check_site_navigation(page, width)
                    check_search(page)
                    for slug in dict.fromkeys(articles.values()):
                        check(page, slug, width)
                    context.close()
            context = browser.new_context(viewport={"width": 390, "height": 850}, reduced_motion="no-preference")
            check_site_navigation(context.new_page(), 390)
            check_contribution_year_expansion(context.new_page())
            check_search(context.new_page())
            context.close()
            context = browser.new_context(viewport={"width": 1024, "height": 850})
            check_rss_links(context.new_page())
            context.close()
            context = browser.new_context(viewport={"width": 1700, "height": 850}, reduced_motion="reduce")
            check_toc_transitions(context.new_page(), code_slug)
            context.close()
            context = browser.new_context(viewport={"width": 390, "height": 850}, reduced_motion="reduce")
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            for route in ("/#%E0%A4%A", f"/blog/{code_slug}/#%E0%A4%A"):
                page.goto("http://127.0.0.1:8766" + route)
                assert page.locator("#site-header").count() == 1
            assert not errors, f"Malformed URL fragments must not break navigation: {errors}"
            context.close()
            context = browser.new_context(viewport={"width": 390, "height": 850}, java_script_enabled=False)
            page = context.new_page()
            page.goto(f"http://127.0.0.1:8766/blog/{code_slug}/")
            pre = page.locator("article.article pre").first
            assert pre.is_visible()
            assert pre.evaluate("(e) => getComputedStyle(e).borderTopStyle !== 'none'")
            context.close()
            context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
            page = context.new_page()
            page.goto(f"http://127.0.0.1:8766/blog/{code_slug}/")
            copy = page.locator(".code-copy").first
            assert copy.count() == 1
            expected = page.locator(".article-code").first.locator("pre").inner_text()
            copy.click()
            actual = page.evaluate("navigator.clipboard.readText()")
            assert actual.replace("\r\n", "\n").strip() == expected.strip()
            context.close()
            browser.close()
            # WebKit covers the mobile/desktop navigation and article path used by Safari.
            safari = playwright.webkit.launch(headless=True)
            try:
                with safari.new_context(is_mobile=True, has_touch=True, reduced_motion="reduce") as context:
                    page = context.new_page()
                    page.goto(f"http://127.0.0.1:8766/blog/{code_slug}/")
                    tag = page.locator(".post-tags .post-tag").first
                    color = tag.evaluate("el => getComputedStyle(el).color")
                    # Simulate the hover state WebKit can leave behind after touch navigation.
                    tag.hover()
                    page.dispatch_event("html", "pointerdown", {"pointerType": "touch"})
                    assert tag.evaluate("el => el.matches(':hover')")
                    expect(tag).to_have_css("color", color)
                    expect(tag).to_have_css("background-size", "0% 1.5px")
                for width in (390, 1024):
                    context = safari.new_context(viewport={"width": width, "height": 850},
                                                 reduced_motion="reduce")
                    page = context.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    check_site_navigation(page, width)
                    check_search(page)
                    page.goto(f"http://127.0.0.1:8766/blog/{code_slug}/")
                    assert page.locator("article.article").count() == 1
                    assert page.locator(".article-code button.code-copy").count() > 0
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
                    assert not errors, f"WebKit {width}px browser errors: {errors}"
                    context.close()
                context = safari.new_context(viewport={"width": 1700, "height": 850}, reduced_motion="reduce")
                check_toc_transitions(context.new_page(), code_slug)
                context.close()
            finally:
                safari.close()
            print("Chromium and WebKit smoke checks passed: navigation, mobile layout, search, themes and articles.")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
