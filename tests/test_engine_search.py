from engine import Wanted, find
from engine.direct import search_source


def wanted(**overrides):
    base = dict(
        title="Moby Dick",
        author="Herman Melville",
        languages=["english"],
        extensions=[".epub", ".pdf"],
    )
    base.update(overrides)
    return Wanted(**base)


def test_annas_archive_search_uses_second_mirror_when_first_is_dead(world):
    results = search_source("annas_archive", wanted())
    assert {c.record.id for c in results} == {"a" * 32, "b" * 32}
    assert world.hits["aa_search"] >= 1


def test_find_ranks_epub_before_pdf(world):
    candidates = list(find(wanted(), sources=["annas_archive"]))
    assert [c.ext for c in candidates] == [".epub", ".pdf"]


def test_libgen_search_skips_dead_mirror(world):
    results = search_source("libgen", wanted(title="One Piece", author="Eiichiro Oda"))
    assert [c.record.format for c in results][0] == "epub"
    assert world.hits["libgen_search"] >= 1
