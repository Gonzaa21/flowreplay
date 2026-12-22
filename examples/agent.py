"""A tiny shop agent with three tools; `create_order` changes state.

The "model" is scripted so the demo runs without an API key. Replace `decide`
with a real LLM call to test an actual agent.

Usage: python examples/agent.py record|replay [--changed]
"""

import sys

from flowreplay import ReplayMismatch, record_session, record_tool, replay_session


@record_tool
def search_products(query: str) -> list[dict]:
    return [{"id": "tee-black", "name": "Black t-shirt", "price": 10}]


@record_tool
def check_stock(product_id: str) -> int:
    return 25


def add_order(state, args, result):
    state.setdefault("orders", []).append(args)


@record_tool(effect=add_order)
def create_order(order_id: str, product_id: str, quantity: int, amount: int, note: str = "") -> dict:
    print("  (real side effect: order created)")
    return {"order_id": order_id, "status": "created"}


def decide(changed: bool) -> None:
    """Stands in for the model's tool-use loop."""
    product = search_products("black t-shirt")[0]
    check_stock(product["id"])
    quantity = 3 if changed else 2
    note = "please ship fast" if changed else "gift"
    create_order("A-1", product["id"], quantity, quantity * product["price"], note)


def main() -> int:
    mode = sys.argv[1]
    session_for = record_session if mode == "record" else replay_session
    try:
        with session_for("checkout-flow") as session:
            decide("--changed" in sys.argv)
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
