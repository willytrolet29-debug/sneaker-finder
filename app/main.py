from __future__ import annotations
import csv, io, json, os, sqlite3, secrets, hashlib, hmac
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", "/data" if Path("/data").exists() else "./data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "sneakflip.db"
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
CURRENCY = os.getenv("CURRENCY", "EUR")

app = FastAPI(title="SNEAKFLIP API", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL DEFAULT 'manual',
            source_id TEXT,
            title TEXT NOT NULL,
            brand TEXT DEFAULT '',
            size TEXT DEFAULT '',
            condition TEXT DEFAULT '',
            url TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            buy_price REAL NOT NULL DEFAULT 0,
            shipping REAL NOT NULL DEFAULT 0,
            fees REAL NOT NULL DEFAULT 0,
            resale_price REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(source, source_id)
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_listings_created ON listings(created_at DESC)")
init_db()

def auth(authorization: Optional[str]):
    if not ADMIN_TOKEN:
        raise HTTPException(503, "ADMIN_TOKEN non configuré dans l'environnement.")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, ADMIN_TOKEN):
        raise HTTPException(401, "Authentification invalide.")

class ListingIn(BaseModel):
    source: str = "manual"
    source_id: str = ""
    title: str = Field(min_length=2, max_length=250)
    brand: str = ""
    size: str = ""
    condition: str = ""
    url: str = ""
    image_url: str = ""
    buy_price: float = Field(ge=0)
    shipping: float = Field(default=0, ge=0)
    fees: float = Field(default=0, ge=0)
    resale_price: float = Field(default=0, ge=0)

def listing_dict(r):
    d = dict(r)
    cost = float(d["buy_price"]) + float(d["shipping"]) + float(d["fees"])
    d["total_cost"] = round(cost, 2)
    d["net_profit"] = round(float(d["resale_price"]) - cost, 2)
    d["roi"] = round((d["net_profit"] / cost) * 100, 1) if cost else 0
    return d

@app.get("/", response_class=HTMLResponse)
def home():
    return (APP_DIR / "static" / "index.html").read_text(encoding="utf-8")

@app.get("/health")
def health():
    return {"status": "ok", "service": "SNEAKFLIP", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.get("/api/config")
def config():
    return {"currency": CURRENCY, "admin_configured": bool(ADMIN_TOKEN), "imports": ["csv", "authorized_json"]}

@app.get("/api/listings")
def get_listings(q: str = "", brand: str = "", min_profit: float = -100000, sort: str = "profit"):
    with db() as c:
        rows = c.execute("SELECT * FROM listings").fetchall()
    items = [listing_dict(r) for r in rows]
    if q:
        ql = q.casefold()
        items = [x for x in items if ql in (x["title"] + " " + x["brand"]).casefold()]
    if brand:
        items = [x for x in items if x["brand"].casefold() == brand.casefold()]
    items = [x for x in items if x["net_profit"] >= min_profit]
    key = {"profit": lambda x: x["net_profit"], "roi": lambda x: x["roi"], "newest": lambda x: x["id"]}.get(sort, lambda x: x["net_profit"])
    items.sort(key=key, reverse=True)
    return {"items": items, "count": len(items)}

@app.get("/api/stats")
def stats():
    with db() as c:
        rows = c.execute("SELECT * FROM listings").fetchall()
    items = [listing_dict(r) for r in rows]
    return {
        "listings": len(items),
        "profitable": sum(1 for x in items if x["net_profit"] > 0),
        "avg_profit": round(sum(x["net_profit"] for x in items) / len(items), 2) if items else 0,
        "best_profit": max((x["net_profit"] for x in items), default=0)
    }

def save_listing(data):
    now = datetime.now(timezone.utc).isoformat()
    source = str(data.get("source") or "manual")[:80]
    source_id = str(data.get("source_id") or "").strip()[:200]
    title = str(data.get("title") or "").strip()[:250]
    if len(title) < 2:
        raise ValueError("Titre manquant ou trop court")
    values = (source, source_id or None, title, str(data.get("brand") or "")[:100],
        str(data.get("size") or "")[:30], str(data.get("condition") or "")[:100],
        str(data.get("url") or "")[:1000], str(data.get("image_url") or "")[:1000],
        max(0, float(data.get("buy_price") or 0)), max(0, float(data.get("shipping") or 0)),
        max(0, float(data.get("fees") or 0)), max(0, float(data.get("resale_price") or 0)), now, now)
    with db() as c:
        if source_id:
            c.execute("""INSERT INTO listings(source,source_id,title,brand,size,condition,url,image_url,buy_price,shipping,fees,resale_price,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(source,source_id) DO UPDATE SET title=excluded.title,brand=excluded.brand,size=excluded.size,
            condition=excluded.condition,url=excluded.url,image_url=excluded.image_url,buy_price=excluded.buy_price,
            shipping=excluded.shipping,fees=excluded.fees,resale_price=excluded.resale_price,updated_at=excluded.updated_at""", values)
        else:
            c.execute("""INSERT INTO listings(source,source_id,title,brand,size,condition,url,image_url,buy_price,shipping,fees,resale_price,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", values)
        return c.execute("SELECT * FROM listings WHERE id=last_insert_rowid()").fetchone()

@app.post("/api/listings")
def create_listing(payload: ListingIn, authorization: Optional[str] = Header(default=None)):
    auth(authorization)
    row = save_listing(payload.model_dump())
    return listing_dict(row)

@app.delete("/api/listings/{listing_id}")
def delete_listing(listing_id: int, authorization: Optional[str] = Header(default=None)):
    auth(authorization)
    with db() as c:
        cur = c.execute("DELETE FROM listings WHERE id=?", (listing_id,))
    if not cur.rowcount:
        raise HTTPException(404, "Annonce introuvable")
    return {"deleted": True}

@app.post("/api/import/csv")
async def import_csv(request: Request, authorization: Optional[str] = Header(default=None)):
    auth(authorization)
    raw = await request.body()
    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        required = {"title", "buy_price"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError("Colonnes obligatoires : title, buy_price")
        count = 0
        for row in reader:
            save_listing({**row, "source": row.get("source") or "csv"})
            count += 1
        return {"imported": count}
    except Exception as e:
        raise HTTPException(400, str(e))

@app.post("/api/sync/json")
async def sync_json(request: Request, authorization: Optional[str] = Header(default=None)):
    auth(authorization)
    try:
        body = await request.json()
        items = body if isinstance(body, list) else body.get("items", [])
        count = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            item.setdefault("source", "authorized_feed")
            save_listing(item)
            count += 1
        return {"synced": count}
    except Exception as e:
        raise HTTPException(400, str(e))

@app.exception_handler(404)
async def not_found(request, exc):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=404, content={"detail": "Ressource introuvable"})
    return JSONResponse(status_code=404, content={"detail": "Page introuvable"})
