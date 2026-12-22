"""Writes dashboard.html: the stage-4 dashboard page, unchanged, answered from recorded replies.
Made by the human side after the run. Seed a stage-4 service first (README.md, "The app"), then from the
repository root: python docs/make_demo.py http://127.0.0.1:8080 opstok docs/dashboard.html"""
import json, sys, urllib.request
sys.dont_write_bytecode = True
sys.path.insert(0, "stage-4")
from app.dashboard import PAGE

base, token, out = sys.argv[1:4]
paths = ["/summary"] + ["/exposures?limit=50" + e for e in ("", *("&ecosystem=" + n for n in ("plain", "wren", "heron", "crane")))]


def get(path):
    request = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(request) as answer:
        return json.load(answer)


data = json.dumps({p: get(p) for p in paths}).replace("<", "\\u003c")
stub = ("<script>(function(){var R=%s;window.fetch=function(p,o){var ok=o.headers.Authorization===%s;"
        "return Promise.resolve({ok:ok,status:ok?200:401,json:function(){return Promise.resolve(R[p]);}});};})();</script>\n"
        % (data, json.dumps("Bearer " + token)))
note = ('<p style="margin:0;padding:10px 16px;background:#1b2430;color:#fff">Recorded answers from a stage-4 service, '
        'not a running one. The page itself is unchanged. The token is <b>%s</b>; any other shows the error state.</p>\n' % token)
page = PAGE.replace("<main>", note + "<main>", 1).replace("<script>", stub + "<script>", 1)
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write(page)
