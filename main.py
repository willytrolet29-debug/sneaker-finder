import csv, io, os, secrets, sqlite3, time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, Header, UploadFile, File, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from pydantic import BaseModel, Field, HttpUrl, field_validator

DB_PATH = os.getenv("DATABASE_PATH", "/data/sneakflip.db")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
FORCE_HTTPS = os.getenv("FORCE_HTTPS", "false").lower() == "true"
app = FastAPI(title="SNEAKFLIP", version="1.1.0", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
if FORCE_HTTPS:
    app.add_middleware(HTTPSRedirectMiddleware)

# Lightweight in-process import throttling; use a gateway/WAF for high traffic.
_attempts = {}
@app.middleware("http")
async def security_headers(request: Request, call_next):
    ip = request.client.host if request.client else "unknown"
    if request.url.path in ("/api/import/csv", "/api/sync/json", "/api/listings") and request.method == "POST":
        now = time.time()
        recent = [t for t in _attempts.get(ip, []) if now-t < 60]
        if len(recent) >= 12:
            return __import__("starlette").responses.JSONResponse({"detail":"Trop de requêtes"}, status_code=429)
        recent.append(now); _attempts[ip] = recent
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    return response

@contextmanager
def db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS listings(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, size TEXT DEFAULT '',
            price REAL NOT NULL, resale REAL DEFAULT 0, fees REAL DEFAULT 0,
            source TEXT NOT NULL, url TEXT NOT NULL, condition TEXT DEFAULT '',
            location TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL, active INTEGER DEFAULT 1
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_listings_active ON listings(active)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_listings_name ON listings(name)")
init_db()

def require_admin(authorization: Optional[str] = Header(default=None)):
    if not ADMIN_TOKEN or len(ADMIN_TOKEN) < 32:
        raise HTTPException(503, "Administration non configurée : définis ADMIN_TOKEN (32 caractères minimum).")
    token = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not secrets.compare_digest(token, ADMIN_TOKEN):
        raise HTTPException(401, "Accès administrateur refusé")
    return True

class ListingIn(BaseModel):
    id: Optional[str] = None
    name: str = Field(min_length=2, max_length=180)
    size: str = Field(default="", max_length=12)
    price: float = Field(ge=0, le=100000)
    resale: float = Field(default=0, ge=0, le=100000)
    fees: float = Field(default=0, ge=0, le=100000)
    source: str = Field(min_length=2, max_length=40)
    url: str = Field(min_length=8, max_length=2000)
    condition: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=1000)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value):
        if not value.startswith(("https://", "http://")):
            raise ValueError("URL http(s) requise")
        return value

def normalize(d):
    now = datetime.now(timezone.utc).isoformat()
    ident = str(d.get("id") or secrets.token_hex(12))
    return (ident, str(d["name"]).strip(), str(d.get("size","")), float(d["price"]),
            float(d.get("resale") or 0), float(d.get("fees") or 0),
            str(d.get("source","Import")).strip(), str(d.get("url","#")).strip(),
            str(d.get("condition","")), str(d.get("location","")), str(d.get("notes","")),
            now, now)

def upsert(rows):
    count = 0
    with db() as c:
        for d in rows:
            vals = normalize(d)
            c.execute("""INSERT INTO listings(id,name,size,price,resale,fees,source,url,condition,location,notes,created_at,updated_at,active)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,1)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name,size=excluded.size,price=excluded.price,
            resale=excluded.resale,fees=excluded.fees,source=excluded.source,url=excluded.url,
            condition=excluded.condition,location=excluded.location,notes=excluded.notes,
            updated_at=excluded.updated_at,active=1""", vals)
            count += 1
    return count

@app.get("/")
def index():
    return FileResponse("app/static/index.html")

@app.get("/mentions-legales")
def legal():
    return FileResponse("app/static/mentions-legales.html")

@app.get("/confidentialite")
def privacy():
    return FileResponse("app/static/confidentialite.html")

@app.get("/cgu")
def terms():
    return FileResponse("app/static/cgu.html")

@app.get("/robots.txt")
def robots():
    return FileResponse("app/static/robots.txt", media_type="text/plain")

@app.get("/health")
def health():
    return {"ok": True, "service": "sneakflip", "version": "1.1.0"}

@app.get("/api/listings")
def get_listings(q: str = "", source: str = "", size: str = "", max_price: Optional[float] = None,
                 min_margin: Optional[float] = None, limit: int = 200, offset: int = 0):
    sql = "SELECT * FROM listings WHERE active=1"
    args = []
    if q:
        sql += " AND lower(name) LIKE ?"; args.append(f"%{q.lower()}%")
    if source:
        sql += " AND lower(source)=lower(?)"; args.append(source)
    if size:
        sql += " AND size=?"; args.append(size)
    if max_price is not None:
        sql += " AND price<=?"; args.append(max_price)
    sql += " ORDER BY (resale-price-fees) DESC, updated_at DESC LIMIT ? OFFSET ?"
    args += [min(max(limit,1),500), max(offset,0)]
    with db() as c:
        rows = [dict(r) for r in c.execute(sql,args).fetchall()]
    for r in rows:
        r["margin"] = round(float(r["resale"])-float(r["price"])-float(r["fees"]),2)
    if min_margin is not None:
        rows = [r for r in rows if r["margin"] >= min_margin]
    return {"items": rows, "count": len(rows), "mode": "authorized-feed/import", "updated_at": datetime.now(timezone.utc).isoformat()}

@app.post("/api/listings", dependencies=[Depends(require_admin)])
def add_listing(item: ListingIn):
    return {"saved": upsert([item.model_dump()])}

@app.post("/api/import/csv", dependencies=[Depends(require_admin)])
async def import_csv(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Fichier CSV requis")
    raw = await file.read()
    if len(raw) > 5_000_000:
        raise HTTPException(413, "CSV trop volumineux (5 Mo maximum)")
    try:
        text = raw.decode("utf-8-sig")
        sample = text[:4096]
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\\t")
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        headers = {str(x).strip().lower() for x in (reader.fieldnames or [])}
        required = {"name","price","source","url"}
        if not required.issubset(headers):
            raise ValueError("Colonnes minimales : name, price, source, url")
        rows = []
        for row in reader:
            d = {str(k).strip().lower(): v for k,v in row.items() if k}
            if not d.get("name") or not d.get("price"): continue
            d["price"] = float(str(d["price"]).replace(",",".").replace("€","").strip())
            for key in ("resale","fees"):
                d[key] = float(str(d.get(key) or 0).replace(",",".").replace("€","").strip())
            d["source"] = d.get("source") or "Import"
            if not str(d.get("url","")).startswith(("https://","http://")):
                raise ValueError("Chaque annonce doit avoir une URL http(s) valide")
            rows.append(d)
            if len(rows) > 10000: raise ValueError("10 000 lignes maximum par import")
        return {"imported": upsert(rows)}
    except Exception as e:
        raise HTTPException(400, f"CSV invalide : {e}")

@app.post("/api/sync/json", dependencies=[Depends(require_admin)])
def sync_json(payload: list[ListingIn]):
    if len(payload) > 10000: raise HTTPException(413, "10 000 annonces maximum")
    return {"synced": upsert([x.model_dump() for x in payload])}

@app.delete("/api/listings/{listing_id}", dependencies=[Depends(require_admin)])
def delete_listing(listing_id: str):
    with db() as c:
        cur = c.execute("UPDATE listings SET active=0 WHERE id=?", (listing_id,))
    if cur.rowcount == 0: raise HTTPException(404, "Annonce introuvable")
    return {"deleted": True}

@app.get("/api/stats")
def stats():
    with db() as c:
        row = c.execute("""SELECT COUNT(*) n, COALESCE(AVG(resale-price-fees),0) avg,
            COALESCE(MAX(resale-price-fees),0) best FROM listings WHERE active=1""").fetchone()
    return {"count": row["n"], "avg_margin": round(row["avg"],2), "best_margin": round(row["best"],2)}

@app.get("/api/config")
def config():
    return {"name":"SNEAKFLIP","version":"1.1.0","sources":["Vinted","Leboncoin","Import"],"automatic_sync":"authorized feeds only"}
