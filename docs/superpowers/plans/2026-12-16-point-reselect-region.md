# 已有点位重新框选实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将显式点位操作按钮改为重新框选已选点位 ROI，同时保留双击参数编辑。

**Architecture:** 将按钮绑定到 `_reselect_selected_point_region`，用现有最小化、指定窗口截图、ROI 选区生命周期。通过 `("point_region", point_id)` 标记选择目的；选区完成后仅更新匹配点的 `region`，然后刷新表格并保存。取消和截图错误不进入更新分支。

**Tech Stack:** Python、Tkinter/ttk、pytest、PyInstaller。

## Task 1：回归测试

**Files:** `tests/test_ui_lifecycle.py`、`tests/test_point_editor.py`

- [x] 将主 UI 测试期望按钮“重新框选选中点位”绑定 `_reselect_selected_point_region`，同时断言 `<Double-1>` 仍绑定 `_edit_point`。
- [x] 测试没有选中行时，重新框选回调不调用 `_select_region`。
- [x] 测试有选中行时调用 `_select_region(("point_region", point_id))`。
- [x] 测试完成 ROI 后只更新该点 `region`，名称、类型、参数和 Modbus mapping 不变，且刷新和保存各调用一次。
- [x] 测试目标点位在框选完成前消失时不改配置。
- [x] 更新 `test_point_editor.py`：无选择时点击重新框选按钮不弹窗；参数编辑器仍通过双击/`_edit_point` 入口打开。
- [x] 运行上述定向测试，确认失败原因是新回调/分支尚不存在。

## Task 2：最小实现

**Files:** `src/dcs_ocr/ui.py`

- [x] 把按钮文字改成“重新框选选中点位”，绑定 `_reselect_selected_point_region`。
- [x] 新增 `_reselect_selected_point_region`，从 Treeview 当前行读取点位 ID；无选择直接返回；有选择时调用 `_select_region(("point_region", point_id))`。
- [x] 扩展 `_continue_region_setup`：收到 `point_region` tuple 后查找现有点位；若存在，仅赋值 `point["region"] = rect`，然后 `_refresh_points()`、`_save()`；若不存在返回。其余 anchor/新增点逻辑保持原样。
- [x] 运行定向测试至通过，再运行全量测试、py_compile 和 pip check。

## Task 3：发布

- [x] 在隔离 Tk 实例验证按钮实际触发框选入口，既有数值和 DI 点仅变更 ROI。
- [x] 使用项目 .venv 运行 `tools/build_portable.ps1`。
- [x] 检查 EXE PYZ 中按钮文本/回调和点位 ROI 更新分支。
- [x] 核对用户配置、日志和模型哈希；更新 handoff 的按钮用途及发布版本信息。

**约束：** 当前目录无 Git 仓库，沿用当前工作区，不做分支或提交。发布前自动备份原目录和用户数据，遵循现有构建脚本保护逻辑。规格：`docs/superpowers/specs/2026-12-16-point-edit-button-design.md`。
