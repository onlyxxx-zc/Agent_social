from app.graph.styles.base import ContentStyleProfile, ImageSlotPlan

_IMAGE = """请根据下面的场景生成一张抖音图文配图。

【画面】
{content}

【要求】
- 3:4 竖图
- 主体清楚
- 只画使用场景或光影
- 不要出现商品本体、外包装、商标、吊牌和清晰可读的文字
"""

_IMAGE_REFERENCE = """参考图是商品实拍。按下面的场景生成一张抖音图文配图，画面里的商品必须和参考图是同一件。

【画面】
{content}

【要求】
- 3:4 竖图
- 主体清楚
- 颜色、款式、材质和细节跟参考图一致，不要换成别的商品
- 不要添加参考图里没有的商标，也不要出现大段文字
"""

DOUYIN = ContentStyleProfile(
    id="douyin",
    label="抖音",
    description="短句图文、竖版配图",
    topic_system_prompt="""你是抖音图文标题作者。

根据产品生成 5 个图文标题。

【要求】
- 15 字以内
- 口语，句子短，一眼能看懂
- 可用一个 emoji
- 不要写成书面长标题""",
    article_system_prompt="""你是电商团队的抖音图文编辑。根据选定的标题和商品资料，只写这一条图文的正文。

- 第一段直接兑现标题。商品介绍说清是什么和有什么特点；场景种草说清什么时候用、为什么适合；选购内容给出可核对的条件；使用答疑直接给答案或步骤。只写当前选题需要的一种内容。
- 每段增加一条有用的信息。同一个卖点只讲一次，省掉无关的参数、价格和功能。资料少就写短，没有最低字数；话说完就收，不硬加促单或互动。
- 商品事实以资料为准。只写有依据的规格、效果、适用范围和操作步骤，保留与本篇用法有关的限制。资料不够时缩小范围，把有依据的部分讲清楚。
- 用商品账号的口吻，具体、口语、少套话。可以描述读者可能遇到的场景；买家评价和亲测体验只有资料明确提供时才引用，并交代来源。
- 正文直接从第一段开始，用纯文本短段，段间留一行。省略标题、小标题、Markdown 和项目符号。相关话题放在末尾单独一行，不凑数量。

输出前删掉三类句子：无资料依据、答非所问、重复表达。

只输出正文和末尾的话题标签。""",
    scene_system_prompt=(
        "根据正文写抖音图文配图的场景描述。"
        "每行一个，不要编号。"
        "只写使用场景和动作，不要写商品颜色、款式、材质或商标，商品外观以实拍参考图为准。"
        "不要描写画面里的文字。竖图，主体清楚。"
    ),
    cover_prompt_template=_IMAGE,
    scene_prompt_template=_IMAGE,
    cover_reference_template=_IMAGE_REFERENCE,
    scene_reference_template=_IMAGE_REFERENCE,
    fallback_prompt="抖音图文，3:4竖图，柔和自然光下的生活场景，主体清楚，画面中没有具体商品、包装、商标、吊牌和文字",
    reference_fallback=(
        "3:4竖图。把参考图里的同一件商品放进柔和自然光下的生活场景，"
        "主体清楚，颜色和款式保持一致，不要换成别的商品，不要出现大段文字"
    ),
    cover_fallback_prompt="抖音图文，3:4竖图，柔和自然光下的生活场景，主体清楚，画面中没有具体商品、包装、商标、吊牌和文字",
    cover_reference_fallback=(
        "3:4竖图。把参考图里的同一件商品放进柔和自然光下的生活场景，"
        "主体清楚，颜色和款式保持一致，不要换成别的商品，不要出现大段文字"
    ),
    image_plan=ImageSlotPlan(
        max_library_body=3,
        pad_scene_until=4,
        require_product_slot=True,
        max_slots=6,
    ),
    filename_prefix="dy",
    parses_digest=False,
    missing_asset_warning="没有匹配到商品实拍图",
)
