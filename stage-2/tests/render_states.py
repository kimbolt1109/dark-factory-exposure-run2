"""Renders every dashboard state at phone and desktop widths (a developer tool,
not part of the service). Usage: python render_states.py <base url> <out dir>

Needs playwright with a chromium; the checks run it inside the harness runner
image against a service container on the same Docker network."""
import json
import sys
import urllib.request

BASE, OUT = sys.argv[1], sys.argv[2]
OPS = "opstok"
SIZES = {"phone": {"width": 390, "height": 844}, "desktop": {"width": 1280, "height": 800}}
n = [0]


def call(method, path, body=None, token=None):
    n[0] += 1
    h = {"Content-Type": "application/json", "Idempotency-Key": "render-%d" % n[0]}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, method=method, headers=h,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


RESET = {"teams": [{"team_id": "t1", "token": "tokaaa"}],
         "deployments": [
             {"deployment_id": "deployment-production-eu-west-1-primary", "team_id": "t1", "criticality": 4, "windows": [0, 3]},
             {"deployment_id": "d2", "team_id": "t1", "criticality": 2, "windows": [1]},
             {"deployment_id": "d3", "team_id": "t1", "criticality": 5, "windows": [2, 5]}],
         "feed_token": "feedtok", "scanner_token": "scantok", "ops_token": OPS}
BIG = "deployment-production-eu-west-1-primary"


def seed():
    call("POST", "/_test/reset", RESET)
    for eco, pkg, vers in (("plain", "libz", ["1.0.0", "2.0.0"]), ("heron", "libz", ["1.9", "2.0"]),
                           ("wren", "pkg-with-a-long-name-for-wrapping", ["1.0.0-rc.1", "1.0.0"]),
                           ("crane", "lib", ["1.2-1", "1.3-1"])):
        for v in vers:
            call("POST", "/releases", {"ecosystem": eco, "package": pkg, "version": v, "day": 0}, "feedtok")
    adv = (("A1", "plain", "libz", None, "2.0.0", 95), ("A2", "heron", "libz", "1.0", "2.0", 80),
           ("ADVISORY-2026-0001-with-a-rather-long-identifier", "wren", "pkg-with-a-long-name-for-wrapping", None, "1.0.0", 50),
           ("A4", "crane", "lib", None, "1.3-1", 20), ("A5", "heron", "libz", "1.5", "2.0", 45))
    for aid, eco, pkg, lo, hi, sev in adv:
        call("POST", "/advisories", {"advisory_id": aid, "ecosystem": eco, "package": pkg,
                                     "ranges": [{"introduced": lo, "fixed": hi}], "severity": sev,
                                     "likelihood": 10, "day": 1}, "feedtok")
    for d in (BIG, "d2", "d3"):
        call("POST", "/deployments/%s/scans" % d, {"day": 2, "packages": [
            {"package": "libz", "version": "1.0.0"}, {"ecosystem": "heron", "package": "libz", "version": "1.9.0"},
            {"ecosystem": "wren", "package": "pkg-with-a-long-name-for-wrapping", "version": "1.0.0-rc.1+build.5"},
            {"ecosystem": "crane", "package": "lib", "version": "1.2-1"}]}, "scantok")
    call("POST", "/advisories/A2/exploited", {"day": 3}, "feedtok")
    call("POST", "/deployments/d2/changes", {"day": 40, "criticality": 3}, OPS)


def shot(page, name, size):
    page.screenshot(path="%s/%s-%s.png" % (OUT, name, size), full_page=True)
    sw = page.evaluate("document.documentElement.scrollWidth")
    cw = page.evaluate("document.documentElement.clientWidth")
    print(name, size, "scrollWidth", sw, "clientWidth", cw, "horizontal-scroll" if sw > cw else "ok")


def run():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for size, vp in SIZES.items():
            page = browser.new_page(viewport=vp)
            call("POST", "/_test/reset", RESET)
            page.goto(BASE + "/dashboard")
            shot(page, "1-initial", size)
            page.get_by_test_id("dashboard-token").fill("wrong")
            page.get_by_test_id("dashboard-open").click()
            page.get_by_test_id("dashboard-error").wait_for(state="visible")
            shot(page, "2-error", size)
            page.get_by_test_id("dashboard-token").fill(OPS)
            page.get_by_test_id("dashboard-open").click()
            page.get_by_test_id("summary-day").wait_for(state="visible")
            shot(page, "3-loaded-none", size)
            seed()
            page.goto(BASE + "/dashboard")
            page.get_by_test_id("dashboard-token").fill(OPS)
            page.get_by_test_id("dashboard-open").click()
            page.get_by_test_id("summary-risk").wait_for(state="visible")
            shot(page, "4-loaded", size)
            page.get_by_test_id("exposures-ecosystem").select_option("heron")
            page.wait_for_function("document.querySelectorAll('[data-testid^=\"exposure-\"][data-testid$=\"-package\"]').length > 0 && "
                                   "[...document.querySelectorAll('[data-testid$=\"-package\"]')].every(e => e.textContent.startsWith('heron'))")
            shot(page, "5-filter-heron", size)
            call("POST", "/deployments/d3/scans", {"day": 41, "packages": [
                {"ecosystem": "heron", "package": "libz", "version": "2.0"}]}, "scantok")
            page.get_by_test_id("dashboard-refresh").click()
            page.wait_for_timeout(500)
            shot(page, "6-after-refresh", size)
            page.close()
        browser.close()


run()
