import asyncio
import json
import os
import subprocess
from difflib import unified_diff
from io import StringIO
from pathlib import Path

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from openai import pydantic_function_tool
from pydantic import BaseModel


class RunCommand(BaseModel):
    """Run a shell command. Start servers in the background: (cd dir && command) > log 2>&1 &"""

    command: str


class ReadFile(BaseModel):
    """Read any file"""

    path: str


class WriteFile(BaseModel):
    """Writes (replaces) a text file"""

    path: str
    content: str


class EditFile(BaseModel):
    """Replace old_text with new_text in a UTF-8 file only if old_text matches exactly once."""

    path: str
    old_text: str
    new_text: str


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


def edit_file(path, old_text, new_text):
    if not old_text:
        return "old_text must not be empty"

    file = Path(path)
    try:
        # newline translation would change literal matches and unrelated content
        content = file.read_text(encoding="utf-8", newline="")
        match = content.find(old_text)
        if match == -1:
            return f"old_text was not found in {path}"
        if content.find(old_text, match + 1) != -1:
            return f"old_text matches more than once in {path}; include more context"
        if old_text == new_text:
            return f"no changes needed in {path}"
        updated = content.replace(old_text, new_text, 1)
        # encode before opening the file so invalid text cannot truncate it
        file.write_bytes(updated.encode("utf-8"))
    except FileNotFoundError:
        return f"{path} does not exist"
    except (OSError, UnicodeError) as error:
        return f"could not edit {path}: {error}"

    lines = unified_diff(
        StringIO(content, newline="\n").readlines(),
        StringIO(updated, newline="\n").readlines(),
        fromfile=str(file),
        tofile=str(file),
    )
    diff = "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for line in lines
    )
    print(diff, end="")
    return f"edited {path}\n{diff}"


# for the agent loop
TOOLS = {
    "run_command": (RunCommand, run_command),
    "read_file": (ReadFile, read_file),
    "write_file": (WriteFile, write_file),
    "edit_file": (EditFile, edit_file),
}

MCP_CONFIG = Path(".mcp.json")
MCP_SERVERS = (
    json.loads(MCP_CONFIG.read_text())["mcpServers"] if MCP_CONFIG.exists() else {}
)

MCP_TOOLS = {}


def connect(server):
    headers = {}
    for name, value in server["headers"].items():
        headers[name] = os.path.expandvars(value)

    http = httpx2.AsyncClient(headers=headers)
    return Client(streamable_http_client(server["url"], http_client=http))


async def list_mcp_tools(server):
    async with connect(server) as client:
        return (await client.list_tools()).tools


async def call_mcp_tool(server, name, args):
    async with connect(server) as client:
        return await client.call_tool(name, args)


# reading the tools initially
def schemas():
    tools = [
        pydantic_function_tool(model, name=name) for name, (model, _) in TOOLS.items()
    ]

    for server in MCP_SERVERS.values():
        for tool in asyncio.run(list_mcp_tools(server)):
            MCP_TOOLS[tool.name] = server
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description or "",
                        "parameters": tool.input_schema,
                    },
                }
            )
    return tools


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
    print("tool call:", name)
    if name not in NO_APPROVAL_NEEDED:
        answer = approve(name, arguments)
        if answer.lower() not in ("y", "yes"):
            if answer.lower() in ("", "n", "no"):
                return "The user denied this tool call. Ask them what to do instead."
            return f"The user denied this tool and said {answer}"

    if name in MCP_TOOLS:
        result = asyncio.run(
            call_mcp_tool(MCP_TOOLS[name], name, json.loads(arguments))
        )

        texts = [c.text for c in result.content if c.type == "text"]
        return "\n".join(texts)

    _, function = TOOLS[name]
    return function(**json.loads(arguments))
