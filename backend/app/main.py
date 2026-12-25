"""Margadarsi One — FastAPI application (modular monolith)."""
import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import SessionLocal
from .routers import academics, admin, attendance, auth, dashboards, exams, checkins, extras, finance, misc, schoolops, students, transport, learning, classroom, iit, gate
from .services.infra import ensure_storage, limiter

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("margadarsi")


async def background_jobs():
    """GPS offline detection every 30 s; location-retention purge once a day."""
    from .services.gps import check_late, check_offline, purge_old_locations
    last_purge = 0.0
    last_backup_try = time.time()  # first nightly copy waits 10 minutes after start, so a new deploy comes up quickly
    starter_done = library_done = False
    ticks = 0
    while True:
        await asyncio.sleep(30)
        ticks += 1
        try:
            db = SessionLocal()
            try:
                loop = asyncio.get_running_loop()
                await asyncio.to_thread(check_offline, db, loop)
                await asyncio.to_thread(check_late, db, loop)
                from .services.backup import make_backup, nightly_due
                if time.time() - last_backup_try > 600 and await asyncio.to_thread(nightly_due, db):
                    last_backup_try = time.time() + 3000  # after a failure, try again in an hour, not every 30 s
                    b = await asyncio.to_thread(make_backup, db)
                    log.info(json.dumps({"event": "db_backup", "rows": b.rows, "bytes": b.size_bytes}))
                if not starter_done:  # one-time starter lesson plans and tests; skips itself once done
                    from .seeddata.learning import seed_learning
                    starter_done = True
                    r = await asyncio.to_thread(seed_learning, db)
                    log.info(json.dumps({"event": "starter_learning", **r}))
                if not library_done and ticks >= 6:  # starter library catalogue, once, a few minutes after start
                    from .seeddata.library import seed_library
                    library_done = True
                    r = await asyncio.to_thread(seed_library, db)
                    log.info(json.dumps({"event": "starter_library", **r}))
                if ticks % 2 == 0:  # logins the admin asked to be made in the background, a batch a minute
                    from .models import SystemSetting
                    from sqlalchemy import select as _sel
                    flag = db.scalar(_sel(SystemSetting).where(SystemSetting.key == "create_missing_logins"))
                    if flag:
                        from .routers.admin import make_missing_logins
                        made, left = await asyncio.to_thread(make_missing_logins, db, 40)
                        if not left:
                            db.delete(flag)
                        db.commit()
                        log.info(json.dumps({"event": "background_logins", "created": made, "remaining": left}))
                if time.time() - last_purge > 86400:
                    n = await asyncio.to_thread(purge_old_locations, db)
                    last_purge = time.time()
                    log.info(json.dumps({"event": "gps_purge", "deleted": n}))
            finally:
                db.close()
        except Exception as e:  # keep the worker alive
            log.error(json.dumps({"event": "background_error", "error": repr(e)}))


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_storage()
    app.state.loop = asyncio.get_running_loop()
    task = asyncio.create_task(background_jobs()) if settings.ENV != "test" else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="Margadarsi One API", version="1.0.0", lifespan=lifespan,
              description="School ERP for Margadarsi High School, Bantumilli. Interactive docs at /docs, schema at /openapi.json.")

app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def guard(request: Request, call_next):
    start = time.perf_counter()
    ip = request.client.host if request.client else "-"
    if request.url.path.startswith("/api/") and settings.ENV != "test":
        if not limiter.check(f"api:{ip}", settings.RATE_LIMIT_PER_MINUTE * (4 if request.url.path.startswith("/api/transport/gps") else 1)):
            return JSONResponse({"detail": "Too many requests"}, status_code=429)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(self)"
    if settings.ENV == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("X-Robots-Tag", "noindex")
        log.info(json.dumps({"method": request.method, "path": request.url.path, "status": response.status_code,
                             "ms": round((time.perf_counter() - start) * 1000, 1), "ip": ip}))
    return response


for r in [auth.router, admin.router, admin.roles_router, admin.settings_router,
          academics.router, academics.years, academics.grades, academics.sections, academics.subjects, academics.assignments,
          academics.periods, academics.timetable, academics.events,
          students.router, students.students, students.guardians, students.links, students.admissions_router, students.applications,
          attendance.router, attendance.staff_att, attendance.leave_router, attendance.discipline,
          exams.router, exams.assessments, exams.schedules, exams.scales, exams.hw,
          finance.router, finance.categories, finance.structures, finance.plans, finance.concessions, finance.invoices, finance.payments,
          finance.expenses, finance.income, finance.hr, finance.staff_router, finance.salary_router,
          transport.router, transport.vehicles, transport.stops, transport.routes, transport.route_stops, transport.assignments,
          transport.maintenance, transport.fuel, transport.geofences, transport.alerts_crud, transport.ws_router,
          misc.library, misc.books, misc.inventory, misc.items, misc.suppliers, misc.asset_maint, misc.comms, misc.notices,
          misc.files, misc.public, misc.gallery, misc.meetings,
          dashboards.router, dashboards.reports,
          extras.media, extras.profiles, extras.gallery_api, extras.achievements, extras.wall, extras.ids, extras.diary, checkins.router,
          schoolops.router, schoolops.public_certs, schoolops.visitors, learning.router, learning.backups, classroom.router, iit.router, gate.router]:
    app.include_router(r)


@app.get("/api/health", tags=["system"])
def health():
    from sqlalchemy import text
    from .services.infra import cache
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        ok = True
    except Exception:
        ok = False
    finally:
        db.close()
    return {"status": "ok" if ok else "degraded", "database": ok, "cache": cache.backend, "env": settings.ENV}


# Search engines: robots.txt and sitemap.xml for the public website.
from fastapi.responses import HTMLResponse, PlainTextResponse, Response  # noqa: E402

from . import seo  # noqa: E402
from .routers.extras import base_url  # noqa: E402


@app.get("/robots.txt", include_in_schema=False)
def robots_txt(request: Request):
    return PlainTextResponse(seo.robots(base_url(request)))


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml(request: Request):
    return Response(seo.sitemap(base_url(request)), media_type="application/xml")


# Serve the built frontend (one process for small deployments). In development the Vite dev server is used instead.
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str, request: Request):
        f = DIST / full_path
        if full_path and f.is_file() and DIST in f.resolve().parents:
            if full_path in ("sw.js", "manifest.webmanifest"):
                media = "application/javascript" if full_path == "sw.js" else "application/manifest+json"
                return FileResponse(f, media_type=media, headers={"Cache-Control": "no-cache"})
            return FileResponse(f)
        # Always fetch the latest page, so phones pick up new menu items after each update.
        nocache = {"Cache-Control": "no-cache, no-store, must-revalidate"}
        page = (DIST / "index.html").read_text(encoding="utf-8")
        path = full_path.strip("/")
        if path in seo.PUBLIC_PATHS:
            db = SessionLocal()
            try:
                return HTMLResponse(seo.render_index(db, page, base_url(request), path), headers=nocache)
            except Exception as e:  # never let a crawler-only extra break the home page
                log.error(json.dumps({"event": "seo_render_error", "error": repr(e)}))
                return HTMLResponse(page, headers=nocache)
            finally:
                db.close()
        return HTMLResponse(seo.noindex(page), headers={**nocache, "X-Robots-Tag": "noindex, nofollow"})
