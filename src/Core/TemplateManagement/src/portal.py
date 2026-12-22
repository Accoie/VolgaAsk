import hashlib
import tomllib
from pathlib import Path
from pathlib import PurePosixPath
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup, Tag


with Path(__file__).with_name("portal.toml").open("rb") as settings:
    PORTAL = tomllib.load(settings)

PAGE = "https://news.volgatech.net/mfc_vlgtch/"
HOSTS = {"news.volgatech.net", "www.volgatech.net", "volgatech.net"}
HTTPS_PORT = 443
MAX_DOWNLOAD_REQUESTS = 5
CONNECT_TIMEOUT_SECONDS = 6
READ_TIMEOUT_SECONDS = 15
DOWNLOAD_CHUNK_BYTES = 64 * 1024
MAX_CATALOG_BYTES = 4 * 1024 * 1024
CATALOG_TTL_SECONDS = 300


def resolve_university_url(base, link):
    """Разрешает ссылки на публичные серверы университета."""
    try:
        parts = urlsplit(urljoin(base, link))
        is_university_https = parts.scheme == "https" and parts.hostname in HOSTS
        if is_university_https and not parts.username and parts.port in (None, HTTPS_PORT):
            return parts._replace(fragment="").geturl()
    except ValueError:
        return None
    return None


def download_portal_file(url, limit):
    """Получает файл с проверкой адреса после перенаправлений."""
    timeout = (CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS)
    for _ in range(MAX_DOWNLOAD_REQUESTS):
        with requests.get(url, stream=True, allow_redirects=False, timeout=timeout) as response:
            if response.is_redirect:
                url = resolve_university_url(url, response.headers["Location"])
                if not url:
                    break
                continue
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_content(DOWNLOAD_CHUNK_BYTES):
                content.extend(chunk)
                if len(content) > limit:
                    raise ValueError("Размер файла превышает допустимый.")
            return bytes(content)
    raise ValueError("Не удалось открыть ссылку МФЦ.")


def extract_link_caption(link: Tag) -> str:
    """Соединяет подпись бланка с названием услуги."""
    title = link.get_text(" ", strip=True)
    for suffix in PORTAL["caption_suffixes"]:
        if title.casefold().endswith(suffix.casefold()):
            title = title[:-len(suffix)].rstrip()
            break
    section = link.find_parent("details")
    heading = section.find("summary") if section else None
    if heading:
        service = heading.get_text(" ", strip=True)
        step = link.find_parent("li")
        if step and step.parent.name == "ol":
            number = len(step.find_previous_siblings("li")) + 1
            service += f" (вариант {number})"
        return service if title.casefold() in PORTAL["generic_captions"] else f"{service} — {title}"
    return title or link.get("title", "")


def extract_form_filename(url, link):
    """Находит имя бланка в адресе или атрибутах ссылки."""
    address = urlsplit(url)
    names = [link.get("download", ""), unquote(address.path)]
    names.extend(name for values in parse_qs(address.query).values() for name in values)
    label = link.get_text(" ", strip=True).casefold()
    words = {word.strip(".,:;()«»") for word in label.split()}
    is_form = not words.isdisjoint(PORTAL["pdf_form_labels"])
    for name in names:
        filename = PurePosixPath(name).name
        if filename.casefold().endswith(".docx"):
            return filename
        if filename.casefold().endswith(".pdf") and is_form:
            return filename
    return None


def parse_template_catalog(html):
    """Собирает бланки независимо от CSS-классов портала."""
    items = {}
    for link in BeautifulSoup(html, "html.parser").select("a[href]"):
        url = resolve_university_url(PAGE, link["href"])
        if not url:
            continue
        filename = extract_form_filename(url, link)
        if filename:
            key = hashlib.sha256(url.encode()).hexdigest()
            items[key] = dict(id=key, url=url, filename=filename, title=extract_link_caption(link) or filename)
    if not items:
        raise ValueError("На странице МФЦ не найдены бланки.")
    return items


class PortalCatalog:
    def __init__(self):
        """Хранит последнюю выборку портала в памяти."""
        self.lock = Lock()
        self.items = {}
        self.expires = 0

    def current(self):
        """Обновляет каталог по запросу раз в пять минут."""
        with self.lock:
            if monotonic() >= self.expires:
                self.items = parse_template_catalog(download_portal_file(PAGE, MAX_CATALOG_BYTES))
                self.expires = monotonic() + CATALOG_TTL_SECONDS
            return self.items
