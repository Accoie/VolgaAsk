import requests

from template_contracts.docx_parts import read_docx_parts
from . import source_repository
from .catalog_errors import InvalidEdit, MissingRecord, PortalUnavailable
from .models import sessions
from .pdf_form import convert_pdf_to_docx
from .portal import PortalCatalog, download_portal_file

MAX_FORM_BYTES = 12 * 1024 * 1024
portal = PortalCatalog()


def catalog():
    """Отмечает бланки, по которым уже составлен шаблон."""
    items = get_current_catalog()
    imported = source_repository.load_imported_form_keys()
    catalog_items = []
    for item in items.values():
        template_id = imported.get(item["url"]) or imported.get(item["filename"])
        catalog_items.append(dict(item, template=template_id))
    return catalog_items


def import_form(source: str):
    """Сохраняет оригинал и открывает черновик бланка."""
    items = get_current_catalog()
    item = items.get(source)
    if not item:
        raise MissingRecord("Бланк отсутствует в каталоге МФЦ.")

    existing_id = source_repository.find_imported_form(item)
    if existing_id:
        return {"id": existing_id}
    content = read_source(item)
    return ingest_template(item, content)


def get_current_catalog():
    """Получает доступные для скачивания бланки."""
    try:
        return portal.current()
    except (requests.RequestException, ValueError) as error:
        raise PortalUnavailable("Каталог МФЦ временно недоступен.") from error


def read_source(item):
    """Скачивает исходный бланк."""
    try:
        content = download_portal_file(item["url"], MAX_FORM_BYTES)
    except requests.RequestException as error:
        raise PortalUnavailable("Не удалось скачать бланк с портала.") from error
    except ValueError as error:
        raise InvalidEdit(str(error)) from error
    return content


def ingest_template(item, content):
    """Сохраняет загруженный файл как черновик."""
    draft = prepare_form(item["filename"], content)
    with sessions().begin() as db:
        return source_repository.save_source(db, item, content, draft)


def prepare_form(filename, content):
    """Проверяет DOCX или конвертирует исходный PDF."""
    try:
        if filename.casefold().endswith(".pdf"):
            return convert_pdf_to_docx(content)
        read_docx_parts(content)
    except ValueError as error:
        raise InvalidEdit(str(error)) from error
    return None
