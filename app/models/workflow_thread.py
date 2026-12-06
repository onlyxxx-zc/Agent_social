"""一条笔记在侧栏里的记录。工作流快照仍在 checkpoint，这份是给列表用的。"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, String, Text

from app.core.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorkflowThread(Base):
    __tablename__ = "workflow_threads"

    thread_id = Column(Text, primary_key=True)
    user_id = Column(String(36), nullable=False, index=True)
    product_name = Column(Text, nullable=False, default="")
    content_style = Column(String(32), nullable=False, default="xiaohongshu")
    selected_topic = Column(Text, nullable=False, default="")
    status = Column(String(64), nullable=False, default="")
    is_completed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
