"""配图通过后的发布节点。失败也结束这条工作流，结果留在状态里供重试。"""
from typing import Any, Dict

from langchain_core.runnables import RunnableConfig

from app.graph.metrics import MetricsContext, merge_metrics
from app.graph.state import AgentState
from app.services.thread_records import user_id_from_thread


async def publish_node(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    """先记下发布中，真正打开发布页的工作由后台任务完成。"""
    configurable = config.get("configurable") or {}
    thread_id = str(configurable.get("thread_id") or "")
    user_id = str(state.get("owner_id") or configurable.get("user_id") or user_id_from_thread(thread_id) or "")
    existing = state.get("node_metrics") or []
    with MetricsContext("publish") as tracker:
        result = {
            "owner_id": user_id,
            "publish_status": "publishing",
            "publish_channel": "",
            "publish_error": "",
            "publish_result": {},
            "status": "publishing",
        }
    result["node_metrics"] = merge_metrics(existing, tracker.to_dict())
    return result
