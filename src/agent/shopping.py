from pathlib import Path

shopping_list = []


def add_items(items):
    shopping_list.extend(items)
    return f"added {items}. The list is now {shopping_list}"


def get_items():
    return f"The list is {shopping_list}"


def read_file(path):
    file = Path(path)
    if not file.exists():
        return f"{path} does not exist yet"
    return file.read_text()


def write_file(path, content):
    file = Path(path)
    file.write_text(content)
    return f"wrote {len(content)} characters to {path}"
