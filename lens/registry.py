import csv, io, requests
URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv"
def load(c, csv_path=None):
    """Official NSE NIFTY 100 CSV (Company Name, Industry, Symbol...). Falls back to a local CSV."""
    try:
        text = open(csv_path, encoding="utf-8").read() if csv_path else requests.get(
            URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
    except Exception as e:
        text = open("data/registry_seed.csv", encoding="utf-8").read(); print("registry fallback:", e)
    n = 0
    for r in csv.DictReader(io.StringIO(text)):
        sym = r.get("Symbol") or r.get("symbol")
        if not sym: continue
        ind = r.get("Industry") or r.get("industry", "")
        c.execute("INSERT OR REPLACE INTO companies VALUES(?,?,?,?)",
                  (sym.strip(), (r.get("Company Name") or r.get("name", "")).strip(), r.get("sector", ind), ind)); n += 1
    c.commit(); return n
