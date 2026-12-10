import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam

from agent.tools import run_tool, schemas

load_dotenv()

# retrieve the env vars
BASE_URL = os.environ["BASE_URL"]
MODEL = os.environ["MODEL"]
API_KEY = os.environ["API_KEY"]

client = OpenAI(base_url=BASE_URL, api_key=API_KEY)

tools = schemas()

BASE_PROMPT = """Give the response in plaintext. Results are shown in a terminal.
            ALL COMMANDS should be safe to run. If you are unsure, ask the user. Avoid things like deleting data, rm -rf,
            You are an assistant helping me anything. 
            Always review the files first and append unless told otherwise."""

SESSION = Path(".curry/session.json")


def save(messages):
    print("~~~Saving session~~~")
    SESSION.parent.mkdir(exist_ok=True)
    SESSION.write_text(json.dumps(messages))


def main() -> None:
    agents_md = Path("AGENTS.md").read_text() if Path("AGENTS.md").exists() else ""
    system: ChatCompletionMessageParam = {
        "role": "system",
        "content": BASE_PROMPT + "\n\n" + agents_md,
    }
    messages: list[ChatCompletionMessageParam] = [system]

    if "--resume" in sys.argv and SESSION.exists():
        messages = json.loads(SESSION.read_text())
        messages[0] = system
        print("resuming session...")

    while True:
        user_input = input("You: ")
        if user_input == "exit":
            break

        messages.append({"role": "user", "content": user_input})

        while True:  # agent loop: keep going until the model stops asking for tools
            with client.chat.completions.stream(
                tools=tools,
                model=MODEL,
                messages=messages,
                stream_options={"include_usage": True},
            ) as stream:
                for event in stream:
                    if event.type == "content.delta":
                        print(event.delta, end="", flush=True)

            message = stream.get_final_completion().choices[0].message
            messages.append(message.model_dump(exclude_none=True))  # type: ignore
            print()

            # no tool calls means this is the answer
            if not message.tool_calls:
                break

            for tool_call in message.tool_calls:
                if tool_call.type != "function":
                    continue
                name = tool_call.function.name

                result = run_tool(name, arguments=tool_call.function.arguments)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result,
                    }
                )
            save(messages)

        save(messages)
