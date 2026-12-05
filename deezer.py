from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass
from typing import Any

from deezer_python_gql import DeezerGQLClient


@dataclass(frozen=True)
class Track:
    id: str
    title: str
    artists: tuple[str, ...]
    album: str = ""
    isrc: str | None = None

    @property
    def artist(self) -> str:
        return ", ".join(self.artists)


def dump_model(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {k: dump_model(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [dump_model(v) for v in value]
    if hasattr(value, "model_dump"):
        return dump_model(value.model_dump())
    if hasattr(value, "dict"):
        return dump_model(value.dict())
    return {
        k: dump_model(v)
        for k, v in vars(value).items()
        if not k.startswith("_")
    }


def pick(d: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in d and d[name] is not None:
            return d[name]
    return None


def normalise_track(obj: Any) -> Track:
    d = dump_model(obj)

    if not isinstance(d, dict):
        raise ValueError(f"Invalid Deezer track data: {d!r}")

    track = d.get("track")

    if not isinstance(track, dict):
        track = d

    if not isinstance(track, dict):
        raise ValueError(f"Invalid Deezer track structure: {track!r}")

    # Deezer uses contributors.edges for its artists
    artists = (
        track.get("contributors")
        or track.get("artists")
        or track.get("artist")
        or []
    )

    if isinstance(artists, dict):
        artists = artists.get("edges") or artists.get("items") or [artists]

    artist_names = []

    for artist in artists or []:
        if not isinstance(artist, dict):
            if isinstance(artist, str):
                artist_names.append(artist)
            continue

        node = artist.get("node") or artist

        if not isinstance(node, dict):
            continue

        name = pick(node, "name", "display_name")

        if name:
            artist_names.append(str(name))

    album = track.get("album") or {}

    if isinstance(album, dict):
        album_name = pick(
            album, "title", "name", "display_title"
        ) or ""
    else:
        album_name = str(album)

    track_id = pick(track, "id", "track_id", "trackId")
    title = pick(track, "title", "name") or ""
    isrc = pick(track, "isrc", "ISRC")

    if track_id is None:
        raise ValueError(
            f"Could not find track ID in Deezer response: {track}"
        )

    return Track(
        id=str(track_id),
        title=str(title),
        artists=tuple(artist_names),
        album=str(album_name),
        isrc=str(isrc) if isrc else None,
    )

    d = dump_model(obj)

    track = d.get("track") if isinstance(d, dict) and isinstance(d.get("track"), dict) else d

    # Deezer uses contributors.edges for its artists
    artists = (
        track.get("contributors")
        or track.get("artists")
        or track.get("artist")
        or []
    )

    if isinstance(artists, dict):
        artists = artists.get("edges", artists.get("items", [artists]))

    artist_names = []

    for artist in artists or []:
        if isinstance(artist, dict):
            node = artist.get("node", artist)
            name = pick(node, "name", "display_name")
            if name:
                artist_names.append(str(name))
        elif isinstance(artist, str):
            artist_names.append(artist)

    album = track.get("album") or {}

    if isinstance(album, dict):
        album_name = pick(album, "title", "name", "display_title") or ""
    else:
        album_name = str(album)

    track_id = pick(track, "id", "track_id", "trackId")
    title = pick(track, "title", "name") or ""
    isrc = pick(track, "isrc", "ISRC")

    if track_id is None:
        raise ValueError(f"Could not find track ID in Deezer response: {track}")

    return Track(
        id=str(track_id),
        title=str(title),
        artists=tuple(artist_names),
        album=str(album_name),
        isrc=str(isrc) if isrc else None,
    )

class DeezerClient:
    def __init__(self, arl: str) -> None:
        self.arl = arl.strip()
        if not self.arl:
            raise ValueError("DEEZER_ARL is empty.")

    def _run(self, coro):
        return asyncio.run(coro)

    def get_me(self) -> dict[str, Any]:
        async def fetch():
            async with DeezerGQLClient(arl=self.arl) as client:
                result = await client.get_me()
                return dump_model(result)

        return self._run(fetch())


    def get_favourite_tracks(self) -> list[Track]:
        async def fetch() -> list[Track]:
            result = []
            after = None

            async with DeezerGQLClient(arl=self.arl) as client:
                while True:
                    page = await client.get_favorite_tracks(
                        first=100,
                        after=after,
                    )

                    raw = dump_model(page)

                    # Actual Deezer response structure
                    favourites = raw.get("user_favorites") or {}
                    tracks = favourites.get("tracks") or {}
                    edges = tracks.get("edges", [])

                    for edge in edges:
                        node = edge.get("node", edge)
                        result.append(normalise_track(node))

                    page_info = (
                        tracks.get("page_info")
                        or tracks.get("pageInfo")
                        or {}
                    )

                    if not page_info.get(
                        "has_next_page",
                        page_info.get("hasNextPage", False),
                    ):
                        break

                    after = page_info.get(
                        "end_cursor",
                        page_info.get("endCursor"),
                    )

                    if not after:
                        break

            return result

        return self._run(fetch())

    def search_tracks(self, query: str) -> list[Track]:
        async def search() -> list[Track]:
            async with DeezerGQLClient(arl=self.arl) as client:
                page = await client.search(query=query)
                raw = dump_model(page)

                if not isinstance(raw, dict):
                    print(
                        f"WARNING: Unexpected Deezer search response "
                        f"for '{query}': {raw!r}"
                    )
                    return []

                # Deezer search results are nested under "results".
                search_data = raw.get("results") or raw

                if not isinstance(search_data, dict):
                    print(
                        f"WARNING: Invalid Deezer search data "
                        f"for '{query}': {search_data!r}"
                    )
                    return []

                tracks = search_data.get("tracks") or {}

                edges = (
                    tracks.get("edges", [])
                    if isinstance(tracks, dict)
                    else []
                )

                result: list[Track] = []

                for edge in edges:
                    node = (
                        edge.get("node", edge)
                        if isinstance(edge, dict)
                        else edge
                    )

                    try:
                        result.append(normalise_track(node))
                    except ValueError:
                        continue

                # Temporary diagnostic output.
                if "not my problem" in query.lower():
                    print("\n=== DEEZER SEARCH DEBUG ===")
                    print(f"Query: {query}")
                    print(f"Results returned: {len(result)}")

                    for track in result:
                        print(
                            f"  {track.title} - {track.artist} "
                            f"(ID: {track.id})"
                        )

                    print("===========================\n")

                return result

        return self._run(search())

    def add_favourite(self, track_id: str) -> None:
        async def add() -> None:
            async with DeezerGQLClient(arl=self.arl) as client:
                await client.add_track_to_favorite(
                    track_id=track_id
                )

        self._run(add())
