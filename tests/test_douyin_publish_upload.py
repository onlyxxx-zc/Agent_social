"""抖音切换图文时会延迟替换上传控件。"""
from app.platforms.browser import (
    _wait_for_douyin_editor,
    _wait_for_douyin_title_input,
    _wait_for_image_upload_input,
)


class _FileInput:
    def __init__(self, accept: str, visible: bool):
        self.accept = accept
        self.visible = visible

    def get_attribute(self, name: str):
        return self.accept if name == "accept" else None

    def is_visible(self):
        return self.visible


class _Inputs:
    def __init__(self, values):
        self.values = values

    def count(self):
        return len(self.values)

    def nth(self, index: int):
        return self.values[index]


class _Page:
    def __init__(self, inputs):
        self.inputs = inputs

    def locator(self, _selector: str):
        return _Inputs(self.inputs)

    def wait_for_timeout(self, _milliseconds: int):
        for item in self.inputs:
            if "image" in item.accept:
                item.visible = True


class _TextElement:
    def __init__(self, placeholder: str, visible: bool = True):
        self.placeholder = placeholder
        self.visible = visible

    def get_attribute(self, name: str):
        if name == "placeholder":
            return self.placeholder
        if name == "data-placeholder":
            return self.placeholder
        return None

    def is_visible(self):
        return self.visible

    def is_editable(self):
        return True


class _TextPage:
    def __init__(self, title, editor):
        self.title = title
        self.editor = editor

    def locator(self, selector: str):
        return _TextInputs([self.title] if "input" in selector else [self.editor])

    def wait_for_timeout(self, _milliseconds: int):
        return None


class _TextInputs:
    def __init__(self, values):
        self.values = values

    def count(self):
        return len(self.values)

    def nth(self, index: int):
        return self.values[index]


def test_waits_for_image_input_instead_of_using_video_input():
    video = _FileInput("video/mp4,video/*", True)
    image = _FileInput("image/png,image/jpeg,image/webp", False)

    result = _wait_for_image_upload_input(_Page([video, image]), timeout_ms=1000)

    assert result is image


def test_returns_none_when_no_image_file_input_appears():
    video = _FileInput("video/mp4,video/*", True)

    result = _wait_for_image_upload_input(_Page([video]), timeout_ms=1)

    assert result is None


def test_finds_current_douyin_title_placeholder():
    title = _TextElement("添加作品标题")

    result = _wait_for_douyin_title_input(_TextPage(title, _TextElement("添加作品描述...")))

    assert result is title


def test_finds_current_douyin_description_editor():
    editor = _TextElement("添加作品描述...")

    result = _wait_for_douyin_editor(_TextPage(_TextElement("添加作品标题"), editor))

    assert result is editor
