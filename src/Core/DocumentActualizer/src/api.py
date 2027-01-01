from contextlib import asynccontextmanager
from pathlib import Path
from threading import Thread
from uuid import UUID

import requests
from catalog_database import CatalogDocument, create_sessions
from catalog_update import record_version
from fastapi import FastAPI, HTTPException, Response
from main import CatalogMonitor
from portal_storage import PortalVersionChangedError, import_pdf, preview_pdf
from pydantic_settings import SettingsConfigDict
from sqlalchemy import select
from volgaask_logging import configure_logging, get_logger
from volgaask_settings import EnvironmentOptions

configure_logging()
logger = get_logger(__name__)


class KnowledgeStorageOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="KB_", frozen=True)

    root: Path


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.sessions = create_sessions()
    monitor = CatalogMonitor(app.state.sessions)
    app.state.monitor = monitor
    Thread(target=monitor.run, daemon=True).start()
    try:
        yield
    finally:
        monitor.stop.set()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.post("/catalog/refresh", status_code=204)
def refresh_listing() -> Response:
    if not app.state.monitor.refresh_listing():
        raise HTTPException(503)
    return Response(status_code=204)


def find_document(catalog_document_id: UUID) -> CatalogDocument:
    query = select(CatalogDocument).where(CatalogDocument.id == catalog_document_id, CatalogDocument.available)
    with app.state.sessions() as session:
        document = session.scalar(query)
    if document is None:
        raise HTTPException(404)
    return document


@app.get("/documents/{catalog_document_id}/preview")
def preview(catalog_document_id: UUID) -> Response:
    document = find_document(catalog_document_id)
    try:
        return Response(preview_pdf(document.url), media_type="application/pdf")
    except (requests.RequestException, ValueError) as error:
        logger.exception("Ошибка просмотра PDF %s", catalog_document_id)
        raise HTTPException(502) from error


@app.post("/documents/{catalog_document_id}/imports/{document_id}")
def save_document(catalog_document_id: UUID, document_id: UUID, checksum: str | None = None) -> str:
    document = find_document(catalog_document_id)
    if checksum is not None and checksum != document.checksum:
        raise HTTPException(409)
    directory = KnowledgeStorageOptions.from_environment().root / "uploads"
    try:
        actual, etag = import_pdf(document.url, checksum, directory, document_id)
    except PortalVersionChangedError as error:
        with app.state.sessions.begin() as db:
            record_version(db, document, error.checksum, error.etag)
        raise HTTPException(409) from error
    except FileExistsError as error:
        raise HTTPException(409) from error
    except (OSError, ValueError) as error:
        logger.exception("Ошибка импорта PDF %s", catalog_document_id)
        raise HTTPException(502) from error
    try:
        with app.state.sessions.begin() as db:
            if not record_version(db, document, actual, etag):
                raise HTTPException(409)
    except Exception:
        (directory / f"{document_id}.pdf").unlink(missing_ok=True)
        raise
    return actual
