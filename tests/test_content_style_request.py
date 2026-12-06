import pytest
from pydantic import ValidationError

from app.api.v1.workflow import StartWorkflowRequest


def test_start_request_defaults_content_style_to_xiaohongshu():
    request = StartWorkflowRequest(product_name="雾面马克杯")
    assert request.content_style == "xiaohongshu"


def test_start_request_rejects_an_unknown_style():
    with pytest.raises(ValidationError):
        StartWorkflowRequest(product_name="雾面马克杯", content_style="zhihu")
