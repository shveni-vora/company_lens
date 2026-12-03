import csv, hashlib, os, time, requests
RATE = float(os.environ.get("LENS_RATE_LIMIT_SECONDS", 1.0))
H = {"User-Agent": "Mozilla/5.0 (CompanyLens research; " + os.environ.get("CONTACT_EMAIL", "n/a") + ")"}
KW = {"annual_report": ["annual report"], "quarterly_result": ["financial result", "outcome of board"],
      "presentation": ["investor presentation", "presentation"], "transcript": ["transcript", "earnings call"],
      "press_release": ["press release"]}
def classify(desc):
    d = desc.lower()
    return next((k for k, v in KW.items() if any(x in d for x in v)), None)
def discover_nse(c, symbols):
    """Best-effort NSE announcements API (needs session cookie; may be blocked -> use manifest.csv)."""
    s = requests.Session(); s.headers.update(H)
    try: s.get("https://www.nseindia.com", timeout=20)
    except Exception as e: print("NSE unreachable:", e); return 0
    n = 0
    for sym in symbols:
        try:
            rows = s.get("https://www.nseindia.com/api/corporate-announcements",
                         params={"index": "equities", "symbol": sym}, timeout=20).json()
        except Exception as e: print("discover fail", sym, e); continue
        for r in rows:
            t = classify(r.get("desc", "")); u = r.get("attchmntFile")
            if t and u and u.lower().endswith(".pdf"):
                n += c.execute("INSERT OR IGNORE INTO documents(symbol,doc_type,period,url) VALUES(?,?,?,?)",
                               (sym, t, (r.get("an_dt") or "")[:11], u)).rowcount
        time.sleep(RATE)
    c.commit(); return n
def load_manifest(c, path="data/manifest.csv"):
    n = 0
    for r in csv.DictReader(open(path, encoding="utf-8")):
        n += c.execute("INSERT OR IGNORE INTO documents(symbol,doc_type,period,url) VALUES(?,?,?,?)",
                       (r["symbol"], r["doc_type"], r["period"], r["url"])).rowcount
    c.commit(); return n
def download(c, retries=3):
    os.makedirs("data/raw", exist_ok=True); ok = fail = dup = 0
    for d in c.execute("SELECT * FROM documents WHERE state IN ('discovered','failed')").fetchall():
        for a in range(retries):
            try:
                b = requests.get(d["url"], headers=H, timeout=60).content
                if not b.startswith(b"%PDF"): raise ValueError("not a PDF")
                h = hashlib.sha256(b).hexdigest()
                if c.execute("SELECT 1 FROM documents WHERE sha256=?", (h,)).fetchone():
                    c.execute("UPDATE documents SET state='duplicate' WHERE id=?", (d["id"],)); dup += 1; break
                p = f"data/raw/{h[:16]}.pdf"; open(p, "wb").write(b)
                c.execute("UPDATE documents SET state='downloaded',sha256=?,path=?,error=NULL WHERE id=?", (h, p, d["id"])); ok += 1; break
            except Exception as e:
                time.sleep(2 ** a)
                if a == retries - 1:
                    c.execute("UPDATE documents SET state='failed',error=? WHERE id=?", (str(e)[:200], d["id"])); fail += 1
        c.commit(); time.sleep(RATE)
    return ok, fail, dup
