"""在写作前取出一份产品介绍。"""
import os
from typing import Any

from app.graph.knowledge import merge_warning_lists, resolve_product_context
from app.graph.metrics import MetricsContext, merge_metrics
from app.graph.state import AgentState


async def retrieve_product_node(state: AgentState, *, store=None) -> dict[str, Any]:
    if state.get("product_context"):
        return {}

    with MetricsContext("retrieve_product") as tracker:
        from app.graph.shop_knowledge import platform_introduction

        shared = await platform_introduction(state.get("product_id") or "")
        if shared is not None and os.getenv("SHOP_READ_MODE") == "shared":
            hits, warnings = shared, ([] if shared else ["没有命中产品介绍"])
        else:
            hits, warnings = await resolve_product_context(
                store,
                source_id=state.get("source_id") or "",
                product_id=state.get("product_id") or "",
                product_name=state.get("product_name") or state.get("topic_direction") or "",
            )
            if shared is not None:
                shared_text = "\n".join(item.get("text") or "" for item in shared)
                local_text = "\n".join(item.get("text") or "" for item in hits)
                if shared_text != local_text:
                    warnings = merge_warning_lists(warnings, ["共享产品介绍和原来的介绍不一致，这一轮仍用原来的介绍"])
        result = {
            "product_context": hits,
            "warnings": merge_warning_lists(state.get("warnings"), warnings),
            "status": state.get("status") or "product_loaded",
            "error": "",
        }
    result["node_metrics"] = merge_metrics(state.get("node_metrics") or [], tracker.to_dict())
    return result
