import os

import psycopg


def search_recipes(query):
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        rows = conn.execute(
            """
            SELECT name, body FROM recipes 
            WHERE search @@ websearch_to_tsquery('english', %s)
            ORDER BY ts_rank(search, websearch_to_tsquery('english', %s)) DESC
            LIMIT 10
            """,
            (query, query),
        ).fetchall()
        return (
            "\n\n".join(f"[{name}]\n{body}" for name, body in rows)
            or "No recipes found"
        )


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
