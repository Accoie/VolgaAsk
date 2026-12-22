import tomllib
import hashlib
import re
from pathlib import Path, PurePosixPath
from typing import BinaryIO
from urllib.parse import parse_qs, unquote, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup, Tag

PAGE = "https://www.volgatech.net/about_the_university/documents/"
MAX_PDF_BYTES = 48 * 1024 * 1024
PDF_CHUNK_BYTES = 64 * 1024
MAX_REQUEST_ATTEMPTS = 5
CONNECT_TIMEOUT_SECONDS = 8
READ_TIMEOUT_SECONDS = 30
with Path(__file__).with_name("portal.toml").open("rb") as settings:
    CAPTIONS = tomllib.load(settings)

UNIVERSITY_DOMAIN = "volgatech.net"
UNSAFE_LINK_CHARACTER = re.compile(r"[\x00-\x1f\x7f\\]")
INVALID_PERCENT_ESCAPE = re.compile(r"%(?![a-fA-F0-9]{2})")


def parse_document_listing(html: bytes | str) -> dict[str, tuple[str, str]]:
    """Извлекает ссылки и официальные названия независимо от CSS-классов."""
    documents: dict[str, tuple[str, str]] = {}
    for anchor in BeautifulSoup(html, "html.parser").select("a[href]"):
        href = anchor.get("href")
        if not isinstance(href, str):
            continue
        url = resolve_portal_url(PAGE, href)
        if not url:
            continue
        filename = extract_pdf_filename(url, anchor)
        if not filename:
            continue
        title = extract_document_title(anchor, filename)
        if title:
            documents.setdefault(url, (title, filename))
    return documents


def fetch_portal_pdf(
    url: str, sink: BinaryIO | None = None, *, previous: tuple[str | None, str | None] | None = None,
) -> tuple[str, str | None]:
    """Возвращает SHA-256 и ETag документа с учётом ответа 304."""
    checksum, etag = previous if previous is not None else (None, None)
    headers: dict[str, str] = {}
    if checksum and etag and sink is None:
        headers["If-None-Match"] = etag
    url = require_portal_url(PAGE, url)
    for _ in range(MAX_REQUEST_ATTEMPTS):
        with requests.get(
            INVALID_PERCENT_ESCAPE.sub("%25", url),
            headers=headers,
            stream=True,
            allow_redirects=False,
            timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
        ) as response:
            if response.status_code == 304 and checksum and headers:
                return checksum, etag
            if response.is_redirect:
                url = require_portal_url(url, response.headers["Location"])
                continue
            response.raise_for_status()
            return calculate_pdf_checksum(response, sink), response.headers.get("ETag")
    raise ValueError("portal_redirect")


def require_portal_url(base: str, link: str) -> str:
    """Возвращает допустимый адрес для скачивания."""
    url = resolve_portal_url(base, link)
    if url is None:
        raise ValueError("portal_url")
    return url


def resolve_portal_url(base: str, link: str) -> str | None:
    """Разрешает только HTTPS-ссылки университета."""
    if UNSAFE_LINK_CHARACTER.search(link):
        return None
    try:
        url = urlsplit(urljoin(base, link))
        host = url.hostname or ""
        port = url.port
    except ValueError:
        return None
    allowed_scheme = url.scheme in {"http", "https"}
    has_credentials = url.username is not None or url.password is not None
    allowed_port = port in (None, 443)
    if not allowed_scheme or has_credentials or not allowed_port:
        return None
    belongs_to_university = host == UNIVERSITY_DOMAIN or host.endswith("." + UNIVERSITY_DOMAIN)
    if not belongs_to_university:
        return None
    return urlunsplit(("https", url.netloc, url.path, url.query, ""))


def extract_pdf_filename(url: str, anchor: Tag) -> str | None:
    """Находит имя PDF в пути, параметрах или атрибуте скачивания."""
    parts = urlsplit(url)
    download_name = anchor.get("download", "")
    path_filename = unquote(PurePosixPath(parts.path).name)
    names = [download_name if isinstance(download_name, str) else "", path_filename]
    for values in parse_qs(parts.query).values():
        names.extend(values)
    for name in names:
        if name.casefold().endswith(".pdf"):
            return PurePosixPath(name.replace("\\", "/")).name
    media_type = anchor.get("type", "")
    if isinstance(media_type, str) and media_type.lower() == "application/pdf":
        return "document.pdf"
    return None


def extract_document_title(anchor: Tag, filename: str) -> str | None:
    """Выбирает подпись ссылки или окружающего её элемента."""
    titles = [anchor.get_text(" ", strip=True), anchor.get("title", ""), anchor.get("aria-label", "")]
    image = anchor.find("img", alt=True)
    if isinstance(image, Tag):
        titles.append(image.get("alt", ""))
    parent = anchor.find_parent(["li", "tr", "p"])

    if parent and len(parent.find_all("a", href=True)) == 1:
        caption = parent.get_text(" ", strip=True).replace(filename, "")
        titles.append(clean_caption(caption))

    for caption in titles:
        if not isinstance(caption, str):
            continue
        title = " ".join(caption.split())
        if is_document_title(title):
            return title
    return None


def clean_caption(caption: str) -> str:
    words = caption.split()
    kept = [word for word in words if word.casefold().strip("().") not in CAPTIONS["noise"]]
    return " ".join(kept).strip(" —:.-")


def is_document_title(title: str) -> bool:
    if title.casefold().endswith(".pdf"):
        return False
    if not any(char.isalpha() for char in title):
        return False
    words = title.casefold().split()
    if words[0] not in CAPTIONS["actions"]:
        return True
    return len(words) > 2 or (len(words) == 2 and words[1] not in CAPTIONS["objects"])


def calculate_pdf_checksum(response: requests.Response, sink: BinaryIO | None) -> str:
    """Проверяет заголовок и размер PDF, затем вычисляет SHA-256."""
    digest = hashlib.sha256()
    bytes_read = 0
    for block in response.iter_content(chunk_size=PDF_CHUNK_BYTES):
        if not block:
            continue
        invalid_header = not bytes_read and not block.startswith(b"%PDF-")
        if invalid_header:
            raise ValueError("invalid_pdf")
        bytes_read += len(block)
        if bytes_read > MAX_PDF_BYTES:
            raise ValueError("too_large")
        digest.update(block)
        if sink is not None:
            sink.write(block)
    if not bytes_read:
        raise ValueError("empty_pdf")
    return digest.hexdigest()
