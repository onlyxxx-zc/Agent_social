"""
LLM 服务模块
使用火山引擎 Doubao API 进行 LLM 调用
支持流式输出和结构化输出
"""
import os
import re
from typing import List, Tuple, Optional, Callable, Any
from dataclasses import dataclass, field
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessageChunk
from pydantic import BaseModel, Field

from app.graph.styles import get_style

load_dotenv()


def _thinking_mode(value: str | None) -> str:
    """LLM_THINKING 只接受 enabled 或 disabled。缺省和无法识别的值都关闭思考。"""
    normalized = (value or "").strip().lower()
    if normalized in ("enabled", "disabled"):
        return normalized
    if normalized:
        print(f"[LLM] LLM_THINKING={value} 无法识别，按 disabled 处理")
    return "disabled"


def _get_pii_callback():
    """获取 PII 脱敏回调（延迟导入避免循环依赖）"""
    try:
        from app.core.callbacks import pii_callback
        return pii_callback
    except ImportError:
        return None


# ============== Pydantic 模型 ==============

class TopicItem(BaseModel):
    """单个选题项"""
    title: str = Field(..., description="选题标题")


class TopicsResponse(BaseModel):
    """选题响应结构"""
    topics: List[TopicItem] = Field(..., description="生成的选题列表")


@dataclass
class LLMUsageInfo:
    """LLM 调用的 token 使用信息"""
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    model: str = ""


@dataclass
class StreamResult:
    """流式输出结果"""
    content: str = ""
    usage: LLMUsageInfo = field(default_factory=LLMUsageInfo)


_VISUAL_SYSTEM_PROMPT = """为AI图片生成工具提取3个配图描述。

格式要求：
- 纯视觉描述，含场景、色彩、风格
- 第一个为封面图，需吸引眼球
- 每行一个，不编号

风格：插画/扁平化/简约现代/温馨治愈
禁止：文字内容、敏感政治暴力内容"""


_FIT_SYSTEM_PROMPT = """你是资深新媒体编辑，负责把已经写好的笔记压到平台字数上限以内。

要求：
- 只压缩，不重写：原有观点、事实、数字、产品信息一个都不能改，也不能新增
- 保留原有的小标题结构和分段，删掉重复表达、铺陈和可有可无的修饰
- 正文必须写到自然收尾（保留结尾的互动提问），不许半句停住，不许用省略号
- 如果原文末尾带话题标签（#开头），原样保留在最后
- 只输出压缩后的正文，不要解释，不要加任何前后缀"""


class LLMService:
    """LLM 服务类 - 使用火山引擎 Doubao API"""

    def __init__(self, enable_pii_anonymize: bool = True):
        self.api_key = os.getenv("LLM_API_KEY", "")
        self.base_url = os.getenv("LLM_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
        
        # 模型配置
        self.model = os.getenv("LLM_MODEL", "doubao-seed-1-8-251228")
        self.model_fast = os.getenv("LLM_MODEL_FAST", "doubao-seed-1-6-flash-250828")
        self.temperature = float(os.getenv("LLM_TEMPERATURE", "0.7"))
        self.temperature_fast = float(os.getenv("LLM_TEMPERATURE_FAST", "0.7"))
        self.temperature_extract = float(os.getenv("LLM_TEMPERATURE_EXTRACT", "0.4"))
        self.thinking = _thinking_mode(os.getenv("LLM_THINKING"))
        
        self.enable_pii_anonymize = enable_pii_anonymize
        self._llm = None
        self._llm_fast = None
        self._llm_extract = None
        
        print(f"[LLM] 模型配置: 标准={self.model}, 快速={self.model_fast}, 思考={self.thinking}")

    def reload(self) -> None:
        """配置页保存后重新读取环境变量，下次调用再用新的密钥和模型。"""
        self.__init__(self.enable_pii_anonymize)
    
    def _get_callbacks(self) -> List:
        """获取回调列表"""
        if self.enable_pii_anonymize:
            pii_callback = _get_pii_callback()
            if pii_callback:
                return [pii_callback]
        return []
    
    def _create_llm(self, model: str, temperature: float) -> ChatOpenAI:
        """创建 LLM 客户端"""
        callbacks = self._get_callbacks()
        kwargs = {
            "model": model,
            "temperature": temperature,
            "api_key": self.api_key,
            "base_url": self.base_url,
            "callbacks": callbacks if callbacks else None,
        }
        if self.thinking == "enabled":
            kwargs["extra_body"] = {"thinking": {"type": "enabled"}}
        return ChatOpenAI(**kwargs)
    
    @property
    def llm(self) -> ChatOpenAI:
        """标准 LLM（文章写作）"""
        if self._llm is None:
            self._llm = self._create_llm(self.model, self.temperature)
        return self._llm
    
    @property
    def llm_fast(self) -> ChatOpenAI:
        """快速 LLM（选题生成）"""
        if self._llm_fast is None:
            self._llm_fast = self._create_llm(self.model_fast, self.temperature_fast)
        return self._llm_fast
    
    @property
    def llm_extract(self) -> ChatOpenAI:
        """提取用 LLM（低 temperature）"""
        if self._llm_extract is None:
            self._llm_extract = self._create_llm(self.model_fast, self.temperature_extract)
        return self._llm_extract
    
    def _extract_usage_info(self, response, model: str = "") -> LLMUsageInfo:
        """从 LLM 响应中提取 token 使用信息"""
        usage = LLMUsageInfo(model=model or self.model)
        
        if hasattr(response, 'response_metadata'):
            token_usage = response.response_metadata.get('token_usage', {})
            usage.input_tokens = token_usage.get('prompt_tokens', 0)
            usage.output_tokens = token_usage.get('completion_tokens', 0)
            usage.total_tokens = token_usage.get('total_tokens', 0)
        
        if hasattr(response, 'usage_metadata') and response.usage_metadata:
            usage.input_tokens = response.usage_metadata.get('input_tokens', usage.input_tokens)
            usage.output_tokens = response.usage_metadata.get('output_tokens', usage.output_tokens)
            usage.total_tokens = response.usage_metadata.get('total_tokens', usage.total_tokens)
        
        return usage
    
    def _update_usage_from_chunk(self, chunk: AIMessageChunk, usage: LLMUsageInfo) -> None:
        """从流式 chunk 更新 token 统计"""
        if hasattr(chunk, 'usage_metadata') and chunk.usage_metadata:
            usage.input_tokens = chunk.usage_metadata.get('input_tokens', usage.input_tokens)
            usage.output_tokens = chunk.usage_metadata.get('output_tokens', usage.output_tokens)
            usage.total_tokens = chunk.usage_metadata.get('total_tokens', usage.total_tokens)
        
        if hasattr(chunk, 'response_metadata') and chunk.response_metadata:
            token_usage = chunk.response_metadata.get('token_usage', {})
            if token_usage:
                usage.input_tokens = token_usage.get('prompt_tokens', usage.input_tokens)
                usage.output_tokens = token_usage.get('completion_tokens', usage.output_tokens)
                usage.total_tokens = token_usage.get('total_tokens', usage.total_tokens)

    # ============== 核心方法 ==============

    def _topic_call_options(self) -> dict:
        # With these models leaving thinking unspecified can enable it at the
        # provider even when our runtime setting says it is off.
        ark_model = self.model_fast.lower().startswith(("deepseek", "doubao")) or "volces.com" in self.base_url
        return {"extra_body": {"thinking": {"type": "disabled"}}} if ark_model and self.thinking == "disabled" else {}

    async def plan_topics(
        self,
        topic_direction: str,
        product_introduction: str = "",
        category: str = "",
        style=None,
        on_topic: Optional[Callable[[str], None]] = None,
    ) -> Tuple[TopicsResponse, LLMUsageInfo]:
        """每生成一行完整标题就交给调用方，不等待整份结构化响应。"""
        profile = style or get_style(None)
        human = self._with_product_facts(
            f"主题：{topic_direction or '产品分享'}",
            topic_direction,
            product_introduction,
            category,
        )
        messages = [
            SystemMessage(content=profile.topic_system_prompt + "\n只输出5行标题，每行一个。不编号，不解释，不输出JSON或Markdown。"),
            HumanMessage(content=human)
        ]
        usage = LLMUsageInfo(model=self.model_fast)
        topics: list[TopicItem] = []
        seen: set[str] = set()
        limit = 22 if profile.id == "wechat" else 15

        def add_topic(line: str) -> None:
            title = re.sub(r"^(?:\d+[.、)）]\s*|[-*]\s+)", "", line.strip()).strip("\"'“”")
            if not title or len(title) > limit or title in seen or len(topics) >= 5:
                return
            if title.endswith(("：", ":")) or any(char in title for char in "`{}[]"):
                return
            seen.add(title)
            topics.append(TopicItem(title=title))
            if on_topic:
                on_topic(title)

        buffer = ""
        finish = ""
        async for chunk in self.llm_fast.astream(
            messages, max_tokens=200, stream_usage=True, **self._topic_call_options(),
        ):
            self._update_usage_from_chunk(chunk, usage)
            finish = chunk.response_metadata.get("finish_reason") or finish
            delta = chunk.content
            if not isinstance(delta, str) or not delta:
                continue
            *lines, buffer = (buffer + delta).split("\n")
            for line in lines:
                add_topic(line)
        if finish != "length":
            add_topic(buffer)
        if len(topics) < 5:
            try:
                fallback, fallback_usage = await self._plan_topics_fallback(human, profile)
            except Exception:
                if not topics:
                    raise
            else:
                usage.input_tokens += fallback_usage.input_tokens
                usage.output_tokens += fallback_usage.output_tokens
                usage.total_tokens += fallback_usage.total_tokens
                for topic in fallback.topics:
                    add_topic(topic.title)
        return TopicsResponse(topics=topics), usage
    
    async def _plan_topics_fallback(self, human: str, style) -> Tuple[TopicsResponse, LLMUsageInfo]:
        """备用方案：手动解析 JSON"""
        import json
        
        system_prompt = style.topic_system_prompt + '\n\nJSON格式输出：{"topics":[{"title":"标题1"},...,{"title":"标题5"}]}'
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=human)
        ]
        
        response = await self.llm_fast.ainvoke(messages, **self._topic_call_options())
        usage = self._extract_usage_info(response, self.model_fast)
        
        try:
            content = response.content.strip()
            # 提取 JSON 部分
            if "```" in content:
                content = re.sub(r'^.*?```(?:json)?\s*', '', content, flags=re.DOTALL)
                content = re.sub(r'\s*```.*$', '', content, flags=re.DOTALL)
            
            json_start = content.find('{')
            json_end = content.rfind('}')
            if json_start != -1 and json_end != -1:
                content = content[json_start:json_end + 1]
            
            data = json.loads(content)
            return TopicsResponse(**data), usage
        except Exception as e:
            print(f"[LLM] JSON 解析失败: {e}")
            return TopicsResponse(topics=[]), usage
    
    async def write_draft(
        self,
        topic: str,
        feedback: str = "",
        revision_count: int = 0,
        style=None,
    ) -> Tuple[str, LLMUsageInfo]:
        """生成文章草稿（非流式）"""
        profile = style or get_style(None)
        user_prompt = self._build_article_prompt(topic, feedback, revision_count)
        
        messages = [
            SystemMessage(content=profile.article_system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        response = await self.llm.ainvoke(messages)
        usage = self._extract_usage_info(response)
        
        return response.content, usage

    async def stream_write_draft_with_usage(
        self,
        topic: str,
        feedback: str = "",
        revision_count: int = 0,
        on_chunk: Optional[Callable[[str], Any]] = None,
        product_introduction: str = "",
        category: str = "",
        style=None,
        char_limit: int = 0,
    ) -> StreamResult:
        """流式生成文章草稿（带 token 统计）

        char_limit > 0 时把平台字数上限直接写进提示词，让模型一次写到位，
        不要等生成完再截断。
        """
        profile = style or get_style(None)
        user_prompt = self._build_article_prompt(
            topic,
            feedback,
            revision_count,
            product_introduction,
            category,
            char_limit,
        )
        
        messages = [
            SystemMessage(content=profile.article_system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        full_content = ""
        usage = LLMUsageInfo(model=self.model)
        
        async for chunk in self.llm.astream(messages):
            if isinstance(chunk, AIMessageChunk):
                if chunk.content:
                    full_content += chunk.content
                    if on_chunk:
                        on_chunk(chunk.content)
                self._update_usage_from_chunk(chunk, usage)
        
        # 估算 token（如果 API 未返回）
        if usage.total_tokens == 0:
            usage.input_tokens = len(profile.article_system_prompt + user_prompt) // 2
            usage.output_tokens = len(full_content) // 2
            usage.total_tokens = usage.input_tokens + usage.output_tokens
        
        return StreamResult(content=full_content, usage=usage)

    async def fit_draft(
        self,
        article: str,
        target_chars: int,
        style=None,
        attempt: int = 0,
    ) -> Tuple[str, LLMUsageInfo]:
        """把超长的草稿压到目标字数以内。

        平台有硬上限（小红书正文 1000 字），超了发布按钮点不动。
        与其把文案砍成半截，不如让模型自己删重复、保结构地压一遍。
        """
        profile = style or get_style(None)
        target = max(200, int(target_chars))
        retry = "上一版还是超了，这次必须更短。" if attempt else ""
        messages = [
            SystemMessage(content=_FIT_SYSTEM_PROMPT),
            HumanMessage(content=(
                f"平台：{profile.label}\n"
                f"压缩后总字数（含标点、emoji、话题标签）不得超过 {target} 字。{retry}\n"
                f"原文：\n{article}"
            )),
        ]
        response = await self.llm.ainvoke(messages, config={"tags": ["fit_draft"]})
        usage = self._extract_usage_info(response, self.model)
        content = (response.content or "").strip()
        # 模型偶尔会把原文用引号或 ``` 包起来，剥掉
        if content.startswith("```"):
            content = re.sub(r"^```[a-zA-Z]*\n?", "", content)
            content = re.sub(r"\n?```$", "", content).strip()
        return content, usage

    async def extract_visual_points(self, article_content: str) -> Tuple[List[str], LLMUsageInfo]:
        """从文章中提取配图要点"""
        truncated = article_content[:1500] if len(article_content) > 1500 else article_content
        
        messages = [
            SystemMessage(content=_VISUAL_SYSTEM_PROMPT),
            HumanMessage(content=f"文章内容：\n{truncated}")
        ]
        
        response = await self.llm_extract.ainvoke(messages)
        usage = self._extract_usage_info(response, self.model_fast)
        
        # 解析响应，清理编号前缀
        points = []
        for line in response.content.strip().split('\n'):
            line = line.strip()
            if line and not line.startswith('-'):
                cleaned = re.sub(r'^\d+[\.\)]\s*', '', line)
                if cleaned:
                    points.append(cleaned)
        
        return points[:3], usage
    
    def _build_article_prompt(
        self,
        topic: str,
        feedback: str,
        revision_count: int,
        product_introduction: str = "",
        category: str = "",
        char_limit: int = 0,
    ) -> str:
        """构建文章生成的用户提示"""
        if feedback and revision_count > 0:
            base = f"选题：{topic}\n\n第{revision_count}次修订，修改意见：{feedback}\n\n请针对性修改。"
        else:
            base = f"选题：{topic}"
        if char_limit > 0:
            base += (
                f"\n\n字数硬限制：全文（含标点、emoji、结尾话题标签）不超过 {char_limit} 字。"
                "宁可少写一节，也不要写超；结尾必须写完，不许写到一半停住。"
            )
        return self._with_product_facts(base, topic, product_introduction, category)

    def _with_product_facts(
        self,
        base: str,
        product_name: str,
        product_introduction: str,
        category: str,
    ) -> str:
        lines = [base, "", f"产品：{product_name or '未命名'}"]
        if (category or "").strip():
            lines.append(f"品类：{category.strip()}")
        if (product_introduction or "").strip():
            lines.append(
                "产品介绍（事实只许来自这里。介绍里没写的具体事实不要编，"
                "包括规格参数、材质成分、价格优惠、功效数据、适用人群、使用禁忌、保质期和售后资质）："
            )
            lines.append(product_introduction.strip())
        else:
            lines.append(
                "当前没有产品介绍，禁止编造规格参数、材质成分、价格优惠、功效数据、"
                "适用人群、使用禁忌、保质期和售后资质。"
            )
        return "\n".join(lines)

    async def draft_scene_lines(
        self,
        article: str,
        product_name: str,
        category: str,
        count: int,
        style=None,
    ) -> Tuple[List[str], LLMUsageInfo]:
        """为需要生成的配图格子写场景描述。"""
        profile = style or get_style(None)
        usage = LLMUsageInfo(model=self.model_fast)
        if count <= 0:
            return [], usage
        category_line = f"品类：{category}\n" if (category or "").strip() else ""
        messages = [
            SystemMessage(content=profile.scene_system_prompt),
            HumanMessage(content=(
                f"产品：{product_name}\n{category_line}"
                f"需要{count}行。\n正文：\n{(article or '')[:1500]}"
            )),
        ]
        try:
            response = await self.llm_extract.ainvoke(messages)
            usage = self._extract_usage_info(response, self.model_fast)
            lines = []
            content = response.content if isinstance(response.content, str) else ""
            for line in content.strip().split("\n"):
                cleaned = re.sub(r"^\d+[\.\)]\s*", "", line.strip())
                if cleaned:
                    lines.append(cleaned)
            if lines:
                while len(lines) < count:
                    lines.append(lines[-1])
                return lines[:count], usage
        except Exception as exc:
            print(f"[LLM] 场景描述失败: {exc}")
        fallback = (article or product_name or "生活场景")[:120]
        return [fallback] * count, usage


# 单例实例
llm_service = LLMService()
