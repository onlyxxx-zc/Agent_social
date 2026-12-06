"""
图片生成服务模块
使用火山方舟 Seedream 图片生成接口生成小红书风格配图
"""
import os
import asyncio
import base64
import uuid
import httpx
from pathlib import Path
from typing import List, Optional
from datetime import datetime
from dotenv import load_dotenv

from app.graph.styles import fallback_image_prompt, get_style, render_image_prompt

# graph_xiaohongshu/.env，不依赖启动时的当前目录
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_ENV_FILE)

_IMAGE_MIME = {
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".png": "png",
    ".webp": "webp",
    ".bmp": "bmp",
    ".gif": "gif",
    ".tif": "tiff",
    ".tiff": "tiff",
    ".heic": "heic",
    ".heif": "heif",
}


def encode_reference_image(reference: str, static_root: Path) -> Optional[str]:
    """把素材库地址变成方舟可接收的参考图。本地图用 Base64，公网 URL 原样传递。"""
    reference = (reference or "").strip()
    if not reference:
        return None
    if reference.startswith("data:image/"):
        return reference
    if reference.startswith("/api/v1/assets/"):
        from app.graph.assets import asset_bytes_for_url
        stored = asset_bytes_for_url(reference)
        if stored is not None:
            data, mime = stored
            encoded = base64.b64encode(data).decode("ascii")
            return f"data:{mime};base64,{encoded}"
    local_path = _local_static_path(reference, static_root)
    if local_path is None:
        from app.graph.assets import asset_file_for_url
        local_path = asset_file_for_url(reference)
    if local_path is not None:
        if not local_path.is_file():
            return None
        mime = _IMAGE_MIME.get(local_path.suffix.lower())
        if not mime:
            return None
        encoded = base64.b64encode(local_path.read_bytes()).decode("ascii")
        return f"data:image/{mime};base64,{encoded}"
    if reference.startswith("https://") or reference.startswith("http://"):
        return reference
    return None


def _local_static_path(reference: str, static_root: Path) -> Optional[Path]:
    marker = "/static/"
    if reference.startswith("/static/"):
        relative = reference[len("/static/"):]
    elif reference.startswith("http://") or reference.startswith("https://"):
        index = reference.find(marker)
        if index == -1:
            return None
        relative = reference[index + len(marker):].split("?", 1)[0]
    else:
        return None
    relative = relative.lstrip("/")
    if not relative or ".." in Path(relative).parts:
        return None
    return static_root / relative


class ImageService:
    """图片生成服务类"""

    def __init__(self):
        self.api_key = (os.getenv("IMAGE_API_KEY") or "").strip()
        self.base_url = (
            os.getenv("IMAGE_BASE_URL")
            or "https://ark.cn-beijing.volces.com/api/v3/images/generations"
        ).strip()
        self.model = (os.getenv("IMAGE_MODEL") or "doubao-seedream-5-0-flash-260915").strip()
        self.size = (os.getenv("IMAGE_SIZE") or "").strip()

        self.static_root = Path(__file__).resolve().parents[2] / "static"
        self.image_dir = self.static_root / "images" / "generated"
        self.image_dir.mkdir(parents=True, exist_ok=True)

        if not self.api_key:
            raise ValueError("IMAGE_API_KEY 未配置")

    def reload(self) -> None:
        """配置页保存后重新读取配图接口。"""
        self.api_key = (os.getenv("IMAGE_API_KEY") or "").strip()
        self.base_url = (
            os.getenv("IMAGE_BASE_URL")
            or "https://ark.cn-beijing.volces.com/api/v3/images/generations"
        ).strip()
        self.model = (os.getenv("IMAGE_MODEL") or "doubao-seedream-5-0-flash-260915").strip()
        self.size = (os.getenv("IMAGE_SIZE") or "").strip()

    def _uses_vendor_extensions(self) -> bool:
        host = self.base_url.lower()
        return "volces.com" in host or "volcengine" in host

    def _build_api_url(self) -> str:
        base = self.base_url.rstrip("/")
        if base.endswith("/images/generations"):
            return base
        return f"{base}/images/generations"

    def _save_bytes(self, content: bytes, prefix: str = "xhs") -> str:
        """保存图片字节到本地"""
        ext = "png" if content.startswith(b"\x89PNG") else "jpg"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        filename = f"{prefix}_{timestamp}_{unique_id}.{ext}"

        file_path = self.image_dir / filename
        file_path.write_bytes(content)

        return f"/static/images/generated/{filename}"

    def _generation_payload(self, prompt: str, image: Optional[str] = None) -> dict:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "response_format": "url",
            "n": 1,
        }
        if self._uses_vendor_extensions():
            payload["size"] = self.size or "2K"
            payload["watermark"] = False
            payload["stream"] = False
        elif self.size:
            payload["size"] = self.size
        if image:
            payload["image"] = image
        return payload

    async def _post_generation(self, prompt: str, image: Optional[str] = None) -> httpx.Response:
        url = self._build_api_url()
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = self._generation_payload(prompt, image)
        slim = {"model": self.model, "prompt": prompt, "n": 1}
        if self.size:
            slim["size"] = self.size
        if image:
            slim["image"] = image
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            if response.status_code == 400 and payload != slim:
                response = await client.post(url, json=slim, headers=headers)
            return response

    async def _call_image_api(
        self,
        prompt: str,
        image: Optional[str] = None,
        prefix: str = "xhs",
    ) -> Optional[str]:
        """请求图片接口，兼容返回地址或 base64 的厂商。"""
        try:
            response = await self._post_generation(prompt, image)
            response.raise_for_status()
            result = response.json()

            items = result.get("data") or []
            first = items[0] if items else {}
            image_url = first.get("url") or ""
            encoded = first.get("b64_json") or ""
            if encoded:
                return self._save_bytes(base64.b64decode(encoded), prefix)
            if not image_url:
                print("[ImageService] API 响应中未找到图片地址")
                return None

            async with httpx.AsyncClient(timeout=120.0) as client:
                image_response = await client.get(image_url)
                image_response.raise_for_status()
                return self._save_bytes(image_response.content, prefix)

        except httpx.HTTPStatusError as e:
            print(f"[ImageService] HTTP 错误: {e.response.status_code} {e.response.text[:300]}")
            return None
        except Exception as e:
            print(f"[ImageService] 请求异常: {e}")
            return None

    async def generate_single_image(
        self,
        prompt: str,
        optimize_for_xhs: bool = True,
        reference_image: Optional[str] = None,
        content_style: Optional[str] = None,
        slot_role: str = "scene",
    ) -> Optional[str]:
        """生成单张图片。有商品实拍时作为参考图一起提交。失败时用备用提示词重试一次。"""
        encoded = encode_reference_image(reference_image or "", self.static_root)
        if reference_image and not encoded:
            print("[ImageService] 商品参考图没有读到，本次只按文字生成")
        if content_style:
            style = get_style(content_style)
        elif optimize_for_xhs:
            style = get_style("xiaohongshu")
        else:
            style = None
        has_reference = bool(encoded)
        if style is None:
            current_prompt = prompt
            fallback_prompt = prompt
            prefix = "xhs"
        else:
            current_prompt = render_image_prompt(
                style, prompt, role=slot_role, has_reference=has_reference
            )
            fallback_prompt = fallback_image_prompt(
                style, role=slot_role, has_reference=has_reference
            )
            prefix = style.filename_prefix

        print(f"[ImageService] 生成图片: {prompt[:50]}... 参考图={'有' if encoded else '无'}")

        image_path = await self._call_image_api(current_prompt, encoded, prefix)
        if image_path:
            print(f"[ImageService] 图片生成成功: {image_path}")
            return image_path

        print("[ImageService] 首次失败，使用备用提示词重试...")
        await asyncio.sleep(1)

        image_path = await self._call_image_api(fallback_prompt, encoded, prefix)
        if image_path:
            print(f"[ImageService] 备用提示词成功: {image_path}")
            return image_path

        print("[ImageService] 图片生成失败，跳过")
        return None

    async def generate_images(
        self,
        visual_points: List[str],
        optimize_for_xhs: bool = True,
        content_style: Optional[str] = None,
    ) -> List[str]:
        """批量生成配图（并行）"""
        if not visual_points:
            return []

        tasks = [
            self.generate_single_image(
                prompt=point,
                optimize_for_xhs=optimize_for_xhs,
                content_style=content_style,
            )
            for point in visual_points
        ]
        results = await asyncio.gather(*tasks)

        image_paths = [path for path in results if path is not None]
        print(f"[ImageService] 成功生成 {len(image_paths)}/{len(visual_points)} 张图片")
        return image_paths


# 单例实例
image_service = ImageService()
