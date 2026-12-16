# 指定窗口框选截图实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 三个 ROI 框选入口最小化主窗后只截取标题唯一匹配的窗口，成功截图后先恢复主窗再进入 ROI 框选。

**Architecture:** 在 `DcsOcrApp` 中增加一个仅供 ROI 框选使用的指定窗口取帧方法，沿用现有标题过滤和 `WindowsCapture.capture_window`。将恢复主窗置于 `_show_frame` 前；错误路径仍恢复并提示。预览和周期采集继续使用 `_get_frame` 原有来源逻辑。

**Tech Stack:** Python 3.13、Tkinter、pytest、Win32 `PrintWindow` 封装。

---

### Task 1：为框选窗口来源和恢复顺序添加回归测试

**Files:**
- Modify: `DCS-OCR/tests/test_ui_lifecycle.py`

- [x] **Step 1：添加测试，验证 desktop 模式下框选仍只按标题获取窗口帧**

```python
def test_region_capture_uses_unique_window_even_when_desktop_mode(monkeypatch):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app.mode_var = type("Var", (), {"get": lambda _self: "desktop"})()
    app.window_var = type("Var", (), {"get": lambda _self: "DCS"})()
    events = []

    class Capture:
        def windows(self):
            return [type("Window", (), {"title": "DCS - Main", "handle": 42})()]

        def capture_window(self, handle):
            events.append(("window", handle))
            return "frame"

        def capture_desktop(self):
            events.append("desktop")
            return "desktop-frame"

    monkeypatch.setattr("dcs_ocr.ui.WindowsCapture", Capture)
    monkeypatch.setattr(app, "_restore_window", lambda: events.append("restore"))
    monkeypatch.setattr(app, "_show_frame", lambda frame, purpose: events.append(("show", frame, purpose)))

    app._capture_region("numeric")

    assert events == [("window", 42), "restore", ("show", "frame", "numeric")]
```

- [x] **Step 2：添加测试，验证零匹配或多匹配时恢复主窗、不显示选择器且不截桌面**

```python
@pytest.mark.parametrize("windows", [[], ["DCS A", "DCS B"]])
def test_region_capture_rejects_non_unique_window_and_restores(monkeypatch, windows):
    app = DcsOcrApp.__new__(DcsOcrApp)
    app.root = FakeRoot()
    app.window_var = type("Var", (), {"get": lambda _self: "DCS"})()
    events = []

    class Capture:
        def windows(self):
            return [type("Window", (), {"title": title, "handle": i})()
                    for i, title in enumerate(windows)]

        def capture_window(self, _handle):
            events.append("capture")
            return "frame"

    monkeypatch.setattr("dcs_ocr.ui.WindowsCapture", Capture)
    monkeypatch.setattr(app, "_restore_window", lambda: events.append("restore"))
    monkeypatch.setattr(app, "_show_frame", lambda *_args: events.append("show"))
    monkeypatch.setattr("dcs_ocr.ui.messagebox.showerror", lambda *_args, **_kwargs: events.append("error"))

    app._capture_region("anchor")

    assert events == ["restore", "error"]
```

- [x] **Step 3：运行上述测试并确认按预期失败**

Run: `DCS-OCR/.venv/Scripts/python.exe -m pytest DCS-OCR/tests/test_ui_lifecycle.py -q --tb=short`
Expected: 新增测试失败，因为当前框选捕获复用 `_get_frame`，desktop 模式会截桌面，且恢复发生在 ROI 窗口关闭之后。

### Task 2：实现指定窗口截图与截图后恢复

**Files:**
- Modify: `DCS-OCR/src/dcs_ocr/ui.py`
- Test: `DCS-OCR/tests/test_ui_lifecycle.py`

- [x] **Step 1：增加 ROI 专用取帧方法**

实现 `_get_region_frame()`：读取 `window_var` 标题过滤文本；空文本抛出“请先选择 DCS 窗口或填写窗口标题”；使用 `WindowsCapture().windows()` 按标题不区分大小写筛选；匹配数不是 1 时抛出包含实际匹配数量的 `ValueError`；唯一匹配时返回 `capture.capture_window(window.handle)`。不得检查 `mode_var`，不得调用 `capture_desktop()`。

- [x] **Step 2：调整 `_capture_region` 成功顺序**

调用 `_get_region_frame()` 取得 frame 后，依次调用 `_restore_window()` 与 `_show_frame(frame, purpose)`。异常路径继续先恢复，再用 `messagebox.showerror` 报错。保持 `_select_region` 的最小化和延迟安排，以及 ROI 完成/取消生命周期不变。

- [x] **Step 3：运行定向测试**

Run: `DCS-OCR/.venv/Scripts/python.exe -m pytest DCS-OCR/tests/test_ui_lifecycle.py -q --tb=short`
Expected: PASS，覆盖 desktop 来源强制指定窗口、唯一匹配、非唯一匹配恢复和 ROI 展示顺序。

- [x] **Step 4：运行完整测试与语法检查**

Run: `DCS-OCR/.venv/Scripts/python.exe -m pytest DCS-OCR/tests -q --tb=short`
Expected: 所有测试通过。

Run: `DCS-OCR/.venv/Scripts/python.exe -m py_compile DCS-OCR/src/dcs_ocr/ui.py`
Expected: exit code 0。

### 规格覆盖自检

- 最小化后延迟截图：由现有 `_select_region` 保留，生命周期测试继续覆盖。
- 三个入口统一行为：三者都调用 `_select_region(purpose)`，由同一路径覆盖。
- 只截唯一匹配窗口、不回退桌面：Task 1 测试与 Task 2 方法覆盖。
- 截图完成后恢复再开 ROI 选择器：成功顺序测试覆盖。
- 失败恢复并提示：零/多匹配测试覆盖。
- 预览和采集来源逻辑不变：只新增并调用 `_get_region_frame`，不改 `_get_frame`。
