import json
import os

from dotenv import load_dotenv
from openai import OpenAI, pydantic_responses_function_tool
from openai.types.responses import FunctionToolParam, ResponseInputParam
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
    """vector search"""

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


tools: list[FunctionToolParam] = [
    pydantic_responses_function_tool(ReadFile, name=shopping.read_file.__name__),
    pydantic_responses_function_tool(WriteFile, name=shopping.write_file.__name__),
    # pydantic_responses_function_tool(ListRecipes, name=recipes.list_recipes.__name__),
    pydantic_responses_function_tool(
        SearchRecipes, name=recipes.search_recipes.__name__
    ),
]

INSTRUCTIONS = "You are an assistant helping me with my shopping list. We will write it on disk. shopping.md. Always review the list first and append unless told otherwise. Find recipes using your tools. Only choose recipes you found"


def main() -> None:
    recipes.embed_recipes()

    # with Responses, the system prompt goes in `instructions`,
    # and the conversation is a list of input items
    items: ResponseInputParam = []

    while True:
        user_input = input("You: ")
        if user_input == "exit":
            break

        items.append({"role": "user", "content": user_input})

        while True:  # growing context
            with client.responses.stream(
                tools=tools,
                model=MODEL,
                instructions=INSTRUCTIONS,
                input=items,
            ) as stream:
                for event in stream:
                    if event.type == "response.output_text.delta":
                        print(event.delta, end="", flush=True)
                    elif event.type == "response.function_call_arguments.delta":
                        # print(event.delta, end="", flush=True)
                        pass

            response = stream.get_final_response()

            # the output is a list of items (text messages, function calls),
            # and they all go back into the conversation
            items += response.output  # type: ignore

            print()
            # print(response.usage)

            # check if tool call
            tool_calls = [item for item in response.output if item.type == "function_call"]
            if not tool_calls:
                break

            for tool_call in tool_calls:
                name = tool_call.name
                args = json.loads(tool_call.arguments)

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
                items.append(
                    {
                        "type": "function_call_output",
                        "call_id": tool_call.call_id,
                        "output": result,
                    }
                )
