import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# retrieve the env vars
BASE_URL = os.environ["BASE_URL"]
MODEL = os.environ["MODEL"]
API_KEY = os.environ["API_KEY"]

client = OpenAI(base_url=BASE_URL, api_key=API_KEY)


def main() -> None:

    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Why cant you add it?"}],
    )

    print(response.choices[0].message.content)
