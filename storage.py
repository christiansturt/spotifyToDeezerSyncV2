
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"

TOKEN_FILE = ROOT / ".spotify_token.json"

SPOTIFY_CACHE_FILE = DATA_DIR / "spotify.json"
DEEZER_CACHE_FILE = DATA_DIR / "deezer.json"
MATCH_FILE = DATA_DIR / "matches.json"
SEARCH_CACHE_FILE = DATA_DIR / "search_results.json"

REPORT_FILE = DATA_DIR / "last_sync.json"
LOG_FILE = DATA_DIR / "sync.log"


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json(path: Path, value: Any) -> None:
    ensure_data_dir()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(value, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    tmp.replace(path)


def load_matches() -> dict[str, str]:
    return load_json(MATCH_FILE, {})


def save_matches(matches: dict[str, str]) -> None:
    save_json(MATCH_FILE, matches)


def load_search_cache() -> dict[str, Any]:
    return load_json(SEARCH_CACHE_FILE, {})


def save_search_cache(cache: dict[str, Any]) -> None:
    save_json(SEARCH_CACHE_FILE, cache)


def load_spotify_cache() -> list[dict[str, Any]] | None:
    return load_json(SPOTIFY_CACHE_FILE, None)


def save_spotify_cache(tracks: list[dict[str, Any]]) -> None:
    save_json(SPOTIFY_CACHE_FILE, tracks)


def load_deezer_cache() -> list[dict[str, Any]] | None:
    return load_json(DEEZER_CACHE_FILE, None)


def save_deezer_cache(tracks: list[dict[str, Any]]) -> None:
    save_json(DEEZER_CACHE_FILE, tracks)


def save_report(report: dict[str, Any]) -> None:
    save_json(REPORT_FILE, report)
