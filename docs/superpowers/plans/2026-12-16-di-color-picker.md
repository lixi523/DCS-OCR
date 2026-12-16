# DI 色号吸管选择器实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** DI 编辑窗口 ON/OFF 色号字段旁增加吸管图标按钮，打开系统颜色选择器并将选择结果回填对应字段。

**Architecture:** 在 `_edit_point` 的 DI 字段生成逻辑中，保留现有 `add_entry` 行为与字段验证，将 ON/OFF 色号行单独布局为 label、entry、Canvas 图标按钮。颜色选择器封装为 `_pick_di_color(variable, title, parent)`：以当前字段作为初始颜色，取消时不操作变量，确认时写回 `#RRGGBB`。不增加依赖。

**Tech Stack:** Python 3.13、Tkinter/ttk、`tkinter.colorchooser`、pytest。

## Task 1：测试系统选择器回填和取消行为

**Files:** `tests/test_point_editor.py`

- [x] 扩展隔离 Tk 编辑器测试，DI 点恰有两个 `Canvas` 吸管控件，数值点没有。
- [x] mock `colorchooser.askcolor`，触发 ON 控件后断言 chooser 收到 ON 当前色号和编辑窗口 parent，返回新颜色后只更新 ON；触发 OFF 控件验证只更新 OFF。
- [x] chooser 返回 `(None, None)` 后确认该字段保持原值。
- [x] 运行测试并确认缺少 picker 控件时失败。

## Task 2：实现图标与颜色回填

**Files:** `src/dcs_ocr/ui.py`

- [x] import `colorchooser`。
- [x] 增加 `_pick_di_color(variable, title, parent)`，使用 `colorchooser.askcolor(color=variable.get(), parent=parent, title=title)`；返回 HEX 非空时回填大写 `#RRGGBB`，取消时不改变变量。
- [x] 将 DI ON/OFF 行用各自 StringVar、Entry 和 22×22 Canvas 组成；Canvas 绘制简洁吸管图标，并绑定鼠标、Enter、Space 触发对应字段的 `_pick_di_color`；其余 DI 行仍走原 `add_entry`。
- [x] 跑新增测试至通过，确认数值编辑器未新增图标。

## Task 3：完整验证

- [x] 运行 `pytest tests -q --tb=short`、`py_compile src/dcs_ocr/ui.py`、`pip check`。
- [x] 使用隔离 Tk 验证 ON/OFF 选择、取消和现有“应用”提交，不读写发布版用户配置。
- [x] 如果当前没有 DCS-OCR 发布进程，使用 `tools/build_portable.ps1` 构建；如进程运行则不停止进程，在最终答复明确只交付源码。
- [x] 构建成功时检查归档代码与配置、日志、模型哈希。

**约束：** 限定改动在 `DCS-OCR/`；无 Git 仓库，不创建分支或提交。规格：`docs/superpowers/specs/2026-12-16-di-color-picker-design.md`。
