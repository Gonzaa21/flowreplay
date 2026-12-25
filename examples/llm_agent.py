"""The shop agent from agent.py, driven by a real model.

Usage: python examples/llm_agent.py record|replay [--reworded|--changed]

Works with any OpenAI-compatible server. Defaults to a local Ollama; override
with LLM_BASE_URL, LLM_MODEL and LLM_API_KEY.
"""

import json
import os
import sys

from openai import OpenAI

from agent import check_stock, create_order, search_products
from flowreplay import record_session, replay_session

SYSTEM = (
    "You are a shop assistant. Call one tool at a time, in this order: "
    "1) search_products with query 'black t-shirt' for black shirts, "
    "2) check_stock for the product found, "
    "3) create_order with order_id 'A-1' and amount = price * quantity. "
    "Then confirm in one sentence."
)
PROMPTS = {
    "default": "I want two black t-shirts. It's a gift.",
    "--reworded": "Hi! Could you get me a couple of black tees? They're a present.",
    "--changed": "I want three black t-shirts. It's a gift.",
}
FUNCTIONS = {f.__name__: f for f in (search_products, check_stock, create_order)}


def schema(name: str, **params: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "parameters": {
                "type": "object",
                "properties": {key: {"type": kind} for key, kind in params.items()},
                "required": [key for key in params if key != "note"],
            },
        },
    }


TOOLS = [
    schema("search_products", query="string"),
    schema("check_stock", product_id="string"),
    schema(
        "create_order",
        order_id="string",
        product_id="string",
        quantity="integer",
        amount="integer",
        note="string",
    ),
]


def run_agent(prompt: str) -> None:
    client = OpenAI(
        base_url=os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1"),
        api_key=os.environ.get("LLM_API_KEY", "ollama"),
    )
    model = os.environ.get("LLM_MODEL", "qwen3:8b")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]

    for _ in range(8):  # stop a model that loops
        reply = client.chat.completions.create(
            model=model, messages=messages, tools=TOOLS, temperature=0
        ).choices[0].message
        if not reply.tool_calls:
            print(f"  model: {reply.content}")
            return
        messages.append(
            {
                "role": "assistant",
                "content": reply.content or "",
                "tool_calls": [call.model_dump() for call in reply.tool_calls],
            }
        )
        for call in reply.tool_calls:
            args = json.loads(call.function.arguments)
            print(f"  tool: {call.function.name} {args}")
            result = FUNCTIONS[call.function.name](**args)
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)}
            )


def main() -> int:
    session_for = record_session if sys.argv[1] == "record" else replay_session
    prompt = PROMPTS[sys.argv[2] if len(sys.argv) > 2 else "default"]
    try:
        with session_for("checkout-llm") as session:
            run_agent(prompt)
            session.assert_calls(
                [
                    ("search_products", {"query": "black t-shirt"}),
                    ("check_stock", {"product_id": "tee-black"}),
                    ("create_order", {"quantity": 2}),
                ]
            )
            assert session.state["orders"][0]["amount"] == 20
    except (AssertionError, LookupError) as failure:
        print(f"FAIL\n{failure}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())