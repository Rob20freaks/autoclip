"""Authenticated, conservative storage inspection and cleanup for Railway web deployments."""
from __future__ import annotations

import os
import secrets
import shutil
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from backend.core.path_utils import get_data_directory, get_projects_directory

router = APIRouter()
_basic = HTTPBasic(auto_error=False)


def _require_admin(credentials: HTTPBasicCredentials | None = Depends(_basic)) -> None:
    username = os.getenv("AUTOCLIP_WEB_AUTH_USERNAME", "")
    password = os.getenv("AUTOCLIP_WEB_AUTH_PASSWORD", "")
    if not username or not password:
        raise HTTPException(status_code=503, detail="Admin authentication is not configured")
    supplied_user = credentials.username if credentials else ""
    supplied_password = credentials.password if credentials else ""
    valid = secrets.compare_digest(supplied_user, username) and secrets.compare_digest(supplied_password, password)
    if not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required",
                            headers={"WWW-Authenticate": "Basic"})


def _safe_files(root: Path):
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(current) / name).is_symlink()]
        for name in files:
            path = Path(current) / name
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                yield path
            except OSError:
                continue


def _report():
    data = get_data_directory().resolve()
    total = 0
    count = 0
    largest = []
    folders = {}
    for path in _safe_files(data):
        try:
            size = path.stat().st_size
            rel = str(path.relative_to(data))
        except OSError:
            continue
        total += size
        count += 1
        top = Path(rel).parts[0] if Path(rel).parts else "(root)"
        item = folders.setdefault(top, {"bytes": 0, "files": 0})
        item["bytes"] += size
        item["files"] += 1
        largest.append({"path": rel, "bytes": size})
    disk = shutil.disk_usage(data)
    return {
        "ok": True,
        "data_dir": str(data),
        "total": {"bytes": total, "files": count},
        "folders": folders,
        "largest_files": sorted(largest, key=lambda row: row["bytes"], reverse=True)[:40],
        "filesystem": {"total_bytes": disk.total, "used_bytes": disk.used, "free_bytes": disk.free},
    }


@router.get("/admin/storage-report")
def storage_report(_admin: None = Depends(_require_admin)):
    return _report()


@router.post("/admin/cleanup-safe")
def cleanup_safe_storage(_admin: None = Depends(_require_admin)):
    """Delete only stale partial downloads in DB-confirmed failed projects and old temp files."""
    from backend.core.database import SessionLocal
    from backend.models.project import Project

    data = get_data_directory().resolve()
    projects_root = get_projects_directory().resolve()
    try:
        with SessionLocal() as db:
            rows = db.query(Project.id, Project.status).all()
        failed_ids = {
            str(project_id)
            for project_id, project_status in rows
            if str(getattr(project_status, "value", project_status)).lower().endswith("failed")
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database could not be verified; nothing was deleted ({type(exc).__name__})")

    now = time.time()
    deleted = []
    bytes_freed = 0

    # Only partial download fragments, only inside a project explicitly marked failed in the DB.
    for project_id in failed_ids:
        project_dir = (projects_root / project_id)
        try:
            resolved_project = project_dir.resolve(strict=True)
            if projects_root not in resolved_project.parents or not resolved_project.is_dir():
                continue
        except OSError:
            continue
        for path in _safe_files(resolved_project):
            if path.suffix.lower() != ".part":
                continue
            try:
                resolved = path.resolve(strict=True)
                if resolved_project not in resolved.parents or resolved.is_symlink():
                    continue
                size = resolved.stat().st_size
                resolved.unlink()
                bytes_freed += size
                deleted.append({"path": str(resolved.relative_to(data)), "bytes": size})
            except OSError:
                continue

    # The dedicated temp directory is for disposable intermediates; only files older than 24h.
    temp_dir = data / "temp"
    if temp_dir.is_dir() and not temp_dir.is_symlink():
        for path in _safe_files(temp_dir):
            try:
                resolved = path.resolve(strict=True)
                if temp_dir.resolve() not in resolved.parents or resolved.is_symlink():
                    continue
                stat = resolved.stat()
                if now - stat.st_mtime < 24 * 3600:
                    continue
                size = stat.st_size
                resolved.unlink()
                bytes_freed += size
                deleted.append({"path": str(resolved.relative_to(data)), "bytes": size})
            except OSError:
                continue

    after = shutil.disk_usage(data)
    return {
        "ok": True,
        "deleted_count": len(deleted),
        "bytes_freed": bytes_freed,
        "deleted_files": deleted[:100],
        "filesystem_free_bytes_after": after.free,
        "note": "Only .part files from database-confirmed failed projects and temp files older than 24 hours were removed. Source videos, completed outputs, project metadata, database, cache and runtime dependencies were preserved.",
    }
