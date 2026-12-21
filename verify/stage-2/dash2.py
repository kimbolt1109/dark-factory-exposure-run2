"""Rows S2-30..S2-38: the dashboard, driven in a headless browser on the host against the service on a published port.
python dash2.py --base http://127.0.0.1:PORT --out DIR [--folder SERVICE_FOLDER]   (screenshots to DIR/shots)
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib2  # noqa: E402
import lib  # noqa: E402
from lib import F, SC, O, T1, T2, call, world, reset, scrub  # noqa: E402
from lib2 import rel2, adv2, scan2, all_exposures2  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROWS = {r: [] for r in ('S2-30', 'S2-31', 'S2-32', 'S2-33', 'S2-34', 'S2-35', 'S2-36', 'S2-37', 'S2-38')}
TID = 'data-testid'


def bad(row, msg):
    ROWS[row].append(scrub(msg)[:400])


def sel(t):
    return '[%s="%s"]' % (TID, t)


def seed_many():
    deps = [{'deployment_id': 'e%d' % (i + 1), 'team_id': 't1' if i < 2 else 't2', 'criticality': 1 + i, 'windows': list(range(7))} for i in range(3)]
    reset(world(deployments=deps))
    spec = [('plain', 'libz', '1.0.0', '2.0.0'), ('wren', 'libz', '1.0.0', '2.0.0'), ('heron', 'libz', '1.0', '2.0'), ('crane', 'libz', '1.0', '2.0')]
    for e, p, v0, v1 in spec:
        rel2(e, p, v0, 0)
        rel2(e, p, v1, 0)
    n = 0
    for e, p, v0, v1 in spec:
        for i in range(6):
            n += 1
            adv2('ADV-%s-%02d' % (e, i), e, p, [{'introduced': None, 'fixed': v1}], sev=[10, 45, 75, 95, 100, 0][i], day=1)
    for d in ('e1', 'e2', 'e3'):
        scan2(d, [(e, p, v0) for e, p, v0, v1 in spec], 6)
    lib.expl('ADV-heron-02', 7)
    lib.expl('ADV-plain-00', 7)
    rel2('plain', 'later', '1.0.0', 40)       # moves the highest day so that low-severity exposures are overdue


def seed_none():
    reset(world())
    rel2('plain', 'quiet', '1.0.0', 0)


def vis(page, t):
    el = page.query_selector(sel(t))
    return bool(el and el.is_visible())


def any_fleet_visible(page):
    for el in page.query_selector_all('[%s^="summary-"], [%s^="exposure-"]' % (TID, TID)):
        if el.is_visible():
            return el.get_attribute(TID)
    return None


def text(page, t):
    el = page.query_selector(sel(t))
    return el.inner_text().strip() if el else None


def open_with(page, tok):
    page.fill(sel('dashboard-token'), tok)
    page.click(sel('dashboard-open'))


def wait_state(page, what, timeout=6000):
    try:
        if what == 'loaded':
            page.wait_for_selector(sel('summary-day'), state='visible', timeout=timeout)
        elif what == 'error':
            page.wait_for_selector(sel('dashboard-error'), state='visible', timeout=timeout)
        return True
    except Exception:
        return False


def rows_of(page):
    cont = page.query_selector(sel('exposures'))
    out = []
    if cont:
        for ch in cont.query_selector_all(':scope > *'):
            out.append(ch.get_attribute(TID))
    return out


def run(base, outdir, folder):
    lib.svc = lib.Svc(base)
    shots = os.path.join(outdir, 'shots')
    os.makedirs(shots, exist_ok=True)
    seed_many()
    api = all_exposures2(O)
    summ = call('GET', '/summary', token=O).j
    ext = []
    with sync_playwright() as p:
        br = p.chromium.launch(channel='chrome', headless=True)
        ctx = br.new_context(viewport={'width': 1280, 'height': 800})
        page = ctx.new_page()
        reqs = []
        page.on('request', lambda r: reqs.append(r.url))
        errs = []
        page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errs.append('pageerror ' + str(e)))
        # ---------- S2-30
        r = call('GET', '/dashboard')
        if not (r.s == 200 and 'text/html' in r.h.get('content-type', '')):
            bad('S2-30', 'GET /dashboard without a token: %s %s' % (r.s, r.h.get('content-type')))
        if r.t > 0.5:
            bad('S2-30', 'GET /dashboard took %.3fs' % r.t)
        body = r.text
        for m_ in re.findall(r'(?:src|href|action)\s*=\s*["\']?\s*((?:https?:)?//[^"\'\s>]+)', body, re.I) + re.findall(r'url\(\s*["\']?((?:https?:)?//[^)"\']+)', body, re.I) + re.findall(r'@import\s+["\']((?:https?:)?//[^"\']+)', body, re.I):
            bad('S2-30', 'dashboard refers to another host: %s' % m_)
        for m_ in re.findall(r'(?:fetch|open|import|importScripts|WebSocket|EventSource)\s*\(\s*[`"\']((?:https?:)?//[^`"\']+)', body):
            bad('S2-30', 'dashboard script contacts another host: %s' % m_)
        r2 = call('GET', '/dashboard', token='whatever')
        if r2.s != 200:
            bad('S2-30', 'GET /dashboard with a token header: %s' % r2.s)
        r3 = call('GET', '/dashboard/')
        # ---------- initial
        page.goto(base + '/dashboard')
        page.wait_for_load_state('networkidle')
        for t in ('dashboard-token', 'dashboard-open', 'dashboard-refresh'):
            if not vis(page, t):
                bad('S2-31', 'initial page: %s not visible' % t)
        if page.query_selector(sel('dashboard-token')).get_attribute('type') not in ('password', 'text', None, 'search'):
            pass
        v = any_fleet_visible(page)
        if v:
            bad('S2-37', 'initial page shows fleet element %s' % v)
        if vis(page, 'dashboard-error'):
            bad('S2-32', 'initial page shows an error')
        if vis(page, 'exposures') and rows_of(page):
            bad('S2-37', 'initial page shows exposure rows')
        # refresh before open: no-op
        page.click(sel('dashboard-refresh'))
        time.sleep(0.8)
        if any_fleet_visible(page) or vis(page, 'dashboard-error'):
            bad('S2-31', 'refresh before open should do nothing; fleet=%s error=%s' % (any_fleet_visible(page), vis(page, 'dashboard-error')))
        page.screenshot(path=os.path.join(shots, 'initial-desktop.png'))
        # ---------- errors
        for label, tok in (('wrong token', 'wrongtokenaa'), ('empty token', ''), ('team token', T1), ('scanner token', SC), ('feed token', F)):
            page.goto(base + '/dashboard')
            open_with(page, tok)
            if not wait_state(page, 'error', 4000):
                bad('S2-32', '%s: dashboard-error not shown' % label)
            elif not text(page, 'dashboard-error'):
                bad('S2-32', '%s: dashboard-error is empty' % label)
            v = any_fleet_visible(page)
            if v:
                bad('S2-37', '%s: fleet element %s visible after a failed open' % (label, v))
        page.goto(base + '/dashboard')
        open_with(page, 'wrongtokenaa')
        wait_state(page, 'error')
        page.screenshot(path=os.path.join(shots, 'error-desktop.png'))
        err_text = text(page, 'dashboard-error')
        if 'wrongtokenaa' in (err_text or ''):
            bad('S2-32', 'the error text repeats the token')
        # success after failure hides the error
        open_with(page, O)
        if not wait_state(page, 'loaded'):
            bad('S2-31', 'open with the ops token did not load the fleet')
        else:
            time.sleep(0.5)
            if vis(page, 'dashboard-error'):
                bad('S2-32', 'error still visible after a successful open')
        # ---------- loaded
        page.wait_for_timeout(500)
        page.screenshot(path=os.path.join(shots, 'loaded-desktop.png'))
        for k, key in (('summary-day', 'day'), ('summary-open-exposures', 'open_exposures'), ('summary-overdue', 'overdue'),
                       ('summary-exploited-open', 'exploited_open'), ('summary-risk', 'risk')):
            t = text(page, k)
            if t is None or not vis(page, k):
                bad('S2-31', '%s not visible after open' % k)
            elif not re.fullmatch(r'\d+', t):
                bad('S2-33', '%s text %r is not a plain decimal integer' % (k, t))
            elif int(t) != summ[key]:
                bad('S2-33', '%s shows %s, GET /summary says %s' % (k, t, summ[key]))
        if summ['overdue'] == 0 or summ['exploited_open'] == 0:
            bad('S2-31', 'driver world has no overdue or exploited exposure (probe problem)')
        rows = rows_of(page)
        exp50 = ['exposure-%s/%s' % (e['deployment_id'], e['advisory_id']) for e in api[:50]]
        if len(api) <= 50:
            bad('S2-35', 'driver world has only %d exposures (probe problem)' % len(api))
        if rows != exp50:
            bad('S2-35', 'exposures container children differ from the first 50 exposures: got %d children, first %s; expected %d, first %s' % (len(rows), rows[:2], len(exp50), exp50[:2]))
        # row details
        for e in api[:50]:
            k = 'exposure-%s/%s' % (e['deployment_id'], e['advisory_id'])
            exp_pkg = '%s %s' % (e['ecosystem'], e['package'])
            got = (text(page, k + '-package'), text(page, k + '-version'), text(page, k + '-due'), text(page, k + '-state'))
            st = 'exploited' if e['exploited'] else ('overdue' if e['overdue'] else 'open')
            exp = (exp_pkg, e['version'], str(e['fix_by']), st)
            if got != exp:
                bad('S2-36', '%s: shows %s, expected %s' % (k, got, exp))
                break
        states = {text(page, 'exposure-%s/%s-state' % (e['deployment_id'], e['advisory_id'])) for e in api[:50]}
        if states != {'exploited', 'overdue', 'open'} and states != {'exploited', 'overdue'}:
            bad('S2-36', 'states shown %s; the world has all three' % sorted(s for s in states if s))
        # dashboard issues no other request than same-origin
        for u in reqs:
            if not u.startswith(base):
                bad('S2-30', 'the page requested another origin: %s' % u)
        # ---------- ecosystem filter
        sel_el = page.query_selector(sel('exposures-ecosystem'))
        if not sel_el:
            bad('S2-34', 'exposures-ecosystem missing')
        else:
            opts = [o.get_attribute('value') for o in sel_el.query_selector_all('option')]
            if opts != ['', 'plain', 'wren', 'heron', 'crane']:
                bad('S2-34', 'select options %s, expected ["", plain, wren, heron, crane]' % opts)
            if sel_el.input_value() != '':
                bad('S2-34', 'initial filter value %r' % sel_el.input_value())
            for eco in ('heron', 'wren', 'crane', 'plain'):
                sel_el.select_option(eco)
                time.sleep(0.9)
                want_ = ['exposure-%s/%s' % (e['deployment_id'], e['advisory_id']) for e in all_exposures2(O, eco=eco)][:50]
                got_ = rows_of(page)
                if got_ != want_:
                    bad('S2-34', 'filter %s: %d rows (first %s) expected %d (first %s)' % (eco, len(got_), got_[:1], len(want_), want_[:1]))
                    break
                for k in got_[:3]:
                    t = text(page, k + '-package') or ''
                    if not t.startswith(eco + ' '):
                        bad('S2-34', 'filter %s row shows %r' % (eco, t))
                # summary stays the fleet summary
                if text(page, 'summary-open-exposures') != str(summ['open_exposures']):
                    bad('S2-34', 'filter %s changed the summary: %s' % (eco, text(page, 'summary-open-exposures')))
            sel_el.select_option('heron')
            time.sleep(0.9)
            page.screenshot(path=os.path.join(shots, 'filtered-desktop.png'))
            # refresh keeps token and filter and picks up new data
            rel2('heron', 'libz', '3.0', 41)
            adv2('ADV-heron-new', 'heron', 'libz', [{'introduced': None, 'fixed': '3.0'}], sev=50, day=41)
            page.click(sel('dashboard-refresh'))
            time.sleep(1.0)
            if sel_el.input_value() != 'heron':
                bad('S2-31', 'refresh changed the filter to %r' % sel_el.input_value())
            if page.input_value(sel('dashboard-token')) != O:
                bad('S2-31', 'refresh changed the token field')
            want_ = ['exposure-%s/%s' % (e['deployment_id'], e['advisory_id']) for e in all_exposures2(O, eco='heron')][:50]
            got_ = rows_of(page)
            if got_ != want_ or not any('ADV-heron-new' in g for g in got_):
                bad('S2-31', 'after refresh (new advisory) rows %d expected %d, new advisory shown: %s' % (len(got_), len(want_), any('ADV-heron-new' in g for g in got_)))
            if text(page, 'summary-day') != str(call('GET', '/summary', token=O).j['day']):
                bad('S2-31', 'refresh did not update the summary')
            page.screenshot(path=os.path.join(shots, 'refreshed-desktop.png'))
        # ---------- failed attempt after success hides the fleet
        open_with(page, 'wrongtokenaa')
        if not wait_state(page, 'error', 4000):
            bad('S2-32', 'a wrong token after a success shows no error')
        time.sleep(0.4)
        v = any_fleet_visible(page)
        if v:
            bad('S2-37', 'after a failed open following a success the fleet is still visible (%s)' % v)
        # ---------- loaded none
        seed_none()
        page.goto(base + '/dashboard')
        open_with(page, O)
        if not wait_state(page, 'loaded'):
            bad('S2-31', 'open on an empty fleet did not show the summary')
        else:
            time.sleep(0.4)
            if rows_of(page):
                bad('S2-35', 'empty fleet shows %d exposure rows' % len(rows_of(page)))
            if text(page, 'summary-open-exposures') != '0':
                bad('S2-33', 'empty fleet summary-open-exposures %r' % text(page, 'summary-open-exposures'))
            page.screenshot(path=os.path.join(shots, 'loaded-none-desktop.png'))
        errs = [e for e in errs if not e.startswith('Failed to load resource')]
        if errs:
            bad('S2-30', 'browser errors: %s' % errs[:3])
        ctx.close()
        # ---------- phone and desktop screenshots in every named state + horizontal scroll
        for name, (wd, ht) in (('phone', (390, 844)), ('desktop', (1280, 800))):
            seed_many()
            c = br.new_context(viewport={'width': wd, 'height': ht})
            pg = c.new_page()

            def scroll_check(state):
                sw = pg.evaluate('Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0)')
                iw = pg.evaluate('window.innerWidth')
                if sw > iw and name == 'phone':
                    bad('S2-38', 'phone width: horizontal scroll in state %s (scrollWidth %d > %d)' % (state, sw, iw))
                if sw > iw and name == 'desktop':
                    bad('S2-38', 'desktop width: horizontal scroll in state %s (scrollWidth %d > %d)' % (state, sw, iw))

            def shot(state):
                pg.wait_for_timeout(400)
                scroll_check(state)
                pg.screenshot(path=os.path.join(shots, '%s-%s.png' % (state, name)), full_page=True)
            pg.goto(base + '/dashboard')
            shot('1-initial')
            open_with(pg, 'wrongtokenaa')
            wait_state(pg, 'error')
            shot('2-error')
            open_with(pg, O)
            wait_state(pg, 'loaded')
            shot('3-loaded-with-exposures')
            pg.query_selector(sel('exposures-ecosystem')).select_option('crane')
            pg.wait_for_timeout(900)
            shot('5-ecosystem-filter')
            pg.click(sel('dashboard-refresh'))
            pg.wait_for_timeout(900)
            shot('6-after-refresh')
            seed_none()
            pg.query_selector(sel('exposures-ecosystem')).select_option('')
            pg.click(sel('dashboard-refresh'))
            pg.wait_for_timeout(900)
            shot('4-loaded-none')
            c.close()
        br.close()
    shots_found = sorted(os.listdir(shots))
    need = ['%s-%s.png' % (s, w) for s in ('1-initial', '2-error', '3-loaded-with-exposures', '4-loaded-none', '5-ecosystem-filter', '6-after-refresh') for w in ('phone', 'desktop')]
    for n in need:
        if n not in shots_found:
            bad('S2-38', 'screenshot %s missing' % n)
    if folder:
        note = os.path.join(folder, 'DASHBOARD.md')
        if not os.path.exists(note):
            bad('S2-38', 'DASHBOARD.md is missing from the service folder')
        else:
            t = open(note, encoding='utf-8', errors='replace').read()
            if len(t) < 200 or '390' not in t or '1280' not in t:
                bad('S2-38', 'DASHBOARD.md is too short or does not name the 390x844 and 1280x800 widths')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--folder')
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    try:
        run(a.base, a.out, a.folder)
    except Exception:
        import traceback
        for k in ROWS:
            ROWS[k].append('dashboard run crashed: ' + traceback.format_exc()[-500:])
    out = {'complete': True, 'rows': [{'row': k, 'status': 'PASS' if not v else 'FAIL', 'failures': v[:8]} for k, v in sorted(ROWS.items())]}
    json.dump(out, open(os.path.join(a.out, 'dash.json'), 'w'), indent=1)
    for r in out['rows']:
        print(r['row'], r['status'], r['failures'][:3])
    sys.exit(0 if all(r['status'] == 'PASS' for r in out['rows']) else 1)


if __name__ == '__main__':
    main()
