"""Exercise the saved model through the same loader used by FastAPI."""

import os
from rate_agent import hint, load_router

os.environ["DOCMIND_ROUTER_DIR"] = "router"
load_router("router")
suggestions = [
    hint(q)
    for q in (
        "Cheapest cement per bag",
        "Multiply 17 by 5",
        "Explain the uploaded quotation",
    )
]
print(suggestions)
if not any(suggestions):
    raise RuntimeError("No confident tool hints from the saved checkpoint")
