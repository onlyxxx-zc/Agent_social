import asyncio

from langchain_core.messages import AIMessageChunk
from langgraph.checkpoint.memory import InMemorySaver

from app.graph.subgraphs.topic_selection import build_topic_selection_subgraph
from app.services.llm_service import LLMService


class _TextStream:
    async def astream(self, _messages, **_kwargs):
        assert _kwargs["extra_body"] == {"thinking": {"type": "disabled"}}
        yield AIMessageChunk(content="通勤怎么")
        yield AIMessageChunk(content="选杯子\n早上带什么")
        yield AIMessageChunk(content="杯\n通勤怎么选杯子\n不用挑很久\n桌面放什么")
        yield AIMessageChunk(
            content="杯\n早餐喝水搭什么杯子",
            usage_metadata={"input_tokens": 100, "output_tokens": 43, "total_tokens": 143},
        )


def test_topic_stream_emits_whole_titles_and_saves_same_choices(monkeypatch):
    service = LLMService(enable_pii_anonymize=False)
    service.model_fast = "deepseek-v4-1-flash-economy"
    service.thinking = "disabled"
    service._llm_fast = _TextStream()
    monkeypatch.setattr("app.graph.nodes.planner.get_llm_service", lambda: service)

    async def run():
        graph = build_topic_selection_subgraph().compile(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "test-topic-stream"}}
        events = [
            event async for event in graph.astream(
                {"topic_direction": "陶瓷马克杯"}, config, stream_mode="custom",
            )
        ]
        final = await graph.aget_state(config)
        titles = [event["title"] for event in events]
        assert titles == ["通勤怎么选杯子", "早上带什么杯", "不用挑很久", "桌面放什么杯", "早餐喝水搭什么杯子"]
        assert final.values["generated_topics"] == titles
        assert final.tasks[0].interrupts[0].value["options"] == titles
        assert final.values["node_metrics"][0]["output_tokens"] == 43

    asyncio.run(run())
