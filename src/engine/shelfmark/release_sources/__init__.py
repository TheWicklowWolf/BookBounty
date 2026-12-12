from dataclasses import dataclass, field

from shelfmark.core.logger import redact_secrets


class SourceUnavailableError(Exception):
    def __init__(self, message: object = "") -> None:
        super().__init__(redact_secrets(str(message)))


@dataclass
class BrowseRecord:
    id: str
    title: str
    source: str
    preview: str | None = None
    author: str | None = None
    publisher: str | None = None
    year: str | None = None
    language: str | None = None
    content: str | None = None
    format: str | None = None
    size: str | None = None
    downloads: int | None = None
    info: dict[str, list[str]] | None = None
    description: str | None = None
    download_urls: list[str] = field(default_factory=list)
    download_path: str | None = None
    priority: int = 0
    progress: float | None = None
    status_message: str | None = None
    added_time: float | None = None
    source_url: str | None = None
