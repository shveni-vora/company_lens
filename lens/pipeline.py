import argparse, json, time
from . import summary, db, registry, acquire, process, intel
def coverage(c):
    docs = c.execute("SELECT state,COUNT(*) n FROM documents GROUP BY state").fetchall()
    q = lambda s: c.execute(s).fetchone()[0]
    cov = {"companies_in_registry": q("SELECT COUNT(*) FROM companies"), "target": 100,
           "companies_with_documents": q("SELECT COUNT(DISTINCT symbol) FROM documents WHERE state IN ('processed','partial')"),
           "documents_by_state": {r["state"]: r["n"] for r in docs},
           "pages_processed": q("SELECT COALESCE(SUM(ok_pages),0) FROM documents"),
           "pages_needing_ocr": q("SELECT COUNT(*) FROM pages WHERE status='needs_ocr'"),
           "companies_with_financial_facts": q("SELECT COUNT(DISTINCT symbol) FROM facts WHERE category='financial'"),
           "missing_documents": [dict(r) for r in c.execute("SELECT symbol,url,error FROM documents WHERE state='failed'")]}
    json.dump(cov, open("COVERAGE.json", "w"), indent=2); return cov
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--discover", action="store_true", help="try NSE announcements API")
    ap.add_argument("--registry-csv"); ap.add_argument("--limit", type=int, default=100); a = ap.parse_args()
    c = db.conn(); T = {}
    def step(name, fn):
        t = time.time(); r = fn(); T[name] = round(time.time() - t, 2); db.log(c, name, f"{r} ({T[name]}s)")
    step("registry", lambda: registry.load(c, a.registry_csv))
    syms = [r[0] for r in c.execute("SELECT symbol FROM companies LIMIT ?", (a.limit,))]
    if a.discover: step("discover", lambda: acquire.discover_nse(c, syms))
    step("manifest", lambda: acquire.load_manifest(c))
    step("download", lambda: acquire.download(c))
    step("process", lambda: process.run(c))
    step("intelligence", lambda: intel.run(c))
    cov = coverage(c); cov["elapsed_seconds_by_step"] = T
    json.dump(cov, open("BENCHMARK_measured.json", "w"), indent=2); summary.write(c); print(json.dumps(cov, indent=2))
if __name__ == "__main__": main()
