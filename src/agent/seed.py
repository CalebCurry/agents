from pathlib import Path

import psycopg

from agent import recipes

DB_SQL = Path(__file__).parent / "db.sql"


def main() -> None:
    # create the table and indexes, and insert the example recipes
    # (safe to run again: nothing is created or inserted twice)
    with psycopg.connect(recipes.DATABASE_URL) as conn:
        conn.execute(DB_SQL.read_text())  # type: ignore[arg-type]
        row = conn.execute("SELECT count(*) FROM recipes").fetchone()
    print(f"database ready: {row[0] if row else 0} recipes")

    # embed any recipe that doesn't have a vector yet
    recipes.embed_recipes()
    print("embeddings ready")
