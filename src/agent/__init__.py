import os

import httpx
from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    # retrieve the env vars
    BASE_URL = os.environ.get("BASE_URL")
    MODEL = os.environ.get("MODEL")
    API_KEY = os.environ.get("API_KEY")

    response = httpx.post(
        f"{BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}"},
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": "Why cant you add it?"}],
        },
        timeout=60,
    )

    print(response.json()["choices"][0]["message"]["content"])
