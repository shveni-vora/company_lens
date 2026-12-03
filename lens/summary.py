import json, os
def write(c, path="RESULTS.md"):
    q = lambda s: c.execute(s).fetchone()[0]
    st = {r[0]: r[1] for r in c.execute("SELECT state,COUNT(*) FROM documents GROUP BY state")}
    secs = 0.0
    if os.path.exists("BENCHMARK_measured.json"):
        secs = sum(json.load(open("BENCHMARK_measured.json")).get("elapsed_seconds_by_step", {}).values())
    rows = [("Companies covered (with processed filings)", f"{q(chr(83)+'ELECT COUNT(DISTINCT symbol) FROM documents WHERE state IN (\'processed\',\'partial\')')} / 100"),
            ("Documents discovered", q("SELECT COUNT(*) FROM documents")),
            ("Documents downloaded", q("SELECT COUNT(*) FROM documents WHERE path IS NOT NULL")),
            ("Pages processed", q("SELECT COALESCE(SUM(ok_pages),0) FROM documents")),
            ("Documents complete", st.get("processed", 0)), ("Documents partial", st.get("partial", 0)),
            ("Documents failed", st.get("failed", 0) + st.get("extract_failed", 0)),
            ("Intelligence profiles completed (companies with financial facts)", q("SELECT COUNT(DISTINCT symbol) FROM facts WHERE category='financial'")),
            ("Processing time, last pipeline run (seconds)", round(secs, 1) if secs else "not measured (run python -m lens.pipeline)"),
            ("AI cost", "$0 (no paid AI used) - edit if this changes"), ("Infrastructure cost", "$0 (local machine) - edit if this changes")]
    body = "# Results summary\n\nGenerated automatically from the database. Do not edit the table; edit the notes below.\n\n| Measure | Value |\n|---|---|\n"
    body += "\n".join(f"| {a} | {b} |" for a, b in rows)
    body += "\n\n## Manual steps I had to do\n- (fill in, e.g. downloaded N PDFs by hand because the site blocked automatic downloads)\n"
    open(path, "w", encoding="utf-8").write(body); return path
