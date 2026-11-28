from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz.fuzz import ratio


@dataclass(frozen=True)
class Match:
    source: object
    candidate: object
    score: float
    method: str


def normalise(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.lower()
    value = value.replace("&", " and ")
    value = re.sub(r"\b(feat|featuring|ft)\.?\b", " ", value)
    value = re.sub(r"\([^)]*\)", " ", value)
    value = re.sub(r"\[[^]]*\]", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def artist_key(artists: tuple[str, ...]) -> str:
    return normalise(" ".join(artists))


def exact_artist_title(a: object, b: object) -> bool:
    return (
        normalise(getattr(a, "title", "")) == normalise(getattr(b, "title", ""))
        and artist_key(getattr(a, "artists", ())) == artist_key(getattr(b, "artists", ()))
    )


def fuzzy_score(a: object, b: object) -> float:
    title = ratio(normalise(getattr(a, "title", "")), normalise(getattr(b, "title", "")))
    artist = ratio(artist_key(getattr(a, "artists", ())), artist_key(getattr(b, "artists", ())))

    album_a = normalise(getattr(a, "album", ""))
    album_b = normalise(getattr(b, "album", ""))
    album = ratio(album_a, album_b) if album_a and album_b else 0

    return title * 0.60 + artist * 0.35 + album * 0.05


def find_best(source: object, candidates: list[object]) -> Match | None:
    if not candidates:
        return None

    source_isrc = (getattr(source, "isrc", None) or "").upper().strip()
    if source_isrc:
        for candidate in candidates:
            candidate_isrc = (getattr(candidate, "isrc", None) or "").upper().strip()
            if candidate_isrc and candidate_isrc == source_isrc:
                return Match(source, candidate, 100.0, "ISRC")

    exact = [c for c in candidates if exact_artist_title(source, c)]
    if exact:
        return Match(source, exact[0], 99.0, "artist+title")

    scored = sorted(
        (Match(source, c, fuzzy_score(source, c), "fuzzy") for c in candidates),
        key=lambda x: x.score,
        reverse=True,
    )
    best = scored[0]

    # Conservative threshold. The title and artist both need to be reasonably close.
    title_score = ratio(
        normalise(getattr(source, "title", "")),
        normalise(getattr(best.candidate, "title", "")),
    )
    artist_score = ratio(
        artist_key(getattr(source, "artists", ())),
        artist_key(getattr(best.candidate, "artists", ())),
    )

    if best.score >= 88 and title_score >= 85 and artist_score >= 80:
        return best

    return None
