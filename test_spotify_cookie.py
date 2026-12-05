import asyncio
from spotapi import Private

SPOTIFY_COOKIE = "sp_dc=AQCJgPDS839R2S_SP8QbqsP4MMOKS3hZOK8ZDLX8ar5dFgPDGsci6iAEHMkkMyaqOfEJ7wv_qJGx0TmLAGtWvWUzDGXx-dOgGtl4e5F6dmSrooNgEjkLeuR867_DRgsvhaBxmRAaTIwXIWTqR9MEj4eGhv06XJzYQD9olTo5edT09xnb9UoU3H1LnnFBNLi6d6kq1t3Mbo7N_dpFYuQ"

async def main():
    async with Private.from_cookies(SPOTIFY_COOKIE) as spotify:
        profile = await spotify.get_profile()
        print("Spotify authentication successful!")
        print("Profile retrieved successfully.")

asyncio.run(main())