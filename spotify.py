
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from spotapi import Private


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


class SpotifyClient:
    def __init__(
        self,
        client_id: str | None = None,
        redirect_uri: str | None = None,
    ) -> None:
        # Retain old constructor arguments for compatibility.
        cookie_file = Path(__file__).with_name("spotify_cookie.txt")

        if not cookie_file.exists():
            raise FileNotFoundError(
                f"Spotify cookie file not found: {cookie_file}"
            )

        self.cookie = cookie_file.read_text(encoding="utf-8").strip()

        if not self.cookie:
            raise ValueError("Spotify cookie file is empty")

        if not self.cookie.startswith("sp_dc="):
            self.cookie = "sp_dc=" + self.cookie

    @staticmethod
    def _run(coro):
        return asyncio.run(coro)

    def login(self) -> None:
        async def authenticate() -> None:
            async with Private.from_cookies(self.cookie) as account:
                profile = await account.get_profile()
                print(
                    f"Spotify authentication successful: "
                    f"{profile.username}"
                )

        self._run(authenticate())

    def get_me(self) -> dict[str, Any]:
        async def fetch() -> dict[str, Any]:
            async with Private.from_cookies(self.cookie) as account:
                profile = await account.get_profile()

                return {
                    "id": profile.username,
                    "display_name": profile.username,
                }

        return self._run(fetch())

    def get_liked_tracks(self) -> list[Track]:
        async def fetch() -> list[Track]:
            async with Private.from_cookies(self.cookie) as account:
                result: list[Track] = []
                seen: set[str] = set()

                async for page in account.liked_tracks.pages(limit=100):
                    for saved in page:
                        t = saved.track

                        # Spotify can retain unavailable tracks
                        # without metadata.
                        if t is None or not t.id or t.id in seen:
                            continue

                        seen.add(t.id)

                        artists = ()

                        if t.artists:
                            artists = tuple(
                                artist.profile.name
                                for artist in t.artists.items
                                if artist.profile and artist.profile.name
                            )

                        album = ""

                        if t.album_of_track:
                            album = t.album_of_track.name

                        result.append(
                            Track(
                                id=t.id,
                                title=t.name,
                                artists=artists,
                                album=album,
                            )
                        )

                return result

        return self._run(fetch())
