import json, os, hashlib, threading
from flask import redirect
from flask import Flask, request, render_template_string as R
from markupsafe import escape, Markup
from . import db, research, intel, pipeline
app = Flask(__name__)
CSS = """
:root{--ink:#14213d;--paper:#f5f6f8;--card:#fff;--line:#e2e5eb;--teal:#0f766e;--tealbg:#e3f3f1;--amber:#9a5b00;--amberbg:#fdf1dc;--red:#a32626;--redbg:#fbe5e5;--mut:#5b6577}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 "Segoe UI",system-ui,sans-serif;display:flex;min-height:100vh}
aside{width:210px;background:var(--ink);color:#c9d1e3;padding:22px 14px;position:sticky;top:0;height:100vh;flex:none}
aside h1{font:700 20px Georgia,serif;color:#fff;margin:0 8px 2px}aside small{display:block;margin:0 8px 22px;color:#8d99b5;font-size:12px}
aside a{display:block;padding:9px 12px;border-radius:8px;color:#c9d1e3;text-decoration:none;margin-bottom:2px}
aside a:hover{background:#22325a;color:#fff}aside a.on{background:var(--teal);color:#fff}
main{flex:1;padding:28px 34px;max-width:1150px;min-width:0}h2{font:700 26px Georgia,serif;margin:0 0 4px}h3{font:600 17px Georgia,serif;margin:26px 0 10px}
.sub{color:var(--mut);margin:0 0 20px}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:22px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}.stat b{display:block;font:700 26px Georgia,serif}.stat span{color:var(--mut);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:12px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th{background:#eef0f4;text-align:left;font-size:13px;color:var(--mut);padding:10px 14px;font-weight:600}td{padding:10px 14px;border-top:1px solid var(--line);vertical-align:top}
tr:hover td{background:#fafbfc}a{color:var(--teal)}td a{font-weight:600;text-decoration:none}
.bar{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px}input,select{padding:10px 12px;border:1px solid #c9ceda;border-radius:8px;font:inherit;background:#fff}
input:focus,select:focus,button:focus-visible,a:focus-visible{outline:2px solid var(--teal);outline-offset:1px}
button,.btn{background:var(--teal);color:#fff;border:0;border-radius:8px;padding:10px 18px;font:600 15px inherit;cursor:pointer;text-decoration:none}
.pill{display:inline-block;padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;background:#eef0f4;color:var(--mut)}
.ok{background:var(--tealbg);color:var(--teal)}.warn{background:var(--amberbg);color:var(--amber)}.bad{background:var(--redbg);color:var(--red)}
.src{font-size:12px;color:var(--mut)}mark{background:#ffe9a8;padding:0 2px}.empty{padding:28px;text-align:center;color:var(--mut);background:var(--card);border:1px dashed #c9ceda;border-radius:10px}
.chips a{display:inline-block;margin:4px 6px 0 0;padding:5px 12px;border:1px solid var(--line);border-radius:99px;background:#fff;text-decoration:none;font-size:13px;font-weight:400}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}.note{background:var(--amberbg);color:var(--amber);padding:10px 14px;border-radius:8px;margin-bottom:14px}
@media(max-width:800px){body{display:block}aside{width:auto;height:auto;position:static;display:flex;flex-wrap:wrap;gap:4px}aside small{display:none}main{padding:18px}.two{grid-template-columns:1fr}}
"""
BASE = """<!doctype html><html lang=en><meta name=viewport content="width=device-width,initial-scale=1"><title>Company Lens</title><style>""" + CSS + """</style>
<aside><h1>Company Lens</h1><small>NIFTY 100 filings intelligence</small>
{% for p,l in [('/','Companies'),('/research','Research'),('/compare','Compare'),('/admin','Add documents'),('/status','Pipeline status')] %}<a href="{{p}}" class="{{'on' if on==p}}">{{l}}</a>{% endfor %}</aside><main>%%BODY%%</main></html>"""
def page(body, on="/", **k): return R(BASE.replace("%%BODY%%", body), on=on, **k)
def one(c, q): return c.execute(q).fetchone()[0]
@app.route("/")
def home():
    c = db.conn(); q, s = request.args.get("q", ""), request.args.get("sector", "")
    rows = c.execute("""SELECT co.*,(SELECT COUNT(*) FROM documents d WHERE d.symbol=co.symbol AND d.state IN('processed','partial')) docs
      FROM companies co WHERE (name LIKE ? OR symbol LIKE ?) AND sector LIKE ? ORDER BY name""", (f"%{q}%", f"%{q}%", f"%{s}%")).fetchall()
    st = [("Companies", one(c, "SELECT COUNT(*) FROM companies"), "in registry"), ("Companies with filings", one(c, "SELECT COUNT(DISTINCT symbol) FROM documents WHERE state IN('processed','partial')"), "of 100 target"),
          ("Documents", one(c, "SELECT COUNT(*) FROM documents WHERE state IN('processed','partial')"), "processed"), ("Pages read", one(c, "SELECT COALESCE(SUM(ok_pages),0) FROM documents"), "text extracted")]
    secs = [r[0] for r in c.execute("SELECT DISTINCT sector FROM companies ORDER BY 1")]
    return page("""<h2>Companies</h2><p class=sub>Browse the NIFTY 100 and open a company to see facts linked to filing pages.</p>
    <div class=stats>{% for a,b,d in st %}<div class=stat><b>{{b}}</b>{{a}}<br><span>{{d}}</span></div>{% endfor %}</div>
    <form class=bar><input name=q value="{{q}}" placeholder="Search name or symbol" size=28><select name=sector><option value="">All sectors</option>{% for x in secs %}<option {{'selected' if x==s}}>{{x}}</option>{% endfor %}</select><button>Filter</button></form>
    {% if rows %}<table><tr><th>Symbol<th>Company<th>Sector<th>Filings</tr>{% for r in rows %}<tr><td><a href="/company/{{r['symbol']}}">{{r['symbol']}}</a><td>{{r['name']}}<td>{{r['sector']}}
    <td>{% if r['docs'] %}<span class="pill ok">{{r['docs']}} processed</span>{% else %}<span class=pill>none yet</span>{% endif %}</tr>{% endfor %}</table>
    {% else %}<div class=empty>No companies match. Clear the filters or run the pipeline to load the registry.</div>{% endif %}""", rows=rows, st=st, secs=secs, q=q, s=s)
@app.route("/company/<sym>")
def company(sym):
    c = db.conn(); co = c.execute("SELECT * FROM companies WHERE symbol=?", (sym,)).fetchone()
    facts = c.execute("SELECT * FROM facts WHERE symbol=? ORDER BY category,key,page", (sym,)).fetchall()
    docs = c.execute("SELECT * FROM documents WHERE symbol=?", (sym,)).fetchall()
    return page("""<p class=src><a href="/">← All companies</a></p><h2>{{co['name'] if co else sym}}</h2><p class=sub>{{sym}} · {{co['sector'] if co}}</p>
    {% if not facts %}<div class=empty>No facts yet for this company. Add its filing PDFs to <code>data/manifest.csv</code> and run the pipeline.</div>{% else %}
    {% if miss %}<div class=note>Not found in the processed filings: {{miss}}. These are left blank rather than guessed.</div>{% endif %}
    {% for cat,title in [('financial','Financials'),('strategic','Strategy and expansion'),('ecosystem','Supply chain and markets'),('risk','Risks')] %}{% set fs = facts|selectattr('category','equalto',cat)|list %}
    {% if fs %}<h3>{{title}} <span class=pill>reported in filings</span></h3><table><tr><th>{{'Metric' if cat=='financial' else 'Statement'}}<th>{{'Value' if cat=='financial' else ''}}<th>Source</tr>
    {% for f in fs %}<tr>{% if cat=='financial' %}<td>{{f['key']}}<td>{{f['value']}} <span class=src>{{f['unit']}}</span>{% else %}<td colspan=2>{{f['value']}}{% endif %}<td class=src>Doc {{f['doc_id']}}, page {{f['page']}}</tr>{% endfor %}</table>{% endif %}{% endfor %}{% endif %}
    <h3>Documents</h3>{% if docs %}<table><tr><th>Type<th>Period<th>Status<th>Pages<th>Link</tr>{% for d in docs %}<tr><td>{{d['doc_type']|replace('_',' ')}}<td>{{d['period']}}
    <td><span class="pill {{'ok' if d['state']=='processed' else 'warn' if d['state'] in('partial','discovered','downloaded') else 'bad'}}">{{d['state']}}</span><td>{{d['ok_pages']}}/{{d['pages']}}<td><a href="{{d['url']}}" target=_blank>Open source</a></tr>{% endfor %}</table>
    {% else %}<div class=empty>No documents tracked for this company.</div>{% endif %}""", co=co, sym=sym, facts=facts, docs=docs, miss=", ".join(intel.missing(c, sym)))
@app.route("/research")
def res():
    c = db.conn(); q = request.args.get("q", ""); sym = request.args.get("symbol", "").upper().strip()
    out = research.ask(c, q, sym or None) if q else None
    ev = [dict(e, sn=Markup(str(escape(e["sn"])).replace("[", "<mark>").replace("]", "</mark>"))) for e in out["evidence"]] if out else []
    ex = ["Which companies are expanding manufacturing capacity?", "Which have announced major capex?", "electronics manufacturing exposure", "supply chain opportunities"]
    return page("""<h2>Research</h2><p class=sub>Ask a question. Answers are passages from the filings with page references. If evidence is thin, you will be told.</p>
    <form class=bar><input name=q value="{{q}}" placeholder="e.g. Which companies announced capex?" size=48><input name=symbol value="{{sym}}" placeholder="Symbol (optional)" size=16><button>Search filings</button></form>
    {% if not out %}<div class=chips>Try: {% for e in ex %}<a href="/research?q={{e|urlencode}}">{{e}}</a>{% endfor %}</div>{% else %}
    <div class="{{'note' if out['answer'].startswith('Insufficient') else 'card'}}">{{out['answer']}}</div>
    {% for e in ev %}<div class=card><b>{{e['symbol']}}</b> <span class=pill>{{e['doc_type']|replace('_',' ')}}</span> <span class=src>page {{e['page']}}</span><p>…{{e['sn']}}…</p><a class=src href="{{e['url']}}" target=_blank>Open source document</a></div>{% endfor %}{% endif %}""", on="/research", q=q, sym=sym, out=out, ev=ev, ex=ex)
@app.route("/compare")
def compare():
    c = db.conn(); a, b = request.args.get("a", "").upper().strip(), request.args.get("b", "").upper().strip()
    g = lambda s: c.execute("SELECT key,value,unit,page FROM facts WHERE symbol=? AND category='financial' ORDER BY key", (s,)).fetchall() if s else []
    cols = [(s, g(s)) for s in (a, b) if s]
    return page("""<h2>Compare</h2><p class=sub>Put two companies side by side. Check units and consolidated/standalone labels before comparing numbers.</p>
    <form class=bar><input name=a value="{{a}}" placeholder="Symbol, e.g. TCS" size=16><input name=b value="{{b}}" placeholder="Symbol, e.g. INFY" size=16><button>Compare</button></form>
    {% if not cols %}<div class=empty>Enter two NSE symbols to compare their reported financials.</div>{% else %}<div class=two>{% for s,rows in cols %}<div><h3 style="margin-top:0">{{s}}</h3>
    {% if rows %}<table><tr><th>Metric<th>Value</tr>{% for r in rows %}<tr><td>{{r['key']}}<td>{{r['value']}} <span class=src>{{r['unit']}} · p.{{r['page']}}</span></tr>{% endfor %}</table>
    {% else %}<div class=empty>No financial facts extracted for {{s}} yet.</div>{% endif %}</div>{% endfor %}</div>{% endif %}""", on="/compare", a=a, b=b, cols=cols)
@app.route("/status")
def status():
    c = db.conn(); cov = pipeline.coverage(c); logs = c.execute("SELECT * FROM log ORDER BY rowid DESC LIMIT 15").fetchall()
    states = cov["documents_by_state"]; tone = lambda s: "ok" if s == "processed" else "bad" if "fail" in s else "warn"
    return page("""<h2>Pipeline status</h2><p class=sub>What has been found, downloaded and processed so far. Numbers are saved to COVERAGE.json.</p>
    <div class=stats><div class=stat><b>{{cov['companies_with_documents']}}/100</b>Companies covered</div><div class=stat><b>{{cov['pages_processed']}}</b>Pages processed</div>
    <div class=stat><b>{{cov['pages_needing_ocr']}}</b>Pages needing OCR</div><div class=stat><b>{{cov['companies_with_financial_facts']}}</b>With financial facts</div></div>
    <h3>Documents by state</h3>{% if states %}<div class=card>{% for k,v in states.items() %}<span class="pill {{tone(k)}}">{{k}}: {{v}}</span> {% endfor %}</div>{% else %}<div class=empty>No documents yet. Add links to data/manifest.csv and run the pipeline.</div>{% endif %}
    {% if cov['missing_documents'] %}<h3>Failed downloads</h3><table><tr><th>Symbol<th>Reason<th>URL</tr>{% for m in cov['missing_documents'] %}<tr><td>{{m['symbol']}}<td>{{m['error']}}<td class=src>{{m['url']}}</tr>{% endfor %}</table>{% endif %}
    <h3>Recent activity</h3><table><tr><th>Time<th>Step<th>Result</tr>{% for l in logs %}<tr><td class=src>{{l['ts']}}<td>{{l['step']}}<td>{{l['msg']}}</tr>{% endfor %}</table>""", on="/status", cov=cov, states=states, logs=logs, tone=tone)

RUN = {"running": False, "msg": "Idle"}
def _job():
    from . import acquire, process
    c = db.conn()
    try:
        RUN.update(running=True, msg="Downloading documents…"); acquire.download(c)
        RUN["msg"] = "Reading pages…"; process.run(c)
        RUN["msg"] = "Extracting facts…"; intel.run(c); pipeline.coverage(c); __import__('lens.summary', fromlist=['x']).write(c)
        RUN["msg"] = "Finished. Open a company profile or the Research page."
    except Exception as e: RUN["msg"] = f"Stopped with an error: {e}"
    RUN["running"] = False
@app.route("/admin")
def admin():
    c = db.conn(); syms = [r[0] for r in c.execute("SELECT symbol FROM companies ORDER BY symbol")]
    pend = one(c, "SELECT COUNT(*) FROM documents WHERE state IN('discovered','downloaded','failed')")
    return page("""{% if RUN['running'] %}<meta http-equiv=refresh content=3>{% endif %}<h2>Add documents</h2>
    <p class=sub>Add a filing, then run extraction. Each page is read, searched and linked back to its source.</p>
    {% if m %}<div class=card>{{m}}</div>{% endif %}
    <h3 style="margin-top:0">1. Add a filing</h3><div class=two>
    <form class=card method=post action="/admin/add"><b>From a web link</b><p class=src>Direct link to a PDF.</p>
    <div class=bar><input name=symbol list=s placeholder="Symbol (TCS)" required size=14><select name=doc_type>{% for t in ['annual_report','quarterly_result','presentation','transcript','press_release'] %}<option>{{t}}</option>{% endfor %}</select>
    <input name=period placeholder="Period (Q2FY26)" size=14><input name=url type=url placeholder="https://…pdf" required style="width:100%"><button>Add link</button></div></form>
    <form class=card method=post action="/admin/upload" enctype=multipart/form-data><b>From a PDF on your computer</b><p class=src>Use this if a site blocks automatic downloads.</p>
    <div class=bar><input name=symbol list=s placeholder="Symbol (TCS)" required size=14><select name=doc_type>{% for t in ['annual_report','quarterly_result','presentation','transcript','press_release'] %}<option>{{t}}</option>{% endfor %}</select>
    <input name=period placeholder="Period (Q2FY26)" size=14><input name=file type=file accept=.pdf required><button>Upload PDF</button></div></form></div>
    <datalist id=s>{% for x in syms %}<option value="{{x}}">{% endfor %}</datalist>
    <h3>2. Extract</h3><div class=card><p><b>{{pend}}</b> document(s) waiting. Status: <span class="pill {{'warn' if RUN['running'] else 'ok'}}">{{RUN['msg']}}</span></p>
    <form method=post action="/admin/run"><button {{'disabled' if RUN['running']}}>Run extraction</button></form></div>
    <p class=src>Progress shows on the <a href="/status">Pipeline status</a> page. A second click only processes new documents.</p>""", on="/admin", syms=syms, pend=pend, RUN=RUN, m=request.args.get("m", ""))
@app.route("/admin/add", methods=["POST"])
def admin_add():
    f = request.form; c = db.conn()
    n = c.execute("INSERT OR IGNORE INTO documents(symbol,doc_type,period,url) VALUES(?,?,?,?)",
                  (f["symbol"].upper().strip(), f["doc_type"], f.get("period", ""), f["url"].strip())).rowcount; c.commit()
    return redirect("/admin?m=" + ("Link added. Now run extraction." if n else "That link was already added."))
@app.route("/admin/upload", methods=["POST"])
def admin_upload():
    f = request.form; b = request.files["file"].read(); c = db.conn()
    if not b.startswith(b"%PDF"): return redirect("/admin?m=That file is not a PDF.")
    h = hashlib.sha256(b).hexdigest(); os.makedirs("data/raw", exist_ok=True); path = f"data/raw/{h[:16]}.pdf"
    if c.execute("SELECT 1 FROM documents WHERE sha256=?", (h,)).fetchone(): return redirect("/admin?m=This PDF was already added.")
    open(path, "wb").write(b)
    c.execute("INSERT INTO documents(symbol,doc_type,period,url,sha256,path,state) VALUES(?,?,?,?,?,?,'downloaded')",
              (f["symbol"].upper().strip(), f["doc_type"], f.get("period", ""), f"upload://{h[:16]}", h, path)); c.commit()
    return redirect("/admin?m=PDF uploaded. Now run extraction.")
@app.route("/admin/run", methods=["POST"])
def admin_run():
    if not RUN["running"]:
        RUN.update(running=True, msg="Starting…"); threading.Thread(target=_job, daemon=True).start()
    return redirect("/admin")

if __name__ == "__main__": app.run(debug=False)
