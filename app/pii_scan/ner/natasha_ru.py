from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache


@dataclass(slots=True)
class NerHit:
    entity_type: str
    unit_index: int
    start: int
    end: int
    value: str
    validators: list[str]


@lru_cache(maxsize=1)
def _load_natasha():
    try:
        from natasha import AddrExtractor, DatesExtractor, MorphVocab, NamesExtractor
    except Exception:
        return None

    morph_vocab = MorphVocab()
    names = NamesExtractor(morph_vocab)
    dates = DatesExtractor(morph_vocab)
    try:
        addrs = AddrExtractor(morph_vocab)
    except Exception:
        addrs = None
    return names, dates, addrs


def natasha_available() -> bool:
    return _load_natasha() is not None


def extract_ru_entities(
    texts: list[str],
    trigger_indices: set[int],
    context_lines: int,
) -> list[NerHit]:
    bundle = _load_natasha()
    if bundle is None:
        return []

    names, dates, addrs = bundle
    if not trigger_indices:
        return []

    process_indices: set[int] = set()
    for idx in trigger_indices:
        start = max(0, idx - context_lines)
        end = min(len(texts), idx + context_lines + 1)
        process_indices.update(range(start, end))

    hits: list[NerHit] = []
    for idx in sorted(process_indices):
        text = texts[idx]
        if not text.strip():
            continue

        for match in names(text):
            start, end = match.span.start, match.span.stop
            value = text[start:end]
            hits.append(NerHit("fio", idx, start, end, value, ["natasha_names"]))

        date_hint = any(k in text.lower() for k in ["дата рождения", "родился", "родилась", "born", "date of birth"])
        for match in dates(text):
            start, end = match.span.start, match.span.stop
            value = text[start:end]
            validators = ["natasha_dates"]
            if date_hint:
                validators.append("dob_hint")
            hits.append(NerHit("dob", idx, start, end, value, validators))

        if addrs is not None:
            for match in addrs(text):
                start, end = match.span.start, match.span.stop
                value = text[start:end]
                hits.append(NerHit("address", idx, start, end, value, ["natasha_addr"]))

    return hits
