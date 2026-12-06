"""按风格档案把素材库候选图排成配图格子。"""


def assemble_slots(assets: list[dict] | None, plan=None) -> list[dict]:
    if plan is None:
        from app.graph.styles import get_style
        plan = get_style(None).image_plan
    assets = assets or []
    body = []
    for asset in assets:
        if asset.get("role") in ("product", "detail") and len(body) < plan.max_library_body:
            body.append(_library(asset))

    slots = []
    covers = [asset for asset in assets if asset.get("role") == "cover"]
    if covers:
        slots.append(_library(covers[0]))
    else:
        slots.append(_generated("cover"))
    slots.extend(body)

    if plan.pad_scene_until > 0 and len(slots) < plan.pad_scene_until:
        scenes = [asset for asset in assets if asset.get("role") == "scene"]
        if scenes:
            slots.append(_library(scenes[0]))
        else:
            slots.append(_generated("scene"))

    if plan.require_product_slot and not body:
        slots.append(_missing("product"))
    return slots[: plan.max_slots]


def missing_asset_warnings(style, slots: list[dict] | None) -> list[str]:
    """没有商品实拍时给出这条风格自己的提示。"""
    slots = slots or []
    has_library_body = any(
        slot.get("source") == "library" and slot.get("role") in ("product", "detail")
        for slot in slots
    )
    has_missing_product = any(
        slot.get("source") == "missing" and slot.get("role") == "product"
        for slot in slots
    )
    plan = style.image_plan
    if plan.require_product_slot and has_missing_product:
        return [style.missing_asset_warning]
    if not plan.require_product_slot and not has_library_body:
        return [style.missing_asset_warning]
    return []


def _library(asset: dict) -> dict:
    return {
        "role": asset.get("role") or "product",
        "source": "library",
        "url": asset.get("url") or "",
        "asset_id": asset.get("asset_id") or "",
    }


def _generated(role: str) -> dict:
    return {"role": role, "source": "generated", "url": "", "asset_id": ""}


def _missing(role: str) -> dict:
    return {"role": role, "source": "missing", "url": "", "asset_id": ""}


def revision_prompt(scene: str, feedback: str) -> str:
    """重画时保留原来的场景，并带上这一次的修改意见。"""
    scene = (scene or "").strip()
    feedback = (feedback or "").strip()
    if scene and feedback:
        return f"{scene}。按这个修改再生成一版：{feedback}"
    return feedback or scene or "按原场景再生成一版"


def product_reference(slots: list[dict] | None) -> str:
    """生成氛围图时带上的商品实拍。优先商品图，其次细节图。"""
    slots = slots or []
    for role in ("product", "detail"):
        for slot in slots:
            if slot.get("source") == "library" and slot.get("role") == role and (slot.get("url") or "").strip():
                return slot["url"].strip()
    return ""
