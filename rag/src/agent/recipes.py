import os

import psycopg

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

EMBED_BASE_URL = os.environ["EMBED_BASE_URL"]
EMBED_MODEL = os.environ["EMBED_MODEL"]
EMBED_API_KEY = os.environ["EMBED_API_KEY"]
DATABASE_URL = os.environ["DATABASE_URL"]


embed_client = OpenAI(base_url=EMBED_BASE_URL, api_key=EMBED_API_KEY)


def embed(text):
    response = embed_client.embeddings.create(model=EMBED_MODEL, input=text)
    return response.data[0].embedding


def embed_recipes():
    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(
            "SELECT id, name, body FROM recipes WHERE embedding IS NULL"
        ).fetchall()

        for id, name, body in rows:
            print(f"embedding {name}")
            conn.execute(
                "UPDATE recipes SET embedding = %s::vector WHERE id = %s",
                (str(embed(body)), id),
            )


def search_recipes(query):
    vector = str(embed(query))
    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(
            """
            SELECT name, body, 1 - (embedding <=> %s::vector) AS similarity FROM recipes 
            ORDER BY embedding <=> %s::vector ASC
            LIMIT 3
            """,
            (vector, vector),
        ).fetchall()
        return (
            "\n\n".join(
                f"[{name}] similarity {similarity:.2f}:\n {body}"
                for name, body, similarity in rows
            )
            or "No recipes found"
        )


def update_recipe(id, body):
    vector = str(embed(body))
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            "UPDATE recipes SET body = %s, embedding = %s WHERE id = %s",
            (body, vector, id),
        )


# print("search:", search_recipes("something quick with poultry"))

# def search_recipes(query):
#     with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
#         rows = conn.execute(
#             """
#             SELECT name, body FROM recipes
#             WHERE search @@ websearch_to_tsquery('english', %s)
#             ORDER BY ts_rank(search, websearch_to_tsquery('english', %s)) DESC
#             LIMIT 10
#             """,
#             (query, query),
#         ).fetchall()
#         return (
#             "\n\n".join(f"[{name}]\n{body}" for name, body in rows)
#             or "No recipes found"
#         )


# import subprocess
# from pathlib import Path

# RECIPES = Path("recipes")


# def list_recipes():
#     return "\n".join(str(path) for path in RECIPES.glob("*.md"))


# def search_recipes(query):
#     result = subprocess.run(
#         ["grep", "-rilE", "-e", query, RECIPES],
#         capture_output=True,
#         text=True,
#         check=False,
#     )
#     return result.stdout or "No recipes found"
