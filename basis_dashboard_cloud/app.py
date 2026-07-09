from __future__ import annotations

import os
import secrets
import shutil
import tempfile
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from database import init_db, latest_snapshot, query_series, sheet_summary, upsert_records
from xlsx_importer import parse_basis_workbook

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
SAMPLE_FILE = BASE_DIR / "sample_data" / "基差示例.xlsx"

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "change-me-now")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-this-secret")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() in {"1", "true", "yes"}

app = FastAPI(title="区域基差数据可视化平台", version="2.0.0")
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="basis_session",
    https_only=COOKIE_SECURE,
    same_site="lax",
    max_age=60 * 60 * 12,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class RegionValue(BaseModel):
    region: str = Field(min_length=1)
    value: float


class DailyRecord(BaseModel):
    sheet_name: str = Field(min_length=1)
    trade_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    values: list[RegionValue]


def require_user(request: Request) -> str:
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return str(user)


@app.on_event("startup")
def startup() -> None:
    init_db()
    if not sheet_summary() and SAMPLE_FILE.exists():
        upsert_records(parse_basis_workbook(SAMPLE_FILE))


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if request.session.get("user"):
        return RedirectResponse(url="/", status_code=303)
    return FileResponse(STATIC_DIR / "login.html")


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    valid_user = secrets.compare_digest(username, ADMIN_USERNAME)
    valid_password = secrets.compare_digest(password, ADMIN_PASSWORD)
    if not (valid_user and valid_password):
        return RedirectResponse(url="/login?error=1", status_code=303)
    request.session.clear()
    request.session["user"] = ADMIN_USERNAME
    return RedirectResponse(url="/", status_code=303)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@app.get("/")
def index(request: Request):
    if not request.session.get("user"):
        return RedirectResponse(url="/login", status_code=303)
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/sheets")
def get_sheets(_: str = Depends(require_user)):
    return sheet_summary()


@app.get("/api/data")
def get_data(
    sheet: str = Query(..., min_length=1),
    start: str | None = None,
    end: str | None = None,
    _: str = Depends(require_user),
):
    return query_series(sheet, start, end)


@app.get("/api/latest")
def get_latest(sheet: str = Query(..., min_length=1), _: str = Depends(require_user)):
    return latest_snapshot(sheet)


@app.post("/api/records")
def save_daily_record(payload: DailyRecord, _: str = Depends(require_user)):
    if not payload.values:
        raise HTTPException(status_code=400, detail="至少需要填写一个区域数据")
    records = [
        {
            "sheet_name": payload.sheet_name,
            "trade_date": payload.trade_date,
            "region": item.region,
            "value": item.value,
        }
        for item in payload.values
    ]
    count = upsert_records(records)
    return {"ok": True, "updated": count}


@app.post("/api/import")
def import_excel(file: UploadFile = File(...), _: str = Depends(require_user)):
    name = file.filename or ""
    if not name.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx 文件")
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
        temp_path = Path(tmp.name)
    try:
        records = parse_basis_workbook(temp_path)
        if not records:
            raise HTTPException(status_code=400, detail="未识别到有效的基差数据")
        count = upsert_records(records)
        return {"ok": True, "updated": count}
    finally:
        temp_path.unlink(missing_ok=True)
