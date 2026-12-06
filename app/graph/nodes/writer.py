"""
文章写作节点
负责根据选定的选题生成文章内容
使用流式输出（非结构化）+ token统计
"""
from typing import Dict, Any
from app.graph.knowledge import introduction_fields
from app.graph.state import AgentState
from app.graph.styles import get_style, parse_digest_article
from app.services import get_llm_service
from app.services.publish_prepare import BODY_LIMITS, clip_article, note_metrics
from app.graph.metrics import MetricsContext, LLMUsage, merge_metrics

# 生成时按平台上限往下留一点余量，话题标签和标点误差都算在里面
_WRITE_MARGIN = 120
# 压缩重写最多尝试几次，还压不下来才退回截断
_FIT_ATTEMPTS = 2


def _write_limit(style_id: str) -> int:
    """按平台上限给出「一次就要写进」的目标字数，0 表示不限。"""
    limit = BODY_LIMITS.get(style_id)
    if not limit:
        return 0
    return max(200, limit - _WRITE_MARGIN)


async def _fit_to_limit(llm_service, article: str, style) -> tuple[str, list]:
    """让正文真正落进平台字数上限。

    超了就请模型按目标字数重写一遍（删重复、保结构、正常收尾），
    实在压不下来才退回按段落截断。返回 (正文, 压缩调用的 usage 列表)。
    """
    limit = BODY_LIMITS.get(style.id)
    if not limit:
        return article, []
    usages = []
    text = article
    for attempt in range(_FIT_ATTEMPTS):
        metrics = note_metrics(text, style.id)
        if metrics["total"] <= limit:
            return text, usages
        target = max(300, limit - metrics["tag_chars"] - 30)
        try:
            fitted, usage = await llm_service.fit_draft(text, target, style, attempt=attempt)
        except Exception as exc:  # 压缩失败不该把整篇稿子废掉
            print(f"[writer] 压缩失败，退回截断: {exc}")
            break
        if not fitted or len(fitted) >= len(text):
            break
        text = fitted
        usages.append(usage)
    metrics = note_metrics(text, style.id)
    if metrics["total"] > limit:
        text = clip_article(text, style.id)
    return text, usages


async def write_draft_node(state: AgentState) -> Dict[str, Any]:
    """
    文章写作节点（流式输出 + 非结构化）
    
    根据选定的选题，调用 LLM 流式生成文章草稿
    如果有修改意见，则根据意见进行修订
    
    注意：这里使用流式方法调用 LLM，配合 graph.astream_events 可以
    实现 token 级别的流式输出到客户端
    
    Args:
        state: 当前工作流状态
        
    Returns:
        更新后的状态字段，包含：
        - article_content: 生成的文章内容
        - node_metrics: 节点执行指标（包含 token 统计）
    """
    selected_topic = state.get("selected_topic", "")
    review_feedback = state.get("review_feedback", "")
    revision_count = state.get("revision_count", 0)
    existing_metrics = state.get("node_metrics", [])
    
    if not selected_topic:
        return {
            "article_content": "",
            "status": "error",
            "error": "未选择选题，无法生成文章",
        }
    
    with MetricsContext("write_draft") as tracker:
        try:
            # 如果有修改意见，增加修订计数
            if review_feedback:
                revision_count += 1
            
            # 获取 LLM 服务
            llm_service = get_llm_service()
            
            # 使用流式输出方法，收集完整内容并获取 token 统计
            introduction, category = introduction_fields(state.get("product_context"))
            style = get_style(state.get("content_style"))
            char_limit = _write_limit(style.id)
            stream_result = await llm_service.stream_write_draft_with_usage(
                topic=selected_topic,
                feedback=review_feedback,
                revision_count=revision_count,
                product_introduction=introduction,
                category=category,
                style=style,
                char_limit=char_limit,
            )
            
            article_content = stream_result.content
            article_meta = {}
            if style.parses_digest:
                article_content, digest = parse_digest_article(article_content)
                article_meta = {"digest": digest}
            # 平台有正文字数上限（小红书 1000 字），超了就压一遍，
            # 不能直接砍，砍出来就是半截话，用户看到的就是「文案被截断」
            article_content, fit_usages = await _fit_to_limit(llm_service, article_content, style)
            usage_info = stream_result.usage
            
            # 记录 LLM 使用信息（生成 + 压缩重写一起算）
            input_tokens = usage_info.input_tokens + sum(u.input_tokens for u in fit_usages)
            output_tokens = usage_info.output_tokens + sum(u.output_tokens for u in fit_usages)
            tracker.set_llm_usage(LLMUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                model=usage_info.model
            ))
            
            result = {
                "article_content": article_content,
                "article_meta": article_meta,
                "revision_count": revision_count,
                "review_status": "pending",
                "status": "draft_generated",
                "error": "",
            }
            
        except Exception as e:
            result = {
                "article_content": "",
                "status": "error",
                "error": f"生成文章失败: {str(e)}",
            }
    
    # 在 with 块结束后（tracker.stop() 已被调用），再获取指标
    result["node_metrics"] = merge_metrics(existing_metrics, tracker.to_dict())
    return result
