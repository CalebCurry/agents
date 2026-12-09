import json
import subprocess
from pathlib import Path

from openai import pydantic_function_tool
from pydantic import BaseModel


class RunCommand(BaseModel):
    """Run an arbitrary shell command.
    Start the web server in the background exactly like this,
    then check it responds:
    (cd web && python3 -m http.server 8000) > server.log 2>&1 &
    This was an example, but refer to the project settings file for specific commands"""

    command: str


class ReadFile(BaseModel):
    """Read any file"""

    path: str


class WriteFile(BaseModel):
    """Writes (replaces) a text file"""

    path: str
    content: str


def run_command(command):
    result = subprocess.run(
        command, shell=True, capture_output=True, text=True, timeout=120, check=False
    )
    return f"exit code - {result.returncode}: {result.stdout}{result.stderr}"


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
TOOLS = {
    "run_command": (RunCommand, run_command),
    "read_file": (ReadFile, read_file),
    "write_file": (WriteFile, write_file),
}


# reading the tools initially
def schemas():
    return [
        pydantic_function_tool(model, name=name) for name, (model, _) in TOOLS.items()
    ]


# permissions
NO_APPROVAL_NEEDED = {"read_file"}


# def approve(name, arguments):
#     answer = input(f"\nApproval needed: [{name}] {arguments}. Approve? (y/n): ")
#     return answer.strip().lower() == "y"


def approve(name, arguments):
    for key, value in json.loads(arguments).items():
        value = str(value)
        if len(value) > 500:
            value = value[:500] + f"\n... ({len(value) - 500} more characters)"
        print(f"  {key}: " + value.replace("\n", "\n    "))
    return input("  Allow? [y/N] or tell me what to do instead: ").strip()


# invoking tools
def run_tool(name, arguments):
    if name not in NO_APPROVAL_NEEDED:
        answer = approve(name, arguments)
        if answer.lower() not in ("y", "yes"):
            if answer.lower() in ("", "n", "no"):
                return "The user denied this tool call. Ask them what to do instead."
            return f"The user denied this tool and said {answer}"
    _, function = TOOLS[name]
    print(name)
    return function(**json.loads(arguments))
