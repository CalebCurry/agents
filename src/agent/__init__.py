import json
import os

from dotenv import load_dotenv
from openai import OpenAI, pydantic_function_tool
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam
from pydantic import BaseModel

from agent import shopping

load_dotenv()

# retrieve the env vars
BASE_URL = os.environ["BASE_URL"]
MODEL = os.environ["MODEL"]
API_KEY = os.environ["API_KEY"]

client = OpenAI(base_url=BASE_URL, api_key=API_KEY)


class AddItems(BaseModel):
    """Adds items to the shopping list"""

    items: list[str]


class GetItems(BaseModel):
    """Get items from the shopping list"""


tools: list[ChatCompletionToolParam] = [
    pydantic_function_tool(AddItems, name=shopping.add_items.__name__),
    pydantic_function_tool(GetItems, name=shopping.get_items.__name__),
]


def main() -> None:
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": "You are an assistant helping me with my shopping list",
        }
    ]

    while True:
        user_input = input("You: ")
        if user_input == "exit":
            break

        messages.append({"role": "user", "content": user_input})

        response = client.chat.completions.create(
            tools=tools,
            model=MODEL,
            messages=messages,
        )

        message = response.choices[0].message

        messages.append(message)  # type: ignore

        # check if tool call
        if message.tool_calls:
            for tool_call in message.tool_calls:
                if tool_call.type != "function":
                    continue
                name = tool_call.function.name
                args = json.loads(tool_call.function.arguments)

                if name == shopping.add_items.__name__:
                    result = shopping.add_items(args["items"])
                elif name == shopping.get_items.__name__:
                    result = shopping.get_items()
                else:
                    result = f"unknown tool {name}"

                # our debugging
                print("name", name, "result:", result)

                # add tool result to the list
                messages.append(
                    {"role": "tool", "tool_call_id": tool_call.id, "content": result}
                )

            response = client.chat.completions.create(
                tools=tools,
                model=MODEL,
                messages=messages,
            )

            message = response.choices[0].message
            messages.append(message)  # type: ignore

        print(message.content)
