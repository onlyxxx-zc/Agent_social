"""把一段文本包成方舟多模态向量接口的请求，并解析返回的向量。"""
import asyncio

import httpx
from langchain_core.embeddings import Embeddings


def multimodal_text_payload(model: str, text: str) -> dict:
    return {
        "model": model,
        "input": [{"type": "text", "text": text}],
    }


def parse_embedding(body: dict) -> list[float]:
    data = body.get("data")
    if isinstance(data, dict) and isinstance(data.get("embedding"), list):
        return [float(value) for value in data["embedding"]]
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and isinstance(item.get("embedding"), list):
                return [float(value) for value in item["embedding"]]
    raise ValueError("向量接口没有返回 embedding")


class ArkMultimodalEmbeddings(Embeddings):
    """调用 /embeddings/multimodal，每次只提交一段文本。"""

    def __init__(self, model: str, api_key: str, base_url: str):
        self.model = model
        self.api_key = api_key
        root = base_url.rstrip("/")
        if root.endswith("/embeddings/multimodal"):
            self.url = root
        else:
            self.url = root + "/embeddings/multimodal"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        response = httpx.post(
            self.url,
            headers=self._headers(),
            json=multimodal_text_payload(self.model, text),
            timeout=60,
        )
        response.raise_for_status()
        return parse_embedding(response.json())

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=60) as client:
            async def one(text: str) -> list[float]:
                response = await client.post(
                    self.url,
                    headers=self._headers(),
                    json=multimodal_text_payload(self.model, text),
                )
                response.raise_for_status()
                return parse_embedding(response.json())

            return list(await asyncio.gather(*(one(text) for text in texts)))

    async def aembed_query(self, text: str) -> list[float]:
        vectors = await self.aembed_documents([text])
        return vectors[0]
