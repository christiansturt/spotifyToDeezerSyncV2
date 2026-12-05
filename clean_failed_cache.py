
import json
import shutil
from pathlib import Path
from datetime import datetime

DATA_DIR = Path(__file__).resolve().parent / "data"

MATCH_FILE = DATA_DIR / "matches.json"
SEARCH_FILE = DATA_DIR / "search_results.json"


def load(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save(path, data):
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def backup(path):
    if path.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = path.with_name(
            f"{path.stem}_backup_{timestamp}{path.suffix}"
        )
        shutil.copy2(path, backup_path)
        print(f"Backup created: {backup_path.name}")


def main():
    print("Cleaning failed Deezer search cache...\n")

    matches = load(MATCH_FILE) if MATCH_FILE.exists() else {}
    searches = load(SEARCH_FILE) if SEARCH_FILE.exists() else {}

    # Remove only explicit failed matches.
    failed_matches = [
        key for key, value in matches.items()
        if value == "__NO_MATCH__"
    ]

    # Remove only explicitly unmatched search results.
    failed_searches = [
        key for key, value in searches.items()
        if isinstance(value, dict)
        and value.get("status") == "unmatched"
    ]

    print(f"Failed matches found: {len(failed_matches)}")
    print(f"Failed searches found: {len(failed_searches)}")

    if not failed_matches and not failed_searches:
        print("Nothing to clean.")
        return

    backup(MATCH_FILE)
    backup(SEARCH_FILE)

    for key in failed_matches:
        del matches[key]

    for key in failed_searches:
        del searches[key]

    save(MATCH_FILE, matches)
    save(SEARCH_FILE, searches)

    print("\nCache cleaning complete.")
    print(f"Removed {len(failed_matches)} failed matches.")
    print(f"Removed {len(failed_searches)} failed searches.")
    print("Successful cached matches and searches were retained.")


if __name__ == "__main__":
    main()
