"""Rule-based intelligence. Every fact keeps doc_id+page; kind='reported'. Missing metrics stay absent (never fabricated)."""
import re
NUM = r"\(?-?[\d,]+\.?\d*\)?"
METRICS = {"revenue": r"(revenue from operations|total income|net sales)", "net_profit": r"(profit after tax|net profit|profit for the (period|year))",
           "ebitda": r"(ebitda|operating profit)", "borrowings": r"(total borrowings|borrowings)", "capex": r"(capital expenditure|capex)"}
UNIT = re.compile(r"(crore|lakh|million|billion)", re.I)
TOPICS = {"strategic": ["capex", "capital expenditure", "capacity expansion", "order book", "guidance", "acquisition", "partnership", "new plant"],
          "ecosystem": ["raw material", "supplier", "supply chain", "export", "electronics manufacturing"],
          "risk": ["risk", "headwind", "uncertain"]}
def num(s):
    neg = s.startswith("(") or s.startswith("-")
    try: v = float(re.sub(r"[(),\-]", "", s)); return -v if neg else v
    except ValueError: return None
def run(c):
    c.execute("DELETE FROM facts"); n = 0
    q = "SELECT p.doc_id,p.page,p.text,d.symbol,d.doc_type FROM pages p JOIN documents d ON d.id=p.doc_id WHERE p.status='ok'"
    for r in c.execute(q).fetchall():
        low = r["text"].lower(); m = UNIT.search(r["text"]); unit = m.group(1).lower() if m else "unspecified"
        cons = "consolidated" if "consolidated" in low else ("standalone" if "standalone" in low else "unspecified")
        for line in r["text"].splitlines():
            for k, pat in METRICS.items():
                if re.search(pat, line, re.I):
                    nums = [x for x in re.findall(NUM, line) if num(x) is not None and len(x) > 2]
                    if nums:
                        n += c.execute("INSERT OR IGNORE INTO facts(symbol,category,key,value,unit,doc_id,page) VALUES(?,?,?,?,?,?,?)",
                                       (r["symbol"], "financial", f"{k} [{cons}]", nums[0], unit, r["doc_id"], r["page"])).rowcount
        for s in re.split(r"(?<=[.!?])\s+", r["text"].replace("\n", " ")):
            if 40 < len(s) < 300:
                for cat, kws in TOPICS.items():
                    if any(k in s.lower() for k in kws):
                        n += c.execute("INSERT OR IGNORE INTO facts(symbol,category,key,value,unit,doc_id,page) VALUES(?,?,?,?,?,?,?)",
                                       (r["symbol"], cat, "mention", s.strip(), "", r["doc_id"], r["page"])).rowcount
    c.commit(); return n
def missing(c, symbol):
    have = {r[0].split(" [")[0] for r in c.execute("SELECT key FROM facts WHERE symbol=? AND category='financial'", (symbol,))}
    return sorted(set(METRICS) - have)
