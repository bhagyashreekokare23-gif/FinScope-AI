"""Local report catalogue. PDFs remain in the project's existing reports directory."""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .config import REPORTS_DIR

router = APIRouter(prefix="/api/library", tags=["Report library"])
ID = re.compile(r"[0-9a-f]{32}\.pdf")
VERSION = 1


@contextmanager
def database():
    conn = sqlite3.connect(REPORTS_DIR.parent / "finscope-library.sqlite3", timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY, filename TEXT, company TEXT, added REAL,
                size INTEGER, stamp INTEGER, version INTEGER, analysis TEXT)""")
            yield conn
    finally:
        conn.close()


def file_for(name):
    path = REPORTS_DIR / name
    if not ID.fullmatch(name) or path.is_symlink() or not path.is_file():
        raise HTTPException(404, "This PDF is no longer available on the server.")
    return path


def register(path, original, company=""):
    stat = path.stat()
    title = Path(original.replace("\\", "/")).name
    title = re.sub(r"[\x00-\x1f\x7f]", "", title)[:240] or path.name
    label = company.strip()[:100] or Path(title).stem[:100]
    with database() as db:
        db.execute("""INSERT OR IGNORE INTO reports VALUES (?,?,?,?,?,?,?,NULL)""",
                   (path.name,title,label,stat.st_mtime,stat.st_size,stat.st_mtime_ns,VERSION))


def snapshot(path, analysis):
    if not ID.fullmatch(path.name):
        return
    stat = path.stat()
    with database() as db:
        db.execute("UPDATE reports SET analysis=?,stamp=?,size=?,version=? WHERE id=?",
                   (json.dumps(analysis,allow_nan=False),stat.st_mtime_ns,stat.st_size,VERSION,path.name))


@router.get("")
def catalogue():
    with database() as db:
        items = db.execute("SELECT * FROM reports ORDER BY added DESC, id").fetchall()
    reports = []
    known = {item["id"] for item in items}
    for item in items:
        try:
            stat = file_for(item["id"]).stat()
        except (HTTPException, FileNotFoundError):
            continue
        valid = (item["stamp"],item["size"],item["version"]) == (stat.st_mtime_ns,stat.st_size,VERSION)
        reports.append(dict(storedFilename=item["id"],filename=item["filename"],
                            company=item["company"],size=stat.st_size,
                            uploadedAt=datetime.fromtimestamp(item["added"],timezone.utc).isoformat(),
                            analysis=json.loads(item["analysis"]) if valid and item["analysis"] else None))
    older = []
    for path in REPORTS_DIR.glob("*.pdf"):
        if path.name in known or not ID.fullmatch(path.name) or path.is_symlink() or not path.is_file():
            continue
        stat = path.stat()
        older.append(dict(id=path.name, size=stat.st_size, date=stat.st_mtime))
    return dict(reports=reports,older=sorted(older,key=lambda r:-r["date"]))


class Label(BaseModel):
    company: str = Field(min_length=1,max_length=100)


@router.put("/{name}")
def label_report(name: str, body: Label):
    path = file_for(name)
    label = body.company.strip()
    if not label:
        raise HTTPException(422,"Enter a company name.")
    # Old uploads have no original filename. Require the user to identify the issuer.
    register(path,path.name,label)
    with database() as db:
        db.execute("UPDATE reports SET company=? WHERE id=?",(label,name))
    return dict(company=label)


@router.get("/{name}/pdf")
def open_pdf(name: str):
    return FileResponse(file_for(name), media_type="application/pdf",
                        headers={"Content-Disposition":"inline","Cache-Control":"private, no-store",
                                 "X-Content-Type-Options":"nosniff"})
