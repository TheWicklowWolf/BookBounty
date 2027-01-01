import logging
import os
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event
from types import SimpleNamespace

from shelfmark.core import mirrors
from shelfmark.core.models import SearchFilters
from shelfmark.download import http as downloader
from shelfmark.release_sources import BrowseRecord
from shelfmark.release_sources.direct_download import annas_archive
from shelfmark.release_sources.direct_download.common import MIN_VALID_FILE_SIZE
from shelfmark.release_sources.direct_download.oceanofpdf import OceanofPDFProvider
from shelfmark.release_sources.libgen import scraper

from .matching import Wanted, language_code, normalize_exts, rank

log = logging.getLogger("bookbounty.engine")

SOURCES = ("annas_archive", "libgen", "oceanofpdf")
LIBGEN_MAX_RESULTS = 50

Progress = Callable[[float], None]
Status = Callable[[str, str | None], None]


@dataclass
class Candidate:
    source: str
    record: BrowseRecord

    @property
    def ext(self) -> str:
        fmt = (self.record.format or "").strip().lstrip(".").lower()
        return f".{fmt}" if fmt else ""

    @property
    def label(self) -> str:
        return f"{self.source}:{self.record.id}"


def enabled_sources() -> list[str]:
    raw = os.environ.get("DOWNLOAD_SOURCES", "")
    chosen = [s.strip() for s in raw.split(",") if s.strip() in SOURCES]
    sources = list(dict.fromkeys(chosen)) or list(SOURCES)
    if not mirrors.is_aa_enabled():
        sources = [s for s in sources if s != "annas_archive"]
    return sources


def query_variants(title: str, author: str) -> list[str]:
    combined = f"{title} {author}".strip()
    return [q for q in dict.fromkeys([combined, title.strip()]) if q]


def _search_annas_archive(query: str, wanted: Wanted) -> list[BrowseRecord]:
    codes = [language_code(lang) for lang in wanted.languages if lang.lower() != "all"]
    filters = SearchFilters(
        lang=[c for c in codes if c] or None,
        format=normalize_exts(wanted.extensions) or None,
    )
    annas_archive.ensure_available()
    records, _ = annas_archive.search_books(query, filters)
    return records


def _search_libgen(query: str, wanted: Wanted) -> list[BrowseRecord]:
    return scraper.search_libgen(
        query, mirrors.get_libgen_mirrors(), max_results=LIBGEN_MAX_RESULTS
    )


def _search_oceanofpdf(query: str, wanted: Wanted) -> list[BrowseRecord]:
    provider = OceanofPDFProvider()
    if not provider.is_enabled():
        return []
    plan = SimpleNamespace(manual_query=query, source_filters=None, languages=None)
    return provider.search(None, plan)


_SEARCHERS = {
    "annas_archive": _search_annas_archive,
    "libgen": _search_libgen,
    "oceanofpdf": _search_oceanofpdf,
}


def search_source(source: str, wanted: Wanted, cancel: Event | None = None) -> list[Candidate]:
    queries = query_variants(wanted.query_title or wanted.title, wanted.query_author or wanted.author)
    for query in queries:
        if cancel is not None and cancel.is_set():
            return []
        try:
            records = _SEARCHERS[source](query, wanted)
        except Exception as exc:
            log.warning("%s search failed for %r: %s", source, query, exc)
            continue
        if records:
            return [Candidate(source, record) for record in records]
    return []


def find(
    wanted: Wanted, cancel: Event | None = None, sources: list[str] | None = None
) -> Iterator[Candidate]:
    for source in sources or enabled_sources():
        if cancel is not None and cancel.is_set():
            return
        ranked = rank(search_source(source, wanted, cancel), wanted)
        log.info("%s: %d acceptable result(s)", source, len(ranked))
        yield from ranked


def _download_libgen(
    record: BrowseRecord,
    dest: Path,
    progress: Progress | None,
    cancel: Event | None,
    status: Status | None,
) -> bool:
    md5 = re.sub(r"^libgen:", "", str(record.id)).lower()
    for base in mirrors.get_libgen_mirrors():
        if cancel is not None and cancel.is_set():
            return False
        ads_url = f"{base.rstrip('/')}/ads.php?md5={md5}"
        if status:
            status("resolving", "Resolving LibGen")
        ads_html = scraper.fetch_page(ads_url, (5, 10))
        if not ads_html:
            continue
        get_url = scraper.resolve_download_url(ads_html, base)
        if not get_url:
            continue
        data = downloader.download_url(
            get_url, record.size or "", progress, cancel, None, status, referer=ads_url
        )
        if not data:
            continue
        if data.tell() < MIN_VALID_FILE_SIZE:
            log.warning("LibGen file from %s too small, trying next mirror", base)
            continue
        data.seek(0)
        with dest.open("wb") as handle:
            handle.write(data.getbuffer())
        return True
    return False
    
def _download_backup(
    record: BrowseRecord,
    dest: Path,
    progress: Progress | None,
    cancel: Event | None,
    status: Status | None,
) -> bool:
    """Try the same file (by MD5) on Welib and Z-Library, in SOURCE_PRIORITY order."""
    if cancel is not None and cancel.is_set():
        return False
    if not (mirrors.get_welib_url_template() or mirrors.get_zlib_url_template()):
        return False
    md5 = re.sub(r"^libgen:", "", str(record.id)).lower()
    result = annas_archive.download_book(replace(record, id=md5), dest, progress, cancel, status)
    return bool(result) and dest.exists()

def download(
    candidate: Candidate,
    dest: Path,
    progress: Progress | None = None,
    cancel: Event | None = None,
    status: Status | None = None,
) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if candidate.source == "annas_archive":
        result = annas_archive.download_book(candidate.record, dest, progress, cancel, status)
        return bool(result) and dest.exists()
    if candidate.source == "oceanofpdf":
        result = OceanofPDFProvider().download(candidate.record, dest, progress, cancel, status)
        return bool(result) and dest.exists()
    return _download_libgen(candidate.record, dest, progress, cancel, status) or _download_backup(
        candidate.record, dest, progress, cancel, status)
