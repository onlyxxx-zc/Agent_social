"""把演示商品写入知识库，并生成一张对应的商品图。"""
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv
from langgraph.store.postgres import PostgresStore

from app.graph.assets import upsert_assets_sync
from app.graph.knowledge import NAMESPACE, build_search_text, chunk_introduction
from app.services.ark_embeddings import ArkMultimodalEmbeddings

load_dotenv(".env")

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "static" / "images" / "fixtures"
CATALOG_PATH = FIXTURE_DIR / "catalog.json"

PRODUCTS = [
    {
        "product_id": "SKU-1001",
        "product_name": "云感睡衣套装",
        "category": "家居服",
        "title": "云感睡衣套装",
        "text": "云感睡衣套装含长袖上衣和长裤。面料是 95% 棉、5% 氨纶，克重约 180gsm，机洗冷水、不可漂白。尺码 S 到 XL，适合居家和产后穿着。颜色有雾粉和燕麦。领口是圆领，裤腰是松紧。不要用烘干机高温烘，以免氨纶松弛。售价 129 元，30 天内不影响二次销售可退换。",
        "image_prompt": "产品摄影，一套雾粉色棉质睡衣整齐叠放在浅灰背景上，柔和日光，真实面料纹理，没有文字和商标",
    },
    {
        "product_id": "SKU-1002",
        "product_name": "雾面陶瓷马克杯",
        "category": "杯具",
        "title": "雾面陶瓷马克杯",
        "text": "雾面陶瓷马克杯容量 300ml，杯高 9.2 厘米，口径 8 厘米。杯身是哑光釉，颜色有暖白和墨绿。可进洗碗机，不可进微波炉超过 3 分钟。适合咖啡、茶和牛奶。杯把承重约 500 克。售价 49 元。掉落瓷釉破损不在保修范围内。",
        "image_prompt": "产品摄影，一只暖白色雾面陶瓷马克杯放在浅木桌上，侧面杯把清晰，柔和侧光，没有文字和商标",
    },
    {
        "product_id": "SKU-1003",
        "product_name": "开放式蓝牙耳机",
        "category": "数码",
        "title": "开放式蓝牙耳机",
        "text": "开放式蓝牙耳机单耳重 8 克，不入耳道。蓝牙 5.3，配对距离约 10 米。续航单次 6 小时，充电盒可再补两次。支持触控暂停。防水等级 IPX4，可防汗，不可游泳。适合跑步和通勤。售价 199 元。首次使用需在充电盒里长按 3 秒进入配对。",
        "image_prompt": "产品摄影，一对开放式耳挂蓝牙耳机和小型充电盒放在浅灰背景上，金属与磨砂塑料质感，没有文字和商标",
    },
    {
        "product_id": "SKU-1004",
        "product_name": "婴儿手口湿巾",
        "category": "母婴",
        "title": "婴儿手口湿巾",
        "text": "婴儿手口湿巾一包 80 抽，采用 EDI 纯水和植物纤维布。无酒精、无香精。适合 0 岁以上宝宝擦嘴和擦手，不可替代洗澡。开封后建议 30 天内用完，盖子要扣严。售价 16.9 元。如出现红疹应停止使用。",
        "image_prompt": "产品摄影，一包柔软的白色婴儿湿巾和抽出的一张湿巾放在干净浅色背景上，没有文字和商标",
    },
    {
        "product_id": "SKU-1005",
        "product_name": "加厚瑜伽垫",
        "category": "运动",
        "title": "加厚瑜伽垫",
        "text": "加厚瑜伽垫尺寸 183×61 厘米，厚度 8 毫米。材质是 TPE，双面防滑。重量约 0.9 千克，可卷起。适合瑜伽、拉伸和居家操。使用后用湿布擦干，不要暴晒。售价 79 元。颜色有苔绿和浅灰。",
        "image_prompt": "产品摄影，一块苔绿色瑜伽垫卷起一半放在浅木地板上，能看到厚度和纹理，没有文字和商标",
    },
    {
        "product_id": "SKU-1006",
        "product_name": "浅烘咖啡豆",
        "category": "食品",
        "title": "浅烘咖啡豆",
        "text": "浅烘咖啡豆净含量 227 克，产地埃塞俄比亚耶加雪菲。烘焙日期印在袋底，建议烘焙后 45 天内饮用。风味是柑橘和茉莉，适合手冲，粉水比 1:15。密封避光保存，不要放冰箱。售价 68 元。本品含咖啡因。",
        "image_prompt": "产品摄影，一堆浅棕色咖啡豆散落在陶瓷碟和亚麻布上，自然光，没有文字和商标",
    },
    {
        "product_id": "SKU-1007",
        "product_name": "反光宠物牵引绳",
        "category": "宠物",
        "title": "反光宠物牵引绳",
        "text": "反光宠物牵引绳伸长 3 米，适合 15 千克以内的狗。织带有夜间反光丝，锁扣是合金。手柄有减震。不要用于咬合力很强的大型犬。售价 59 元。每月检查锁扣是否松动。",
        "image_prompt": "产品摄影，一条灰色反光狗绳盘好放在浅色背景上，金属锁扣清晰，没有文字和商标",
    },
    {
        "product_id": "SKU-1008",
        "product_name": "阅读台灯",
        "category": "家居",
        "title": "阅读台灯",
        "text": "阅读台灯色温可在 3000K 到 5000K 之间三档调节，功率 8 瓦。灯臂可弯折，底座直径 14 厘米。USB 供电，线长 1.5 米。适合书桌。不要用湿手触摸接口。售价 89 元。质保一年，人为摔坏除外。",
        "image_prompt": "产品摄影，一盏白色可弯折阅读台灯亮着暖光，放在浅木书桌上，没有文字和商标",
    },
    {
        "product_id": "SKU-1009",
        "product_name": "轻量跑鞋",
        "category": "鞋履",
        "title": "轻量跑鞋",
        "text": "轻量跑鞋单只约 210 克，鞋面是透气网布，中底回弹厚度 22 毫米。尺码 36 到 44。适合日常慢跑和通勤，不适合越野碎石。可手洗鞋面，不要机洗。售价 239 元。颜色有雾蓝和黑色。",
        "image_prompt": "产品摄影，一双雾蓝色轻量跑鞋并排放在浅灰背景上，鞋底和网布纹理清楚，没有文字和商标",
    },
    {
        "product_id": "SKU-1010",
        "product_name": "补水面膜",
        "category": "美妆",
        "title": "补水面膜",
        "text": "补水面膜一盒 5 片。主要成分是透明质酸和泛醇，无酒精。适合干性和混合性皮肤，敏感肌首次使用前在耳后试用。敷 15 分钟后取下，不要隔夜敷。售价 39 元。开封的单片请一次用完。",
        "image_prompt": "产品摄影，一片白色补水面膜和简洁的浅色包装盒放在大理石台面上，没有可读文字和商标",
    },
    {
        "product_id": "SKU-1011",
        "product_name": "登机行李箱",
        "category": "出行",
        "title": "登机行李箱",
        "text": "登机行李箱外尺寸 55×35×23 厘米，容量约 36 升，自重 2.7 千克。PC 外壳，静音万向轮。适合 3 到 5 天短途。拉杆有三档。不要坐在箱子上。售价 329 元。轮子非人为损坏保修两年。",
        "image_prompt": "产品摄影，一只浅灰色登机行李箱直立在浅色背景前，轮子和拉杆可见，没有文字和商标",
    },
    {
        "product_id": "SKU-1012",
        "product_name": "布艺儿童绘本",
        "category": "图书",
        "title": "布艺儿童绘本",
        "text": "布艺儿童绘本共 12 页，适合 1 到 3 岁。页面是布面，可水洗，不可漂白。故事讲一只小熊找帽子。无塑料小零件。售价 45 元。家长陪读，不要让孩子撕咬内页填充。",
        "image_prompt": "产品摄影，一本厚布面儿童绘本摊开在浅木桌上，画面是柔和插画风格，没有清晰可读的商标文字",
    },
    {
        "product_id": "SKU-1013",
        "product_name": "小型空气炸锅",
        "category": "厨房",
        "title": "小型空气炸锅",
        "text": "小型空气炸锅容量 3 升，额定功率 1200 瓦。适合 1 到 2 人。温度 80 到 200 摄氏度，定时最长 30 分钟。炸篮可拆洗，机身不可浸水。售价 199 元。使用时与墙面保持 10 厘米距离。",
        "image_prompt": "产品摄影，一台白色小型空气炸锅放在厨房台面上，炸篮微开，干净日光，没有文字和商标",
    },
    {
        "product_id": "SKU-1014",
        "product_name": "偏光太阳镜",
        "category": "配饰",
        "title": "偏光太阳镜",
        "text": "偏光太阳镜镜片是 TAC 偏光片，镜框是 TR90，整副重 22 克。适合驾车和海边。可阻挡日常眩光，不能替代焊接护目镜。附收纳盒。售价 99 元。不要用纸巾干擦镜片，用清水和眼镜布。",
        "image_prompt": "产品摄影，一副深色偏光太阳镜放在浅灰背景上，镜腿展开，没有文字和商标",
    },
    {
        "product_id": "SKU-1015",
        "product_name": "氨基酸洗发水",
        "category": "个护",
        "title": "氨基酸洗发水",
        "text": "氨基酸洗发水容量 300ml。主要表活是椰油酰谷氨酸钠，适合油性和头皮容易紧绷的人。每周使用 3 到 4 次。不添加硅油。售价 42 元。入眼后用清水冲洗。开封后 12 个月内用完。",
        "image_prompt": "产品摄影，一瓶磨砂质感的浅绿色洗发水瓶放在湿润的浅色石面上，没有可读文字和商标",
    },
    {
        "product_id": "SKU-1016",
        "product_name": "网布办公椅",
        "category": "家具",
        "title": "网布办公椅",
        "text": "网布办公椅座高 45 到 52 厘米可调，靠背是弹力网布，扶手可翻起。承重建议 120 千克以内。适合居家办公。气压棒保修三年。售价 459 元。安装需要十字螺丝刀，约 20 分钟。不要站到椅子上。",
        "image_prompt": "产品摄影，一把浅灰色网布办公椅放在白墙和浅木地板前，侧面完整可见，没有文字和商标",
    },
]


def save_product(store, product: dict) -> int:
    source_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    chunks = chunk_introduction(product["text"])
    for index, chunk in enumerate(chunks):
        store.put(
            NAMESPACE,
            f"{source_id}:{index}",
            {
                "text": chunk,
                "search_text": build_search_text(product["category"], product["product_name"], chunk),
                "platform": "xiaohongshu",
                "product_id": product["product_id"],
                "product_name": product["product_name"],
                "category": product["category"],
                "title": product["title"],
                "source_id": source_id,
                "chunk_index": index,
                "created_at": created_at,
            },
        )
    existing = store.search(
        NAMESPACE,
        filter={"platform": "xiaohongshu", "product_id": product["product_id"]},
        limit=50,
    )
    for item in existing:
        if item.value.get("source_id") != source_id:
            store.delete(NAMESPACE, item.key)
    return len(chunks)


def generate_image(product: dict, dest: Path) -> bool:
    api_key = os.getenv("IMAGE_API_KEY") or os.getenv("LLM_API_KEY")
    url = (os.getenv("IMAGE_BASE_URL") or "").strip()
    if not url.endswith("/images/generations"):
        url = url.rstrip("/") + "/images/generations"
    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": os.getenv("IMAGE_MODEL"),
            "prompt": product["image_prompt"],
            "response_format": "url",
            "size": "2K",
            "stream": False,
            "watermark": False,
        },
        timeout=180,
    )
    response.raise_for_status()
    image_url = (response.json().get("data") or [{}])[0].get("url")
    if not image_url:
        return False
    content = httpx.get(image_url, timeout=180).content
    dest.write_bytes(content)
    return True


def main() -> None:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    embeddings = ArkMultimodalEmbeddings(
        os.getenv("EMBEDDING_MODEL"),
        os.getenv("LLM_API_KEY"),
        os.getenv("EMBEDDING_BASE_URL") or os.getenv("LLM_BASE_URL"),
    )
    catalog = []
    with PostgresStore.from_conn_string(
        os.getenv("POSTGRES_URI"),
        index={
            "dims": int(os.getenv("EMBEDDING_DIMS")),
            "embed": embeddings,
            "fields": ["search_text"],
            "ann_index_config": {"kind": "hnsw", "vector_type": "halfvec"},
        },
    ) as store:
        for product in PRODUCTS:
            chunks = save_product(store, product)
            filename = product["product_id"].lower() + ".jpg"
            dest = FIXTURE_DIR / filename
            print("image", product["product_name"], flush=True)
            try:
                ok = generate_image(product, dest)
            except Exception as exc:
                print("image_failed", product["product_id"], type(exc).__name__, str(exc)[:180], flush=True)
                ok = False
            if ok:
                catalog.append({
                    "asset_id": "fix-" + product["product_id"],
                    "url": f"/static/images/fixtures/{filename}",
                    "role": "product",
                    "product_id": product["product_id"],
                    "product_name": product["product_name"],
                    "file_path": str(dest.resolve()),
                })
            print("saved", product["product_id"], product["product_name"], "chunks", chunks, "image", ok, flush=True)
    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    upsert_assets_sync(catalog)
    print("catalog", len(catalog), flush=True)


if __name__ == "__main__":
    main()
