import json
import os
from typing import Any

AA_MIRRORS = (
    "https://annas-archive.gl,https://annas-archive.pk,https://annas-archive.vg,"
    "https://annas-archive.gd,https://annas-archive.is"
)
LIBGEN_MIRRORS = "https://libgen.bz,https://libgen.la,https://libgen.gl,https://libgen.vg"

_TRUE = {"1", "true", "yes", "on"}


def _entries(ids: list[str]) -> list[dict[str, Any]]:
    return [{"id": source_id, "enabled": True} for source_id in ids]


_DEFAULTS: dict[str, Any] = {
    "AA_ENABLED": False,
    "AA_MIRROR_URLS": AA_MIRRORS,
    "LIBGEN_MIRROR_URLS": LIBGEN_MIRRORS,
    "OCEANOFPDF_MIRROR_URLS": "https://oceanofpdf.com/",
    "AA_BASE_URL": "auto",
    "AA_DONATOR_KEY": "",
    "DIRECT_DOWNLOAD_ENABLED": True,
    "DIRECT_DOWNLOAD_LANGUAGE_FROM_PATH": False,
    "FAST_SOURCES_DISPLAY": _entries(["aa-fast", "libgen"]),
    "SOURCE_PRIORITY": _entries(["aa-slow-nowait", "aa-slow-wait", "oceanofpdf"]),
    "SUPPORTED_FORMATS": ["epub", "mobi", "azw3", "fb2", "djvu", "cbz", "cbr", "pdf"],
    "USE_CF_BYPASS": True,
    "USING_EXTERNAL_BYPASSER": False,
    "EXT_BYPASSER_URL": "http://flaresolverr:8191",
    "EXT_BYPASSER_PATH": "/v1",
    "EXT_BYPASSER_TIMEOUT": 60000,
    "CUSTOM_DNS": "auto",
    "CUSTOM_DNS_MANUAL": "",
    "USE_DOH": True,
    "CERTIFICATE_VALIDATION": "enabled",
    "PROXY_MODE": "none",
    "HTTP_PROXY": "",
    "HTTPS_PROXY": "",
    "SOCKS5_PROXY": "",
    "NO_PROXY": "",
    "RELEASE_SEARCH_TIMEOUT": 300,
    "MAX_RETRY": 10,
    "DEFAULT_SLEEP": 5,
    "STATUS_TIMEOUT": 3600,
    "METADATA_CACHE_ENABLED": True,
}


def _coerce(raw: str, template: Any) -> Any:
    if isinstance(template, bool):
        return raw.strip().lower() in _TRUE
    if isinstance(template, int):
        try:
            return int(raw)
        except ValueError:
            return template
    if isinstance(template, float):
        try:
            return float(raw)
        except ValueError:
            return template
    if isinstance(template, list):
        text = raw.strip()
        if text.startswith("["):
            try:
                return json.loads(text)
            except ValueError:
                return template
        items = [part.strip() for part in text.split(",") if part.strip()]
        if template and isinstance(template[0], dict):
            return _entries(items)
        return items
    return raw


class Config:
    def __init__(self) -> None:
        self._overrides: dict[str, Any] = {}

    def get(self, key: str, default: Any = None, user_id: Any = None) -> Any:
        if key in self._overrides:
            return self._overrides[key]
        template = _DEFAULTS.get(key, default)
        raw = os.environ.get(key)
        if raw is not None and raw.strip() != "":
            return _coerce(raw, template)
        return template if key in _DEFAULTS else default

    def override(self, key: str, value: Any) -> None:
        self._overrides[key] = value

    def clear_overrides(self) -> None:
        self._overrides.clear()

    def __getattr__(self, key: str) -> Any:
        if key.startswith("_"):
            raise AttributeError(key)
        return self.get(key)


config = Config()
