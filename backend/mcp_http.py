"""Remote Streamable HTTP transport for connecting AutoClip to ChatGPT."""
from __future__ import annotations

import asyncio
import base64
import binascii
import os
import secrets
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from starlette.routing import Mount, Route
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from backend.mcp_server import server, configure_environment, setup_logging
import backend.mcp_app_tools  # noqa: F401


lowlevel_server = getattr(server, "_lowlevel_server", None) or getattr(server, "_mcp_server", None)
if lowlevel_server is None:
    raise RuntimeError("AutoClip MCP SDK server internals are not available")

session_manager = StreamableHTTPSessionManager(
    app=lowlevel_server,
    event_store=None,
    json_response=True,
    stateless=True,
)


async def handle_mcp(scope, receive, send):
    await session_manager.handle_request(scope, receive, send)


async def health(_request):
    return JSONResponse({"ok": True, "service": "autoclip-mcp", "mcp_endpoint": "/mcp"})


def _scan_storage():
    """Collect sizes and file counts without opening or changing user files."""
    data_dir = Path("/app/data")
    if not data_dir.exists():
        return {"ok": False, "error": "Data directory does not exist.", "data_dir": str(data_dir)}

    folder_stats = {}
    database_files = []
    largest_files = []
    total_bytes = 0
    total_files = 0

    for root, dirs, files in os.walk(data_dir, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(root) / name).is_symlink()]
        relative = Path(root).relative_to(data_dir)
        folder_name = relative.parts[0] if relative.parts else "(root)"
        stats = folder_stats.setdefault(folder_name, {"bytes": 0, "files": 0})

        for filename in files:
            path = Path(root) / filename
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                size = path.stat().st_size
            except OSError:
                continue

            stats["bytes"] += size
            stats["files"] += 1
            total_bytes += size
            total_files += 1
            largest_files.append({
                "path": str(path.relative_to(data_dir)),
                "bytes": size,
            })

            if path.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
                database_files.append({
                    "path": str(path.relative_to(data_dir)),
                    "bytes": size,
                })

    project_statuses = []
    projects_root = data_dir / "projects"
    if projects_root.is_dir():
        from backend.services.quick_output_runner import status as get_project_status
        for project_dir in projects_root.iterdir():
            if not project_dir.is_dir() or project_dir.is_symlink():
                continue
            try:
                current = get_project_status(project_dir.name, export_kits=False)
                project_statuses.append({
                    "project_id": project_dir.name,
                    "status": current.get("status"),
                    "phase": current.get("phase"),
                    "error": (current.get("error") or "")[:240] or None,
                })
            except Exception as exc:  # noqa: BLE001
                project_statuses.append({
                    "project_id": project_dir.name,
                    "status": "unknown",
                    "phase": None,
                    "error": type(exc).__name__,
                })

    disk = shutil.disk_usage(data_dir)
    return {
        "ok": True,
        "scope": "read-only; media contents are not opened; project status metadata is read",
        "data_dir": str(data_dir),
        "total": {"bytes": total_bytes, "files": total_files},
        "folders": folder_stats,
        "database_files": database_files,
        "project_statuses": project_statuses,
        "largest_files": sorted(largest_files, key=lambda item: item["bytes"], reverse=True)[:50],
        "filesystem": {
            "total_bytes": disk.total,
            "used_bytes": disk.used,
            "free_bytes": disk.free,
        },
    }


async def storage_report(_request):
    try:
        report = await asyncio.to_thread(_scan_storage)
        return JSONResponse(report, status_code=200 if report.get("ok") else 404)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": f"Storage scan failed: {type(exc).__name__}"}, status_code=500)


async def cleanup_failed_partial_page(_request):
    return HTMLResponse("""<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bersihkan file sementara AutoClip</title>
<style>body{font:16px system-ui;background:#10131b;color:#eef2ff;max-width:620px;margin:8vh auto;padding:24px}main{background:#1b2130;border:1px solid #30394d;border-radius:16px;padding:24px}button{font:inherit;padding:12px 18px;border:0;border-radius:9px;background:#b45309;color:white;font-weight:700;cursor:pointer}</style></head>
<body><main><h2>Bersihkan file sementara yang gagal</h2>
<p>Halaman ini hanya menghapus <code>projects/17153e61-06f9-47dc-bdfa-86b2a1a6de49/raw/input.f399.mp4.part</code> (sekitar 197 MB).</p>
<p>Proyek, metadata, database, dan runtime AutoClip tidak dihapus.</p>
<form method="post" action="/admin/cleanup-failed-part"><button type="submit">Hapus file sementara 197 MB</button></form></main></body></html>""")


async def cleanup_failed_partial(_request):
    project_id = "17153e61-06f9-47dc-bdfa-86b2a1a6de49"
    relative = Path("projects") / project_id / "raw" / "input.f399.mp4.part"
    data_dir = Path("/app/data").resolve()
    target = data_dir / relative
    try:
        from backend.services.quick_output_runner import status as get_project_status
        current = await asyncio.to_thread(get_project_status, project_id, export_kits=False)
        if current.get("status") != "failed":
            return JSONResponse({"ok": False, "error": "Project is not failed; file was not deleted."}, status_code=409)
        if target.is_symlink() or not target.is_file():
            return JSONResponse({"ok": False, "error": "Target file is missing or is not a regular file."}, status_code=404)
        resolved = target.resolve()
        if data_dir not in resolved.parents or resolved != (data_dir / relative):
            return JSONResponse({"ok": False, "error": "Target path validation failed."}, status_code=400)
        size = target.stat().st_size
        await asyncio.to_thread(target.unlink)
        return JSONResponse({"ok": True, "deleted": str(relative), "bytes_freed": size,
                             "message": "Only the approved failed partial video file was deleted."})
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": f"Cleanup failed: {type(exc).__name__}"}, status_code=500)


async def home(_request):
    return HTMLResponse("""<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AutoClip MCP</title><style>
:root{color-scheme:dark}body{font:16px system-ui;background:#10131b;color:#eef2ff;max-width:760px;margin:8vh auto;padding:24px}
main{background:#1b2130;border:1px solid #30394d;border-radius:18px;padding:28px}
h1{margin-top:0}input,button{font:inherit;border-radius:10px;padding:13px;border:1px solid #48536c}
input{box-sizing:border-box;width:100%;background:#111827;color:white;margin:12px 0}
button{background:#7c5cff;color:white;border:0;font-weight:700;cursor:pointer}
small{color:#aeb9ce}.status{white-space:pre-wrap;margin-top:18px;color:#c7d2fe}
</style></head><body><main><h1>AutoClip</h1>
<p>Ubah video YouTube menjadi klip vertikal secara otomatis.</p>
<form id="f"><label>URL YouTube</label><input id="url" type="url" required placeholder="https://www.youtube.com/watch?v=..." />
<button type="submit">Buat klip otomatis</button></form>
<p><small>Target durasi 60–90 detik · 9:16 · Shorts, TikTok, Reels</small></p>
<div class="status" id="s">Siap menerima URL YouTube.</div></main>
<script>
const form=document.getElementById('f'),statusBox=document.getElementById('s');
form.addEventListener('submit',async e=>{e.preventDefault();statusBox.textContent='Memulai proses…';
try{const r=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({youtube_url:document.getElementById('url').value})});
const d=await r.json();if(!r.ok||!d.ok)throw new Error(d.error||'Gagal memulai');statusBox.textContent='Job: '+d.project_id+'\nMemproses…';
let done=false;while(!done){await new Promise(res=>setTimeout(res,5000));const q=await fetch('/api/jobs/'+encodeURIComponent(d.project_id));const st=await q.json();statusBox.textContent='Status: '+st.status+'\nTahap: '+(st.stage||st.phase||'')+'\n'+JSON.stringify(st.outputs||[],null,2);done=['completed','partial','failed','cancelled'].includes(st.status)}}
catch(err){statusBox.textContent='Error: '+err.message}});
</script></body></html>""")


async def create_job(request):
    from backend.mcp_app_tools import create_youtube_clips
    try:
        body = await request.json()
        result = create_youtube_clips(
            youtube_url=body.get("youtube_url", ""),
            max_clips=body.get("max_clips", 5),
            platforms=body.get("platforms"),
        )
        status = 200 if result.get("ok") else 400
        return JSONResponse(result, status_code=status)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": str(exc)[:500]}, status_code=500)


async def job_status(request):
    from backend.mcp_server import get_quick_output_status
    project_id = request.path_params["project_id"]
    try:
        return JSONResponse(get_quick_output_status(project_id, export_kits=True))
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": str(exc)[:500]}, status_code=500)


async def download_output(request):
    project_id = request.path_params["project_id"]
    kind = request.path_params["kind"]
    try:
        index = int(request.path_params["index"])
        from backend.services import quick_output_runner as quick
        result = quick.status(project_id, export_kits=True)
        outputs = result.get("outputs", [])
        if index < 0 or index >= len(outputs):
            return PlainTextResponse("Output not found.", status_code=404)
        field = {"video": "video_path", "cover": "cover_path", "kit": "kit_path"}.get(kind)
        if not field:
            return PlainTextResponse("Unsupported file type.", status_code=400)
        raw_path = outputs[index].get(field)
        project_dir = Path(result.get("project_dir", "")).resolve()
        if not raw_path:
            return PlainTextResponse("File is not ready.", status_code=404)
        path = Path(raw_path).resolve()
        if project_dir not in path.parents or not path.is_file():
            return PlainTextResponse("File not found.", status_code=404)
        return FileResponse(path, filename=path.name)
    except (ValueError, FileNotFoundError):
        return PlainTextResponse("Project or file not found.", status_code=404)
    except Exception as exc:  # noqa: BLE001
        return PlainTextResponse(str(exc)[:300], status_code=500)


class BasicAuthMiddleware:
    """Bearer auth for remote MCP; HTTP Basic auth for the UI and JSON API."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path", "").rstrip("/") == "/health":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        raw = headers.get(b"authorization", b"")
        path = scope.get("path", "").rstrip("/")

        if path == "/mcp" or path.startswith("/mcp/"):
            token = os.getenv("AUTOCLIP_MCP_BEARER_TOKEN", "")
            allowed_hosts = {
                item.strip().lower()
                for item in os.getenv("AUTOCLIP_MCP_ALLOWED_HOSTS", "").split(",")
                if item.strip()
            }
            host_header = headers.get(b"host", b"").decode("latin-1").lower()
            host = host_header.split(":", 1)[0]
            if not token or not allowed_hosts:
                response = PlainTextResponse("Remote MCP authentication is not configured.", status_code=503)
                await response(scope, receive, send)
                return
            if host not in allowed_hosts:
                response = PlainTextResponse("Host is not allowed.", status_code=421)
                await response(scope, receive, send)
                return
            try:
                scheme, _, supplied = raw.decode("latin-1").partition(" ")
            except UnicodeDecodeError:
                scheme, supplied = "", ""
            if scheme.lower() != "bearer" or not secrets.compare_digest(supplied, token):
                response = PlainTextResponse(
                    "Bearer token required.",
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await response(scope, receive, send)
                return
            if scope.get("path") == "/mcp":
                scope["path"] = "/mcp/"
                scope["raw_path"] = b"/mcp/"
            await self.app(scope, receive, send)
            return

        username = os.getenv("AUTOCLIP_WEB_AUTH_USERNAME", "")
        password = os.getenv("AUTOCLIP_WEB_AUTH_PASSWORD", "")
        if not username or not password:
            response = PlainTextResponse("AutoClip authentication is not configured.", status_code=503)
            await response(scope, receive, send)
            return

        valid = False
        if raw.startswith(b"Basic "):
            try:
                decoded = base64.b64decode(raw[6:], validate=True).decode("utf-8")
                supplied_user, supplied_password = decoded.split(":", 1)
                valid = secrets.compare_digest(supplied_user, username) and secrets.compare_digest(supplied_password, password)
            except (ValueError, UnicodeDecodeError, binascii.Error):
                valid = False
        if not valid:
            response = PlainTextResponse(
                "Authentication required.",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="UTF-8"'},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_app):
    configure_environment()
    setup_logging(verbose=False)
    async with session_manager.run():
        yield


app = Starlette(
    routes=[
        Route("/health", health),
        Route("/health/", health),
        Route("/", home),
        Route("/admin/storage-report", storage_report, methods=["GET"]),
        Route("/admin/cleanup", cleanup_failed_partial_page, methods=["GET"]),
        Route("/admin/cleanup-failed-part", cleanup_failed_partial, methods=["POST"]),
        Route("/api/jobs", create_job, methods=["POST"]),
        Route("/api/jobs/{project_id:str}", job_status, methods=["GET"]),
        Route("/api/jobs/{project_id:str}/files/{kind:str}/{index:int}", download_output, methods=["GET"]),
        Mount("/mcp", app=handle_mcp),
    ],
    lifespan=lifespan,
)
app.add_middleware(BasicAuthMiddleware)
