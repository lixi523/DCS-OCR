# DCS-OCR 系统托盘与选区窗口行为实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 关闭主窗时将 DCS-OCR 收入托盘，并在锚点、数值和 DI 区域选取期间最小化主窗、结束后恢复。

**Architecture:** 新增薄的托盘适配器，使用 pystray 和 Pillow 创建图标/菜单；托盘线程只向线程安全队列发送命令，Tk 主线程轮询并执行恢复或退出。DcsOcrApp 负责隐藏、恢复、退出及选区最小化/恢复，已有 ROI 预览与坐标逻辑保持不变。

**Tech Stack:** Python 3.13、Tkinter、pystray、Pillow、pytest、PyInstaller。

**Spec:** `DCS-OCR/docs/superpowers/specs/2026-12-16-system-tray-design.md`

## Global Constraints

- 功能与发布内容限定在 `DCS-OCR/`。
- 目标为 Windows 10/11 x64；不承诺其他操作系统或架构。
- 保留已有模型、`.venv`、`.tmp`、发布配置和其他文件。
- 托盘回调不得直接调用 Tk 控件；所有 Tk 窗口操作在 Tk 主线程执行。
- 区域取消、关闭选区窗和异常路径必须恢复主窗；取消配置对话框不提交配置。

## Review Focus

- 托盘图标建立失败时，关闭操作不能隐藏主窗造成应用失去可见入口；测试 close-to-tray 失败保持窗口可见。
- 托盘线程发出命令时，Tk 操作必须只由主线程处理；测试命令入队及主线程分派。
- 选区框选完成、用户取消、截图失败三种退出路径都恢复主窗；测试每一条路径。
- 锚点文字输入/点位设置要在恢复主窗后触发；测试选区完成先恢复再继续配置回调。
- 冻结包必须包含 pystray 的动态 Windows 后端依赖；最终构建后检查包内文件并启动 GUI。

---

### Task 1: 托盘适配器与命令分派

**Files:**
- Create: `DCS-OCR/src/dcs_ocr/tray.py`
- Modify: `DCS-OCR/tests/test_tray.py`

**Interfaces:**
- `TrayController(commands: queue.Queue[str])` 创建 pystray 图标；`start()` 使用非阻塞运行；`stop()` 关闭图标。
- 双击图标和“显示窗口”菜单项向队列写入 `"show"`；“退出”菜单项写入 `"exit"`。
- 可注入/替换 icon factory，使单元测试不启动 Windows 原生托盘。

- [x] **Step 1: 写失败测试**：验证 show/exit 回调分别向队列写入对应命令，`start()` 与 `stop()` 调用图标生命周期接口，并覆盖 Windows 单击/双击消息。
- [x] **Step 2: 运行测试并确认缺少接口/消息常量时失败。**
- [x] **Step 3: 实现 `TrayController` 和 Windows 双击适配**：使用 pystray 菜单，Pillow 生成图标，托盘回调只入队；屏蔽 `WM_LBUTTONUP`，仅 `WM_LBUTTONDBLCLK` 激活默认菜单项。
- [x] **Step 4: 重跑定向测试并确认通过。**

### Task 2: Tk 窗口行为、依赖与发布包

**Files:**
- Modify: `DCS-OCR/src/dcs_ocr/ui.py`
- Modify: `DCS-OCR/pyproject.toml`
- Modify: `DCS-OCR/requirements-runtime.txt`
- Modify: `DCS-OCR/tools/build_portable.ps1`
- Modify: `DCS-OCR/tests/test_ui_lifecycle.py`

**Interfaces:**
- `DcsOcrApp` 持有托盘命令队列和 `TrayController`；现有 `_poll_events` 每轮处理待办托盘命令。
- 托盘 show 执行 `deiconify`、`lift`；exit 调用现有 `close()`；主窗 WM_DELETE_WINDOW 执行隐藏而非退出。
- `_select_region(purpose)` 先 `iconify()`，再经 Tk `after` 延迟获取截图；选区完成/取消/失败都恢复主窗。

- [x] **Step 1: 写失败测试**：用 fake root 验证关闭隐藏、托盘命令分派、三类选区最小化和延迟截图，框选完成/取消/异常均恢复，托盘初始化失败保持主窗可见。
- [x] **Step 2: 运行定向测试并确认现有 UI 行为不满足要求。**
- [x] **Step 3: 实现 UI 生命周期和选区恢复**：选区后恢复窗口再弹配置输入；真实退出停止服务和托盘后销毁 root。
- [x] **Step 4: 将 `pystray` 加入运行依赖，PyInstaller 收集其模块、metadata 和 Windows 后端。**
- [x] **Step 5: 定向/完整测试通过（35 passed），`pip check` 无 broken requirements。**
- [x] **Step 6: 最终便携包重建成功；发布目录含 pystray Windows 后端、metadata 和 OCR 依赖 metadata；模型哈希匹配，用户配置/日志已恢复；冻结 EXE 已启动并可读取 GUI 状态。**

## 工作区约束

当前目录不属于 Git 仓库，故不创建 Git branch/worktree，也不执行 commit。实施过程不覆盖用户发布配置；构建前按已采用的方式备份并恢复配置与日志。
