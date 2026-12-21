"""The operations dashboard page (GET /dashboard): one static, self-contained
HTML document. It loads nothing from any other host."""

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Exposure dashboard</title>
<style>
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#f4f6f8;color:#1b2430;font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:960px;margin:0 auto;padding:16px}
h1{font-size:1.5rem;margin:8px 0 2px}
.hint{margin:0 0 16px;color:#4a5668}
.card{background:#fff;border:1px solid #d5dbe3;border-radius:10px;padding:14px;margin-bottom:16px}
.controls{display:grid;gap:12px;grid-template-columns:minmax(0,1fr)}
label{display:block;font-weight:600;font-size:.9rem;margin-bottom:4px}
input,select{width:100%;min-height:44px;font:inherit;padding:8px 10px;border:1px solid #98a4b3;border-radius:8px;background:#fff;color:inherit}
.buttons{display:flex;gap:10px}
button{flex:1;min-height:44px;font:inherit;font-weight:600;border-radius:8px;border:1px solid #1d4f91;background:#1d4f91;color:#fff;cursor:pointer}
button.secondary{background:#fff;color:#1d4f91}
button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #f2b705;outline-offset:1px}
.error{margin-top:12px;padding:10px 12px;border:1px solid #b3261e;border-radius:8px;background:#fdecea;color:#7a1410;font-weight:600}
[hidden]{display:none!important}
.tiles{display:grid;gap:10px;grid-template-columns:repeat(2,minmax(0,1fr));margin-bottom:16px}
.tile{background:#fff;border:1px solid #d5dbe3;border-radius:10px;padding:10px 12px;min-width:0}
.tile .cap{display:block;font-size:.8rem;color:#4a5668}
.tile .num{display:block;font-size:1.5rem;font-weight:700;overflow-wrap:anywhere}
#exposures{display:grid;gap:8px}
.row{display:grid;gap:4px 12px;grid-template-columns:minmax(0,1fr) auto;background:#fff;border:1px solid #d5dbe3;border-radius:10px;padding:10px 12px;min-width:0}
.row .id{font-weight:700;overflow-wrap:anywhere;min-width:0}
.row .pk{grid-column:1/2;overflow-wrap:anywhere;min-width:0}
.row .ver{grid-column:1/2;color:#4a5668;overflow-wrap:anywhere;min-width:0}
.row .due{grid-column:1/2}
.row .due::before{content:"due day ";color:#4a5668;font-size:.85rem}
.row .st{grid-column:2/3;grid-row:1/2;align-self:start;padding:2px 10px;border-radius:999px;font-size:.85rem;font-weight:700;border:1px solid}
.st.open{background:#e8f1fb;color:#14416e;border-color:#14416e}
.st.overdue{background:#fff3d6;color:#6b4a00;border-color:#6b4a00}
.st.exploited{background:#fdecea;color:#7a1410;border-color:#7a1410}
.empty{padding:12px;color:#4a5668}
.tile:last-child{grid-column:1/-1}
.listhead{display:none}
@media (min-width:700px){
 .controls{grid-template-columns:minmax(0,2fr) auto minmax(0,1fr);align-items:end}
 .tiles{grid-template-columns:repeat(5,minmax(0,1fr))}
 .listhead,.row{grid-template-columns:minmax(0,2fr) minmax(0,2fr) minmax(0,1.5fr) minmax(0,1fr) 110px;gap:4px 12px;align-items:center}
 .listhead{display:grid;padding:0 12px;font-size:.8rem;color:#4a5668}
 .row .id,.row .pk,.row .ver,.row .due,.row .st{grid-column:auto;grid-row:auto}
 .row .due::before{content:""}
 .row .st{justify-self:start;align-self:center}
 .tile:last-child{grid-column:auto}
}
</style>
</head>
<body>
<main>
<h1>Exposure dashboard</h1>
<p class="hint">Enter the operations token to read the fleet.</p>
<section class="card controls" aria-label="Controls">
 <div><label for="tok">Operations token</label>
  <input id="tok" data-testid="dashboard-token" type="text" autocomplete="off" autocapitalize="off" spellcheck="false"></div>
 <div class="buttons">
  <button type="button" data-testid="dashboard-open" id="open">Open</button>
  <button type="button" class="secondary" data-testid="dashboard-refresh" id="refresh">Refresh</button>
 </div>
 <div><label for="eco">Ecosystem</label>
  <select id="eco" data-testid="exposures-ecosystem">
   <option value="">All ecosystems</option>
   <option value="plain">plain</option>
   <option value="wren">wren</option>
   <option value="heron">heron</option>
   <option value="crane">crane</option>
  </select></div>
</section>
<div class="error" role="alert" data-testid="dashboard-error" id="err" hidden></div>
<section id="fleet" hidden>
 <div class="tiles">
  <div class="tile"><span class="cap">Day</span><span class="num" data-testid="summary-day" id="s-day"></span></div>
  <div class="tile"><span class="cap">Open exposures</span><span class="num" data-testid="summary-open-exposures" id="s-open"></span></div>
  <div class="tile"><span class="cap">Overdue</span><span class="num" data-testid="summary-overdue" id="s-over"></span></div>
  <div class="tile"><span class="cap">Exploited open</span><span class="num" data-testid="summary-exploited-open" id="s-expl"></span></div>
  <div class="tile"><span class="cap">Risk</span><span class="num" data-testid="summary-risk" id="s-risk"></span></div>
 </div>
 <div class="listhead" id="head" aria-hidden="true"><span>Exposure</span><span>Package</span><span>Version</span><span>Due</span><span>State</span></div>
 <div id="exposures" data-testid="exposures"></div>
 <div class="empty" id="none" hidden>No open exposures.</div>
</section>
</main>
<script>
(function () {
  var tok = document.getElementById("tok");
  var eco = document.getElementById("eco");
  var err = document.getElementById("err");
  var fleet = document.getElementById("fleet");
  var list = document.getElementById("exposures");
  var none = document.getElementById("none");
  var opened = false;
  var attempted = false;
  var seq = 0;

  function showError(message) {
    fleet.hidden = true;
    list.textContent = "";
    err.textContent = message;
    err.hidden = false;
  }

  function cell(cls, text, testid) {
    var el = document.createElement("span");
    el.className = cls;
    el.textContent = text;
    if (testid) { el.setAttribute("data-testid", testid); }
    return el;
  }

  function stateOf(e) {
    return e.exploited ? "exploited" : (e.overdue ? "overdue" : "open");
  }

  function render(summary, exposures) {
    document.getElementById("s-day").textContent = String(summary.day);
    document.getElementById("s-open").textContent = String(summary.open_exposures);
    document.getElementById("s-over").textContent = String(summary.overdue);
    document.getElementById("s-expl").textContent = String(summary.exploited_open);
    document.getElementById("s-risk").textContent = String(summary.risk);
    list.textContent = "";
    exposures.forEach(function (e) {
      var id = e.deployment_id + "/" + e.advisory_id;
      var base = "exposure-" + id;
      var st = stateOf(e);
      var row = document.createElement("div");
      row.className = "row";
      row.setAttribute("data-testid", base);
      row.appendChild(cell("id", id));
      row.appendChild(cell("pk", e.ecosystem + " " + e.package, base + "-package"));
      row.appendChild(cell("ver", e.version, base + "-version"));
      row.appendChild(cell("due", String(e.fix_by), base + "-due"));
      row.appendChild(cell("st " + st, st, base + "-state"));
      list.appendChild(row);
    });
    none.hidden = exposures.length > 0;
    document.getElementById("head").hidden = exposures.length === 0;
    err.hidden = true;
    fleet.hidden = false;
  }

  function get(path, token) {
    return fetch(path, { headers: { "Authorization": "Bearer " + token } }).then(function (r) {
      if (!r.ok) { var e = new Error("status"); e.status = r.status; throw e; }
      return r.json();
    });
  }

  function read() {
    var mine = ++seq;
    attempted = true;
    var token = tok.value;
    var query = "/exposures?limit=50" + (eco.value ? "&ecosystem=" + encodeURIComponent(eco.value) : "");
    Promise.all([get("/summary", token), get(query, token)]).then(function (res) {
      if (mine !== seq) { return; }
      opened = true;
      render(res[0], res[1].exposures);
    }, function (e) {
      if (mine !== seq) { return; }
      opened = false;
      if (e && (e.status === 401 || e.status === 403)) {
        showError("That token is not the operations token.");
      } else if (e && e.status) {
        showError("The fleet could not be read (status " + e.status + ").");
      } else {
        showError("The fleet could not be read (no answer).");
      }
    });
  }

  document.getElementById("open").addEventListener("click", read);
  document.getElementById("refresh").addEventListener("click", function () {
    if (attempted) { read(); }
  });
  eco.addEventListener("change", function () {
    if (opened) { read(); }
  });
})();
</script>
</body>
</html>
"""
