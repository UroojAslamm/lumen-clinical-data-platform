"""HTTP endpoints. Only counts leave, and only through the guard."""

import base64
import hashlib
import json
import logging
import mimetypes
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.cohort import cohort
from api.guard import MIN_GROUP, Answered, Guard
from api.spec import CohortSpec

ROOT = Path(__file__).resolve().parent.parent
WEB_FOLDER = ROOT / "web"
PUBLIC_FILES = ("video.html", "lumen-demo.mp4", "images/film.jpg", "proposal.pdf")  # in docs/
LARGEST_BODY = 10_000  # bytes; a cohort query needs a few hundred
INVALID_QUERY = "The query is not valid. Check the field names, codes, numbers and options."
log = logging.getLogger("lumen.api")

# Windows can map these to text/plain, and browsers then refuse to run them.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/wasm", ".wasm")

# Names and codes only, sorted by name: sorting by size would reveal a ranking.
OPTIONS_SQL = {
    "diagnoses": """
        SELECT code, mode(description) AS name FROM conditions SEMI JOIN patients USING (pid)
        GROUP BY code HAVING COUNT(DISTINCT pid) >= ? ORDER BY name, code""",
    "drugs": """
        SELECT ingredient AS name
        FROM (SELECT pid, unnest(ingredients) AS ingredient
              FROM medications SEMI JOIN patients USING (pid))
        GROUP BY ingredient HAVING COUNT(DISTINCT pid) >= ? ORDER BY name""",
    "labs": """
        SELECT code, mode(description) AS name FROM observations SEMI JOIN patients USING (pid)
        WHERE value_num IS NOT NULL
        GROUP BY code HAVING COUNT(DISTINCT pid) >= ? ORDER BY name, code""",
}


def create_app(release_dir: Path, private_dir: Path) -> FastAPI:
    release_dir, private_dir = Path(release_dir), Path(private_dir)
    report_path = release_dir / "report.json"
    attack_sample = private_dir / "sample"
    app = FastAPI(title="LUMEN", docs_url=None, redoc_url=None, openapi_url=None)
    _add_safe_responses(app)

    # The release is opened for each request, so a new pipeline run is picked up at once
    # and the server never keeps the file locked.
    @contextmanager
    def open_release() -> Iterator[duckdb.DuckDBPyConnection]:
        database = release_dir / "lumen.duckdb"
        if not database.exists():
            raise HTTPException(503, "No release found. Run the pipeline first.")
        con = duckdb.connect(str(database), read_only=True)
        try:
            yield con
        finally:
            con.close()

    @app.get("/api/report")
    def report() -> FileResponse:
        if not report_path.exists():
            raise HTTPException(503, "No report found. Run the pipeline first.")
        return FileResponse(report_path, media_type="application/json")

    @app.get("/api/options")
    def options() -> dict:
        with open_release() as con:
            return {name: _rows(con, sql) for name, sql in OPTIONS_SQL.items()}

    @app.post("/api/count")
    def count(spec: CohortSpec) -> dict:
        with open_release() as con:
            pids = cohort(con, spec)
            population = {pid for (pid,) in con.execute("SELECT pid FROM patients").fetchall()}
        dataset_id = json.loads(report_path.read_text(encoding="utf-8"))["dataset_id"]
        result = Guard(private_dir / "guard.duckdb", dataset_id, population).release("api", pids)
        if isinstance(result, Answered):
            return {"status": "answered", "count": result.count}
        return {"status": "refused", "rule": result.rule, "message": result.message}

    @app.get("/api/attacks")
    def list_attacks() -> list[dict]:
        return [
            {"name": a.name, "title": a.title, "description": a.description}
            for a in _attacks_module().ATTACKS
        ]

    @app.post("/api/attacks/{name}")
    def run_attack(name: str) -> dict:
        attacks = _attacks_module()
        if name not in {attack.name for attack in attacks.ATTACKS}:
            raise HTTPException(404, "There is no attack with this name.")
        if not attack_sample.is_dir():
            raise HTTPException(503, "No attack sample found. Run the pipeline first.")
        result = attacks.run_attack(name, attack_sample)
        return {
            "input": result.input,
            "outcome": result.outcome,
            "rule": result.rule,
            "reason": result.reason,
        }

    for name in PUBLIC_FILES:
        _add_public_file(app, name)
    if (WEB_FOLDER / "fonts").is_dir():
        # The film page looks for its fonts where GitHub Pages has them.
        app.mount("/app/fonts", StaticFiles(directory=WEB_FOLDER / "fonts"), name="fonts")
    if WEB_FOLDER.is_dir():
        app.mount("/", StaticFiles(directory=WEB_FOLDER, html=True), name="web")
    return app


def _add_public_file(app: FastAPI, name: str) -> None:
    """Serve the film or the proposal by its exact name, so nothing else in docs/ is reachable."""

    @app.api_route(f"/{name}", methods=["GET", "HEAD"])
    def public_file() -> FileResponse:
        path = ROOT / "docs" / name
        if not path.is_file():
            raise HTTPException(404, "This file is not here.")
        return FileResponse(path)


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    result = con.execute(sql, [MIN_GROUP])
    columns = [column[0] for column in result.description]
    return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def _attacks_module():
    """Imported on first use, so the API also runs without the redteam folder."""
    try:
        from redteam import attacks
    except ImportError:
        raise HTTPException(503, "The attack module is not installed.") from None
    return attacks


def _add_safe_responses(app: FastAPI) -> None:
    """Security headers on every response, and errors that reveal nothing."""
    headers = {
        "Content-Security-Policy": _content_security_policy(),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }

    @app.exception_handler(RequestValidationError)
    def invalid_query(request: Request, error: RequestValidationError) -> JSONResponse:
        # The default response repeats the submitted value, so it is replaced completely.
        return JSONResponse({"status": "invalid", "message": INVALID_QUERY}, status_code=422)

    # Another website could point its own name at this computer. Only local names are answered.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def protect(request: Request, call_next):
        size = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not size.isdigit() or int(size) > LARGEST_BODY:
            return JSONResponse({"detail": "The request is too large."}, 413, headers)
        try:
            response = await call_next(request)
        except Exception as error:
            # Only the type is logged, because an error text can contain data.
            log.error("Unexpected %s in the API", type(error).__name__)
            response = JSONResponse({"detail": "Something went wrong."}, status_code=500)
        response.headers.update(headers)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def _content_security_policy() -> str:
    """Allow local files only, plus the blob and data URLs that three.js uses for textures."""
    return "; ".join(
        [
            "default-src 'self'",
            f"script-src 'self' 'wasm-unsafe-eval' {_import_map_hashes()}".strip(),
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data: blob:",
            "font-src 'self' data:",
            "connect-src 'self' data: blob:",
            "worker-src 'self' blob:",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        ]
    )


def _import_map_hashes() -> str:
    """Three.js needs an inline import map. Allow exactly that text and no other inline script."""
    page = WEB_FOLDER / "index.html"
    if not page.exists():
        return ""
    maps = re.findall(
        r'<script type="importmap">(.*?)</script>', page.read_text(encoding="utf-8"), re.DOTALL
    )
    digests = [base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() for text in maps]
    return " ".join(f"'sha256-{digest}'" for digest in digests)
