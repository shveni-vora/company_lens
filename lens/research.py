import re
MIN_HITS = 2
STOP = {"the", "which", "what", "have", "are", "has", "and", "for", "with", "companies", "within"}
def ask(c, question, symbol=None, k=8):
    toks = [t for t in re.findall(r"[a-z]{3,}", question.lower()) if t not in STOP]
    if not toks: return {"answer": "Insufficient evidence: ask a more specific question.", "evidence": []}
    sql = ("SELECT f.symbol,f.doc_id,f.page,snippet(pages_fts,0,'[',']','…',24) sn,d.doc_type,d.url FROM pages_fts f "
           "JOIN documents d ON d.id=f.doc_id WHERE pages_fts MATCH ?" + (" AND f.symbol=?" if symbol else "") + " ORDER BY rank LIMIT ?")
    rows = [dict(r) for r in c.execute(sql, [" OR ".join(toks)] + ([symbol] if symbol else []) + [k])]
    if len(rows) < MIN_HITS: return {"answer": "Insufficient evidence in the processed filings to answer this.", "evidence": rows}
    cos = sorted({r["symbol"] for r in rows})
    return {"answer": f"Retrieved passages (extractive, not AI-generated) from: {', '.join(cos)}. Check the cited pages; nothing beyond them is claimed.", "evidence": rows}
