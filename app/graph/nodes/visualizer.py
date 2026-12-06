"""
视觉内容生成节点
负责从文章中提取配图要点并生成图片
"""
import asyncio
from typing import Dict, Any, Literal
from langgraph.types import Command, interrupt
from app.graph.assets import get_asset_library
from app.graph.images import assemble_slots, missing_asset_warnings, product_reference, revision_prompt
from app.graph.knowledge import introduction_fields, merge_warning_lists
from app.graph.styles import get_style
from app.graph.state import AgentState
from app.services import get_llm_service, get_image_service
from app.graph.metrics import MetricsContext, LLMUsage, merge_metrics


async def extract_visuals_node(state: AgentState) -> Dict[str, Any]:
    """
    提取视觉要点节点
    
    从文章内容中提取适合配图的要点
    
    Args:
        state: 当前工作流状态
        
    Returns:
        更新后的状态字段
    """
    article_content = state.get("article_content", "")
    existing_metrics = state.get("node_metrics", [])
    
    if not article_content:
        return {
            "visual_points": [],
            "status": "error",
            "error": "文章内容为空，无法提取视觉要点",
        }
    
    with MetricsContext("extract_visuals") as tracker:
        try:
            # 获取 LLM 服务
            llm_service = get_llm_service()
            visual_points, usage_info = await llm_service.extract_visual_points(article_content)
            
            # 记录 LLM 使用信息
            tracker.set_llm_usage(LLMUsage(
                input_tokens=usage_info.input_tokens,
                output_tokens=usage_info.output_tokens,
                total_tokens=usage_info.total_tokens,
                model=usage_info.model
            ))
            
            result = {
                "visual_points": visual_points,
                "status": "visuals_extracted",
                "error": "",
            }
            
        except Exception as e:
            result = {
                "visual_points": [],
                "status": "error",
                "error": f"提取视觉要点失败: {str(e)}",
            }
    
    # 在 with 块结束后（tracker.stop() 已被调用），再获取指标
    result["node_metrics"] = merge_metrics(existing_metrics, tracker.to_dict())
    return result


async def generate_images_node(state: AgentState) -> Dict[str, Any]:
    """
    生成配图节点
    
    根据视觉要点生成配图（部分失败时仍会返回成功的图片）
    
    Args:
        state: 当前工作流状态
        
    Returns:
        更新后的状态字段
    """
    visual_points = state.get("visual_points", [])
    existing_metrics = state.get("node_metrics", [])
    
    if not visual_points:
        return {
            "image_urls": [],
            "status": "completed",  # 改为 completed，不阻塞工作流
            "error": "视觉要点为空，跳过配图生成",
        }
    
    with MetricsContext("generate_images") as tracker:
        try:
            # 获取图片服务
            image_service = get_image_service()
            image_urls = await image_service.generate_images(visual_points)
            
            # 即使部分图片生成失败，也标记为完成
            if len(image_urls) < len(visual_points):
                error_msg = f"部分配图生成失败 ({len(image_urls)}/{len(visual_points)} 成功)"
            else:
                error_msg = ""
            
            result = {
                "image_urls": image_urls,
                "status": "completed",
                "error": error_msg,
            }
            
        except Exception as e:
            # 即使全部失败，也标记为完成（不阻塞工作流）
            result = {
                "image_urls": [],
                "status": "completed",
                "error": f"配图生成失败: {str(e)[:100]}",
            }
    
    # 在 with 块结束后（tracker.stop() 已被调用），再获取指标
    result["node_metrics"] = merge_metrics(existing_metrics, tracker.to_dict())
    return result


async def match_assets_node(state: AgentState) -> Dict[str, Any]:
    """向素材库要这个商品的图。失败时留空并记一条提示。"""
    existing_metrics = state.get("node_metrics", [])
    with MetricsContext("match_assets") as tracker:
        warnings = []
        try:
            assets = await get_asset_library().search_images(
                product_id=state.get("product_id") or "",
                product_name=state.get("product_name") or state.get("topic_direction") or "",
            )
        except Exception as exc:
            assets = []
            warnings.append(f"素材库暂时不可用：{exc}")
        result = {
            "matched_assets": assets,
            "warnings": merge_warning_lists(state.get("warnings"), warnings),
            "status": "assets_matched",
            "error": "",
        }
    result["node_metrics"] = merge_metrics(existing_metrics, tracker.to_dict())
    return result


async def compose_images_node(state: AgentState) -> Dict[str, Any]:
    """按格子使用素材库原图，只生成缺的氛围图。"""
    existing_metrics = state.get("node_metrics", [])
    style = get_style(state.get("content_style"))
    slots = assemble_slots(state.get("matched_assets"), style.image_plan)
    generated_indexes = [index for index, slot in enumerate(slots) if slot["source"] == "generated"]
    warnings = []
    visual_points = []

    with MetricsContext("compose_images") as tracker:
        try:
            if generated_indexes:
                _introduction, category = introduction_fields(state.get("product_context"))
                llm_service = get_llm_service()
                visual_points, scene_usage = await llm_service.draft_scene_lines(
                    state.get("article_content") or "",
                    state.get("product_name") or state.get("topic_direction") or "",
                    category,
                    len(generated_indexes),
                    style=style,
                )
                tracker.set_llm_usage(LLMUsage(
                    input_tokens=scene_usage.input_tokens,
                    output_tokens=scene_usage.output_tokens,
                    total_tokens=scene_usage.total_tokens,
                    model=scene_usage.model,
                ))
                image_service = get_image_service()
                reference = product_reference(slots)
                prompts = [
                    visual_points[offset] if offset < len(visual_points) else visual_points[-1]
                    for offset in range(len(generated_indexes))
                ]
                urls = await asyncio.gather(
                    *(
                        image_service.generate_single_image(
                            prompt,
                            reference_image=reference,
                            content_style=style.id,
                            slot_role=slots[slot_index]["role"],
                        )
                        for slot_index, prompt in zip(generated_indexes, prompts)
                    )
                )
                for slot_index, prompt, url in zip(generated_indexes, prompts, urls):
                    slots[slot_index]["prompt"] = prompt
                    if url:
                        slots[slot_index]["url"] = url
                    else:
                        slots[slot_index]["source"] = "missing"
                        slots[slot_index]["url"] = ""
                        warnings.append(f"{slots[slot_index]['role']} 图没有生成出来")
            image_urls = [slot["url"] for slot in slots if slot.get("url")]
            warnings.extend(missing_asset_warnings(style, slots))
            result = {
                "post_images": slots,
                "image_urls": image_urls,
                "visual_points": visual_points,
                "warnings": merge_warning_lists(state.get("warnings"), warnings),
                "status": "images_pending_review",
                "error": "",
            }
        except Exception as exc:
            result = {
                "post_images": slots,
                "image_urls": [slot["url"] for slot in slots if slot.get("url")],
                "visual_points": visual_points,
                "warnings": merge_warning_lists(state.get("warnings"), [f"配图没有完成：{exc}"]),
                "status": "images_pending_review",
                "error": "",
            }
    result["node_metrics"] = merge_metrics(existing_metrics, tracker.to_dict())
    return result


def image_review_decision(user_input, slots: list) -> tuple[Literal["regenerate_image", "publish"], dict]:
    """通过就去发布。对一张生成图给出意见就重画，重画几次都回到审核。"""
    if not isinstance(user_input, dict):
        user_input = {}
    if user_input.get("action") != "revise":
        return "publish", {
            "status": "publishing",
            "image_feedback": "",
            "image_revise_index": -1,
            "error": "",
        }
    feedback = (user_input.get("feedback") or "").strip()
    try:
        index = int(user_input.get("index"))
    except (TypeError, ValueError):
        index = -1
    target = slots[index] if 0 <= index < len(slots) else None
    if target is None or target.get("source") != "generated" or not feedback:
        return "regenerate_image", {
            "image_revise_index": -1,
            "image_feedback": "",
            "status": "images_revising",
            "error": "",
        }
    return "regenerate_image", {
        "image_revise_index": index,
        "image_feedback": feedback,
        "status": "images_revising",
        "error": "",
    }


async def human_image_review_node(state: AgentState) -> Command:
    """整组配图停下来等人审。不通过就带着意见重画，再回到这里。"""
    slots = state.get("post_images") or []
    user_input = interrupt({
        "message": "请审核配图。整组通过后发到对应平台；某一张不满意就写下修改意见，会按意见重画，直到通过。",
        "action_required": "review_images",
        "post_images": slots,
        "options": ["approve", "revise"],
    })
    destination, update = image_review_decision(user_input, slots)
    if destination == "publish":
        return Command(update=update, goto="publish")
    return Command(update=update, goto="regenerate_image")


async def regenerate_image_node(state: AgentState) -> Dict[str, Any]:
    """按最近一次修改意见重画指定的生成图，其它格子不动。"""
    existing_metrics = state.get("node_metrics", [])
    slots = [dict(slot) for slot in (state.get("post_images") or [])]
    warnings = []
    try:
        index = int(state.get("image_revise_index"))
    except (TypeError, ValueError):
        index = -1
    feedback = (state.get("image_feedback") or "").strip()
    target = slots[index] if 0 <= index < len(slots) else None

    with MetricsContext("regenerate_image") as tracker:
        try:
            if target is None or target.get("source") != "generated" or not feedback:
                warnings.append("只能给已生成的配图填写修改意见")
            else:
                prompt = revision_prompt(target.get("prompt") or "", feedback)
                image_service = get_image_service()
                url = await image_service.generate_single_image(
                    prompt,
                    reference_image=product_reference(slots),
                    content_style=get_style(state.get("content_style")).id,
                    slot_role=target.get("role") or "scene",
                )
                if url:
                    target["url"] = url
                    target["source"] = "generated"
                else:
                    warnings.append("这张图没有重画出来，仍保留上一张")
        except Exception as exc:
            warnings.append(f"这张图没有重画出来：{exc}")
    return {
        "post_images": slots,
        "image_urls": [slot["url"] for slot in slots if slot.get("url")],
        "warnings": merge_warning_lists(state.get("warnings"), warnings),
        "status": "images_pending_review",
        "error": "",
        "node_metrics": merge_metrics(existing_metrics, tracker.to_dict()),
    }
