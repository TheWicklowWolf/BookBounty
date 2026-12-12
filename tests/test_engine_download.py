import threading

from engine import Wanted, download, find
from engine.direct import Candidate, search_source
from fake_mirrors import AA_MD5, payload


def wanted():
    return Wanted(
        title="Moby Dick",
        author="Herman Melville",
        languages=["english"],
        extensions=[".epub"],
    )


def first_aa_candidate():
    return next(find(wanted(), sources=["annas_archive"]))


def test_aa_download_via_libgen_fast_source(world, tmp_path):
    dest = tmp_path / "book.epub"
    progress, states = [], []
    ok = download(
        first_aa_candidate(),
        dest,
        progress.append,
        threading.Event(),
        lambda state, message: states.append(state),
    )
    assert ok
    assert dest.read_bytes() == payload()
    assert world.hits["libgen_get"] == 1
    assert progress


def test_aa_download_via_slow_partner_when_fast_sources_disabled(world, tmp_path, monkeypatch):
    monkeypatch.setenv("FAST_SOURCES_DISPLAY", "aa-fast")
    monkeypatch.setenv("USE_CF_BYPASS", "true")
    dest = tmp_path / "book.epub"
    assert download(first_aa_candidate(), dest, None, threading.Event(), None)
    assert dest.read_bytes() == payload()
    assert world.hits.get("libgen_get", 0) == 0
    assert world.hits["aa_file"] == 1


def test_libgen_direct_download(world, tmp_path):
    candidate = search_source("libgen", Wanted(
        title="One Piece", author="Eiichiro Oda", languages=["english"], extensions=[".epub"]
    ))[0]
    dest = tmp_path / "libgen.epub"
    assert download(candidate, dest, None, threading.Event(), None)
    assert dest.read_bytes() == payload()


def test_libgen_download_fails_cleanly_when_get_key_rejected(world, tmp_path, monkeypatch):
    from fixtures import libgen_sample as lg

    monkeypatch.setattr(lg, "GET_KEY", "OTHER")
    candidate = search_source("libgen", Wanted(
        title="One Piece", author="Eiichiro Oda", languages=["english"], extensions=[".epub"]
    ))[0]
    dest = tmp_path / "libgen.epub"
    assert not download(candidate, dest, None, threading.Event(), None)
    assert not dest.exists()


def test_cancel_before_download_returns_false(world, tmp_path):
    cancel = threading.Event()
    cancel.set()
    dest = tmp_path / "book.epub"
    assert not download(first_aa_candidate(), dest, None, cancel, None)
    assert not dest.exists()


def test_cloudflare_challenge_solved_by_external_bypasser(world, tmp_path, monkeypatch):
    world.challenge_aa = True
    monkeypatch.setenv("USE_CF_BYPASS", "true")
    monkeypatch.setenv("USING_EXTERNAL_BYPASSER", "true")
    monkeypatch.setenv("EXT_BYPASSER_URL", world.flaresolverr_url)
    results = search_source("annas_archive", Wanted(
        title="Moby Dick", author="Herman Melville", languages=["english"], extensions=[".epub"]
    ))
    assert {c.record.id for c in results} == {"a" * 32}
    assert world.hits["flaresolverr"] >= 1
