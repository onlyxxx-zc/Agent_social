"""
LangGraph 状态定义模块
定义工作流中流转的状态结构

LangGraph 1.0+ 推荐使用 TypedDict 定义状态
"""
from typing import Any, Dict, List, Literal, TypedDict

from app.graph.assets import AssetImage


class NodeMetric(TypedDict, total=False):
    """
    单个节点的执行指标
    
    Attributes:
        node_name: 节点名称
        duration_ms: 执行耗时(毫秒)
        input_tokens: 输入token数量
        output_tokens: 输出token数量
        total_tokens: 总token数量
        start_time: 开始时间(ISO格式)
        end_time: 结束时间(ISO格式)
        model: 使用的模型名称
    """
    node_name: str
    duration_ms: float
    input_tokens: int
    output_tokens: int
    total_tokens: int
    start_time: str
    end_time: str
    model: str


class RetrievedHit(TypedDict, total=False):
    key: str
    title: str
    text: str
    product_id: str
    category: str
    chunk_index: int
    score: float | None


class PostImage(TypedDict, total=False):
    role: Literal["cover", "product", "detail", "scene"]
    source: Literal["library", "generated", "missing"]
    url: str
    asset_id: str
    prompt: str


class AgentState(TypedDict, total=False):
    """
    AI 内容运营助手的状态定义
    
    LangGraph 1.0+ 使用 TypedDict 定义状态结构
    total=False 表示所有字段都是可选的
    
    Attributes:
        product_name: 产品名
        product_id: 产品编号，可空
        source_id: 选中的产品介绍文档编号，可空
        product_context: 本次使用的产品介绍分段
        matched_assets: 素材库返回的候选图
        post_images: 带来源的最终配图
        warnings: 非致命提示
        topic_direction: 与产品名相同，供历史列表继续显示
        content_style: 发布风格，xiaohongshu / douyin / wechat
        article_meta: 风格附带字段，公众号摘要放在 digest
        generated_topics: AI 生成的候选选题列表（标题列表）
        selected_topic: 用户选中的选题
        article_content: AI 生成的文章内容
        review_feedback: 用户的审核反馈意见
        review_status: 审核状态 (pending/approved/rejected)
        revision_count: 修改次数
        visual_points: 从文章中提取的图片文案要点
        image_urls: 生成的图片 URL 列表
        status: 当前工作流状态描述
        error: 错误信息（如果有）
        node_metrics: 各节点执行指标
    """
    # 产品与知识库
    product_name: str
    product_id: str
    source_id: str
    product_context: List[RetrievedHit]
    matched_assets: List[AssetImage]
    post_images: List[PostImage]
    warnings: List[str]

    # 选题阶段
    topic_direction: str
    content_style: str
    generated_topics: List[str]  # 选题标题列表
    selected_topic: str
    
    # 写作阶段
    article_content: str
    article_meta: Dict[str, str]
    review_feedback: str
    review_status: Literal["pending", "approved", "rejected"]
    revision_count: int
    
    # 视觉阶段
    visual_points: List[str]
    image_urls: List[str]
    image_revise_index: int
    image_feedback: str

    # 发布
    owner_id: str
    publish_status: str
    publish_channel: str
    publish_error: str
    publish_result: Dict[str, Any]
    
    # 工作流元数据
    status: str
    error: str
    
    # 节点执行指标
    node_metrics: List[NodeMetric]


# 状态初始值
INITIAL_STATE: AgentState = {
    "product_name": "",
    "product_id": "",
    "source_id": "",
    "product_context": [],
    "matched_assets": [],
    "post_images": [],
    "warnings": [],
    "topic_direction": "",
    "content_style": "xiaohongshu",
    "generated_topics": [],
    "selected_topic": "",
    "article_content": "",
    "article_meta": {},
    "review_feedback": "",
    "review_status": "pending",
    "revision_count": 0,
    "visual_points": [],
    "image_urls": [],
    "image_revise_index": -1,
    "image_feedback": "",
    "owner_id": "",
    "publish_status": "",
    "publish_channel": "",
    "publish_error": "",
    "publish_result": {},
    "status": "initialized",
    "error": "",
    "node_metrics": [],
}
