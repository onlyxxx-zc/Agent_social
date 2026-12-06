"""一条内容在某一天的平台数据。按平台、标题和日期覆盖更新。"""
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint

from app.core.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ContentMetric(Base):
    __tablename__ = "content_metrics"
    __table_args__ = (
        UniqueConstraint("platform", "title", "snapshot_date", name="uq_content_metric_snapshot"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    thread_id = Column(String(80), nullable=False, default="", index=True)
    platform = Column(String(32), nullable=False, default="")
    title = Column(String(500), nullable=False, default="")
    snapshot_date = Column(String(10), nullable=False, default="")
    views = Column(Integer, nullable=False, default=0)
    likes = Column(Integer, nullable=False, default=0)
    comments = Column(Integer, nullable=False, default=0)
    favorites = Column(Integer, nullable=False, default=0)
    shares = Column(Integer, nullable=False, default=0)
    follows = Column(Integer, nullable=False, default=0)
    profile_visits = Column(Integer, nullable=False, default=0)
    source = Column(String(200), nullable=False, default="")
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
