# 点位修改按钮实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 主界面增加“修改选中点位”按钮，复用已有编辑器。

**Architecture:** 在现有操作栏删除按钮前插入 ttk.Button，绑定 `_edit_point`；保留双击事件及编辑器实现。

**Tech Stack:** Python、Tkinter/ttk、pytest、PyInstaller。

## Task 1：按钮和兼容行为

- [x] 扩展 `tests/test_ui_lifecycle.py::test_build_ui_includes_help_button`，检查 `修改选中点位` 的 command 等于 `app._edit_point`，并验证 `<Double-1>` 仍绑定同一方法。
- [x] 执行 `.venv/Scripts/python.exe -m pytest tests/test_ui_lifecycle.py -q`，确认缺少修改按钮的断言失败。
- [x] 在 `src/dcs_ocr/ui.py` 的删除按钮前添加：

```python
ttk.Button(actions, text="修改选中点位", command=self._edit_point).pack(side="left", padx=3)
```

- [x] 执行完整 pytest 和 py_compile；检查无选择时 `_edit_point()` 不打开编辑器。
- [x] 以隔离 Tk 实例检查按钮创建、实际回调打开旧数值/DI 编辑器、应用保存；不修改用户配置或操作用户窗口。
- [x] 检查操作栏布局，保证新增按钮及原有启动/停止在默认尺寸可见；必要时仅针对新增按钮采用局部布局调整。

## Task 2：发布验证

- [ ] 使用 `tools/build_portable.ps1` 和项目 .venv 构建便携包。
- [ ] 检查发布 EXE 的 PYZ 归档包含按钮文本及 `_edit_point` 绑定。
- [ ] 对照构建前备份核对配置、日志哈希，核对源模型和包内模型哈希。
- [ ] 更新 handoff 并说明验证边界。

## 执行约束

当前目录无 Git 仓库，沿用当前工作区，无分支/提交操作。复用已存在的构建备份策略，不停止用户程序，不覆盖用户配置。规格为 `docs/superpowers/specs/2026-12-16-point-edit-button-design.md`。本计划在当前会话 inline 执行。

## 执行记录

Task 1: complete — 78 passed in 1.58s，语法检查通过，隔离 Tk 编辑保存及默认操作栏宽度检查通过。
Ruling: 实际按钮保存检查发现既有编辑器将协议地址直接显示为一基输入，应用后地址减一；这是修改功能的直接数据完整性问题，因此同步修复地址输入框格式化。新增 tests/test_point_editor.py，覆盖数值/DI 的 FC03、FC04 及旧离散 DI，共五种编辑保存组合；红测显示 28/40029、28/30029 不一致，绿测验证修改参数后值和状态地址不变。
Ruling: 多次创建 Tk 根窗口出现本机 Tcl 初始化错误；集成测试改为模块级共享隐藏根窗口，每例销毁子控件，避免重复初始化。
历史 .tmp/verify_point_editor.py 使用旧输入框标签，不能用于当前版本；由新的正式编辑器回归测试替代。默认操作栏按钮宽度及间距共 930 px，默认窗口 1000 px 内可容纳，无需改布局。
