import os, tempfile
os.environ["LENS_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from lens import db, intel, research, acquire
def seed():
    c = db.conn(); c.execute("INSERT INTO documents(id,symbol,doc_type,url,state) VALUES(1,'ABC','quarterly_result','u','processed')")
    t = "Consolidated results (Rs in crore)\nRevenue from operations 12,345.67 11,000.00\nWe plan capacity expansion of our new plant by FY27 to meet demand."
    c.execute("INSERT INTO pages VALUES(1,1,?,'ok')", (t,)); c.execute("INSERT INTO pages_fts(text,doc_id,page,symbol) VALUES(?,1,1,'ABC')", (t,)); c.commit(); return c
def test_classify(): assert acquire.classify("Investor Presentation Q2") == "presentation"
def test_intel_keeps_page_and_unit():
    c = seed(); intel.run(c); f = c.execute("SELECT * FROM facts WHERE category='financial'").fetchone()
    assert f["value"] == "12,345.67" and f["unit"] == "crore" and f["page"] == 1 and "consolidated" in f["key"]
    assert "ebitda" in intel.missing(c, "ABC")
def test_research_insufficient_evidence():
    c = seed(); assert research.ask(c, "semiconductor fabrication subsidies")["answer"].startswith("Insufficient")
