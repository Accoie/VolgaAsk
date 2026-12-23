import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Thread
from uuid import UUID

import requests
from fastapi import FastAPI, HTTPException, Response
from sqlalchemy import select

from catalog_database import CatalogDocument, create_sessions
from main import main as synchronize_catalog
from portal_storage import PortalVersionChanged, import_pdf, preview_pdf


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.sessions = create_sessions()
    Thread(target=synchronize_catalog, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def find_document(catalog_id: UUID) -> CatalogDocument:
    query = select(CatalogDocument).where(CatalogDocument.id == catalog_id, CatalogDocument.available)
    with app.state.sessions() as session:
        document = session.scalar(query)
    if document is None:
        raise HTTPException(404)
    return document


@app.get("/documents/{catalog_id}/preview")
def preview(catalog_id: UUID) -> Response:
    document = find_document(catalog_id)
    try:
        return Response(preview_pdf(document.url), media_type="application/pdf")
    except (requests.RequestException, ValueError) as error:
        logging.exception("Ошибка просмотра PDF %s", catalog_id)
        raise HTTPException(502) from error


@app.post("/documents/{catalog_id}/imports/{document_id}", status_code=204)
def save_document(catalog_id: UUID, document_id: UUID, checksum: str) -> Response:
    document = find_document(catalog_id)
    if not document.checksum or checksum != document.checksum:
        raise HTTPException(409)
    try:
        import_pdf(document.url, checksum, Path(os.environ["KB_ROOT"]) / "uploads", document_id)
    except (PortalVersionChanged, FileExistsError) as error:
        raise HTTPException(409) from error
    except (OSError, ValueError) as error:
        logging.exception("Ошибка импорта PDF %s", catalog_id)
        raise HTTPException(502) from error
    return Response(status_code=204)
