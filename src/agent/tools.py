import json
from pathlib import Path

from openai import pydantic_function_tool
from pydantic import BaseModel


class ReadFile(BaseModel):
    """Read any file"""

    path: str


class WriteFile(BaseModel):
    """Writes (replaces) a text file"""

    path: str
    content: str


def write_file(path, content):
    file = Path(path)
    file.write_text(content)
    return f"wrote {len(content)} characters to {path}"


def read_file(path):
    file = Path(path)
    if not file.exists():
        return f"{path} does not exist"
    return file.read_text()


# for the agent loop
TOOLS = {"read_file": (ReadFile, read_file), "write_file": (WriteFile, write_file)}


# reading the tools initially
def schemas():
    return [
        pydantic_function_tool(model, name=name) for name, (model, _) in TOOLS.items()
    ]


# invoking tools
def run_tool(name, arguments):
    _, function = TOOLS[name]
    return function(**json.loads(arguments))
