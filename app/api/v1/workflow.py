"""
工作流 API 接口模块
提供启动、查看状态、恢复运行等核心接口
支持SSE流式输出

LangGraph 1.0+ 语法：使用 Command 模式恢复中断的工作流
"""
import uuid
import json
from typing import Optional, Dict, Any, List, Literal, AsyncGenerator
from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictBool
from langgraph.types import Command
import psycopg

from app.graph.knowledge import public_hits
from app.graph.workflow import get_graph
from app.graph.state import INITIAL_STATE
from app.graph.utils import get_checkpointer
from app.core.config import settings
from app.core.logger import app_logger
from app.models.user import User
from app.dependencies.auth import get_current_user
from app.platforms.publish_desktop import verification_pending
from app.services.publish_jobs import cancel_wechat_check, schedule_publish
from app.services.thread_records import (
    delete_workflow_thread,
    group_thread_records,
    save_thread_from_snapshot,
    sync_workflow_threads,
    thread_info_payload,
    user_id_from_thread,
)

router = APIRouter(prefix="/workflow", tags=["Workflow"])


# ============== 请求/响应模型 ==============

class NodeMetricInfo(BaseModel):
    """节点执行指标"""
    node_name: str = Field(..., description="节点名称")
    duration_ms: float = Field(default=0, description="执行耗时(毫秒)")
    input_tokens: int = Field(default=0, description="输入token数量")
    output_tokens: int = Field(default=0, description="输出token数量")
    total_tokens: int = Field(default=0, description="总token数量")
    start_time: str = Field(default="", description="开始时间")
    end_time: str = Field(default="", description="结束时间")
    model: str = Field(default="", description="使用的模型")


class StartWorkflowRequest(BaseModel):
    """启动工作流请求"""
    topic_direction: str = Field(default="", description="旧字段，未传产品名时当作产品名")
    product_name: str = Field(default="", description="产品名")
    product_id: str = Field(default="", description="产品编号，可空")
    source_id: str = Field(default="", description="已选产品介绍的文档编号，可空")
    content_style: Literal["xiaohongshu", "douyin", "wechat"] = Field(
        default="xiaohongshu",
        description="发布风格。不传时按小红书",
    )


class StartWorkflowResponse(BaseModel):
    """启动工作流响应"""
    thread_id: str = Field(..., description="工作流线程ID")
    status: str = Field(..., description="当前状态")
    generated_topics: List[str] = Field(default=[], description="生成的选题标题列表")
    message: str = Field(..., description="提示信息")
    interrupt_info: Optional[Dict[str, Any]] = Field(default=None, description="中断信息")
    node_metrics: List[NodeMetricInfo] = Field(default=[], description="节点执行指标")
    product_context: List[Dict[str, Any]] = Field(default=[], description="命中的产品介绍摘要")
    warnings: List[str] = Field(default=[], description="非致命提示")


class WorkflowStateResponse(BaseModel):
    """工作流状态响应"""
    thread_id: str = Field(..., description="工作流线程ID")
    status: str = Field(..., description="当前状态")
    values: Dict[str, Any] = Field(default={}, description="当前状态值")
    next_nodes: List[str] = Field(default=[], description="下一个待执行节点")
    is_completed: bool = Field(default=False, description="是否已完成")
    interrupt_info: Optional[Dict[str, Any]] = Field(default=None, description="中断信息")
    node_metrics: List[NodeMetricInfo] = Field(default=[], description="节点执行指标")


class ResumeWorkflowRequest(BaseModel):
    """恢复工作流请求"""
    action: Literal["select_topic", "approve", "reject", "revise_image"] = Field(
        ..., 
        description="操作类型：select_topic(选择选题)、approve(通过审核)、reject(驳回)、revise_image(重画一张配图)"
    )
    data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="操作数据，select_topic时需要selected_topic，reject时需要feedback，revise_image时需要index和feedback"
    )


class ResumeWorkflowResponse(BaseModel):
    """恢复工作流响应"""
    thread_id: str = Field(..., description="工作流线程ID")
    status: str = Field(..., description="当前状态")
    message: str = Field(..., description="提示信息")
    next_nodes: List[str] = Field(default=[], description="下一个待执行节点")
    is_completed: bool = Field(default=False, description="是否已完成")
    result: Optional[Dict[str, Any]] = Field(default=None, description="完成时的结果")
    interrupt_info: Optional[Dict[str, Any]] = Field(default=None, description="下一个中断信息")
    node_metrics: List[NodeMetricInfo] = Field(default=[], description="节点执行指标")


class ThreadInfo(BaseModel):
    """线程信息"""
    thread_id: str = Field(..., description="线程ID")
    topic_direction: str = Field(default="", description="主题方向")
    selected_topic: str = Field(default="", description="选中的选题")
    status: str = Field(default="", description="当前状态")
    is_completed: bool = Field(default=False, description="是否已完成")
    created_at: Optional[str] = Field(default=None, description="创建时间")
    content_style: str = Field(default="", description="发布风格")


class ProductThreadGroup(BaseModel):
    """同一平台下，同一个产品的笔记。"""
    product_name: str = Field(..., description="产品名")
    threads: List[ThreadInfo] = Field(default=[], description="该产品的笔记，新的在前")


class PlatformThreadGroup(BaseModel):
    """一个发布平台下的笔记。"""
    content_style: str = Field(..., description="xiaohongshu / douyin / wechat")
    total: int = Field(default=0, description="该平台的笔记数")
    products: List[ProductThreadGroup] = Field(default=[], description="按产品分组")


class ThreadListResponse(BaseModel):
    """线程列表响应"""
    threads: List[ThreadInfo] = Field(default=[], description="线程列表，新的在前")
    total: int = Field(default=0, description="总数")
    platforms: List[PlatformThreadGroup] = Field(default=[], description="按平台再按产品分组")


class PublishWorkflowRequest(BaseModel):
    confirmed_not_published: StrictBool = False


async def _remember_thread(user_id, thread_id: str, snapshot) -> None:
    try:
        await save_thread_from_snapshot(user_id, thread_id, snapshot)
    except Exception as exc:
        app_logger.error("保存笔记记录失败", thread_id=thread_id, error=str(exc))


# ============== 辅助函数 ==============

def _public_state_values(values: Dict[str, Any]) -> Dict[str, Any]:
    copied = dict(values or {})
    copied["product_context"] = public_hits(copied.get("product_context"))
    if isinstance(copied.get("publish_result"), dict):
        copied["publish_result"] = _public_publish_result(copied)
    return copied


def _public_publish_result(values: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in (values.get("publish_result") or {}).items() if key != "_wechat_check"}


def extract_interrupt_info(state_snapshot) -> Optional[Dict[str, Any]]:
    """
    从状态快照中提取中断信息
    
    LangGraph 1.0+ 的中断信息存储在 tasks 中
    """
    if not state_snapshot or not hasattr(state_snapshot, 'tasks'):
        return None
    
    for task in state_snapshot.tasks:
        if hasattr(task, 'interrupts') and task.interrupts:
            for interrupt_obj in task.interrupts:
                if hasattr(interrupt_obj, 'value'):
                    return interrupt_obj.value
    
    return None


def _content_snapshot(merged: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "article_content": merged.get("article_content", ""),
        "visual_points": merged.get("visual_points", []),
        "image_urls": merged.get("image_urls", []),
        "post_images": merged.get("post_images", []),
        "warnings": merged.get("warnings", []),
        "product_context": public_hits(merged.get("product_context")),
        "content_style": merged.get("content_style") or "xiaohongshu",
        "article_meta": merged.get("article_meta") or {},
        "publish_status": merged.get("publish_status") or "",
        "publish_channel": merged.get("publish_channel") or "",
        "publish_error": merged.get("publish_error") or "",
        "publish_result": _public_publish_result(merged),
    }


def _completion_message(merged: Dict[str, Any]) -> str:
    status = merged.get("publish_status") or ""
    if status == "published" and merged.get("publish_channel") == "wechat_api":
        return "已通过公众号接口提交发表"
    if status == "published":
        return "已提交到平台"
    if status == "awaiting_scan":
        return "草稿已填好，请管理员扫码完成发表"
    if status == "verifying":
        return "正在自动核对公众号发表记录"
    if status == "unknown":
        return "平台没有确认结果，请到后台核对后再决定要不要重发"
    if status == "publishing":
        return "正在后台打开发布页"
    if status == "failed":
        return "内容已完成，发布没有成功"
    if status == "skipped":
        return "内容已完成。发布未开启"
    return "工作流已完成"


_SETTLED_PUBLISH = {"published", "awaiting_scan", "verifying"}
_PUBLISH_REQUESTS: set[str] = set()


def _is_empty_state_value(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def merge_inflight_subgraph_values(state_snapshot) -> Dict[str, Any]:
    """
    把进行中的子图状态合并进父图 values。

    选题子图停在 interrupt 时，generated_topics、status、node_metrics
    只写在子图 checkpoint 里。父图 values 仍是启动时的 started 和空列表。
    侧边栏恢复如果只读父图，选题列表就是空的。
    """
    values = dict(getattr(state_snapshot, "values", None) or {})
    tasks = getattr(state_snapshot, "tasks", None) or ()
    for task in tasks:
        sub_state = getattr(task, "state", None)
        raw_sub_values = getattr(sub_state, "values", None)
        if not raw_sub_values:
            continue
        sub_values = dict(raw_sub_values)
        for key, sub_val in sub_values.items():
            if _is_empty_state_value(values.get(key)) and not _is_empty_state_value(sub_val):
                values[key] = sub_val
        sub_status = sub_values.get("status")
        if sub_status and sub_status not in ("initialized", "started"):
            values["status"] = sub_status
        sub_metrics = sub_values.get("node_metrics") or []
        parent_metrics = values.get("node_metrics") or []
        if isinstance(sub_metrics, list) and len(sub_metrics) > len(parent_metrics):
            values["node_metrics"] = sub_metrics
    return values


# ============== API 接口 ==============

def _new_topic_run(request: StartWorkflowRequest, user_id: str) -> tuple[str, dict]:
    product_name = (request.product_name or request.topic_direction).strip()
    if not product_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请填写产品名")
    thread_id = f"{user_id}_{uuid.uuid4()}"
    app_logger.workflow_started(
        thread_id=thread_id, topic_direction=product_name, content_style=request.content_style,
    )
    return thread_id, {
        **INITIAL_STATE,
        "product_name": product_name,
        "product_id": request.product_id.strip(),
        "source_id": request.source_id.strip(),
        "topic_direction": product_name,
        "content_style": request.content_style,
        "owner_id": user_id,
        "status": "started",
    }


async def _finish_topic_run(graph, config: dict, user_id: str) -> StartWorkflowResponse:
    thread_id = config["configurable"]["thread_id"]
    snapshot = await graph.aget_state(config, subgraphs=True)
    values = merge_inflight_subgraph_values(snapshot)
    generated = values.get("generated_topics") or []
    interrupt_info = extract_interrupt_info(snapshot)
    if values.get("status") == "error" or not generated or not interrupt_info:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="没有生成可用的选题，请重试。")
    await _remember_thread(user_id, thread_id, snapshot)
    app_logger.workflow_stage_changed(
        thread_id=thread_id, stage="topics_generated", topics_count=len(generated),
    )
    return StartWorkflowResponse(
        thread_id=thread_id,
        status=values.get("status", "topics_generated"),
        generated_topics=generated,
        message="请选择一个选题继续",
        interrupt_info=interrupt_info,
        node_metrics=values.get("node_metrics") or [],
        product_context=public_hits(values.get("product_context")),
        warnings=list(values.get("warnings") or []),
    )


@router.post("/start", response_model=StartWorkflowResponse)
async def start_workflow(
    request: StartWorkflowRequest,
    current_user: User = Depends(get_current_user),
) -> StartWorkflowResponse:
    """旧客户端可以继续一次性读取选题列表。"""
    user_id = str(current_user.id)
    thread_id, initial = _new_topic_run(request, user_id)
    config = {"configurable": {"thread_id": thread_id}}
    try:
        graph = await get_graph()
        await graph.ainvoke(initial, config)
        return await _finish_topic_run(graph, config, user_id)
    except HTTPException:
        raise
    except Exception as exc:
        app_logger.workflow_error(thread_id=thread_id, error=str(exc), stage="start")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="启动选题失败，请重试。") from exc


@router.post("/stream/start")
async def stream_start_workflow(
    request: StartWorkflowRequest,
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """尽早显示完整标题；保存人工选题中断点后才允许进入撰写。"""
    user_id = str(current_user.id)
    thread_id, initial = _new_topic_run(request, user_id)
    config = {"configurable": {"thread_id": thread_id}}

    async def generate():
        yield format_sse_event("init", {"thread_id": thread_id})
        yield format_sse_event("start", {})
        try:
            graph = await get_graph()
            async for _path, event in graph.astream(
                initial, config, stream_mode="custom", subgraphs=True,
            ):
                if event.get("type") == "topic":
                    yield format_sse_event("topic", {"title": event["title"]})
            result = await _finish_topic_run(graph, config, user_id)
            yield format_sse_event("done", {
                "status": result.status,
                "interrupt_info": result.interrupt_info,
                "values": {
                    key: getattr(result, key)
                    for key in ("generated_topics", "product_context", "warnings")
                } | {"node_metrics": [metric.model_dump() for metric in result.node_metrics]},
            })
        except HTTPException as exc:
            yield format_sse_event("error", {"message": exc.detail})
        except Exception as exc:
            app_logger.workflow_error(thread_id=thread_id, error=str(exc), stage="start")
            yield format_sse_event("error", {"message": "启动选题失败，请重试。"})

    return StreamingResponse(
        generate(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/state/{thread_id}", response_model=WorkflowStateResponse)
async def get_workflow_state(
    thread_id: str,
    current_user: User = Depends(get_current_user)
) -> WorkflowStateResponse:
    """
    获取工作流当前状态
    
    Args:
        thread_id: 工作流线程ID
        
    Returns:
        当前工作流状态快照
    """
    try:
        # 验证 thread_id 属于当前用户
        if not thread_id.startswith(str(current_user.id)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权访问此工作流"
            )
        
        # 获取编译后的图
        graph = await get_graph()
        
        # 配置
        config = {"configurable": {"thread_id": thread_id}}
        
        # subgraphs=True 才会带上子图 checkpoint。
        # 选题中断发生在 topic_selection 子图内部，父图 values 还没有选题列表。
        state_snapshot = await graph.aget_state(config, subgraphs=True)
        
        if state_snapshot is None or state_snapshot.values is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"未找到工作流: {thread_id}"
            )
        
        # 获取下一个待执行节点
        next_nodes = list(state_snapshot.next) if state_snapshot.next else []
        
        # 判断是否已完成
        is_completed = len(next_nodes) == 0 and not extract_interrupt_info(state_snapshot)
        
        # 获取中断信息
        interrupt_info = extract_interrupt_info(state_snapshot)
        
        # 父图 + 进行中的子图
        values = _public_state_values(merge_inflight_subgraph_values(state_snapshot))
        if values.get("publish_status") == "publishing" and verification_pending(str(current_user.id), thread_id):
            values["publish_needs_verification"] = True
        node_metrics = values.get("node_metrics", [])
        await _remember_thread(current_user.id, thread_id, state_snapshot)
        
        return WorkflowStateResponse(
            thread_id=thread_id,
            status=values.get("status", "unknown"),
            values=values,
            next_nodes=next_nodes,
            is_completed=is_completed,
            interrupt_info=interrupt_info,
            node_metrics=node_metrics
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取工作流状态失败: {str(e)}"
        )


@router.post("/resume/{thread_id}", response_model=ResumeWorkflowResponse)
async def resume_workflow(
    thread_id: str, 
    request: ResumeWorkflowRequest,
    current_user: User = Depends(get_current_user)
) -> ResumeWorkflowResponse:
    """
    恢复工作流运行 (LangGraph 1.0+ Command 模式)
    
    使用 Command 对象向中断的工作流提供用户输入并恢复执行
    
    Args:
        thread_id: 工作流线程ID
        request: 包含操作类型和数据的请求体
        
    Returns:
        恢复后的工作流状态
    """
    try:
        # 验证 thread_id 属于当前用户
        if not thread_id.startswith(str(current_user.id)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权访问此工作流"
            )
        
        # 获取编译后的图
        graph = await get_graph()

        config = {
            "configurable": {
                "thread_id": thread_id,
                "user_id": str(current_user.id),
            }
        }

        # 获取当前状态
        current_state = await graph.aget_state(config)
        
        if current_state is None or current_state.values is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"未找到工作流: {thread_id}"
            )
        
        # 根据操作类型构建 resume 数据
        # LangGraph 1.0+ 使用 Command(resume=value) 来恢复中断
        resume_value: Dict[str, Any] = {}
        current_interrupt = extract_interrupt_info(current_state) or {}
        current_action = current_interrupt.get("action_required", "")
        
        if request.action == "select_topic":
            # 选择选题
            if not request.data or "selected_topic" not in request.data:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="选择选题需要提供 selected_topic"
                )
            resume_value = {
                "selected_topic": request.data["selected_topic"],
            }
            # 记录选题
            app_logger.topic_selected(
                thread_id=thread_id,
                selected_topic=request.data["selected_topic"]
            )
            
        elif request.action == "approve":
            resume_value = {
                "action": "approve",
            }
            if current_action != "review_images":
                app_logger.draft_approved(thread_id=thread_id)

        elif request.action == "revise_image":
            if current_action != "review_images":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="当前不在配图审核",
                )
            if not request.data or request.data.get("index") is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="重画配图需要提供 index",
                )
            feedback = str(request.data.get("feedback") or "").strip()
            if not feedback:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="重画配图需要填写修改意见",
                )
            try:
                image_index = int(request.data.get("index"))
            except (TypeError, ValueError):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="配图序号不正确",
                )
            resume_value = {
                "action": "revise",
                "index": image_index,
                "feedback": feedback,
            }
            
        elif request.action == "reject":
            # 审核驳回
            feedback = request.data.get("feedback", "") if request.data else ""
            resume_value = {
                "action": "reject",
                "feedback": feedback,
            }
            # 记录驳回
            revision_count = current_state.values.get("revision_count", 0)
            app_logger.draft_rejected(
                thread_id=thread_id,
                feedback=feedback,
                revision_count=revision_count
            )
        
        # 使用 Command 恢复工作流
        # LangGraph 1.0+ 中，使用 ainvoke(Command(resume=value), config) 恢复
        resume_command = Command(resume=resume_value)
        
        # 恢复运行直到下一个中断点或结束
        result = await graph.ainvoke(resume_command, config)
        
        # 获取更新后的状态。子图刚结束时，合并结果和父图可能还差一步。
        updated_state = await graph.aget_state(config, subgraphs=True)
        merged = merge_inflight_subgraph_values(updated_state)
        next_nodes = list(updated_state.next) if updated_state.next else []
        interrupt_info = extract_interrupt_info(updated_state)
        is_completed = len(next_nodes) == 0 and not interrupt_info
        await _remember_thread(current_user.id, thread_id, updated_state)
        if merged.get("publish_status") == "publishing":
            schedule_publish(thread_id, str(current_user.id))
        
        # 获取节点指标
        node_metrics = merged.get("node_metrics", [])
        
        # 构建响应
        message = "操作成功"
        final_result = None
        snapshot = _content_snapshot(merged)
        
        if is_completed:
            message = _completion_message(merged)
            final_result = snapshot
            # 记录工作流完成
            app_logger.workflow_completed(thread_id=thread_id)
        elif interrupt_info:
            action_required = interrupt_info.get("action_required", "")
            if action_required == "review":
                message = "文章草稿已生成，请审核"
                # 记录草稿生成
                article_content = merged.get("article_content", "")
                app_logger.draft_generated(
                    thread_id=thread_id,
                    word_count=len(article_content)
                )
            elif action_required == "review_images":
                message = "请审核配图"
                final_result = snapshot
            elif action_required == "select_topic":
                message = "请选择选题"
            else:
                message = "等待用户操作"
        
        return ResumeWorkflowResponse(
            thread_id=thread_id,
            status=merged.get("status", "unknown"),
            message=message,
            next_nodes=next_nodes,
            is_completed=is_completed,
            result=final_result,
            interrupt_info=interrupt_info,
            node_metrics=node_metrics
        )
        
    except HTTPException:
        raise
    except Exception as e:
        app_logger.workflow_error(
            thread_id=thread_id,
            error=str(e),
            stage="resume"
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"恢复工作流失败: {str(e)}"
        )


@router.post("/publish/{thread_id}", response_model=ResumeWorkflowResponse)
async def publish_workflow(
    thread_id: str,
    current_user: User = Depends(get_current_user),
    request: PublishWorkflowRequest | None = None,
) -> ResumeWorkflowResponse:
    """把已完成的内容再发一次。正在等待发布节点时，从那里继续。"""
    if user_id_from_thread(thread_id) != str(current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问此工作流")
    if thread_id in _PUBLISH_REQUESTS:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="这条内容正在提交，请等待发布结果。")
    _PUBLISH_REQUESTS.add(thread_id)
    try:
        graph = await get_graph()
        config = {
            "configurable": {
                "thread_id": thread_id,
                "user_id": str(current_user.id),
            }
        }
        current_state = await graph.aget_state(config)
        if current_state is None or not current_state.values:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"未找到工作流: {thread_id}")
        values = current_state.values
        if extract_interrupt_info(current_state):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="还在审核，通过配图后才会发布")
        publish_status_value = values.get("publish_status") or ""
        confirmed = request is not None and request.confirmed_not_published
        if publish_status_value in _SETTLED_PUBLISH:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="这条已提交、等待扫码或正在核对，暂不能重复提交。",
            )
        if publish_status_value == "publishing":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="这条内容正在提交，请等待发布结果。")
        if publish_status_value == "unknown":
            if values.get("content_style") != "douyin" or not confirmed:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="平台没有确认上次提交结果，请先到作品管理核对。",
                )
        elif confirmed:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="发布状态已变化，请刷新后再操作。")
        if not (values.get("article_content") or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="这条记录没有可发布的正文。")
        next_nodes = list(current_state.next or [])
        if next_nodes == ["publish"]:
            await graph.ainvoke(None, config)
        elif next_nodes:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="这条内容还没到发布")
        else:
            await graph.aupdate_state(config, {
                "owner_id": str(current_user.id),
                "publish_status": "publishing",
                "publish_channel": "",
                "publish_error": "",
                "publish_result": {},
                "status": "publishing",
            }, as_node="publish")

        updated_state = await graph.aget_state(config, subgraphs=True)
        merged = merge_inflight_subgraph_values(updated_state)
        next_nodes = list(updated_state.next) if updated_state.next else []
        interrupt_info = extract_interrupt_info(updated_state)
        is_completed = len(next_nodes) == 0 and not interrupt_info
        await _remember_thread(current_user.id, thread_id, updated_state)
        if merged.get("publish_status") == "publishing":
            schedule_publish(thread_id, str(current_user.id))
        app_logger.workflow_completed(thread_id=thread_id)
        return ResumeWorkflowResponse(
            thread_id=thread_id,
            status=merged.get("status", "unknown"),
            message=_completion_message(merged),
            next_nodes=next_nodes,
            is_completed=is_completed,
            result=_content_snapshot(merged),
            interrupt_info=interrupt_info,
            node_metrics=merged.get("node_metrics", []),
        )
    except HTTPException:
        raise
    except Exception as exc:
        app_logger.workflow_error(thread_id=thread_id, error=str(exc), stage="publish")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"发布失败: {exc}")
    finally:
        _PUBLISH_REQUESTS.discard(thread_id)


@router.get("/history/{thread_id}")
async def get_workflow_history(
    thread_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    获取工作流的历史状态记录
    
    Args:
        thread_id: 工作流线程ID
        
    Returns:
        历史状态列表
    """
    try:
        # 验证 thread_id 属于当前用户
        if not thread_id.startswith(str(current_user.id)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权访问此工作流"
            )
        
        # 获取编译后的图
        graph = await get_graph()
        
        # 配置
        config = {"configurable": {"thread_id": thread_id}}
        
        # 获取历史状态
        history = []
        async for state in graph.aget_state_history(config):
            history.append({
                "config": state.config,
                "values": dict(state.values) if state.values else {},
                "next": list(state.next) if state.next else [],
                "created_at": state.created_at if hasattr(state, "created_at") else None,
            })
        
        return {
            "thread_id": thread_id,
            "history": history[:20],  # 限制返回最近 20 条
            "total": len(history)
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取工作流历史失败: {str(e)}"
        )


@router.get("/threads", response_model=ThreadListResponse)
async def get_all_threads(
    current_user: User = Depends(get_current_user)
) -> ThreadListResponse:
    """
    获取所有工作流线程列表
    
    Returns:
        线程列表，包含每个线程的基本信息
    """
    try:
        graph = await get_graph()
        records = await sync_workflow_threads(str(current_user.id), graph)
        platforms = [
            PlatformThreadGroup(
                content_style=platform["content_style"],
                total=platform["total"],
                products=[
                    ProductThreadGroup(
                        product_name=product["product_name"],
                        threads=[ThreadInfo(**thread_info_payload(item)) for item in product["threads"]],
                    )
                    for product in platform["products"]
                ],
            )
            for platform in group_thread_records(records)
        ]
        threads = [ThreadInfo(**thread_info_payload(item)) for item in records]
        return ThreadListResponse(
            threads=threads,
            total=len(threads),
            platforms=platforms,
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取线程列表失败: {str(e)}"
        )


@router.delete("/threads/{thread_id}")
async def delete_thread(
    thread_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    删除指定的工作流线程
    
    Args:
        thread_id: 工作流线程ID
        
    Returns:
        删除结果
    """
    try:
        # 验证 thread_id 属于当前用户
        if not thread_id.startswith(str(current_user.id)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权删除此工作流"
            )
        
        await cancel_wechat_check(thread_id)
        # 从 PostgreSQL 数据库删除
        async with await psycopg.AsyncConnection.connect(
            settings.postgres_uri,
            autocommit=True
        ) as conn:
            async with conn.cursor() as cur:
                # 删除相关记录
                await cur.execute(
                    "DELETE FROM checkpoint_writes WHERE thread_id = %s",
                    (thread_id,)
                )
                await cur.execute(
                    "DELETE FROM checkpoint_blobs WHERE thread_id = %s",
                    (thread_id,)
                )
                await cur.execute(
                    "DELETE FROM checkpoints WHERE thread_id = %s",
                    (thread_id,)
                )

        await delete_workflow_thread(str(current_user.id), thread_id)
        return {"success": True, "message": f"线程 {thread_id} 已删除"}
        
    except HTTPException:
        raise
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除线程失败: {str(e)}"
        )


# ============== SSE 流式输出请求模型 ==============
# 注意：流式输出仅用于文章生成场景（select_topic 和 reject 操作）
# 选题阶段和审核通过阶段不需要流式，请使用普通接口

class StreamResumeWorkflowRequest(BaseModel):
    """
    流式恢复工作流请求
    
    仅支持需要文章生成的操作：
    - select_topic: 选择选题后生成文章（需要流式）
    - reject: 驳回后重新生成文章（需要流式）
    
    审核通过(approve)请使用普通接口 POST /resume/{thread_id}
    """
    action: Literal["select_topic", "reject"] = Field(
        ..., 
        description="操作类型：select_topic(选择选题后生成文章)、reject(驳回后重新生成文章)"
    )
    data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="操作数据，select_topic时需要selected_topic，reject时可提供feedback"
    )


# ============== SSE 流式输出 API (使用官方 graph.astream) ==============

def format_sse_event(event_type: str, data: Any) -> str:
    """
    将事件格式化为SSE格式
    
    Args:
        event_type: 事件类型
        data: 事件数据
        
    Returns:
        SSE格式字符串
    """
    payload = {
        "type": event_type,
        "data": data
    }
    return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


async def stream_graph_updates(
    graph, 
    input_data: Any, 
    config: Dict[str, Any]
) -> AsyncGenerator[str, None]:
    """
    使用 LangGraph astream_events 流式输出文章生成过程
    
    专门用于文章生成场景，提供 token 级别的流式输出
    
    Args:
        graph: 编译后的图
        input_data: 输入数据 (Command 对象)
        config: 配置 (包含 thread_id)
        
    Yields:
        SSE格式的事件字符串
    """
    try:
        # 发送开始事件
        yield format_sse_event("start", {})
        
        # 用于收集 token 统计
        token_stats = {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0
        }
        
        # 使用 astream_events 获取 LLM token 级别的流式输出
        async for event in graph.astream_events(input_data, config, version="v2"):
            event_kind = event.get("event", "")
            event_name = event.get("name", "")
            event_data = event.get("data", {})
            event_tags = event.get("tags") or []
            # 超字数后的压缩重写不是给用户看的正文，别把它的 token 混进草稿里
            if "fit_draft" in event_tags:
                continue
            
            if event_kind == "on_chat_model_start":
                yield format_sse_event("llm_start", {
                    "model": event_name
                })
                
            elif event_kind == "on_chat_model_stream":
                # LLM token 级别的流式输出 - 文章生成的核心
                chunk = event_data.get("chunk", {})
                if hasattr(chunk, "content") and chunk.content:
                    yield format_sse_event("llm_token", {
                        "content": chunk.content
                    })
                    
            elif event_kind == "on_chat_model_end":
                output = event_data.get("output", {})
                # 提取 token 使用信息
                usage_info = {}
                if hasattr(output, "usage_metadata") and output.usage_metadata:
                    usage_info = {
                        "input_tokens": output.usage_metadata.get("input_tokens", 0),
                        "output_tokens": output.usage_metadata.get("output_tokens", 0),
                        "total_tokens": output.usage_metadata.get("total_tokens", 0)
                    }
                    token_stats.update(usage_info)
                elif hasattr(output, "response_metadata") and output.response_metadata:
                    token_usage = output.response_metadata.get("token_usage", {})
                    if token_usage:
                        usage_info = {
                            "input_tokens": token_usage.get("prompt_tokens", 0),
                            "output_tokens": token_usage.get("completion_tokens", 0),
                            "total_tokens": token_usage.get("total_tokens", 0)
                        }
                        token_stats.update(usage_info)
                
                yield format_sse_event("llm_end", {
                    "model": event_name,
                    "usage": usage_info if usage_info else token_stats
                })
        
        # 获取最终状态，并写回笔记记录
        final_state = await graph.aget_state(config, subgraphs=True)
        merged = merge_inflight_subgraph_values(final_state)
        interrupt_info = extract_interrupt_info(final_state)
        next_nodes = list(final_state.next) if final_state.next else []
        is_completed = len(next_nodes) == 0 and not interrupt_info
        finished_thread_id = (config.get("configurable") or {}).get("thread_id", "")
        if finished_thread_id:
            await _remember_thread(user_id_from_thread(finished_thread_id), finished_thread_id, final_state)
        
        # 发送完成事件
        yield format_sse_event("done", {
            "status": merged.get("status", "unknown"),
            "next_nodes": next_nodes,
            "is_completed": is_completed,
            "interrupt_info": interrupt_info,
            "values": merged
        })
        
    except Exception as e:
        # 发送错误事件
        yield format_sse_event("error", {"message": str(e)})


@router.post("/stream/resume/{thread_id}")
async def stream_resume_workflow(
    thread_id: str, 
    request: StreamResumeWorkflowRequest,
    current_user: User = Depends(get_current_user)
):
    """
    流式恢复工作流 - 仅用于文章生成场景
    
    使用 Server-Sent Events (SSE) 实时返回 LLM 生成的文章内容（token 级别流式输出）
    
    支持的操作：
    - select_topic: 选择选题后，流式生成文章
    - reject: 驳回审核后，流式重新生成文章
    
    注意：审核通过(approve)不需要流式，请使用普通接口 POST /resume/{thread_id}
    
    事件类型说明：
    - resume: 恢复开始
    - llm_start: LLM 开始生成
    - llm_token: LLM 输出的每个 token（文章内容逐字输出）
    - llm_end: LLM 生成完成，包含 token 统计
    - done: 工作流阶段完成
    - error: 错误信息
    """
    # 验证 thread_id 属于当前用户
    if not thread_id.startswith(str(current_user.id)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问此工作流"
        )
    
    async def generate():
        try:
            # 获取编译后的图
            graph = await get_graph()
            
            # 配置
            config = {"configurable": {"thread_id": thread_id}}
            
            # 获取当前状态
            current_state = await graph.aget_state(config)
            
            if current_state is None or current_state.values is None:
                yield format_sse_event("error", {"message": f"未找到工作流: {thread_id}"})
                return
            
            # 根据操作类型构建 resume 数据
            resume_value: Dict[str, Any] = {}
            
            if request.action == "select_topic":
                if not request.data or "selected_topic" not in request.data:
                    yield format_sse_event("error", {"message": "选择选题需要提供 selected_topic"})
                    return
                resume_value = {
                    "selected_topic": request.data["selected_topic"],
                }
                
            elif request.action == "reject":
                feedback = request.data.get("feedback", "") if request.data else ""
                resume_value = {
                    "action": "reject",
                    "feedback": feedback,
                }
            
            # 使用 Command 恢复工作流
            resume_command = Command(resume=resume_value)
            
            # 发送恢复信息
            yield format_sse_event("resume", {
                "thread_id": thread_id,
                "action": request.action
            })
            
            # 流式输出文章生成过程
            async for event in stream_graph_updates(graph, resume_command, config):
                yield event
                
        except Exception as e:
            yield format_sse_event("error", {"message": str(e)})
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
