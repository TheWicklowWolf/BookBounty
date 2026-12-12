from types import SimpleNamespace

from engine import Wanted, rank
from engine.matching import author_ratio, language_ok, title_ratio


def cand(title, author, fmt="epub", language="en", source="annas_archive"):
    record = SimpleNamespace(title=title, author=author, format=fmt, language=language)
    return SimpleNamespace(source=source, record=record)


def wanted(**kw):
    base = dict(title="Blood Ties", author="Jo Nesbø", languages=["english"], extensions=[".epub", ".mobi"])
    base.update(kw)
    return Wanted(**base)


def test_accented_author_matches_plain_ascii():
    assert author_ratio("Jo Nesbø", "Jo Nesbo") == 100


def test_author_with_translator_credit_matches():
    assert author_ratio("Jo Nesbø", "Nesbø, Jo; Bartlett, Don") == 100


def test_wrong_author_scores_low():
    assert author_ratio("Jo Nesbø", "Stephen King") < 50


def test_subtitle_variant_still_matches_but_below_exact():
    exact = title_ratio("Killing Moon", "Killing Moon")
    subtitle = title_ratio("Killing Moon", "Killing Moon: A Harry Hole Novel (13)")
    assert exact == 100
    assert 90 <= subtitle < exact


def test_series_prefix_variant_matches():
    assert title_ratio("Cockroaches", "Harry Hole 02 - Cockroaches") >= 90


def test_rank_prefers_listed_format_order_then_score():
    ranked = rank(
        [cand("Blood Ties", "Jo Nesbo", "mobi"), cand("Blood Ties", "Jo Nesbo", "epub")],
        wanted(),
    )
    assert [c.record.format for c in ranked] == ["epub", "mobi"]


def test_rank_rejects_wrong_language_format_and_author():
    ranked = rank(
        [
            cand("Blood Ties", "Jo Nesbo", language="de"),
            cand("Blood Ties", "Jo Nesbo", fmt="pdf"),
            cand("Blood Ties", "Someone Else"),
            cand("Blood Ties", "Jo Nesbo"),
        ],
        wanted(),
    )
    assert len(ranked) == 1


def test_rank_unknown_author_needs_near_exact_title():
    assert rank([cand("Blood Ties", None)], wanted())
    assert not rank([cand("Blood Ties Extended Edition Box", None)], wanted())


def test_non_fiction_average_mode_allows_one_weaker_side():
    weak_author = cand("Blood Ties", "Jo Nesbo Jr Extra Words Here")
    assert rank([weak_author], wanted(average_mode=True, min_ratio=80))


def test_language_all_and_missing_language_pass():
    assert language_ok("de", ["all"])
    assert language_ok("", ["english"])
    assert language_ok("English [en]", ["english"])
    assert not language_ok("de", ["english"])
