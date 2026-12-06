"""整理配图：缺的氛围图应同时生成，而不是一张等一张。"""
import asyncio

from app.graph.nodes.visualizer import compose_images_node
from app.services.llm_service import LLMUsageInfo


def test_missing_atmosphere_images_are_generated_together(monkeypatch):
    started = []
    references = []

    class FakeLLM:
        async def draft_scene_lines(self, article, product_name, category, count, style=None):
            return [f"场景{index}" for index in range(count)], LLMUsageInfo(model="fake")

    class FakeImages:
        async def generate_single_image(self, prompt, optimize_for_xhs=True, reference_image=None, **kwargs):
            started.append(asyncio.get_running_loop().time())
            references.append(reference_image)
            await asyncio.sleep(0.2)
            return f"/static/{prompt}.jpg"

    monkeypatch.setattr("app.graph.nodes.visualizer.get_llm_service", lambda: FakeLLM())
    monkeypatch.setattr("app.graph.nodes.visualizer.get_image_service", lambda: FakeImages())

    result = asyncio.run(compose_images_node({
        "matched_assets": [{
            "asset_id": "fix-1",
            "url": "/static/images/fixtures/sku.jpg",
            "role": "product",
            "product_id": "SKU-1",
        }],
        "article_content": "周末把杯子放在窗边。",
        "product_name": "雾面陶瓷马克杯",
        "product_context": [],
        "warnings": [],
        "node_metrics": [],
    }))

    assert [slot["source"] for slot in result["post_images"]] == ["generated", "library", "generated"]
    assert len(started) == 2
    assert references == ["/static/images/fixtures/sku.jpg", "/static/images/fixtures/sku.jpg"]
    assert started[1] - started[0] < 0.1
    assert result["node_metrics"][0]["duration_ms"] < 350
