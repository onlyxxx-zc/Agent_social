"""配图审核可以反复打回同一张，直到通过。"""
import asyncio

from app.graph.nodes.visualizer import image_review_decision, regenerate_image_node


def test_revise_returns_to_regeneration_until_approve():
    slots = [
        {"role": "cover", "source": "generated", "url": "/cover.jpg", "prompt": "机场"},
        {"role": "product", "source": "library", "url": "/product.jpg"},
    ]
    for feedback in ("人离箱子远一点", "箱壳再亮一点"):
        destination, update = image_review_decision(
            {"action": "revise", "index": 0, "feedback": feedback},
            slots,
        )
        assert destination == "regenerate_image"
        assert update["image_feedback"] == feedback
        assert update["image_revise_index"] == 0
    destination, update = image_review_decision({"action": "approve"}, slots)
    assert destination == "publish"
    assert update["status"] == "publishing"


def test_library_photo_is_not_a_revise_target():
    slots = [{"role": "product", "source": "library", "url": "/product.jpg"}]
    destination, update = image_review_decision(
        {"action": "revise", "index": 0, "feedback": "换个角度"},
        slots,
    )
    assert destination == "regenerate_image"
    assert update["image_revise_index"] == -1


def test_regenerate_replaces_only_the_requested_image_and_keeps_the_product(monkeypatch):
    prompts = []

    class FakeImages:
        async def generate_single_image(self, prompt, optimize_for_xhs=True, reference_image=None, **kwargs):
            prompts.append((prompt, reference_image))
            return f"/new-{len(prompts)}.jpg"

    monkeypatch.setattr("app.graph.nodes.visualizer.get_image_service", lambda: FakeImages())
    state = {
        "post_images": [
            {"role": "cover", "source": "generated", "url": "/old-cover.jpg", "prompt": "机场拉杆箱"},
            {"role": "product", "source": "library", "url": "/product.jpg", "asset_id": "sku"},
            {"role": "scene", "source": "generated", "url": "/old-scene.jpg", "prompt": "电梯口"},
        ],
        "warnings": [],
        "node_metrics": [],
        "image_revise_index": 0,
        "image_feedback": "人离箱子远一点",
    }

    first = asyncio.run(regenerate_image_node(state))
    assert first["post_images"][0]["url"] == "/new-1.jpg"
    assert first["post_images"][1]["url"] == "/product.jpg"
    assert first["post_images"][2]["url"] == "/old-scene.jpg"
    assert prompts[0][0] == "机场拉杆箱。按这个修改再生成一版：人离箱子远一点"
    assert prompts[0][1] == "/product.jpg"
    assert first["status"] == "images_pending_review"

    state["post_images"] = first["post_images"]
    state["image_feedback"] = "箱壳再亮一点"
    second = asyncio.run(regenerate_image_node(state))
    assert second["post_images"][0]["url"] == "/new-2.jpg"
    assert second["post_images"][1]["url"] == "/product.jpg"
    assert prompts[1][0] == "机场拉杆箱。按这个修改再生成一版：箱壳再亮一点"
