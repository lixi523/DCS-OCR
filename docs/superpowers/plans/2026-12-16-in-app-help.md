# 应用内使用帮助实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 DCS-OCR 主窗口增加“使用帮助”按钮，提供离线可读、可滚动的完整中文操作教程。

**Architecture:** 在 `DcsOcrApp` 主窗口按钮行增加帮助入口，并在同一 UI 类中管理一个非模态 `Toplevel`。教程使用只读 `Text` 与垂直滚动条显示；保存窗口引用，重复打开时聚焦已有窗口，关闭时清除引用。教程正文写为模块常量，不读取外部文件。

**Tech Stack:** Python 3.13、Tkinter/ttk、pytest。

---

### Task 1：为帮助按钮与教程窗口行为添加测试

**Files:**
- Modify: `DCS-OCR/tests/test_ui_lifecycle.py`
- Modify: `DCS-OCR/src/dcs_ocr/ui.py`

- [x] **Step 1：为帮助窗口视图和单例行为添加测试**

测试以 `DcsOcrApp.__new__` 建立轻量实例，替换 `tk.Toplevel`、`tk.Text`、`ttk.Scrollbar`、`ttk.Button` 为记录调用的 fake。断言 `_show_help()` 创建一次 Toplevel、标题为“DCS-OCR 使用教程”、设置 transient 但不调用 grab、创建只读 Text 并连接滚动条、教程包含首次配置/锚点/DI/质量码/40021/FC03 内容，且提供关闭按钮。

随后再次调用 `_show_help()`，断言不会再创建 Toplevel 而是调用现有窗口 `deiconify()` 和 `lift()`。触发窗口的 `WM_DELETE_WINDOW` 回调后断言窗口销毁且 `app._help_window is None`。

- [x] **Step 2：运行新增测试并确认预期失败**

Run: `DCS-OCR/.venv/Scripts/python.exe -m pytest DCS-OCR/tests/test_ui_lifecycle.py -q --tb=short`
Expected: FAIL，当前没有 `_show_help` 和 `_help_window`。

### Task 2：实现帮助教程窗口

**Files:**
- Modify: `DCS-OCR/src/dcs_ocr/ui.py`
- Test: `DCS-OCR/tests/test_ui_lifecycle.py`

- [x] **Step 1：定义完整中文教程内容**

在 `ui.py` 顶层定义 `HELP_TEXT`，按规格涵盖：截图来源与选窗、保存配置、锚点、数值点与 DI 点、框选窗口规则、启动停止与运行状态排查、质量码/延迟、Modbus 启用/监听/Unit ID、FC03 `40021` 对应协议地址 `20`、新点 float32 与状态偏移、旧 FC04 兼容、只读限制。

- [x] **Step 2：添加帮助按钮**

在 `_build_ui()` 的 `actions` 按钮组内增加 `ttk.Button(actions, text="使用帮助", command=self._show_help)`，不改变其他按钮命令。

- [x] **Step 3：实现非模态、可滚动且单实例的窗口**

`_show_help()` 在 `_help_window` 仍存活时调用其 `deiconify()`/`lift()` 并返回。否则创建 Toplevel、设标题并 `transient(self.root)`；以 `tk.Text(state="disabled", wrap="word")` 放教程，用 `ttk.Scrollbar(command=text.yview)` 并设 `text.configure(yscrollcommand=scrollbar.set)`；添加“关闭”按钮。通过 `WM_DELETE_WINDOW` 调用同一 close handler，handler 销毁窗口并将 `_help_window` 置为 `None`。不调用 `grab_set()`，保持主界面可操作。

- [x] **Step 4：运行帮助窗口定向测试**

Run: `DCS-OCR/.venv/Scripts/python.exe -m pytest DCS-OCR/tests/test_ui_lifecycle.py -q --tb=short`
Expected: PASS，覆盖内容、只读/滚动、非模态、重复打开复用和关闭清理。

- [x] **Step 5：运行全量测试和语法检查**

Run: `DCS-OCR/.venv/Scripts/python.exe -m pytest DCS-OCR/tests -q --tb=short`
Expected: 所有测试通过。

Run: `DCS-OCR/.venv/Scripts/python.exe -m py_compile DCS-OCR/src/dcs_ocr/ui.py`
Expected: exit code 0。

### 规格覆盖自检

- 主界面按钮：Task 2 Step 2。
- 教程章节内容：Task 2 Step 1。
- 非模态、可滚动、只读、关闭按钮：Task 1 测试与 Task 2 Step 3。
- 重复打开聚焦已有窗口：Task 1 测试与 Task 2 Step 3。
- 无联网或外部文件依赖：教程正文作为 Python 常量。
- 不改变采集、配置、Modbus：仅改 `ui.py` 布局/帮助窗口和测试。
