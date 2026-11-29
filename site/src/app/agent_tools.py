"""The tools EkoAgent may call. All of them are read-only.

Safety rules built into the code (not left to the AI's good behaviour):
- The signed-in user comes from the server session. The model cannot choose or change it,
  and a `uid` or `email` argument is simply ignored.
- Order tools only ever return the signed-in user's own orders.
- Arguments are checked strictly; anything odd gives a harmless error, never an exception.
- Results contain no emails, user ids or other personal data.
"""
import re

from src.app import knowledge, orders
from src.app.catalog import search_products as catalog_search

DECLARATIONS = [
    {"name": "search_faq",
     "description": "Search the shop FAQ for policies, how-to answers and general help.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "The customer's question"}}, "required": ["query"]}},
    {"name": "search_products",
     "description": "Find phones in the catalog. Use for recommendations, prices and stock.",
     "parameters": {"type": "object", "properties": {
         "query": {"type": "string", "description": "Words such as camera, 5G, compact, gaming"},
         "brand": {"type": "string"},
         "max_price_pln": {"type": "integer", "description": "Maximum price in PLN"}}}},
    {"name": "list_my_orders",
     "description": "List the signed-in customer's own recent orders. Takes no arguments.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "get_order",
     "description": "Get status and items of one of the signed-in customer's own orders.",
     "parameters": {"type": "object", "properties": {"order_id": {"type": "string", "description": "16-character order id"}}, "required": ["order_id"]}},
]


def _text(value, limit=100) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _zl(cents: int) -> str:
    return f"{cents / 100:,.2f}".replace(",", " ").replace(".", ",") + " zł"


def search_faq(args: dict, user) -> dict:
    hits = knowledge.search(_text(args.get("query"), 200), limit=3)
    return {"answers": [{"question": f.question, "answer": f.answer} for f, _ in hits]} if hits else {"answers": []}


def search_products(args: dict, user) -> dict:
    max_price = args.get("max_price_pln")
    max_cents = max_price * 100 if type(max_price) is int and 0 < max_price < 1_000_000 else None
    results = []
    for product in catalog_search(_text(args.get("query")), _text(args.get("brand")) or None):
        available = [v for v in product.variants if v.stock > 0]
        if not available:
            continue
        cheapest = min(v.pricePLN for v in available)
        if max_cents is not None and cheapest > max_cents:
            continue
        results.append({"name": product.name, "brand": product.brand, "from_price": _zl(cheapest),
                        "in_stock": True, "specs": product.specs, "page": f"/product/{product.id}"})
    results.sort(key=lambda item: item["name"])
    return {"products": results[:5], "total_matches": len(results)}


def list_my_orders(args: dict, user) -> dict:
    if user is None:
        return {"error": "The customer is not signed in."}
    mine = sorted(orders.repo().for_user(user.uid), key=lambda o: o["createdAt"], reverse=True)[:10]
    return {"orders": [{"order_id": o["id"], "date": o["createdAt"][:10], "status": o["status"],
                        "total": _zl(o["totalPLN"]), "items": sum(line["qty"] for line in o["items"])} for o in mine]}


def get_order(args: dict, user) -> dict:
    if user is None:
        return {"error": "The customer is not signed in."}
    order_id = args.get("order_id")
    order = orders.repo().get(order_id) if isinstance(order_id, str) and re.fullmatch(orders.ORDER_ID_PATTERN, order_id) else None
    if order is None or order["uid"] != user.uid:  # someone else's order looks like a missing one
        return {"error": "Order not found."}
    return {"order_id": order["id"], "status": order["status"], "date": order["createdAt"][:10],
            "total": _zl(order["totalPLN"]),
            "items": [{"name": line["name"], "qty": line["qty"], "price_each": _zl(line["unitPricePLN"])} for line in order["items"]]}


TOOLS = {"search_faq": search_faq, "search_products": search_products,
         "list_my_orders": list_my_orders, "get_order": get_order}


def run(name: str, args, user) -> dict:
    handler = TOOLS.get(name)
    if handler is None:
        return {"error": "Unknown tool."}
    try:
        return handler(args if isinstance(args, dict) else {}, user)
    except Exception:  # a tool bug must never crash the chat or leak details
        return {"error": "The tool failed. Try another way."}
