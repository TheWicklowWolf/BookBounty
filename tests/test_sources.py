"""Which sites are used, with Anna's Archive off, and when a LibGen download fails."""

import threading

import pytest
from flask import Flask

from engine import Wanted, download
from engine.direct import enabled_sources, search_source
from fake_mirrors import file_response, payload
from fixtures import libgen_sample as lg
from shelfmark.core import mirrors


def test_annas_archive_is_off_unless_switched_on(monkeypatch):
    for key in ("AA_ENABLED", "AA_MIRROR_URLS", "DOWNLOAD_SOURCES"):
        monkeypatch.delenv(key, raising=False)
    assert enabled_sources() == ["libgen", "oceanofpdf"]
    assert mirrors.get_aa_mirrors() == []

def test_the_copycat_address_is_not_built_in(monkeypatch):
    monkeypatch.setenv("AA_ENABLED", "true")
    monkeypatch.delenv("AA_MIRROR_URLS", raising=False)
    assert "https://annas-archive.is" not in mirrors.get_aa_mirrors()

@pytest.fixture()
def backup_sites(world, monkeypatch):
    hits = []
    welib, zlib = Flask("welib_fake"), Flask("zlib_fake")

    @welib.route("/md5/<md5>")
    def welib_page(md5):
        hits.append("welib")
        return "<html><body>not here</body></html>"

    @zlib.route("/md5/<md5>")
    def zlib_page(md5):
        hits.append("zlib")
        return '<html><body><a class="addDownloadedBook" href="/dl">Download</a></body></html>'

    @zlib.route("/dl")
    def zlib_file():
        return file_response()

    monkeypatch.setenv("WELIB_MIRROR_URLS", world._start(welib))
    monkeypatch.setenv("ZLIB_MIRROR_URLS", world._start(zlib).replace("127.0.0.1", "localhost"))
    # Shelfmark compares a link's host without its port, so a fake on a port needs this.
    monkeypatch.setattr(mirrors, "get_zlib_cookie_domains", lambda: {"localhost"})
    monkeypatch.setenv("SOURCE_PRIORITY", "aa-slow-nowait,aa-slow-wait,welib,zlib,oceanofpdf")
    monkeypatch.setenv("USE_CF_BYPASS", "true")
    return hits


def test_failed_libgen_download_tries_welib_then_zlibrary(
    world, backup_sites, tmp_path, monkeypatch
):
    monkeypatch.setenv("AA_ENABLED", "false")
    book = search_source(
        "libgen",
        Wanted(
            title="One Piece",
            author="Eiichiro Oda",
            languages=["english"],
            extensions=[".epub"],
        ),
    )[0]
    monkeypatch.setattr(lg, "GET_KEY", "OTHER")  # LibGen now refuses the file
    dest = tmp_path / "book.epub"

    assert download(book, dest, None, threading.Event(), None)
    assert dest.read_bytes() == payload()
    assert backup_sites == ["welib", "zlib"]
    assert not [name for name in world.hits if name.startswith("aa_")]
