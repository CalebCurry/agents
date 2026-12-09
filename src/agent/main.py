import os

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


def main() -> None:
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": "You are an assistant helping me with my shopping list. We will write it on disk. shopping.md. Always review the list first and append unless told otherwise.",
        }
    ]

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
            messages.append(message)  # type: ignore
            print()

            # no tool calls means this is the answer
            if not message.tool_calls:
                break

            for tool_call in message.tool_calls:
                if tool_call.type != "function":
                    continue
                name = tool_call.function.name

                print("tool call:", name, tool_call.function.arguments)

                result = run_tool(name, arguments=tool_call.function.arguments)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result,
                    }
                )
