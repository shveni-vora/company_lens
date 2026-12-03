import pdfplumber
from concurrent.futures import ProcessPoolExecutor
MIN_CHARS = 50
def extract(path):
    out = []
    with pdfplumber.open(path) as pdf:
        for i, pg in enumerate(pdf.pages, 1):
            try: t = (pg.extract_text() or "").strip()
            except Exception: t = ""
            out.append((i, t, "ok" if len(t) >= MIN_CHARS else "needs_ocr"))
    return out
def run(c, workers=4):
    docs = c.execute("SELECT id,symbol,path FROM documents WHERE state='downloaded'").fetchall()
    with ProcessPoolExecutor(workers) as ex:
        futs = {d["id"]: (d, ex.submit(extract, d["path"])) for d in docs}
        for did, (d, f) in futs.items():
            try: pages = f.result()
            except Exception as e:
                c.execute("UPDATE documents SET state='extract_failed',error=? WHERE id=?", (str(e)[:200], did)); c.commit(); continue
            c.execute("DELETE FROM pages WHERE doc_id=?", (did,)); c.execute("DELETE FROM pages_fts WHERE doc_id=?", (did,))
            for n, t, s in pages:
                c.execute("INSERT INTO pages VALUES(?,?,?,?)", (did, n, t, s))
                if s == "ok": c.execute("INSERT INTO pages_fts(text,doc_id,page,symbol) VALUES(?,?,?,?)", (t, did, n, d["symbol"]))
            ok = sum(1 for p in pages if p[2] == "ok")
            st = "processed" if ok == len(pages) else ("partial" if ok else "extract_failed")
            c.execute("UPDATE documents SET state=?,pages=?,ok_pages=? WHERE id=?", (st, len(pages), ok, did)); c.commit()
    return len(docs)
