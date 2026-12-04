from __future__ import annotations
import csv, io, json, os, sqlite3, secrets, hashlib, hmac
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request, HTTPException, Header, File, Form, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from app.pricing import estimate_resale, CATEGORY_LABELS, CONDITIONS

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", "/data" if Path("/data").exists() else "./data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "sneakflip.db"
SCANS_DIR = DATA_DIR / "scans"
SCANS_DIR.mkdir(parents=True, exist_ok=True)
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
CURRENCY = os.getenv("CURRENCY", "EUR")
MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif"}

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
        c.execute("""CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            brand TEXT DEFAULT '',
            category TEXT DEFAULT '',
            size TEXT DEFAULT '',
            condition TEXT DEFAULT '',
            label_text TEXT DEFAULT '',
            buy_price REAL NOT NULL DEFAULT 0,
            resale_low REAL NOT NULL DEFAULT 0,
            resale_mid REAL NOT NULL DEFAULT 0,
            resale_high REAL NOT NULL DEFAULT 0,
            confidence TEXT DEFAULT '',
            basis TEXT DEFAULT '',
            garment_file TEXT DEFAULT '',
            label_file TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_scans_created ON scans(created_at DESC)")
init_db()

def auth(authorization: Optional[str]):
    if not ADMIN_TOKEN:
        raise HTTPException(503, "ADMIN_TOKEN non configuré dans l'environnement.")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, ADMIN_TOKEN):
        raise HTTPException(401, "Authentification invalide.")

def auth_scans(authorization: Optional[str]):
    """Les photos de scans restent ouvertes seulement tant qu'aucun jeton n'est défini."""
    if ADMIN_TOKEN:
        auth(authorization)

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

@app.get("/scan", response_class=HTMLResponse)
def scan_page():
    return (APP_DIR / "static" / "mobile.html").read_text(encoding="utf-8")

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

class EstimateIn(BaseModel):
    title: str = ""
    brand: str = ""
    category: str = ""
    condition: str = "bon"
    label_text: str = ""
    buy_price: float = Field(default=0, ge=0)

def _scan_public(row) -> dict:
    d = dict(row)
    sid = d["id"]
    garment = d.pop("garment_file", "") or ""
    label = d.pop("label_file", "") or ""
    d["garment_url"] = f"/api/scans/{sid}/photo/garment" if garment else ""
    d["label_url"] = f"/api/scans/{sid}/photo/label" if label else ""
    d["has_garment"] = bool(garment)
    d["has_label"] = bool(label)
    buy = float(d.get("buy_price") or 0)
    d["net_profit"] = round(float(d["resale_mid"]) - buy, 2) if buy else None
    return d

def _sniff_ext(data: bytes, filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext in IMAGE_EXT:
        return ".jpg" if ext == ".jpeg" else ext
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    raise HTTPException(400, "Format d'image non pris en charge (JPEG, PNG, WEBP, GIF).")

async def _store_image(upload: Optional[UploadFile], prefix: str) -> str:
    if upload is None or not (upload.filename or "").strip():
        return ""
    data = await upload.read()
    if not data:
        return ""
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image trop lourde (8 Mo maximum).")
    ext = _sniff_ext(data, upload.filename or "")
    name = f"{prefix}-{secrets.token_hex(8)}{ext}"
    target = SCANS_DIR / name
    target.write_bytes(data)
    return name

def _remove_scan_file(name: str):
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return
    path = (SCANS_DIR / name).resolve()
    if path.parent == SCANS_DIR.resolve() and path.exists():
        path.unlink()

@app.get("/api/estimate/options")
def estimate_options():
    return {
        "categories": [{"id": key, "label": CATEGORY_LABELS[key]} for key in CATEGORY_LABELS if key != "vetement"],
        "conditions": [{"id": key, "label": label} for key, (label, _) in CONDITIONS.items()],
    }

@app.post("/api/estimate")
def estimate(payload: EstimateIn):
    return estimate_resale(
        category=payload.category,
        brand=payload.brand,
        condition=payload.condition,
        title=payload.title,
        label_text=payload.label_text,
        buy_price=payload.buy_price,
    )

@app.get("/api/scans")
def list_scans(q: str = "", authorization: Optional[str] = Header(default=None)):
    auth_scans(authorization)
    with db() as c:
        rows = c.execute("SELECT * FROM scans ORDER BY id DESC").fetchall()
    items = [_scan_public(r) for r in rows]
    if q:
        needle = q.casefold()
        items = [x for x in items if needle in " ".join([
            x.get("title") or "", x.get("brand") or "", x.get("category") or "", x.get("label_text") or "", x.get("size") or ""
        ]).casefold()]
    return {"items": items, "count": len(items)}

@app.get("/api/scans/{scan_id}")
def get_scan(scan_id: int, authorization: Optional[str] = Header(default=None)):
    auth_scans(authorization)
    with db() as c:
        row = c.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Scan introuvable")
    return _scan_public(row)

@app.get("/api/scans/{scan_id}/photo/{kind}")
def scan_photo(scan_id: int, kind: str, authorization: Optional[str] = Header(default=None)):
    auth_scans(authorization)
    if kind not in {"garment", "label"}:
        raise HTTPException(404, "Photo introuvable")
    column = "garment_file" if kind == "garment" else "label_file"
    with db() as c:
        row = c.execute(f"SELECT {column} AS name FROM scans WHERE id=?", (scan_id,)).fetchone()
    if not row or not row["name"]:
        raise HTTPException(404, "Photo introuvable")
    name = row["name"]
    if "/" in name or "\\" in name or name.startswith("."):
        raise HTTPException(404, "Photo introuvable")
    path = (SCANS_DIR / name).resolve()
    if path.parent != SCANS_DIR.resolve() or not path.is_file():
        raise HTTPException(404, "Photo introuvable")
    return FileResponse(path)

@app.post("/api/scans")
async def create_scan(
    authorization: Optional[str] = Header(default=None),
    title: str = Form(""),
    brand: str = Form(""),
    category: str = Form(""),
    size: str = Form(""),
    condition: str = Form("bon"),
    label_text: str = Form(""),
    buy_price: float = Form(0),
    garment: Optional[UploadFile] = File(default=None),
    label: Optional[UploadFile] = File(default=None),
):
    auth_scans(authorization)
    if buy_price < 0:
        raise HTTPException(400, "Le prix d'achat doit être positif.")
    title = title.strip()[:250]
    brand = brand.strip()[:100]
    category = category.strip()[:40]
    size = size.strip()[:30]
    condition = condition.strip()[:40]
    label_text = label_text.strip()[:2000]
    estimate = estimate_resale(
        category=category, brand=brand, condition=condition,
        title=title, label_text=label_text, buy_price=buy_price,
    )
    if len(title) < 2:
        bits = [estimate["brand_label"], estimate["category_label"]]
        title = " ".join(b for b in bits if b).strip() or "Vêtement scanné"
    garment_name = ""
    label_name = ""
    try:
        garment_name = await _store_image(garment, "garment")
        label_name = await _store_image(label, "label")
        now = datetime.now(timezone.utc).isoformat()
        with db() as c:
            cur = c.execute("""INSERT INTO scans(
                title,brand,category,size,condition,label_text,buy_price,
                resale_low,resale_mid,resale_high,confidence,basis,garment_file,label_file,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                title, estimate["brand_label"] or brand, estimate["category"], size,
                estimate["condition"], label_text, round(float(buy_price or 0), 2),
                estimate["resale_low"], estimate["resale_mid"], estimate["resale_high"],
                estimate["confidence"], estimate["basis"], garment_name, label_name, now,
            ))
            row = c.execute("SELECT * FROM scans WHERE id=?", (cur.lastrowid,)).fetchone()
        payload = _scan_public(row)
        payload["note"] = estimate["note"]
        return payload
    except HTTPException:
        _remove_scan_file(garment_name)
        _remove_scan_file(label_name)
        raise
    except Exception:
        _remove_scan_file(garment_name)
        _remove_scan_file(label_name)
        raise

@app.delete("/api/scans/{scan_id}")
def delete_scan(scan_id: int, authorization: Optional[str] = Header(default=None)):
    auth_scans(authorization)
    with db() as c:
        row = c.execute("SELECT garment_file, label_file FROM scans WHERE id=?", (scan_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Scan introuvable")
        c.execute("DELETE FROM scans WHERE id=?", (scan_id,))
    _remove_scan_file(row["garment_file"] or "")
    _remove_scan_file(row["label_file"] or "")
    return {"deleted": True}

@app.exception_handler(404)
async def not_found(request, exc):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=404, content={"detail": "Ressource introuvable"})
    return JSONResponse(status_code=404, content={"detail": "Page introuvable"})
