import re
from dataclasses import dataclass

from thefuzz import fuzz
from unidecode import unidecode

try:
    import iso639
except ImportError:
    iso639 = None

SUBTITLE_PENALTY = 5


@dataclass
class Wanted:
    title: str
    author: str
    languages: list[str]
    extensions: list[str]
    min_ratio: float = 90
    average_mode: bool = False
    query_title: str | None = None
    query_author: str | None = None


def fold(text: str) -> str:
    text = unidecode(str(text or "")).lower()
    return " ".join(re.sub(r"[^a-z0-9\s]", " ", text).split())


def sorted_tokens(text: str) -> str:
    return " ".join(sorted(fold(text).split()))


def title_variants(text: str) -> list[str]:
    raw = str(text or "")
    variants = [fold(raw), fold(re.split(r"[:(\[]", raw, maxsplit=1)[0])]
    if " - " in raw:
        variants.append(fold(raw.rsplit(" - ", 1)[-1]))
    return [v for i, v in enumerate(variants) if v and v not in variants[:i]]


def title_ratio(wanted: str, found: str) -> float:
    w_variants, f_variants = title_variants(wanted), title_variants(found)
    if not w_variants or not f_variants:
        return 0
    best = fuzz.ratio(w_variants[0], f_variants[0])
    for i, w in enumerate(w_variants):
        for j, f in enumerate(f_variants):
            if i or j:
                best = max(best, fuzz.ratio(w, f) - SUBTITLE_PENALTY)
    return best


def author_ratio(wanted: str, found: str) -> float:
    w, f = sorted_tokens(wanted), sorted_tokens(found)
    if not w or not f:
        return 0
    if set(w.split()) <= set(f.split()):
        return 100
    best = fuzz.ratio(w, f)
    for part in re.split(r"[;&]|\band\b", str(found or "")):
        part_tokens = sorted_tokens(part)
        if part_tokens:
            best = max(best, fuzz.ratio(w, part_tokens))
    return best


def language_code(value: str) -> str:
    text = str(value or "").strip()
    if not text or iso639 is None:
        return ""
    for attempt in (text, text.title(), text.lower()):
        try:
            lang = iso639.Lang(attempt)
            return lang.pt1 or lang.pt3 or ""
        except Exception:
            continue
    return ""


def language_ok(found: str, allowed: list[str]) -> bool:
    wanted = {str(a).strip().lower() for a in allowed if str(a).strip()}
    if not wanted or "all" in wanted:
        return True
    codes = {language_code(a) for a in wanted} - {""}
    parts = [p for p in re.split(r"[,;/|]", str(found or "")) if p.strip()]
    found_codes = {language_code(p) for p in parts} - {""}
    if not found_codes or not codes:
        return True
    return bool(found_codes & codes)


def normalize_ext(value: str) -> str:
    return str(value or "").strip().lstrip(".").lower()


def normalize_exts(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        for token in re.split(r"[,\s]+", str(value)):
            ext = normalize_ext(token)
            if ext and ext not in out:
                out.append(ext)
    return out


def rank(candidates: list, wanted: Wanted) -> list:
    extensions = normalize_exts(wanted.extensions)
    scored = []
    for order, candidate in enumerate(candidates):
        record = candidate.record
        ext = normalize_ext(record.format)
        if extensions and ext and ext not in extensions:
            continue
        if not language_ok(record.language or "", wanted.languages):
            continue
        t = title_ratio(wanted.title, record.title or "")
        a = author_ratio(wanted.author, record.author or "") if record.author else None
        if a is None:
            if t < max(wanted.min_ratio, 95):
                continue
            combined = t
        elif wanted.average_mode:
            combined = (t + a) / 2
            if combined <= wanted.min_ratio:
                continue
        else:
            if t < wanted.min_ratio or a < wanted.min_ratio:
                continue
            combined = (t + a) / 2
        fmt_index = extensions.index(ext) if ext in extensions else len(extensions)
        scored.append((fmt_index, -combined, order, candidate))
    scored.sort(key=lambda item: item[:3])
    return [item[3] for item in scored]
