"""Browser side of the stage 2 probes. Needs playwright (the df-harness-runner image).

Usage: python - <probe> <base url>   (prints one JSON result line; screenshots go to /out)
"""
import asyncio
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request

from playwright.async_api import async_playwright

BASE = ""
problems = []
notes = []
VALUE = '[data-testid="counter-value"]'
BUTTON = '[data-testid="increment-button"]'
INCREMENT = "**/counter/increment"
READ = "**/counter"

# Records every text the value element ever holds, and clicks that reach an enabled button.
SPY = """
window.__texts = []; window.__clicks = 0;
document.addEventListener('click', e => {
  if (e.target.closest && e.target.closest('[data-testid="increment-button"]')) window.__clicks++;
}, true);
new MutationObserver(() => {
  const el = document.querySelector('[data-testid="counter-value"]');
  if (el && window.__texts[window.__texts.length - 1] !== el.textContent) window.__texts.push(el.textContent);
}).observe(document, {subtree: true, childList: true, characterData: true});
"""


def bad(text):
    if len(problems) < 30:
        problems.append(text)


def api(method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as answer:
        return answer.status, answer.headers, answer.read()


def reset(n):
    api("POST", "/_test/reset", {"value": n})


def current():
    return json.loads(api("GET", "/counter")[2])["value"]


def add(n):
    for _ in range(n):
        api("POST", "/counter/increment")


async def shown(page):
    return (await page.locator(VALUE).inner_text(timeout=5000)).strip()


async def expect_shown(page, want, where, timeout=5.0):
    end = time.monotonic() + timeout
    while True:
        got = await shown(page)
        if got == str(want):
            return
        if time.monotonic() > end:
            bad(f"{where}: page shows {got!r}, expected {str(want)!r}")
            return
        await asyncio.sleep(0.05)


async def open_page(browser, width=1280, height=800, routes=()):
    page = await browser.new_page(viewport={"width": width, "height": height})
    page.log = []
    page.errors = []
    page.on("request", lambda r: page.log.append((r.method, r.url)))
    page.on("pageerror", lambda e: page.errors.append(f"page error: {e}"))
    page.on("console", lambda m: page.errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("requestfailed", lambda r: page.errors.append(f"request failed: {r.url}"))
    page.on("response", lambda r: page.errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    await page.add_init_script(SPY)
    for pattern, handler in routes:
        await page.route(pattern, handler)
    await page.goto(BASE + "/", wait_until="load", timeout=10000)
    return page


def posts(page):
    return sum(1 for m, u in page.log if m == "POST" and u.endswith("/counter/increment"))


async def never_unreturned(page, allowed, start, where):
    """B2: once the first server value is shown, every later text is a value the server returned."""
    texts = [t.strip() for t in await page.evaluate("window.__texts")]
    if str(start) not in texts:
        return
    for text in texts[texts.index(str(start)):]:
        if re.search(r"\d", text) and text not in {str(v) for v in allowed}:
            bad(f"{where}: element held {text!r}, which the server never returned (history {texts})")
            return


async def U4(browser):
    status, headers, _ = api("GET", "/")
    notes.append(f"GET /: {status} {headers.get('Content-Type')}")
    if status != 200 or "text/html" not in (headers.get("Content-Type") or ""):
        bad(f"GET / answered {status} {headers.get('Content-Type')}")
    page = await open_page(browser)
    for selector in (VALUE, BUTTON):
        if not await page.locator(selector).is_visible():
            bad(f"{selector} is not visible")
    urls = sorted({u for m, u in page.log if m == "GET" and u.startswith(BASE)} | {BASE + "/"})
    notes.append(f"loaded: {urls}")
    slowest = [0.0]

    def fetch():
        for url in urls:
            start = time.monotonic()
            try:
                urllib.request.urlopen(url, timeout=10).read()
            except urllib.error.HTTPError as exc:
                if "favicon" not in url:
                    bad(f"under load {url}: {exc.code}")
            except Exception as exc:
                bad(f"under load {url}: {type(exc).__name__}: {exc}")
            slowest[0] = max(slowest[0], time.monotonic() - start)

    threads = [threading.Thread(target=fetch) for _ in range(100)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    notes.append(f"slowest under 100 clients: {slowest[0]:.3f} s")
    if slowest[0] > 2.5:
        bad(f"slowest page or asset answer took {slowest[0]:.2f} s")


async def U5(browser):
    for seed in (0, 7, 999999, 1000000):
        reset(seed)
        page = await open_page(browser)
        await expect_shown(page, seed, f"seed {seed}")
        for pseudo in ("::before", "::after"):
            content = await page.locator(VALUE).evaluate(
                "(e, p) => [e, ...e.querySelectorAll('*')].map(x => getComputedStyle(x, p).content)", pseudo)
            if any(c not in ("none", "normal", '""') for c in content):
                bad(f"generated {pseudo} text on the value element: {content}")
        if not await page.locator(VALUE).is_visible():
            bad(f"seed {seed}: value element not visible")
        await never_unreturned(page, [seed], seed, f"seed {seed}")
        if seed == 1000000:
            await page.locator(BUTTON).click()
            await expect_shown(page, 1000001, "click past 1000000")
        await page.close()


async def U6(browser):
    reset(7)
    page = await open_page(browser)
    await expect_shown(page, 7, "load")
    button = page.locator(BUTTON)
    kind = await button.evaluate("e => [e.tagName, e.type || '', e.getAttribute('role') || '']")
    notes.append(f"element: {kind}")
    is_button = kind[0] == "BUTTON" or (kind[0] == "INPUT" and kind[1] in ("button", "submit")) or kind[2] == "button"
    if not is_button:
        bad(f"increment-button is not a button: {kind}")
    if not await button.is_enabled():
        bad("button is disabled after load")
    await button.click()
    await expect_shown(page, 8, "mouse click")
    for n, key in ((9, "Enter"), (10, "Space")):
        await button.focus()
        await page.keyboard.press(key)
        await expect_shown(page, n, f"{key} key")
    await asyncio.sleep(1)
    if current() != 10:
        bad(f"three presses left the server at {current()}, expected 10")


async def U7(browser):
    reset(7)
    page = await open_page(browser)
    await expect_shown(page, 7, "load")
    await asyncio.sleep(1)
    reads = sum(1 for m, u in page.log if m == "GET" and u.split("?")[0] == BASE + "/counter")
    notes.append(f"requests on load: {page.log}")
    if reads < 1:
        bad("page load did not call GET /counter")
    if posts(page) or current() != 7:
        bad(f"page load changed the counter: {posts(page)} POSTs, server {current()}")
    await page.close()

    async def fake(route):
        await route.fulfill(status=200, content_type="application/json", body='{"value":4242}')

    page = await open_page(browser, routes=[(READ, fake)])
    await expect_shown(page, 4242, "GET /counter answered 4242")


async def U8(browser):
    reset(7)
    page = await open_page(browser)
    await expect_shown(page, 7, "load")
    await page.locator(BUTTON).click()
    await expect_shown(page, 8, "one click")
    await asyncio.sleep(1.5)
    if posts(page) != 1 or current() != 8:
        bad(f"one click: {posts(page)} POSTs, server {current()}")
    await never_unreturned(page, [7, 8], 7, "one click")
    await page.close()

    reset(7)
    page = await open_page(browser)
    await expect_shown(page, 7, "load")
    add(5)
    await page.locator(BUTTON).click()
    await expect_shown(page, 13, "click after another client added 5")
    await never_unreturned(page, [7, 13], 7, "other client")
    await page.close()

    async def fake(route):
        await route.fulfill(status=200, content_type="application/json", body='{"value":5000}')

    reset(7)
    page = await open_page(browser, routes=[(INCREMENT, fake)])
    await expect_shown(page, 7, "load")
    await page.locator(BUTTON).click()
    await expect_shown(page, 5000, "POST answered 5000")
    await page.close()

    async def slow(route):
        answer = await route.fetch()
        await asyncio.sleep(0.4)
        await route.fulfill(response=answer)

    reset(0)
    page = await open_page(browser, routes=[(INCREMENT, slow)])
    await expect_shown(page, 0, "load")
    box = await page.locator(BUTTON).bounding_box()
    for _ in range(10):
        await page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        await asyncio.sleep(0.03)
    await asyncio.sleep(6)
    clicks = await page.evaluate("window.__clicks")
    notes.append(f"10 fast clicks: {clicks} reached the enabled button, {posts(page)} POSTs")
    if clicks < 1 or posts(page) != clicks or current() != clicks:
        bad(f"fast clicks: {clicks} enabled clicks, {posts(page)} POSTs, server {current()}")
    await expect_shown(page, current(), "after fast clicks")
    await page.close()

    delays = [1.5, 0.1]

    async def reorder(route):
        delay = delays.pop(0) if delays else 0.1
        answer = await route.fetch()
        await asyncio.sleep(delay)
        await route.fulfill(response=answer)

    reset(7)
    page = await open_page(browser, routes=[(INCREMENT, reorder)])
    await expect_shown(page, 7, "load")
    box = await page.locator(BUTTON).bounding_box()
    for _ in range(2):
        await page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        await asyncio.sleep(0.2)
    await asyncio.sleep(3)
    await expect_shown(page, current(), "first answer arriving after the second")
    await page.close()

    async def slow_read(route):
        answer = await route.fetch()
        await asyncio.sleep(1.5)
        await route.fulfill(response=answer)

    reset(7)
    page = await browser.new_page()
    page.log = []
    page.on("request", lambda r: page.log.append((r.method, r.url)))
    await page.add_init_script(SPY)
    await page.route(READ, slow_read)
    await page.goto(BASE + "/", wait_until="domcontentloaded")
    await asyncio.sleep(0.4)
    box = await page.locator(BUTTON).bounding_box()
    await page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    await asyncio.sleep(3)
    clicks = await page.evaluate("window.__clicks")
    notes.append(f"click before the first read answered: {clicks} reached an enabled button, server {current()}")
    if posts(page) != clicks:
        bad(f"click during load: {clicks} enabled clicks, {posts(page)} POSTs")
    await expect_shown(page, current(), "click while the first read is unanswered")
    await page.close()

    async def fail(route):
        await route.fulfill(status=500, body="no")

    async def drop(route):
        await route.abort()

    for name, handler in (("POST answered 500", fail), ("POST connection dropped", drop)):
        reset(7)
        page = await open_page(browser, routes=[(INCREMENT, handler)])
        await expect_shown(page, 7, "load")
        await page.locator(BUTTON).click()
        await asyncio.sleep(1.5)
        notes.append(f"{name}: element holds {await shown(page)!r}")
        await never_unreturned(page, [7], 7, name)
        await page.close()


async def U9(browser):
    reset(7)
    page = await open_page(browser)
    await expect_shown(page, 7, "load")
    add(3)
    await page.reload()
    await expect_shown(page, 10, "reload after another client added 3")
    reset(2)
    await page.reload()
    await expect_shown(page, 2, "reload after a lower seed")


async def layout(page, where):
    data = await page.evaluate("""() => {
      const out = {scroll: document.documentElement.scrollWidth, width: document.documentElement.clientWidth,
                   height: window.innerHeight};
      for (const id of ['counter-value', 'increment-button']) {
        const el = document.querySelector(`[data-testid="${id}"]`);
        const r = el.getBoundingClientRect(), s = getComputedStyle(el);
        const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        let opacity = 1;
        for (let x = el; x; x = x.parentElement) opacity *= parseFloat(getComputedStyle(x).opacity);
        out[id] = {l: r.left, t: r.top, r: r.right, b: r.bottom, font: parseFloat(s.fontSize),
                   opacity, onTop: !!hit && el.contains(hit), overflow: el.scrollWidth - el.clientWidth,
                   color: s.color, background: s.backgroundColor};
      }
      return out;
    }""")
    notes.append(f"{where}: {json.dumps(data)}")
    if data["scroll"] > data["width"]:
        bad(f"{where}: sideways scrolling, content {data['scroll']} px in a {data['width']} px window")
    a, b = data["counter-value"], data["increment-button"]
    for name, box in (("counter-value", a), ("increment-button", b)):
        if box["l"] < 0 or box["r"] > data["width"] or box["t"] < 0 or box["b"] > data["height"]:
            bad(f"{where}: {name} is outside the window {box}")
        if box["font"] < 12 or box["opacity"] < 0.9 or not box["onTop"]:
            bad(f"{where}: {name} is not readable (font {box['font']}, opacity {box['opacity']}, on top {box['onTop']})")
    if a["l"] < b["r"] and b["l"] < a["r"] and a["t"] < b["b"] and b["t"] < a["b"]:
        bad(f"{where}: the two elements overlap")


async def U10(browser):
    for width, height in ((320, 568), (390, 844), (1280, 800)):
        for seed in (7, 1000000):
            reset(seed)
            page = await open_page(browser, width, height)
            await expect_shown(page, seed, "load")
            for state in ("loaded", "clicked", "reloaded"):
                if state == "clicked":
                    await page.locator(BUTTON).click()
                    await expect_shown(page, seed + 1, "click")
                if state == "reloaded":
                    await page.reload()
                    await expect_shown(page, seed + 1, "reload")
                await layout(page, f"{width}px {state} {seed}")
                await page.screenshot(path=f"/out/{width}-{state}-{seed}.png")
            await page.close()


async def U11(browser):
    reset(7)
    page = await open_page(browser)
    await expect_shown(page, 7, "load")
    await page.locator(BUTTON).click()
    await expect_shown(page, 8, "click")
    await page.reload()
    await expect_shown(page, 8, "reload")
    await asyncio.sleep(1)
    notes.append(f"requests: {sorted(set(page.log))}")
    for _, url in page.log:
        if not url.startswith((BASE + "/", "data:")):
            bad(f"request to another origin: {url}")
    for error in page.errors:
        if "favicon" not in error and not (error.startswith("console:") and "404" in error):
            bad(error)
    errors_404 = [e for e in page.errors if e.startswith("console:") and "404" in e]
    other_404 = [e for e in page.errors if e.startswith("404") and "favicon" not in e]
    if errors_404 and other_404:
        bad(f"missing files: {other_404}")
    for url in sorted({u for m, u in page.log if m == "GET" and u.startswith(BASE)}):
        try:
            text = urllib.request.urlopen(url, timeout=10).read().decode("utf-8", "replace")
        except urllib.error.HTTPError:
            continue
        outside = re.findall(r"""(?:https?:)?//[A-Za-z0-9-]+\.[A-Za-z]{2,}[^\s"'<>)]*""", text)
        outside = [o for o in outside if "www.w3.org" not in o]
        if outside:
            notes.append(f"outside addresses written in {url}: {outside}")


async def U12(browser):
    reset(7)
    page = await open_page(browser)
    await expect_shown(page, 7, "load")
    for state in ("loaded", "clicked", "reloaded"):
        if state == "clicked":
            await page.locator(BUTTON).click()
            await expect_shown(page, 8, "click")
        if state == "reloaded":
            await page.reload()
            await expect_shown(page, 8, "reload")
        for selector in (VALUE, BUTTON):
            n = await page.locator(selector).count()
            if n != 1:
                bad(f"{state}: {n} elements match {selector}")


async def main(probe):
    async with async_playwright() as play:
        browser = await play.chromium.launch()
        try:
            await globals()[probe](browser)
        except Exception as exc:
            bad(f"probe stopped: {type(exc).__name__}: {str(exc)[:600]}")
        await browser.close()


if __name__ == "__main__":
    probe, BASE = sys.argv[1], sys.argv[2].rstrip("/")
    end = time.monotonic() + 60
    while True:
        try:
            api("GET", "/health")
            break
        except Exception:
            if time.monotonic() > end:
                bad("not healthy within 60 s")
                break
            time.sleep(0.1)
    asyncio.run(main(probe))
    print(json.dumps({"probe": probe, "ok": not problems, "problems": problems, "notes": notes}))
