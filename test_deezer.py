import asyncio
import json
import os

from dotenv import load_dotenv
from deezer_python_gql import DeezerGQLClient

load_dotenv()

arl = os.getenv("DEEZER_ARL")

if not arl:
    raise RuntimeError("DEEZER_ARL was not found in .env")


def show_model(label, value):
    print(f"\n--- {label} ---")
    print("Type:", type(value))

    if hasattr(value, "model_dump"):
        data = value.model_dump(mode="json")
    else:
        data = str(value)

    print(json.dumps(data, indent=2, default=str)[:10000])


async def main():
    async with DeezerGQLClient(arl=arl) as client:
        me = await client.get_me()
        show_model("GET ME", me)

        favourites = await client.get_favorite_tracks(first=3)
        show_model("FAVOURITES (first 3)", favourites)


asyncio.run(main())