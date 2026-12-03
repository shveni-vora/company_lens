import os, sqlite3
DB = os.environ.get("LENS_DB", "data/lens.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS companies(symbol TEXT PRIMARY KEY,name TEXT,sector TEXT,industry TEXT);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY,symbol TEXT,doc_type TEXT,period TEXT,url TEXT UNIQUE,
  sha256 TEXT,path TEXT,state TEXT DEFAULT 'discovered',error TEXT,pages INTEGER DEFAULT 0,ok_pages INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS pages(doc_id INTEGER,page INTEGER,text TEXT,status TEXT,PRIMARY KEY(doc_id,page));
CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(text,doc_id UNINDEXED,page UNINDEXED,symbol UNINDEXED);
CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY,symbol TEXT,category TEXT,key TEXT,value TEXT,unit TEXT,
  doc_id INTEGER,page INTEGER,kind TEXT DEFAULT 'reported',UNIQUE(symbol,category,key,doc_id,page,value));
CREATE TABLE IF NOT EXISTS log(ts TEXT DEFAULT CURRENT_TIMESTAMP,step TEXT,msg TEXT);
"""
def conn():
    os.makedirs(os.path.dirname(DB) or ".", exist_ok=True)
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; c.executescript(SCHEMA); return c
def log(c, step, msg):
    c.execute("INSERT INTO log(step,msg) VALUES(?,?)", (step, msg)); c.commit(); print(f"[{step}] {msg}")
