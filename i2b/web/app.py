from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.templating import Jinja2Templates

from i2b import __version__
from i2b.config import default_settings
from i2b.web import store
from i2b.web.middleware import SecurityHeadersMiddleware
from i2b.web.public import link_label


def create_app() -> FastAPI:
    settings = default_settings()
    db_path = settings.data_dir / "i2b.sqlite3"
    templates_dir = Path(__file__).resolve().parent / "templates"

    app = FastAPI(
        title="I2B 趋势看板",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    if settings.behind_proxy:
        from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

        th = settings.trusted_hosts.strip()
        trusted = [h.strip() for h in th.split(",") if h.strip()] if th else "*"
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=trusted)

    if settings.trusted_hosts.strip():
        hosts = [h.strip() for h in settings.trusted_hosts.split(",") if h.strip()]
        if hosts:
            app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    app.add_middleware(SecurityHeadersMiddleware)

    templates = Jinja2Templates(directory=str(templates_dir))

    def _err(request: Request, *, title: str, message: str, status: int = 404) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "error.html",
            {"title": title, "message": message, "app_version": __version__},
            status_code=status,
        )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> JSONResponse:
        if not db_path.exists():
            return JSONResponse({"status": "not_ready", "reason": "no_database"}, status_code=503)
        return JSONResponse({"status": "ready"})

    @app.get("/robots.txt", response_class=PlainTextResponse)
    def robots_txt() -> str:
        return "User-agent: *\nAllow: /\n"

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> HTMLResponse:
        if not db_path.exists():
            return templates.TemplateResponse(request, "empty.html", {"app_version": __version__})
        con = store.connect(db_path)
        try:
            counts = store.db_counts(con)
            runs = store.list_runs(con, limit=8)
            top = store.list_trend_cards(con, limit=8)
        finally:
            con.close()
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "counts": counts,
                "runs": runs,
                "top_trends": top,
                "app_version": __version__,
            },
        )

    @app.get("/trends", response_class=HTMLResponse)
    def trends(request: Request, q: str | None = Query(default=None), limit: int = Query(default=60, ge=5, le=200)) -> HTMLResponse:
        if not db_path.exists():
            return RedirectResponse("/", status_code=302)
        con = store.connect(db_path)
        try:
            items = store.list_trend_cards(con, limit=limit, q=q)
        finally:
            con.close()
        return templates.TemplateResponse(
            request,
            "trends.html",
            {"items": items, "q": q or "", "app_version": __version__},
        )

    @app.get("/trends/{ref}", response_class=HTMLResponse)
    def trend_detail(request: Request, ref: str) -> HTMLResponse:
        if not db_path.exists():
            return _err(
                request,
                title="暂无数据",
                message="尚未生成分析数据。请在项目目录执行：i2b run",
                status=503,
            )
        con = store.connect(db_path)
        try:
            item = store.get_trend_card_for_public(con, ref)
            if not item:
                return _err(
                    request,
                    title="页面不存在",
                    message="未找到对应趋势，或链接已失效。请从「趋势」列表重新进入。",
                    status=404,
                )
            leading = [{"href": u, "label": link_label(u, i)} for i, u in enumerate(item["payload"].get("leading_evidence", []) or [], start=1)]
            lagging = [{"href": u, "label": link_label(u, i)} for i, u in enumerate(item["payload"].get("lagging_evidence", []) or [], start=1)]
            related_ops = store.list_opportunities_for_trend_rowid(con, item["rowid"])
        finally:
            con.close()
        return templates.TemplateResponse(
            request,
            "trend_detail.html",
            {
                "item": item,
                "leading_links": leading,
                "lagging_links": lagging,
                "related_ops": related_ops,
                "app_version": __version__,
            },
        )

    @app.get("/opportunities", response_class=HTMLResponse)
    def opportunities(request: Request, limit: int = Query(default=60, ge=5, le=200)) -> HTMLResponse:
        if not db_path.exists():
            return RedirectResponse("/", status_code=302)
        con = store.connect(db_path)
        try:
            items = store.list_opportunities(con, limit=limit)
        finally:
            con.close()
        return templates.TemplateResponse(request, "opportunities.html", {"items": items, "app_version": __version__})

    @app.get("/opportunities/{ref}", response_class=HTMLResponse)
    def opportunity_detail(request: Request, ref: str) -> HTMLResponse:
        if not db_path.exists():
            return _err(
                request,
                title="暂无数据",
                message="尚未生成分析数据。请在项目目录执行：i2b run",
                status=503,
            )
        con = store.connect(db_path)
        try:
            item = store.get_opportunity_for_public(con, ref)
        finally:
            con.close()
        if not item:
            return _err(
                request,
                title="页面不存在",
                message="未找到对应机会，或链接已失效。请从「机会」列表重新进入。",
                status=404,
            )
        kw = item["payload"].get("aso_seed_keywords") or []
        if not isinstance(kw, list):
            kw = []
        keywords = [str(x) for x in kw[:16] if str(x).strip()]

        def _pretty_json(text: str) -> str:
            try:
                return json.dumps(json.loads(text), ensure_ascii=False, indent=2)
            except Exception:
                return text

        raw_o = item.get("raw_opportunity_payload_json") or ""
        raw_t = item.get("raw_trend_payload_json")
        ctx = {
            "item": item,
            "keywords": keywords,
            "app_version": __version__,
            "opportunity_json_pretty": _pretty_json(raw_o),
            "trend_json_pretty": _pretty_json(raw_t) if raw_t is not None else "",
        }
        return templates.TemplateResponse(request, "opportunity_detail.html", ctx)

    @app.get("/runs", response_class=HTMLResponse)
    def runs(request: Request) -> HTMLResponse:
        if not db_path.exists():
            return RedirectResponse("/", status_code=302)
        con = store.connect(db_path)
        try:
            items = store.list_runs(con, limit=60)
        finally:
            con.close()
        return templates.TemplateResponse(request, "runs.html", {"items": items, "app_version": __version__})

    return app
