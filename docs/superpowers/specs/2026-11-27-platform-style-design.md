# 平台风格：小红书 / 抖音 / 微信公众号

日期：2026-11-27  
状态：待评审  
范围：`graph_xiaohongshu` 现有商品帖工作流

这份方案替代 `docs/superpowers/specs/2026-11-26-content-style-design.md`。旧稿里的第三种风格是知乎，配图还走已经卸下的 `extract_visuals → generate_images`。现在的主图是商品检索、选题、写作、审稿、素材匹配和组图。风格只改这一条图里的提示词和配图规则。

## 决定

风格在第一步「选择产品」选定，和产品名一起交给 `POST /api/v1/workflow/start`。点「生成选题」之后，工作流按这份风格取系统提示词。图里不增加「等待选风格」节点。

同一次线程只有一个风格。写入状态之后不能改。要换风格就新建一条工作流。

## 为什么停在选产品，而不是生成选题前再等一次

当前主图：

```
START → retrieve_product → topic_selection → write_draft → human_review
                                                   ↑              │ approve
                                                   └── reject ────┤
                                                                  ▼
                                    match_assets → compose_images → human_image_review
```

选题子图是 `plan_topics → human_select_topic`。`plan_topics` 直接调用模型。第一次 `interrupt` 在标题已经生成之后。

风格要参与写这 5 个标题。标题公式、字数和语气在三个平台上不一样，所以 `content_style` 必须在 `plan_topics` 执行前就在状态里。用户这时还停在第一步，表单上多三个选项即可。

风格也不依赖产品检索的结果。检索只提供产品事实，三个平台共用同一份介绍。因此不把选风格插到 `retrieve_product` 和 `plan_topics` 之间。

图仍编译一次。`get_graph()` 不按风格分叉。节点读 `get_style(state["content_style"])`，换成该档案上的系统提示词、出图模板和配图格子。三条平台边、三张图、三套中断会把选题、审稿和 checkpoint 复制三份，而步骤顺序并没有变。

## 三个风格

| id | 名称 | 选题 | 正文 | 配图 |
| --- | --- | --- | --- | --- |
| `xiaohongshu` | 小红书 | 沿用现在的爆款标题，15 字以内 | 800–1200 字的笔记 | 现有格子：封面、最多 3 张商品或细节、必要时一张场景，总数不超过 6。生成图 3:4 |
| `douyin` | 抖音 | 图文标题，15 字以内，短句 | 300–600 字的图文笔记 | 与小红书相同的配图格子。生成图 3:4 |
| `wechat` | 微信公众号 | 适合订阅号列表的完整句子，22 字以内 | 1200–2200 字的正文，不另写摘要 | 一张 3:4 封面，至多 2 张商品或细节，再加一张 3:4 文内图。总数不超过 4 |

默认是 `xiaohongshu`。请求没带 `content_style`，以及 checkpoint 里没有该字段的旧线程，都按小红书处理。非法值由请求模型拒绝，返回 422，不落到小红书。

三个平台都产出图文：标题、正文、配图。没有短视频、口播或字幕。抖音和小红书的差别在句子长短、语气和画幅。

### 小红书

把 `LLMService` 上现有的选题、正文提示词，以及 `ImageService` 上现有的 3:4 模板和备用提示词，原样挪进档案。`assemble_slots` 现有行为就是小红书的格子规则，现有测试继续针对这份规则。

`draft_scene_lines` 里写死的「小红书配图」句子也挪进档案。

### 抖音

选题：5 个图文标题。15 字以内，口语，句子短。可用一个 emoji。不写书面长标题。

正文：300–600 字的图文笔记。第一段一句话点明这件事，接着 2–4 个短段，每段一个卖点或用法。结尾一句行动号召，再加 3–5 个话题标签。审核页继续渲染这一份 Markdown，不另拆字段。

配图格子与小红书相同。出图提示词要求 3:4 竖图，主体清楚，画面里不渲染文字。有商品实拍时仍作为参考图提交。没有实拍时，`warnings` 追加「没有匹配到商品实拍图」，并保留缺图格子。

文件名前缀：`dy`。

### 微信公众号

选题：5 个标题，句子完整，可以有悬念。不用堆 emoji，最多一个。不用小红书口癖。

正文：一句导语，3–5 个 Markdown 二级标题段，结尾一句可以划线的收束，再加一句「关注 / 在看」。语言比小红书收，比论文松。

正文直接是 Markdown，不另写摘要，也不在审核页单列摘要。三份档案的 `parses_digest` 都是 false。

封面和文内图都用 3:4 竖图，和另外两个平台相同。文件名前缀：`wx`。

## 风格档案

新目录 `app/graph/styles/`。

```
app/graph/styles/base.py
app/graph/styles/xiaohongshu.py
app/graph/styles/douyin.py
app/graph/styles/wechat.py
app/graph/styles/__init__.py
```

```python
@dataclass(frozen=True)
class ImageSlotPlan:
    max_library_body: int
    pad_scene_until: int       # 小红书为 4；抖音为 0，表示不补场景
    require_product_slot: bool
    max_slots: int

@dataclass(frozen=True)
class ContentStyleProfile:
    id: str
    label: str
    description: str
    topic_system_prompt: str
    article_system_prompt: str
    scene_system_prompt: str
    cover_prompt_template: str      # 含 {content}
    scene_prompt_template: str      # 含 {content}
    cover_reference_template: str   # 含 {content}
    scene_reference_template: str   # 含 {content}
    fallback_prompt: str
    reference_fallback: str
    image_plan: ImageSlotPlan
    filename_prefix: str
    parses_digest: bool
```

```python
def get_style(style_id: str | None) -> ContentStyleProfile:
    """None 或空字符串返回小红书。未知 id 抛 ValueError。"""
```

节点不写 `if style == "douyin"`。公众号摘要解析是写作节点里唯一按 `parses_digest` 开关的后处理。

`assemble_slots(assets, plan)` 按 `ImageSlotPlan` 排格子：

1. 有 `cover` 素材就用第一张，否则生成封面。
2. `product` 和 `detail` 按返回顺序收入，不超过 `max_library_body`。
3. `pad_scene_until` 大于 0 且当前张数不足该值时，有 `scene` 素材用第一张，否则生成一张场景图。
4. `require_product_slot` 为真、且第 2 步一张都没有时，追加 `role=product, source=missing`。
5. 截断到 `max_slots`。

小红书的计划是 `max_library_body=3`、`pad_scene_until=4`、`require_product_slot=True`、`max_slots=6`，结果与现在的 `assemble_slots` 一致。抖音是 `1 / 0 / False / 2`。公众号是 `2 / 当前封面和正文图之后仍要一张场景 / True / 4`。公众号的 `pad_scene_until` 取一个足够大的数，使封面和商品图之后总会再要一张场景；实现时用 `99`，再被 `max_slots=4` 截断。

`compose_images` 对 `role=cover` 的生成格使用封面模板，其余生成格使用场景模板。有参考图时用对应的 reference 模板。保存文件时把 `filename_prefix` 传给 `ImageService`。图片接口的 `size` 继续是已经在用的 `"2K"`，画幅写在提示词里。

## 状态与接口

`AgentState` 增加：

```python
content_style: str
article_meta: Dict[str, str]
```

`INITIAL_STATE` 里 `content_style` 为 `"xiaohongshu"`，`article_meta` 为 `{}`。

`StartWorkflowRequest` 增加：

```python
content_style: Literal["xiaohongshu", "douyin", "wechat"] = "xiaohongshu"
```

`start_workflow` 把它放进 `initial_input`。`workflow_started` 用已有的 `**kwargs` 带上 `content_style`。恢复接口不接收风格。

`ThreadInfo` 增加 `content_style: str = ""`。列表从 checkpoint 读取，空值在接口层填成 `xiaohongshu`。

`GET /workflow/state/{thread_id}` 的 `values` 已是整包状态，带上新字段即可。

产品介绍的检索条件继续是 `platform=xiaohongshu`。这个字段表示产品目录，不随发布风格改变。同一份介绍可以写出三种稿。

`POST /api/v1/image/generate` 增加同一个 `content_style`，默认 `xiaohongshu`。保留 `optimize_for_xhs`：请求没写 `content_style` 时，`optimize_for_xhs=true` 用小红书档案，`false` 使用原始 prompt。两者都写了时以 `content_style` 为准。

`plan_topics`、`stream_write_draft_with_usage`、`draft_scene_lines` 增加风格参数。系统提示词从档案读。`LLMService` 上的三份平台提示词常量删除，避免两处文案以后不一致。用户消息仍只追加产品事实，平台规则不写进用户消息。

## 前端

第一步，产品名上方放三个单选，默认小红书：

- 小红书：短标题、口语笔记、竖版配图
- 抖音：短句图文、竖版配图
- 微信公众号：列表标题、长文、横版封面

`handleStart` 把 `contentStyle` 放进 `streamStartWorkflow` 的请求体。进入选题页之后，这一组单选不再出现。

第一步之后的信息条增加「发布风格」。值来自本次选择；从历史恢复时来自 `values.content_style`，空则显示小红书。

步骤名保持「选择产品、选择选题、审核文案、审核配图、完成」。各步说明按风格换文案：

| 步骤 | 小红书 | 抖音 | 公众号 |
| --- | --- | --- | --- |
| 选题 | 选一个能卖的标题 | 选一个短标题 | 选一个适合列表的标题 |
| 审文案 | 通过后进入配图 | 通过后进入配图 | 通过后进入封面和文内图 |
| 审配图 | 整组通过就完成 | 整组通过就完成 | 封面和文内图通过就完成 |
| 完成 | 这条笔记可以发出去了 | 这条图文可以发出去了 | 这篇推文可以贴进后台了 |

侧边栏在线程标题下显示风格名称。

导出的 HTML 仍是一份文档：标题、正文、图片。三个平台的图片都是 3:4。文件名仍用标题。

完成提示按风格说「笔记已完成」「图文已完成」「推文已完成」。

## 文件

| 文件 | 改动 |
| --- | --- |
| `app/graph/styles/*` | 新建档案、格子计划和注册表 |
| `app/graph/state.py` | `content_style`、`article_meta` |
| `app/graph/images.py` | `assemble_slots` 接收 `ImageSlotPlan` |
| `app/services/llm_service.py` | 三个写作相关方法接收档案 |
| `app/services/image_service.py` | 按模板和前缀出图 |
| `app/graph/nodes/planner.py` | 把风格传给选题 |
| `app/graph/nodes/writer.py` | 把风格传给写作；公众号解析摘要 |
| `app/graph/nodes/visualizer.py` | 组图和场景描述读档案 |
| `app/api/v1/workflow.py` | 启动入参、线程列表、启动日志 |
| `app/api/v1/image.py` | `content_style`，兼容 `optimize_for_xhs` |
| `frontend/src/App.vue` | 风格单选、说明文案、摘要、导出比例 |
| `frontend/src/api.js` | 启动请求带 `content_style` |
| `frontend/src/style.css` | 风格单选 |
| `README.md` | 启动请求示例加上 `content_style` |

`workflow.py` 的边、中断和子图不动。`app/graph/knowledge.py` 的检索过滤不动。

## 测试

1. `get_style(None)`、`get_style("")`、`get_style("xiaohongshu")` 返回小红书。`get_style("douyin")`、`get_style("wechat")` 返回对应档案。`get_style("zhihu")` 抛 `ValueError`。
2. 三份档案的 `id` 不重复。三份 `parses_digest` 都是 false。公众号正文提示词不含单独的「摘要：」行。
3. 现有 `assemble_slots` 用例改为显式传入小红书计划，断言保持不变。抖音使用同一套格子。公众号无素材时是待生成封面、待生成场景、一个缺图商品格。
4. 三种风格都不从正文里拆摘要。
5. 同一句场景描述套模板后，三个平台都含「3:4」，不含「9:16」「16:9」「2.35:1」。抖音和公众号的模板不含「小红书」。
6. 用 TestClient 调启动接口：不传 `content_style` 时，写入图的初始状态是 `xiaohongshu`；`content_style` 为 `zhihu` 时返回 422。模型和出图用假实现。

## 本期不做

- 把稿件发到小红书、抖音或微信后台。
- 生成短视频、配音或字幕文件。
- 一个线程里切换风格，或一次生成三个版本。
- 在 `plan_topics` 前增加选风格的 `interrupt`。
- 按风格拆工作流的边，或按风格各编译一张图。
- 按风格改知识库的 `platform` 过滤。
- 按平台改图片接口的像素 `size`。
- 三套手机预览壳。
- 重命名包目录 `graph_xiaohongshu`。

## 验收

1. 第一步可以选三个风格，默认小红书。不选时，选题和正文仍是现在的小红书语气，配图格子与现在一致。
2. 选抖音后，选题是 15 字以内的短标题，正文是 300–600 字的图文笔记，配图格子与小红书相同，生成图提示词含「3:4」。提示词里不出现短视频、口播、字幕。
3. 选公众号后，审核页只有正文，没有单独的摘要框；生成图和页面展示都是 3:4 竖图。
4. 刷新或从侧边栏打开旧线程，风格仍在。旧数据没有该字段时显示小红书。
5. 进入选题页之后不能改风格。新建工作流可以重新选。
