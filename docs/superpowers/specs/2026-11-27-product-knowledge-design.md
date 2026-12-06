# 商品帖：知识库与素材库接口

日期：2026-11-27  
状态：待实现（定稿）  
范围：`graph_xiaohongshu` 现有小红书工作流，支持多品类商品。平台仍只有小红书。不建素材库系统。

知识库只放产品介绍。不放优秀文章，也不从旧帖里学标题或口气。小红书的写法仍由现有系统提示词规定。

品类是可选的自由文本，不是类目树。一份介绍对应一个在售商品。系统不预设卖什么，也不按行业分图。

## 目标

运营输入或选择产品。系统按该产品的介绍生成标题，人选一个。正文按选定标题和同一份产品介绍来写。配图按文案摘要生成这个商品所处场景的氛围图，商品图从预留的素材库接口取。素材库没有图时，这一格留空，不用模型补一张假商品图。

人仍然停在两处：选标题、审正文。产品介绍在线程开始时检索一次。选题、写作和驳回重写都用这份结果。

## 已确认的现状

主图现在是：

```
START → topic_selection → write_draft → human_review
              ↑                              │ approve
              └──────── reject ──────────────┤
                                             ▼
                              extract_visuals → generate_images → END
```

驳回目前只回到 `write_draft`，不能退回重选标题。本方案保持这条回路。若以后要重选标题，回路放在 `retrieve_product` 之后，不重新查库。

选题子图是 `plan_topics → human_select_topic`。`plan_topics` 只读 `topic_direction`。写作只读 `selected_topic` 和驳回意见。配图把视觉要点全部交给 Seedream 生成。`app/services/image_service.py` 的风格示例里写了美食、穿搭、家居，实现时去掉。

相关代码：

- 状态：`app/graph/state.py` 的 `AgentState`、`INITIAL_STATE`
- 图：`app/graph/workflow.py` 的 `build_workflow_graph`、`get_compiled_graph`
- 选题子图：`app/graph/subgraphs/topic_selection.py`
- 节点：`app/graph/nodes/planner.py`、`writer.py`、`visualizer.py`
- 提示词：`app/services/llm_service.py`
- 出图：`app/services/image_service.py`
- 启动接口：`POST /api/v1/workflow/start`，请求体只有 `topic_direction`
- 持久化：`app/graph/utils.py` 的 `AsyncPostgresSaver`，编译时没有挂 Store
- 前端第一步：`frontend/src/App.vue` 的主题输入，`frontend/src/api.js` 的 `streamStartWorkflow`

图是单例，编译一次。新产品字段放进状态，不按产品或品类各编译一张图。

环境里已经安装的 Store 是 `langgraph.store.postgres.AsyncPostgresStore`。语义检索要 pgvector，建库时调用 `await store.setup()`。节点函数只要声明 `store` 关键字参数，编译进图的 Store 会注进去。

## 两份资料分开

| 资料 | 存在哪 | 谁读 | 用来做什么 |
| --- | --- | --- | --- |
| 产品介绍 | LangGraph Store | 选题、写作、生图提示词 | 这个商品的事实。介绍里写了什么就算什么，不拆成固定字段表 |
| 商品图 | 素材库接口 | 出图节点 | 真实商品图。本期接口是空实现 |

Store 只存自由文本分段。商品图的文件、权限和产品绑定留在现有素材库。口气和结构不从知识库学习。

## 目标图

检索放在主图上，不放进选题子图。子图单独编译时拿不到父图的 Store。

```
START → retrieve_product → topic_selection → write_draft → human_review
                                                   ↑              │ approve
                                                   └── reject ────┤
                                                                  ▼
                                                   match_assets → compose_images → END
```

`topic_selection` 内部仍是 `plan_topics → human_select_topic`。`plan_topics` 和 `write_draft` 都读 `product_context`。

`retrieve_product` 若发现 `product_context` 已有内容，直接返回空更新。

`extract_visuals` 和 `generate_images` 不再挂到主图。函数可以留在原文件里。

## 状态

`AgentState` 增加这些字段。旧字段保留。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `product_name` | `str` | 运营输入或点选的产品名 |
| `product_id` | `str` | 素材库和知识库用的产品编号。可空 |
| `source_id` | `str` | 下拉选中已有介绍时带入的文档编号。可空 |
| `product_context` | `list[RetrievedHit]` | 本次产品介绍分段。本线程内不覆盖 |
| `matched_assets` | `list[AssetImage]` | 素材库返回的候选图，交给 `compose_images` |
| `post_images` | `list[PostImage]` | 带来源的最终配图 |
| `warnings` | `list[str]` | 非致命提示，例如单张图失败、素材库超时。不进入失败页 |
| `topic_direction` | `str` | 继续等于 `product_name`，历史列表不用改字段 |

`image_urls` 仍是 `post_images` 里 `url` 非空的列表，按展示顺序。

```python
class RetrievedHit(TypedDict):
    key: str
    title: str
    text: str
    product_id: str
    category: str
    chunk_index: int
    score: float | None

class PostImage(TypedDict):
    role: Literal["cover", "product", "detail", "scene"]
    source: Literal["library", "generated", "missing"]
    url: str           # missing 时为 ""
    asset_id: str      # 生成图和缺图为 ""
```

`AssetImage` 定义在 `app/graph/assets.py`，由 `app/graph/state.py` 引入。

`INITIAL_STATE` 补空字符串和空列表。checkpoint 里没有新字段时，节点用 `.get` 的默认值，按「没有产品介绍」写作。

只保证新启动的线程。不迁移旧 checkpoint。

## Store

命名空间固定为 `("kb", "xiaohongshu")`。全公司一份目录，不按登录用户拆。用户隔离只作用于工作流线程。

一条记录的 `value`。下面的产品名和品类只是一条示例，目录里会有很多商品：

```python
{
    "text": "产品介绍的这一段",
    "search_text": "品类：家居服\n产品名：云感睡衣\n产品介绍的这一段",
    "platform": "xiaohongshu",
    "product_id": "",
    "product_name": "云感睡衣",
    "category": "家居服",       # 可空自由文本，空字符串表示没填
    "title": "云感睡衣",
    "source_id": "uuid",       # 同一份介绍的各段相同
    "chunk_index": 0,
    "created_at": "2026-11-27T06:00:00Z",
}
```

向量嵌入 `search_text`，不嵌入 `text`。`category` 非空时，`search_text` 为 `品类：{category}\n产品名：{product_name}\n{分段正文}`。`category` 为空时省略品类行。拼进提示词时只用 `text`。

`platform`、`product_id`、`product_name`、`category`、`source_id` 放在 `value` 顶层，给 `asearch` 的 `filter` 用。

Store 在 `app/main.py` 的 `lifespan` 里打开和关闭，跟现有 checkpointer 一样，不在模块导入时连库。连接池可以与 `AsyncPostgresSaver` 共用，或由 `AsyncExitStack` 持有。`await store.setup()` 在启动时执行一次。

```python
embeddings = OpenAIEmbeddings(
    model=settings.embedding_model,
    base_url=settings.embedding_base_url,
    api_key=settings.embedding_api_key,
    check_embedding_ctx_length=False,
)

AsyncPostgresStore.from_conn_string(
    settings.postgres_uri,
    index={
        "dims": settings.embedding_dims,
        "embed": embeddings,
        "fields": ["search_text"],
    },
)
```

`EMBEDDING_MODEL` 若配置，必须是 Ark 文本 `/embeddings` 支持的模型。未配置时 Store 只做编号和名称的精确匹配，不启用向量索引，服务仍可启动。配置了模型但 Postgres 没有 `vector` 扩展时，知识库标记为不可用，主工作流继续。

| 变量 | 作用 |
| --- | --- |
| `EMBEDDING_MODEL` | 文本向量模型名 |
| `EMBEDDING_DIMS` | 与该模型输出维数一致 |
| `EMBEDDING_BASE_URL` | 默认同 `LLM_BASE_URL` |
| `EMBEDDING_API_KEY` | 默认同 `LLM_API_KEY` |
| `EMBEDDING_SCORE_THRESHOLD` | 语义检索最低分，默认 `0.55`，上线前按实测调整 |

`get_compiled_graph` 改为 `workflow.compile(checkpointer=checkpointer, store=store)`。

## 检索规则

一份产品介绍对应一个 `source_id`。选题和写作读同一份。

1. `source_id` 非空：按 `platform=xiaohongshu` 且 `source_id` 精确过滤，最多 20 段。命中即用。
2. 否则 `product_id` 非空：按 `platform` 且 `product_id` 精确过滤，分页拉全。若有多个 `source_id`，只留 `created_at` 最新的一份，最多 20 段。命中后不再做语义补全。
3. 前两步未命中：按 `platform` 且 `product_name` 精确过滤。只有一份 `source_id` 时使用它。有多份时不挑选，`product_context` 置空，`warnings` 写明有多份同名介绍。
4. 生成标题和正文不使用语义检索来选定产品。名称搜索只用于资料下拉的包含匹配。
5. 选定分段按 `chunk_index` 升序拼接 `text`。进入提示词最多 4000 字，超出从末尾截断，并写入 `warnings`。

知识库为空、未达阈值或检索抛错时，`product_context` 为空列表，工作流继续。`error` 不因此置位。检索异常写入日志和 `warnings`。

## 提示词

实现前复核 `app/services/llm_service.py` 的系统提示词：只保留小红书的标题、分段、口语和结尾要求，去掉针对单一品类的话术。

用户消息只追加产品介绍。`category` 非空时多一行品类。

```text
产品：{product_name}
品类：{category}

产品介绍（事实只许来自这里。介绍里没写的具体事实不要编，包括规格参数、材质成分、价格优惠、功效数据、适用人群、使用禁忌、保质期和售后资质）：
{product_introduction}
```

`product_introduction` 为空时，用户消息写明：当前没有产品介绍，禁止编造规格参数、材质成分、价格优惠、功效数据、适用人群、使用禁忌、保质期和售后资质。

写作用户消息在选题和驳回意见之外追加同一块。

`plan_topics` 和 `stream_write_draft_with_usage` 增加可选参数 `product_introduction` 和 `category`。不传时行为与现在一致。

## 配图

`match_assets` 调用素材库，结果写入 `matched_assets`。素材库异常时捕获，列表置空，`warnings` 追加一句，工作流继续。

`compose_images` 读取 `matched_assets`，用 `assemble_slots` 决定每一格来源。只有需要生成的格子调用 `ImageService`。

协议在 `app/graph/assets.py`：

```python
class AssetImage(TypedDict):
    asset_id: str
    url: str
    role: Literal["cover", "product", "detail", "scene"]
    product_id: str

class AssetLibrary(Protocol):
    async def search_images(
        self, *, product_id: str, product_name: str, limit: int = 6
    ) -> list[AssetImage]: ...
```

`EmptyAssetLibrary.search_images` 返回 `[]`。`get_asset_library()` 现在固定返回它。以后只换这个工厂。

组图顺序就是展示顺序，总数不超过 6：

1. `role` 为 `product` 或 `detail` 的素材，按返回顺序最多 3 张，`source=library`。
2. 有 `cover` 则用第一张做封面，插到最前。没有则生成一张封面，插到最前。
3. 此时不足 4 张：有 `scene` 素材就用第一张放在最后；没有再生成一张场景图放在最后。
4. 一张 `product` 或 `detail` 都没有时，追加 `role=product, source=missing, url=""`。封面和场景仍可生成。

生图提示词分两层：

- 由已审定正文、`product_name` 和命中记录里的 `category` 推导场景、色调和构图。不写死某一个行业的画风。
- 固定要求 3:4 竖图和小红书生活质感，并写明：只生成与文案匹配的使用场景或光影，画面里不要出现商品本体、外包装、商标、吊牌和清晰可读的文字。

单格生成失败时，该格改为 `source=missing`。整条工作流仍 `completed`。缺图原因写入 `warnings`，不写入 `error`。

`visual_points` 只存实际送给模型的生成提示词。素材库原图不另写视觉描述。

## 知识库接口

路由 `app/api/v1/knowledge.py`，前缀 `/api/v1/knowledge`，沿用现有登录依赖。

`POST /items`

```json
{
  "title": "云感睡衣",
  "text": "面料为……适合……禁止宣称医疗功效。",
  "product_id": "",
  "product_name": "云感睡衣",
  "category": "家居服"
}
```

`platform` 由服务端写成 `xiaohongshu`。`title`、`text`、`product_name` 必填。`text` 去掉首尾空白后至少 20 个字符，否则 400。`product_id` 和 `category` 可空，写入前去掉首尾空白。

`product_id` 非空时，先写入新的 `source_id`，成功后再删除该编号下的旧分段。

切段按这个顺序：

1. 把 `\r\n` 和 `\r` 收成 `\n`，去掉首尾空白。
2. 按空行拆段，丢掉空段。
3. 单段超过 800 字时，按 800 字切开，相邻段重叠 80 字，步长 720。
4. 短段按顺序合并，段间用 `\n\n` 连接，合并后不超过 800 字。
5. 每段一条记录，共用新的 `source_id` 和同一个 `created_at`。`chunk_index` 从 0 起。同时写入 `search_text`。

Store 的 key 是 `{source_id}:{chunk_index}`。

`GET /items?q=&category=&product_id=&limit=20&offset=0`

- 传了 `product_id` 或 `category` 时，放进 `asearch` 的 `filter`。分页每次 `limit=200`，直到拉完，再按 `source_id` 聚合。
- 传了 `q` 时，在聚合后的摘要上对 `product_name`、`title`、`product_id` 做不区分大小写的包含匹配。当前规模在应用层过滤，不另建表。
- 按 `created_at` 倒序。`limit` 默认 20，最大 100。

```json
{
  "total": 42,
  "items": [
    {
      "source_id": "uuid",
      "title": "云感睡衣",
      "product_id": "SKU-001",
      "product_name": "云感睡衣",
      "category": "家居服",
      "chunk_count": 3,
      "created_at": "2026-11-27T06:00:00Z"
    }
  ]
}
```

`DELETE /items/{source_id}` 按 `platform` 和 `source_id` 分页拉全部分段。没有则 404。有则逐条 `adelete`。

## 工作流接口

`StartWorkflowRequest` 增加 `product_name`，以及可选的 `product_id`、`source_id`。

只传了原来的 `topic_direction` 时，把它当作 `product_name`。两个都传时以 `product_name` 为准。两者都空则 400。

```python
product_name = 解析结果
product_id = request.product_id or ""
source_id = request.source_id or ""
topic_direction = product_name
```

工作流状态返回增加 `product_name`、`product_id`、`source_id`、`product_context`、`post_images`、`warnings`。`product_context` 只返回 `title`、`product_id`、`category`。

线程列表仍显示 `topic_direction`，因此历史标题是产品名。

## 前端

第一步是可搜索的输入，也允许直接打字：

- 输入时防抖请求 `GET /api/v1/knowledge/items?q=关键词&limit=10`。下拉显示产品名、品类和编号。
- 点中一项就回填 `product_name`、`product_id` 和 `source_id`。
- 用户再改产品名文本时，清空 `source_id`。
- 库里没有的商品可以只填名字提交。产品编号仍是可选项。

选题页和审稿页列出本次产品介绍的标题。有品类就带上品类。没有命中时显示「这次没有命中产品介绍」。

完成页每张图标注「素材库」或「生成」。`source=missing` 显示「未匹配到商品实拍图」，不渲染破损图片，并可以在前端隐藏这一格。`warnings` 非空时，完成页顶部用一条提示，页面仍是完成态。

侧栏「资料」不进入四步工作流：

- 表单有标题、产品名、品类、产品编号、介绍正文，提交到 `POST /items`。
- 列表可以按关键词和品类筛选、分页、删除。

## 文件

新增：

- `app/graph/knowledge.py`：切段、分页拉全、列表过滤、按编号和语义阈值取回一整份介绍
- `app/graph/assets.py`：`AssetImage`、`AssetLibrary`、`EmptyAssetLibrary`、`get_asset_library`
- `app/graph/nodes/retrieve.py`：`retrieve_product_node`
- `app/graph/images.py`：`assemble_slots`
- `app/api/v1/knowledge.py`
- `tests/test_knowledge_chunks.py`：换行规范化、超长重叠切分、短段合并、`search_text` 带品类和不带品类
- `tests/test_image_slots.py`：无素材、各类 `role`、超过 6 张截断

修改：

- `app/graph/utils.py`、`app/main.py`：在 `lifespan` 里打开和关闭 Store，挂上知识库路由
- `app/graph/workflow.py`：新边，`compile(..., store=store)`
- `app/graph/state.py`
- `app/graph/nodes/planner.py`、`writer.py`
- `app/graph/nodes/visualizer.py`：`match_assets_node`、`compose_images_node`
- `app/services/llm_service.py`：去掉单品类话术，接上产品介绍和品类
- `app/services/image_service.py`：按正文推导场景，并加上不画商品本体的约束
- `app/api/v1/workflow.py`
- `app/core/config.py`：嵌入模型和阈值
- `frontend/src/api.js`
- `frontend/src/App.vue`

切段和 `assemble_slots` 用测试锁住。检索和出图不在这批测试里调用真模型。

## 实现顺序

1. 状态、启动接口和产品名输入。知识库未接入时，生成结果与现在一致。
2. Store 启动、嵌入联调、切段、录入、同编号覆盖、搜索分页和删除。用不同品类的多份介绍打通 `asearch`。
3. `retrieve_product`、下拉点选和提示词。点选已有商品不串到别的介绍。空库和无关新品可以走完流程。
4. `match_assets`、`assemble_slots` 和生图约束。完成页能显示生成图、缺图格子和 `warnings`。
5. 审稿页展示介绍标题和品类。驳回一次后，`product_context` 的 `key` 列表不变。

## 不做

- 不把优秀文章或爆款范文放进知识库。
- 不建多级类目、类目后台，也不把产品介绍拆成行业参数表。
- 不实现素材库的存储、上传和检索。
- 不把商品图放进 Store，也不让模型重画商品本体。
- 不把写作改成由模型自己决定要不要查库。
- 不加知乎和公众号。
- 不把整库塞进一次提示词。
- 不迁移旧线程的 checkpoint。
