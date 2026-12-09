from pathlib import Path


def read_file(path):
    file = Path(path)
    if not file.exists():
        return f"{path} does not exist yet"
    return file.read_text()


def write_file(path, content):
    file = Path(path)
    file.write_text(content)
    return f"wrote {len(content)} characters to {path}"
