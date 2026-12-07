import json
import os

from dotenv import load_dotenv
from openai import OpenAI, pydantic_function_tool
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam
from pydantic import BaseModel

from agent import recipes, shopping

load_dotenv()

# retrieve the env vars
BASE_URL = os.environ["BASE_URL"]
MODEL = os.environ["MODEL"]
API_KEY = os.environ["API_KEY"]

client = OpenAI(base_url=BASE_URL, api_key=API_KEY)


# class AddItems(BaseModel):
#     """Adds items to the shopping list"""

#     items: list[str]


# class GetItems(BaseModel):
#     """Get items from the shopping list"""


class SearchRecipes(BaseModel):
    """search by keyword. words are ANDed. use or between words to match any.
    We are using websearch_to_tsquery"""

    query: str


class ListRecipes(BaseModel):
    """lists the file path to each recipe"""


class ReadFile(BaseModel):
    """Read a text file"""

    path: str


class WriteFile(BaseModel):
    """Writes (replaces) a text file"""

    path: str
    content: str


tools: list[ChatCompletionToolParam] = [
    pydantic_function_tool(ReadFile, name=shopping.read_file.__name__),
    pydantic_function_tool(WriteFile, name=shopping.write_file.__name__),
    # pydantic_function_tool(ListRecipes, name=recipes.list_recipes.__name__),
    pydantic_function_tool(SearchRecipes, name=recipes.search_recipes.__name__),
]


def main() -> None:
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": "You are an assistant helping me with my shopping list. We will write it on disk. shopping.md. Always review the list first and append unless told otherwise. Find recipes using your tools. Only choose recipes you found",
        }
    ]

    while True:
        user_input = input("You: ")
        if user_input == "exit":
            break

        messages.append({"role": "user", "content": user_input})

        while True:  # growing context
            with client.chat.completions.stream(
                tools=tools,
                model=MODEL,
                messages=messages,
                stream_options={"include_usage": True},
            ) as stream:
                for event in stream:
                    if event.type == "content.delta":
                        print(event.delta, end="", flush=True)
                    elif event.type == "tool_calls.function.arguments.delta":
                        # print(event.arguments_delta, end="", flush=True)
                        pass

            message = stream.get_final_completion().choices[0].message

            messages.append(message)  # type: ignore

            print()
            # print(stream.get_final_completion().usage)

            # check if tool call
            if not message.tool_calls:
                break

            for tool_call in message.tool_calls:
                if tool_call.type != "function":
                    continue
                name = tool_call.function.name
                args = json.loads(tool_call.function.arguments)

                # debug line
                print("tool call:", name, args)

                if name == shopping.read_file.__name__:
                    result = shopping.read_file(args["path"])
                elif name == shopping.write_file.__name__:
                    result = shopping.write_file(args["path"], args["content"])
                # elif name == recipes.list_recipes.__name__:
                #     result = recipes.list_recipes()
                elif name == recipes.search_recipes.__name__:
                    result = recipes.search_recipes(args["query"])
                else:
                    result = f"unknown tool {name}"

                # our debugging
                # print("name", name, "result:", result)

                # add tool result to the list
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result,
                    }
                )
