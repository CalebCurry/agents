from pathlib import Path
import subprocess

RECIPES = Path("recipes")


def list_recipes():
    return "\n".join(str(path) for path in RECIPES.glob("*.md"))


def search_recipes(query):
    result = subprocess.run(
        ["grep", "-rilE", "-e", query, RECIPES],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout or "No recipes found"
