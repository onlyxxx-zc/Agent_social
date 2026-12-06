# 内容风格：小红书 / 知乎 / 微信公众号

日期：2026-11-26  
状态：待评审  
范围：`graph_xiaohongshu` 现有内容生成工作流

## 目标

用户在启动一次内容生成时选择发布风格。同一次工作流只服务一个风格，选题、正文、配图描述、出图提示词都按该风格生成。

三个风格：

| id | 名称 | 读者预期 |
| --- | --- | --- |
| `xiaohongshu` | 小红书 | 短标题、口语、emoji、竖版氛围图 |
| `zhihu` | 知乎 | 判断或提问式标题、论证清楚的长回答、信息图 |
| `wechat` | 微信公众号 | 可转发的标题、独立摘要、导语加分段正文、横版封面 |

默认值是 `xiaohongshu`。未传风格的旧客户端、以及 checkpoint 里没有该字段的历史线程，都按小红书处理。

## 已确认的现状

风格没有独立字段，写在提示词常量里：

- `app/services/llm_service.py`：`TOPIC_SYSTEM_PROMPT`、`ARTICLE_SYSTEM_PROMPT`、`VISUAL_SYSTEM_PROMPT` 全部按小红书爆款来写。
- `app/services/image_service.py`：`XHS_STYLE_PROMPT` 要求 3:4 竖版和小红书氛围；`generate_images(optimize_for_xhs=True)`。
- `app/graph/state.py` 的 `AgentState` 只有 `topic_direction`，没有风格。
- `POST /api/v1/workflow/start` 的 `StartWorkflowRequest` 只有 `topic_direction`。
- 前端步骤 0（`frontend/src/App.vue`）只有主题输入框。`streamStartWorkflow` 也只提交主题。
- 图是单例：`get_graph()` 编译一次。风格必须放进状态，不能按风格各编译一张图。

主图拓扑保持不变：

```
START → topic_selection → write_draft → human_review
              ↑                              │ approve
              └──────── reject ──────────────┤
                                             ▼
                              extract_visuals → generate_images → END
```

人工选题和人工审稿继续存在。本期不接三个平台的发布接口。

## 方案比较

### 方案 A：风格档案 + 同一张图（采用）

新增只读的风格档案。启动时把 `content_style` 写入 `AgentState`。选题、写作、配图三个节点按档案取提示词和张数。图的边不拆。

适合现在的差异：三个平台的差别在标题公式、篇幅、语气、配图张数和画幅，控制流相同。加第四个平台时新增一份档案，并在启动接口的枚举里登记。

### 方案 B：每个平台一张 LangGraph

三套图、三套中断和审核。平台以后若要完全不同的步骤（例如知乎去掉配图、公众号加排版节点），扩展最自由。当前会把选题中断、审稿、指标、checkpoint 复制三份，而差异还集中在提示词。本期不采用。

### 方案 C：一个大提示词里塞平台名

系统提示词留一份，运行时拼一段「你现在为某某平台写作」。改动最小。标题字数、摘要、配图张数和画幅仍散落在各节点的 if 里，档案边界会重新糊掉。本期不采用。

## 行为约定

1. 风格在 `POST /workflow/start` 选定，写入状态后不可改。要换风格就新建工作流。中途改风格会让已生成的选题和正文对不上。
2. 一次线程只有一个风格。
3. 正文统一仍是 Markdown，审核页继续展示这一份正文。
4. 只有公众号多一个可复制字段：`article_meta.digest`（摘要）。小红书的话题标签留在正文末尾，不单拆字段。
5. 三个风格都走配图。张数和画幅按档案，不新增「跳过配图」分支。
6. 图片接口的 `size` 本期继续用已经在用的 `"2K"`。画幅写进提示词。Seedream 对自定义宽高的限制还没在本项目验证，像素尺寸不进本期。
7. 历史线程缺少 `content_style` 时视为 `xiaohongshu`。
8. 非法风格值返回 400，不静默落到小红书。缺省（请求没带该字段）才落到小红书。

## 风格档案

新目录 `app/graph/styles/`。

```
app/graph/styles/base.py          # ContentStyleProfile
app/graph/styles/xiaohongshu.py
app/graph/styles/zhihu.py
app/graph/styles/wechat.py
app/graph/styles/__init__.py      # 注册表与 get_style()
```

```python
@dataclass(frozen=True)
class ContentStyleProfile:
    id: str
    label: str
    description: str
    topic_system_prompt: str
    article_system_prompt: str
    visual_system_prompt: str
    image_prompt_template: str       # 含 {content}
    cover_image_prompt_template: str # 第一张；可与上面相同
    fallback_image_prompts: tuple[str, ...]
    image_count: int
    image_filename_prefix: str
    parses_digest: bool
```

```python
def get_style(style_id: str | None) -> ContentStyleProfile:
    """None 或空字符串 → 小红书。未知 id → ValueError。"""
```

节点只通过 `get_style(state.get("content_style"))` 取档案，不在节点里写平台分支。公众号摘要解析是唯一按 `parses_digest` 开关的后处理，放在写作节点。

### 小红书 `xiaohongshu`

沿用现在的爆款规则，从 `LLMService` 类属性挪到档案。

- 选题：5 个标题。数字痛点、悬念、情绪、身份、对比。20 字以内，口语，可用 emoji。
- 正文：800–1200 字。开头用故事、问题或数据。口语，适度 emoji。小标题分段。结尾用提问引导评论。Markdown。
- 配图：3 张。第一张是封面。视觉描述是场景、色彩、风格，不写画面里的文字。
- 出图提示词：高质感、明亮或治愈、3:4 竖版。失败回退仍用现在的三条生活场景提示词。
- 文件名前缀：`xhs`。
- `parses_digest`：false。

### 知乎 `zhihu`

- 选题：5 个标题。问句（「为什么……」「如何看待……」）或判断句。15–40 字。不用 emoji，不用「绝了」「救命」。像值得打开的问题，而不是广告口号。
- 正文：1800–3000 字。第一段给结论。之后用 Markdown 二级标题分段，每段有论点、理由和可核对的例子。语气克制，第二人称少用。结尾用一句收束，不引导「评论区扣 1」。不使用 emoji。
- 配图：2 张。信息图或示意插画，16:9，扁平、留白、标注感用图形表达，画面里不渲染文字。不要生活照和 ins 氛围。
- 出图提示词：干净的信息图或概念插画，冷色或低饱和，16:9 横版。
- 回退提示词示例方向：流程图式扁平插画、对比结构示意图、抽象数据场景。各一条，且不含「小红书」。
- 文件名前缀：`zhihu`。
- `parses_digest`：false。

### 微信公众号 `wechat`

- 选题：5 个标题。适合转发和订阅号列表。22 字以内。可以有悬念，句子完整。不用堆 emoji，最多一个。不用小红书口癖。
- 正文：1200–2200 字。结构固定为：一句导语、3–5 个小标题段、结尾一句可被划线的收束，再加「关注 / 在看」式的轻量行动号召（一句话，不写成长段营销）。语言是书面口语，比知乎松，比小红书收。
- 摘要：模型在正文前单独输出一行，供运营粘贴到公众号「摘要」。推荐不超过 54 字（列表里大致能看全），硬上限 120 字。摘要不是正文的第一段复制粘贴，要能独立说明这篇讲什么。
- 模型输出约定（仅公众号）：

```text
摘要：<一行>
正文：
<Markdown 正文>
```

「摘要：」和「正文：」各占标签行，摘要内容在同一行。正文从「正文：」的下一行开始。

- 配图：3 张。第一张是封面横图，提示词要求约 2.35:1 的宽幅场景，主体居中偏上，底部留空，避免重要内容贴边。后两张是文内配图，16:9，编辑部配图而不是自拍生活照。
- 封面和文内用档案里的两个模板。`generate_images` 对第 0 张用 `cover_image_prompt_template`，其余用 `image_prompt_template`。
- 文件名前缀：`wx`。
- `parses_digest`：true。

解析规则写在写作节点，失败不让工作流报错：

1. 匹配开头的 `摘要[:：]\s*(.+)`，取第一行，截断到 120 字，写入 `article_meta["digest"]`。
2. 正文取 `正文[:：]` 之后的全部文本，去掉首尾空白，写入 `article_content`。
3. 任一标签缺失：`article_content` 保留模型原文，`article_meta["digest"]` 为 `""`。状态仍是 `draft_generated`。
4. 流式阶段照常把 token 推给前端。`done` 事件里的 `article_content` 已是去头之后的正文，摘要在 `article_meta`。

## 状态与接口

`AgentState` 增加：

```python
content_style: str          # "xiaohongshu" | "zhihu" | "wechat"
article_meta: Dict[str, str]
```

`INITIAL_STATE`：`content_style` 为 `"xiaohongshu"`，`article_meta` 为 `{}`。

`StartWorkflowRequest`：

```python
topic_direction: str          # 现有约束不变
content_style: Literal["xiaohongshu", "zhihu", "wechat"] = "xiaohongshu"
```

`start_workflow` 把这两个字段放进 `initial_input`。响应不新增字段；风格已经在后续 `values` 里。日志 `workflow_started` 带上 `content_style`。

`ThreadInfo` 增加 `content_style: str = ""`。列表查询从 checkpoint values 读取；空值在接口层填成 `xiaohongshu`，侧边栏能直接显示。

`GET /workflow/state/{thread_id}` 的 `values` 已是整包状态，带上新字段即可，响应模型不用改。

图片测试接口 `POST /api/v1/image/generate`：

- 新增 `content_style`，与工作流同一枚举，默认 `xiaohongshu`。
- 保留 `optimize_for_xhs`。请求没写 `content_style` 时：`optimize_for_xhs=true` 用小红书档案，`false` 使用原始 prompt、不套风格模板。
- 两者都写了时以 `content_style` 为准。

`ImageService.generate_single_image` / `generate_images` 的 `optimize_for_xhs: bool` 改为接收风格 id 或档案。封面与文内模板的选择放在 `generate_images`：下标 0 用封面模板。

## 调用链

```
前端选择风格 + 主题
        │
        ▼
POST /workflow/start
content_style 写入 checkpoint
        │
        ▼
plan_topics_node
get_style → topic_system_prompt
        │
        ▼
write_draft_node
get_style → article_system_prompt
公众号再解析摘要
        │
        ▼
extract_visuals_node
get_style → visual_system_prompt（提示词里写明张数）
结果切片到 image_count
        │
        ▼
generate_images_node
按档案套封面模板 / 文内模板，前缀用档案的 image_filename_prefix
```

`llm_service.plan_topics`、`stream_write_draft_with_usage`、`write_draft`、`extract_visual_points` 增加 `style: ContentStyleProfile` 参数。系统提示词从档案读，不再读类上的三份常量。类上的三份常量删除，避免两处文案以后不一致。

`_build_article_prompt` 保持「选题 + 可选修订意见」，不把平台规则再写一遍。平台规则只在 system prompt。

`extract_visual_points` 在解析行之后执行 `points[:style.image_count]`。

## 前端

步骤 0 在主题输入上方放三个单选卡片，默认小红书：

- 小红书：短标题、口语、竖版配图
- 知乎：问答式长文、信息图
- 微信公众号：标题、摘要、横版封面

`handleStart` 把 `contentStyle` 传给 `streamStartWorkflow`。`api.js` 的 `startWorkflow` 和 `streamStartWorkflow` 的请求体增加 `content_style`。

步骤 1 及之后的信息条增加「发布风格：小红书 / 知乎 / 微信公众号」。值来自本次选择；从历史恢复时来自 `values.content_style`，空则显示小红书。

审核页：`article_meta.digest` 非空时，在正文上方显示只读摘要框，方便复制到公众号后台。摘要为空时不显示这个框。

流式写作时，屏幕上会先出现模型原文（公众号包含「摘要：」那一行）。`applyReviewResult` 在 `done` 时用 `values.article_content` 覆盖打字机缓冲，这个覆盖要保留，并同时把 `values.article_meta` 写入页面状态。覆盖之后正文里不再有摘要行。驳回重写走同一条覆盖。

侧边栏线程标题下用档案的 `label` 显示风格。列表接口已经返回 `content_style`。

本期不做三个平台各自的手机预览壳。审核区仍然是 Markdown 正文加配图列表。

## 文件

| 文件 | 改动 |
| --- | --- |
| `app/graph/styles/*` | 新建档案与注册表 |
| `app/graph/state.py` | `content_style`、`article_meta` |
| `app/services/llm_service.py` | 方法接收档案；删除类上的平台提示词 |
| `app/services/image_service.py` | 按档案套模板和文件名前缀 |
| `app/graph/nodes/planner.py` | 把风格传给选题 |
| `app/graph/nodes/writer.py` | 把风格传给写作；公众号解析摘要 |
| `app/graph/nodes/visualizer.py` | 配图描述和出图都读档案 |
| `app/api/v1/workflow.py` | 启动入参、线程列表字段、启动日志 |
| `app/api/v1/image.py` | `content_style`，兼容 `optimize_for_xhs` |
| `frontend/src/App.vue` | 风格卡片、信息条、摘要框、历史回填 |
| `frontend/src/api.js` | 启动请求带 `content_style` |
| `frontend/src/style.css` | 风格卡片 |
| `README.md` | 启动请求示例加上 `content_style` |

`workflow.py` 的边、中断、子图结构不动。

## 测试

项目里还没有自动化测试目录。本期用可单测的纯函数兜住风格边界，不要求把 LangGraph 整图跑起来。

建议放在 `graph_xiaohongshu/tests/`：

1. `get_style(None)`、`get_style("")`、`get_style("xiaohongshu")` 返回小红书档案。`get_style("wechat")`、`get_style("zhihu")` 返回对应档案。`get_style("douyin")` 抛 `ValueError`。
2. 三份档案的 `id` 不重复；`image_count` 分别为 3、2、3；只有公众号 `parses_digest` 为 true。
3. 摘要解析：标准「摘要 / 正文」拆成 digest 和正文；缺标签时正文等于原文、digest 为空；摘要超过 120 字被截断。
4. 出图提示词：给定同一句视觉描述，小红书结果含「3:4」，知乎结果含「16:9」且不含「小红书」，公众号第一张含「2.35:1」、第二张含「16:9」。

接口用现有应用的 TestClient 或等价调用测两条：缺省 `content_style` 时启动入参落到小红书；`content_style=douyin` 返回 400。LLM 和出图用假实现，不打外部 API。

## 本期不做

- 把稿件发到小红书、知乎或微信后台。
- 一个线程里切换风格，或一次生成三个版本。
- 知乎专栏 / 想法、公众号多图文、小红书图文封面排版器。
- 按平台改图片接口的像素 `size`。
- 重命名包目录 `graph_xiaohongshu`。
- 三套手机预览 UI。

## 验收

1. 启动时可选三个风格，默认小红书。不选风格时，选题和正文仍是现在的小红书语气。
2. 选知乎后，选题是问句或判断句，正文明显长于小红书稿，配图为 2 张横版信息图提示词。
3. 选公众号后，审核页能看到独立摘要，正文不含「摘要：」那一行；第一张图的提示词是宽幅封面，后两张是 16:9。
4. 刷新或从侧边栏打开旧线程，风格仍在，旧数据没有该字段时显示小红书。
5. 工作流中途不能改风格。新建工作流可以重新选。
