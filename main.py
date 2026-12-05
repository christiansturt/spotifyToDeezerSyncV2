
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any
import time
from dotenv import load_dotenv

from deezer import DeezerClient, Track as DeezerTrack
from spotify import SpotifyClient, Track as SpotifyTrack

from storage import (
    ensure_data_dir,
    load_matches,
    save_matches,
    load_search_cache,
    save_search_cache,
    load_spotify_cache,
    save_spotify_cache,
    load_deezer_cache,
    save_deezer_cache,
    save_report,
    LOG_FILE,
)

from matcher import Match, find_best, normalise, artist_key


# -------------------------------------------------------------
# General helpers
# -------------------------------------------------------------

def log(message: str) -> None:
    ensure_data_dir()

    timestamp = datetime.now().astimezone().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    line = f"{timestamp} {message}"

    print(line)

    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()

    if not value:
        raise RuntimeError(f"{name} is not set in .env")

    return value


def spotify_client() -> SpotifyClient:
    return SpotifyClient()


def deezer_client() -> DeezerClient:
    return DeezerClient(require_env("DEEZER_ARL"))


def print_track(t: Any) -> str:
    return f"{getattr(t, 'artist', '')} - {getattr(t, 'title', '')}"


def cached_track(track_class: type, data: dict) -> Any:
    """Reconstruct a Track object from its JSON representation."""

    data = dict(data)

    # JSON stores tuples as lists. Convert artists back to a tuple.
    data["artists"] = tuple(data.get("artists") or ())

    return track_class(**data)


def unique_tracks(tracks: list[Any]) -> list[Any]:
    """Remove duplicate tracks using their IDs."""

    seen = set()
    result = []

    for track in tracks:
        if track.id not in seen:
            seen.add(track.id)
            result.append(track)

    return result

def search_with_retry(dz, query, matches, search_cache):
    delays = [60, 120, 240]

    for attempt in range(len(delays) + 1):
        try:
            time.sleep(0.1)
            return dz.search_tracks(query)

        except Exception as exc:
            error_text = str(exc).lower()

            status_code = (
                getattr(exc, "status_code", None)
                or getattr(exc, "status", None)
            )

            is_rate_limit = (
                status_code == 429
                or "429" in error_text
                or "too many requests" in error_text
            )

            if not is_rate_limit:
                raise

            # Save progress before waiting or stopping.
            save_matches(matches)
            save_search_cache(search_cache)

            if attempt >= len(delays):
                log(
                    "Deezer rate limit persists after retries. "
                    "Progress has been saved; stopping."
                )
                raise

            wait = delays[attempt]

            log(
                f"Deezer rate limit (HTTP 429). "
                f"Waiting {wait} seconds before retry "
                f"({attempt + 1}/{len(delays)})."
            )

            time.sleep(wait)

    return []
# -------------------------------------------------------------
# Status
# -------------------------------------------------------------

def status() -> None:
    sp = spotify_client()
    dz = deezer_client()

    me = sp.get_me()
    sp_tracks = sp.get_liked_tracks()

    dz_me = dz.get_me()
    dz_tracks = dz.get_favourite_tracks()

    sp_name = (
        me.get("display_name")
        or me.get("id")
        or "unknown"
    )

    dz_name = (
        dz_me.get("display_name")
        or dz_me.get("name")
        or dz_me.get("username")
        or dz_me.get("id")
        or "unknown"
    )

    print()
    print(f"Spotify: {sp_name}")
    print(f"Spotify liked songs: {len(sp_tracks)}")
    print(f"Deezer: {dz_name}")
    print(f"Deezer favourite tracks: {len(dz_tracks)}")


# -------------------------------------------------------------
# Load or download libraries
# -------------------------------------------------------------

def get_spotify_tracks(
    sp: SpotifyClient,
    refresh: bool,
) -> list[SpotifyTrack]:

    cached = None if refresh else load_spotify_cache()

    if cached is not None:
        tracks = [
            cached_track(SpotifyTrack, t)
            for t in cached
        ]

        log(f"Loaded Spotify cache: {len(tracks)} tracks")
        return tracks

    log("Downloading Spotify liked songs...")

    tracks = sp.get_liked_tracks()

    save_spotify_cache([
        asdict(t) for t in tracks
    ])

    log(f"Spotify: {len(tracks)} liked songs")
    log("Saved Spotify cache.")

    return tracks


def get_deezer_tracks(
    dz: DeezerClient,
    refresh: bool,
) -> list[DeezerTrack]:

    cached = None if refresh else load_deezer_cache()

    if cached is not None:
        tracks = [
            cached_track(DeezerTrack, t)
            for t in cached
        ]

        log(f"Loaded Deezer cache: {len(tracks)} tracks")
        return tracks

    log("Downloading Deezer favourite tracks...")

    tracks = dz.get_favourite_tracks()

    save_deezer_cache([
        asdict(t) for t in tracks
    ])

    log(f"Deezer: {len(tracks)} favourite tracks")
    log("Saved Deezer cache.")

    return tracks


# -------------------------------------------------------------
# Local matching
# -------------------------------------------------------------

def build_local_indexes(
    deezer_tracks: list[DeezerTrack],
) -> tuple[dict, dict, dict]:

    by_id = {}
    by_isrc = {}
    by_artist_title = {}

    for track in deezer_tracks:
        by_id[track.id] = track

        if track.isrc:
            isrc = track.isrc.upper().strip()
            by_isrc.setdefault(isrc, track)

        key = (
            normalise(track.title),
            artist_key(track.artists),
        )

        by_artist_title.setdefault(key, track)

    return by_id, by_isrc, by_artist_title


def find_local_match(
    source: SpotifyTrack,
    by_isrc: dict,
    by_artist_title: dict,
) -> Match | None:

    # First try ISRC.
    if source.isrc:
        candidate = by_isrc.get(
            source.isrc.upper().strip()
        )

        if candidate:
            return Match(
                source,
                candidate,
                100.0,
                "ISRC",
            )

    # Then exact artist + title.
    key = (
        normalise(source.title),
        artist_key(source.artists),
    )

    candidate = by_artist_title.get(key)

    if candidate:
        return Match(
            source,
            candidate,
            99.0,
            "artist+title",
        )

    return None


# -------------------------------------------------------------
# Spotify -> Deezer synchronisation
# -------------------------------------------------------------

def sync(
    dry_run: bool,
    refresh: bool = False,
) -> None:

    sp = spotify_client()
    dz = deezer_client()

    # ---------------------------------------------------------
    # Load libraries
    # ---------------------------------------------------------

    spotify_tracks = get_spotify_tracks(sp, refresh)
    deezer_tracks = get_deezer_tracks(dz, refresh)

    deezer_by_id, deezer_by_isrc, deezer_by_artist_title = (
        build_local_indexes(deezer_tracks)
    )

    # ---------------------------------------------------------
    # Load matching caches
    # ---------------------------------------------------------

    matches = load_matches()
    search_cache = load_search_cache()

    report: dict[str, Any] = {
        "started": datetime.now(timezone.utc).isoformat(),
        "spotify_total": len(spotify_tracks),
        "deezer_total": len(deezer_tracks),
        "spotify_to_deezer": [],
    }

    deezer_add: list[DeezerTrack] = []

    log("Matching Spotify -> Deezer...")

    # ---------------------------------------------------------
    # Process Spotify tracks
    # ---------------------------------------------------------

    for i, source in enumerate(spotify_tracks, 1):

        cache_key = f"spotify:{source.id}"

        match = None

        # 1. Check existing Deezer favourites locally.
        # This always takes priority over the search cache.

        match = find_local_match(
            source,
            deezer_by_isrc,
            deezer_by_artist_title,
        )

        # 2. Check previously cached search results.

        if match is None:

            cached_result = search_cache.get(source.id)

            if isinstance(cached_result, dict):

                if cached_result.get("status") == "matched":

                    candidate = cached_track(
                        DeezerTrack,
                        cached_result["track"],
                    )

                    match = Match(
                        source,
                        candidate,
                        cached_result.get("score", 100.0),
                        cached_result.get("method", "cache"),
                    )

                # An unmatched result is deliberately not searched again.

            else:

                # 3. Check the older match cache.

                old_cached_id = matches.get(cache_key)

                if old_cached_id == "__NO_MATCH__":

                    search_cache[source.id] = {
                        "status": "unmatched",
                    }

                elif old_cached_id in deezer_by_id:

                    candidate = deezer_by_id[old_cached_id]

                    match = Match(
                        source,
                        candidate,
                        100.0,
                        "cache",
                    )

                else:

                    # 4. Search Deezer only if necessary.

                    query = f"{source.title} {source.artist}"

                    try:
                        candidates = search_with_retry(
                            dz,
                            query,
                            matches,
                            search_cache,
                        )

                    except Exception:
                        # Preserve progress if Deezer rejects a request.
                        save_matches(matches)
                        save_search_cache(search_cache)
                        raise

                    match = find_best(source, candidates)

                    if match:

                        search_cache[source.id] = {
                            "status": "matched",
                            "track": asdict(match.candidate),
                            "score": match.score,
                            "method": match.method,
                        }

                    else:

                        search_cache[source.id] = {
                            "status": "unmatched",
                        }

        # -----------------------------------------------------
        # Record match
        # -----------------------------------------------------

        if match:

            candidate = match.candidate

            matches[cache_key] = candidate.id

            already_present = candidate.id in deezer_by_id

            report["spotify_to_deezer"].append({
                "source": asdict(source),
                "target": asdict(candidate),
                "score": match.score,
                "method": match.method,
                "already_present": already_present,
            })

            if not already_present:
                deezer_add.append(candidate)

        else:

            matches[cache_key] = "__NO_MATCH__"

            report["spotify_to_deezer"].append({
                "source": asdict(source),
                "target": None,
                "score": 0,
                "method": "unmatched",
                "already_present": False,
            })

        # -----------------------------------------------------
        # Save progress
        # -----------------------------------------------------

        if i % 10 == 0:
            save_matches(matches)
            save_search_cache(search_cache)

        if i % 50 == 0:
            log(f"  processed {i}/{len(spotify_tracks)}")

    # Save final matching progress.
    save_matches(matches)
    save_search_cache(search_cache)

    # Remove duplicate additions.
    deezer_add = unique_tracks(deezer_add)

    # ---------------------------------------------------------
    # Summary statistics
    # ---------------------------------------------------------

    report["deezer_to_add"] = len(deezer_add)

    report["unmatched"] = sum(
        x["target"] is None
        for x in report["spotify_to_deezer"]
    )

    report["fuzzy_matches"] = sum(
        x["target"] is not None and x["score"] < 99
        for x in report["spotify_to_deezer"]
    )

    report["finished"] = datetime.now(timezone.utc).isoformat()

    # ---------------------------------------------------------
    # Display results
    # ---------------------------------------------------------

    print()
    print("=== Synchronisation summary ===")

    print(f"Spotify liked songs:       {len(spotify_tracks)}")
    print(f"Deezer favourite tracks:   {len(deezer_tracks)}")

    print()
    print(f"Deezer tracks to add:      {len(deezer_add)}")
    print(f"Unmatched Spotify tracks:  {report['unmatched']}")
    print(f"Fuzzy matches:             {report['fuzzy_matches']}")

    # ---------------------------------------------------------
    # Dry run or apply changes
    # ---------------------------------------------------------

    if dry_run:

        print("\nDRY RUN: no changes have been made.")

        print("\nTracks that would be added to Deezer:")

        for track in deezer_add:
            print(f"  + {print_track(track)}")

 
    elif deezer_add:

        print(f"\n{len(deezer_add)} tracks are available to add to Deezer.")
        print("You will be prompted individually for each track.")
        print("\nA = Add | S = Skip | Q = Quit")

        added_count = 0
        skipped_count = 0

        for i, track in enumerate(deezer_add, 1):

            print("\n" + "-" * 65)
            print(f"Track {i} of {len(deezer_add)}")
            print(f"Title : {track.title}")
            print(f"Artist: {track.artist}")
            print(f"Album : {track.album or 'Unknown'}")
            print(f"Deezer ID: {track.id}")
            print("-" * 65)

            while True:
                answer = input("[A]dd / [S]kip / [Q]uit: ").strip().lower()

                if answer in ("a", "s", "q"):
                    break

                print("Please enter A, S or Q.")

            if answer == "q":
                print("\nSynchronisation stopped.")
                break

            if answer == "s":
                skipped_count += 1
                print("Skipped.")
                continue

            # Add the track to Deezer.
            try:
                print("Adding track to Deezer...")
                dz.add_favourite(track.id)

                # Retrieve the current favourites to verify the addition.
                print("Checking Deezer favourites...")
                current_favourites = dz.get_favourite_tracks()

                favourite_ids = {
                    str(t.id) for t in current_favourites
                }

                if str(track.id) in favourite_ids:
                    print("SUCCESS: Track confirmed in Deezer favourites.")

                    added_count += 1

                    # Update the local cache immediately.
                    deezer_tracks.append(track)

                    save_deezer_cache([
                        asdict(t)
                        for t in unique_tracks(deezer_tracks)
                    ])

                else:
                    print(
                        "WARNING: Deezer accepted the request, "
                        "but the track was not found in favourites."
                    )
                    print("Stopping to avoid possible duplicate additions.")
                    break

            # except Exception as exc:
            #     print(f"ERROR adding/verifying track: {exc}")
            #     print("Stopping synchronisation. Progress is saved.")
            #     break
            except Exception:
                import traceback
                traceback.print_exc()
                return 1

        print("\n" + "=" * 65)
        print("Synchronisation summary")
        print(f"Added and verified: {added_count}")
        print(f"Skipped:            {skipped_count}")
        print("=" * 65)

        log(
            f"Interactive sync finished: "
            f"{added_count} added, {skipped_count} skipped."
        )


    else:

        print("\nNothing to add.")

    # ---------------------------------------------------------
    # Save report
    # ---------------------------------------------------------

    save_report(report)

    log("Synchronisation finished.")


# -------------------------------------------------------------
# Command-line interface
# -------------------------------------------------------------

def main() -> int:

    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Synchronise Spotify liked songs to Deezer favourites."
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True,
    )

    sub.add_parser(
        "spotify-login",
        help="Authenticate with Spotify.",
    )

    sub.add_parser(
        "status",
        help="Show account and library sizes.",
    )

    sync_parser = sub.add_parser(
        "sync",
        help="Synchronise Spotify liked songs to Deezer.",
    )

    sync_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Calculate changes without modifying Deezer.",
    )

    sync_parser.add_argument(
        "--refresh",
        action="store_true",
        help="Force download of both music libraries.",
    )

    args = parser.parse_args()

    try:

        if args.command == "spotify-login":

            spotify_client().login()

        elif args.command == "status":

            status()

        elif args.command == "sync":

            sync(
                dry_run=args.dry_run,
                refresh=args.refresh,
            )

        return 0

    except KeyboardInterrupt:

        print("\nCancelled.")
        return 130

    except Exception as exc:

        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1



if __name__ == "__main__":
    import traceback

    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        input("Press Enter to exit...")