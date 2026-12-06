"""商品图。二进制放在这张表里，和产品介绍分开。"""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, LargeBinary, String

from app.core.db import Base


class ProductAsset(Base):
    __tablename__ = "product_assets"

    asset_id = Column(String(64), primary_key=True, default=lambda: uuid.uuid4().hex)
    product_id = Column(String(64), nullable=False, default="", index=True)
    product_name = Column(String(200), nullable=False, default="", index=True)
    role = Column(String(16), nullable=False, default="product")
    url = Column(String(500), nullable=False, default="")
    file_path = Column(String(1000), nullable=False, default="")
    content = Column(LargeBinary, nullable=True)
    mime = Column(String(64), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    def as_asset(self, url: str) -> dict:
        return {
            "asset_id": self.asset_id,
            "url": url,
            "role": self.role or "product",
            "product_id": self.product_id or "",
        }
