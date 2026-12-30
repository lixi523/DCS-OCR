# DCS-OCR Handoff

更新日期：2026-12-28

## 1. 项目目标

开发部署在 DCS 操作站 Windows 上的便携式只读采集软件：按固定周期截取一个当前组态画面，对固定 ROI 做 PaddleOCR 数值识别，并通过只读 Modbus TCP Server 提供点位值、有效状态、质量码和数据年龄。

首版范围：Windows 10/11 x64、Python 3.10–3.13 开发环境、CPU 推理、单画面、OCR 数值点。软件只做采集和只读发布，不承担控制、保护或安全联锁功能；截图成功不等于 DCS 源点位真实更新成功。

## 2. 当前进度

- 当前发布版本：`v0.1.3`。`main` 最新提交为 `031f1a2 更新使用教程并补充界面说明`，工作区干净；本地 `main`、`x32` 与 `v0.1.3` 均指向该提交；版本号在 `pyproject.toml` 和 `src/dcs_ocr/__init__.py` 均已为 `0.1.3`。
- `v0.1.3` 已提交、推送并再次移动到最新提交；GitHub Actions `Build and Release` 对 `main` 推送（`52308145811`）和 `v0.1.3` 标签推送（`52308152747`）均已成功，conclusion 均为 `success`；GitHub Release 资产 `DCS-OCR-v0.1.3-win64.zip`（351,602,660 bytes）已于 2026-12-28T13:57:12Z 重新上传。项目工作流只匹配小写 `v*`，大写 `V0.1.3` 不会触发 CI。
- 单画面 MVP 源码、测试、设计文档、模型准备脚本和便携构建脚本均已完成；旧 DI（颜色/吸管/去抖）功能已全部移除。
- 已实现 Win32 桌面/指定窗口截图、ROI 裁剪、PaddleOCR `TextRecognition` 封装、周期采集、质量状态、快照、只读 Modbus TCP Server（FC1/2/3/4）、系统托盘、使用帮助、关于窗口和高级设置。
- 已实现 ROI 像素缓存与分段计时；`models/PP-OCRv6_medium_rec/` 与 `models/PP-OCRv6_small_rec/` 均存在；UI“高级设置 → 识别模型”可切换 `models/` 下完整模型目录，保存后停止并重新启动采集生效。
- 界面已按内容收紧并完成实测：主窗口内容请求宽度约 478 px（下限 `max(460, reqwidth)`）；采集配置框与运行状态框均宽 462 px、左右 `padx=8`；窗口标题输入框约 106 px，使选择窗口按钮及周期文本/输入框整体右移 30 px；日志文本框使用 `width=1` 自适应拉伸。
- “选择窗口”已改为图标按钮，保留 `_choose_window` 操作，悬停气泡提示“选择窗口”；端口输入框 `width=4`、地址输入框 `width=4`、周期输入框 `width=5`。其他操作按钮也已改为 Pillow 绘制图标按钮并带悬停提示，图标生成失败时回退文字。
- 使用帮助中的《DCS-OCR 使用教程》已同步最新界面和操作：图标按钮与气泡提示、选择窗口对话框、截图预览红/绿标注、保存配置位置、点位编辑/自动保存、运行状态/列表列宽、高级设置和托盘说明。
- 最新本地便携发布包由 `tools/build_portable.ps1` 在 2026-12-28 21:39:40 构建，输出 `dist/DCS-OCR/DCS-OCR.exe`（45,405,500 bytes）；发布目录约 768 MiB，包含 medium 与 small 两套模型。
- **当前 `dist/DCS-OCR/config/config.json` 实测**：19 个数值点，`page.anchor_text=运行系统`，`capture.mode=window`、`window_title=运行系统`、`interval_ms=1000`、`max_publish_delay_ms=3000`、`stale_timeout_ms=5000`，`recognition.model_name=PP-OCRv6_small_rec`、`model_dir=models/PP-OCRv6_small_rec`，Modbus 已启用（`127.0.0.1:502`、`unit_id=1`）。`dist/` 与 `.tmp/` 不纳入 Git。
- `dist/DCS-OCR/config/` 当前有 `config.json`、`config.json.bak`、`config.json.pre-id-fc03.bak`、`config.json.pre-remove-di.bak`；不要覆盖运行配置和备份。`dist/DCS-OCR/logs/dcs-ocr.log` 仍是旧记录，不能据此证明当前配置已完成现场验收。
- 真实 DCS 现场完整验收（当前 19 点配置下的截图场景、OCR 准确率与耗时、Modbus 互通、长时运行、干净离线目标机）尚未完成。

## 3. 已完成修改

- 基础功能：Tkinter UI、Win32 截图、PaddleOCR `TextRecognition` 封装、周期采集、质量状态、快照、只读 Modbus TCP Server、系统托盘、“使用帮助”和“关于”。
- 框选锚点/数值点及“重新框选选中点位”时主窗最小化，按窗口标题唯一匹配并 `PrintWindow` 截取指定窗口，取图后恢复主窗；未匹配或多匹配报错，不回退桌面截图。周期采集/预览仍遵循 `desktop/window` 截图来源。
- 仅数值点版本：新点默认 Holding Registers/FC03、float32、`scale=1`，主地址 `40021 + 2 × (ID - 1)`，有效/质量/年龄偏移 `+1000/+2000/+3000`。旧配置迁移备份 `config.json.pre-id-fc03.bak`/`config.json.pre-remove-di.bak` 并保留数值点映射；全局 FC02 与 FC03 40001–40020 状态表保留。
- ROI 缓存与分段计时：`AcquisitionService._ocr_cache` 以锚点/点位语义键保存图像签名与识别结果；状态事件包含 `capture_ms/crop_ms/ocr_ms/publish_ms/ocr_images/ocr_cache_hits`；状态栏显示分段耗时、送识别数和缓存命中数。
- 轻量模型与切换：新增官方 `models/PP-OCRv6_small_rec/`（保留 medium 原目录）；`tools/prepare_model.ps1` 支持 medium/small/tiny，目标目录存在时拒绝覆盖；`tools/build_portable.ps1` 按 `models/` 相对路径生成 `model-manifest.sha256` 并强制校验 small（若存在）。
- 长时运行加固：采集事件队列有界（64，丢弃最旧）；UI 事件轮询异常记录后继续调度；UI 日志文本框上限 500 行；磁盘日志使用 `RotatingFileHandler`（2 MB × 6 个文件）。
- 便携构建清理：`tools/build_portable.ps1` 成功构建后删除 `.tmp/pyinstaller-work-*`，仅保留最新 3 份 `.tmp/previous-release-*`，清理失败不中断构建。
- 界面改造：截图预览叠加每个 ID 的绿色框和 `IDx` 标注、红色锚点框和“锚点”标注；点位列表按标题和单元格内容自动列宽；主窗口按控件请求宽度收紧；所有操作按钮改为 Pillow 绘制图标按钮并带悬停提示，图标生成失败回退文字；保存配置按钮移至高级设置右侧；采集配置区改两行紧凑布局，采集配置框与运行状态框左右对齐；选择窗口图标按钮、端口/地址/周期输入框宽度调整；窗口标题输入框改为 `width=14, ipadx=1`，使选择窗口按钮及周期控件右移 30 px；日志文本框改为 `width=1` 自适应。
- 版本与文档：`pyproject.toml`、`src/dcs_ocr/__init__.py` 更新为 `0.1.3`；`README.md`、`docs/开发与打包.md` 更新版本与说明。
- 使用帮助教程：`src/dcs_ocr/ui.py` 的 `_build_help_text()` / `HELP_TEXT` 已按最新界面更新，补充图标按钮与气泡提示、选择窗口列表、截图预览锚点/ID 标注、保存配置位置、点位编辑/自动保存、运行状态/列表列宽、高级设置和系统托盘说明；保留首次配置、质量码、ROI 缓存、Modbus 地址公式和全局寄存器点表。
- 测试与发布：`tests/test_point_editor.py` 改用 `app.edit_button`；`tests/test_ui_lifecycle.py` 版本断言更新为 `v0.1.3`，帮助文本测试新增新界面关键词断言；当前测试共 104 项。

## 4. 关键文件

- `src/dcs_ocr/ui.py`：配置界面、图标绘制、悬停提示、采集配置区、截图预览叠加、点位列表、高级设置、状态栏、帮助/关于窗口、托盘交互；窗口尺寸逻辑在 `_fit_main_window()`，采集配置框在 `_build_ui()`。
- `src/dcs_ocr/service.py`：周期截图、ROI 裁剪、OCR 像素缓存、分段计时、画面确认、质量状态、快照发布；事件队列上限 `EVENT_QUEUE_SIZE = 64`。
- `src/dcs_ocr/recognition.py`：PaddleOCR `TextRecognition` 封装与批量 `predict`。
- `src/dcs_ocr/capture.py`：Win32 桌面/指定窗口截图（仅内存，不写盘）。
- `src/dcs_ocr/config.py`：默认配置、校验、旧配置迁移/删除 DI 备份、模型路径。
- `src/dcs_ocr/modbus.py`、`src/dcs_ocr/snapshot.py`、`src/dcs_ocr/quality.py`：只读 Modbus Server、寄存器编码与状态快照、数值解析/质量码。
- `src/dcs_ocr/__main__.py`：日志配置；`RotatingFileHandler(logs/dcs-ocr.log, maxBytes=2_000_000, backupCount=5)`。
- `src/dcs_ocr/tray.py`、`src/dcs_ocr/launcher.py`：托盘与启动入口（冻结 EXE 的 DLL 搜索路径配置）。
- `src/dcs_ocr/__init__.py`：`__version__ = "0.1.3"`。
- `models/PP-OCRv6_medium_rec/`、`models/PP-OCRv6_small_rec/`：两套官方模型目录，不得删除或覆盖。
- `tools/build_portable.ps1`：便携打包脚本；`tools/prepare_model.ps1`：模型下载/准备。
- `tests/`：`test_service.py`、`test_ui_lifecycle.py`、`test_config.py`、`test_modbus.py`、`test_quality.py`、`test_tray.py`、`test_id_mapping.py`、`test_point_editor.py` 等，共 104 项。
- `docs/设计方案.md`、`docs/开发与打包.md`、`README.md`：设计、打包与使用说明。
- `dist/DCS-OCR/`：最新 portable 发布包（含 `config/` 与 `logs/`；当前 config 为 19 点 small 配置）。
- `.tmp/`：当前保留两个 wheelhouse 目录、`system-tray-progress.md` 与最新发布备份 `previous-release-20261228-214003`；没有 `pyinstaller-work-*` 目录。

## 5. 不能动的边界

- 保留 `models/PP-OCRv6_medium_rec/` 原文件，不覆盖、不重新下载；保留 `models/PP-OCRv6_small_rec/`。新增/切换模型前保留原目录以便回退；`tiny` 模型未获得下载授权。
- 不得删除/覆盖用户 `.venv`、`dist/DCS-OCR/config/`（当前 19 点 small 配置及四个备份文件）、`dist/DCS-OCR/logs/`、模型文件；需要重建发布包前确认目标 `DCS-OCR.exe` 未运行，并保留目标机原 `config/` 与 `logs/`。
- `.tmp` 历史构建目录清理已获得用户授权；构建脚本当前保留最新 3 份 `.tmp/previous-release-*`，不要移除该策略；如需保留更多备份，先与用户确认再调大 `$PrevReleaseKeep`。
- 不恢复已移除的 DI/颜色/吸管/去抖功能；不改动既有 Modbus 寄存器全局表、点位地址迁移和只读语义，除非用户明确授权。
- 不得将软件描述为可控制 DCS、保证源数据实时或可用于安全联锁；不得把截图成功等同于源点位真实更新。
- 不要擅自从 small 切回 medium 或覆盖 `dist/DCS-OCR/config/config.json`；当前配置已是 small，变更现场配置或默认模型前先与用户确认并保留备份。
- 现场只能发布完整 `dist/DCS-OCR/` 目录，不复制 `build` 或仅复制 EXE；不要改成运行时联网下载模型。
- 不得向用户输出或写入凭证/密钥；本项目暂无凭证需求。

## 6. 已经否掉的方案

- 首版不做多画面自动轮巡，只采集一个配置画面。
- 不做 Modbus Client 主动写远端 Server；当前只读 Server，写功能码拒绝。
- 不恢复 DI 颜色/图形识别、吸管取色和去抖模块。
- 固定 ROI 首版不做整屏文字检测；只使用文字识别模型。
- 不在运行中的发布程序联网下载模型；模型随发布包携带。
- Windows 7 不纳入首版；不假定重新打包即可支持 Win7。
- 实际实现为 Tkinter 与项目内 Modbus 代码，不采用早期设计文档中的 PySide6/第三方 Modbus 库建议；后续以代码为准。
- 仅调大 `max_publish_delay_ms` 不提高更新速度，只放宽超期判无效门限，不能当性能优化。
- 把 ROI 裁得更紧不能降低 OCR 时间：预处理会把最小输入宽度固定到 320，成本主要取决于送识别图像数量与模型本身。
- 在点数多且每轮像素都变化的场景下，单靠像素缓存无法显著提升速度，必须降低单张推理成本（轻量模型、线程配置或专用识别方案）。
- 不采用截图落盘/长期保存原始截图调试的方案；运行时不保存截图。
- 不采用无限保留历史打包目录/构建暂存目录的方案；改为成功构建后自动清理，仅保留最新 3 份发布备份。

## 7. 当前风险点

- **发布配置状态需与用户确认**：当前 `dist/DCS-OCR/config/config.json` 为 19 个数值点、`PP-OCRv6_small_rec`、`interval_ms=1000`、`max_publish_delay_ms=3000`、`stale_timeout_ms=5000`，与旧 handoff 的 7 点/medium/2000 不一致；日志没有可证明当前配置已完成现场验收的记录。新窗口不要覆盖该配置，先核实用户意图与现场结果。
- `PP-OCRv6_small_rec` 在当前 19 点与真实 DCS 画面上的准确率、耗时未知；若出现误识别、锚点失配或跳变，应先保留配置备份并与用户确认后评估切回 medium。
- 19 点下每轮 OCR 负载比此前 7 点更大；缓存命中取决于 ROI 像素是否变化；目标机 CPU 核数与 Paddle 线程配置（默认 10 线程可能过订阅）尚未确认。
- 最新构建曾遇到 PyInstaller 临时 `base_library.zip` 工作目录瞬态消失，重试后成功；当前最终构建和 CI 均成功，但后续构建仍需关注同类瞬态问题。
- `v0.1.3` 标签已被强制移动并重新发布多次；后续变更若需重新发布，需确认是否继续移动同名标签或改用新版本号，避免发布资产与客户端缓存混淆。
- `README.md` 与 `docs/开发与打包.md` 已同步 `v0.1.3` 发布标签示例；后续改版本时需同步 `pyproject.toml`、`__init__.py` 和测试中的版本断言。
- 开发环境 `.venv\Lib\site-packages\__editable__.dcs_ocr-0.1.0.pth` 曾指向旧路径，需继续用 `PYTHONPATH=src` 或确认后修复 editable 安装。
- `tools/prepare_model.ps1` 使用 `Invoke-WebRequest`，此前沙箱曾报 TLS `SEC_E_NO_CREDENTIALS`；准备新模型时改用 Python `urllib` 并核对官方 SHA256。
- 现场 GUI 托盘、框选最小化恢复、真实 DCS 截图（前台/遮挡/最小化/DPI/RDP/弹窗）、Modbus 网络绑定/防火墙/接收端互通、长时运行（内存/句柄/日志轮转）、干净离线 Windows 10/11 x64 目标机依赖与运行库许可仍未完成。
- 发布目录约 768 MiB；模型来源/许可归档仍未补齐。第三方 OCR 库长时冻结 EXE 行为曾在开发环境做过短时隔离实测，未做长时间探针。

## 8. 已经跑过的测试

- 最新复核：完整 `.venv\Scripts\python.exe -m pytest -q` 通过（104 项）；定向 `tests\test_ui_lifecycle.py` 21 项通过；`git diff --check` 通过。
- 本轮界面验证：启动 Tk 测量得到主窗口内容请求宽度约 478 px；采集配置框设置为随窗口拉伸、左右 `padx=8`；调整后采集配置框与运行状态框均宽 462 px，窗口标题输入框约 106 px，选择窗口按钮及周期控件按预期右移 30 px。
- 最新构建验证：`tools/build_portable.ps1` 成功生成 `dist/DCS-OCR/DCS-OCR.exe`（45,405,500 bytes，2026-12-28 21:39:40）；GitHub Actions `Build and Release` 对 `main` 与 `v0.1.3` 均成功，Release 资产已重新上传。
- 历史隔离探针：临时 HOME/cwd 下加载 `PP-OCRv6_medium_rec` 对合成图 `123.45` 推理 4 次；识别结果正确，cwd/模型目录无新增文件，HOME 仅创建空目录。
- 历史 PowerShell 语法检查和清理函数测试：5 个 `previous-release-*` 保留最新 3 个、旧 2 个删除；`pyinstaller-work-*` 全部删除；实际清理后 `.tmp` 不再保留旧工作目录。
- 历史测试记录：全量 pytest 通过；ROI 缓存测试（不变跳过 OCR、单点变化只送该点、锚点变化触发重确认及质量码 4、OCR 异常不缓存下轮重试、事件含分段计时/送识别数/命中数）；模型选择测试；按钮顺序与关于弹窗测试；合成 ROI 基准（本机 i5-10210U：small 8 张约 323–387 ms、1 张约 53–70 ms；medium 8 张约 3.6–3.8 s、1 张约 0.6 s）。
- **未完成**：当前 19 点配置的现场准确率/耗时验收；长时冻结 EXE 稳定性与离线目标机验收。

## 9. 下一步计划

1. 先与用户确认当前 `dist/DCS-OCR/config/config.json`（19 点、small、interval 1000、maxDelay 3000、stale 5000、Modbus 502）是否为目标现场配置，以及是否已有真实现场试跑结果；在任何修改前备份 `dist/DCS-OCR/config/` 与 `logs/`。
2. 完成真实 DCS 现场验收：对当前所有点位及中文锚点核对静态、变化、负号、小数点、边界值/告警颜色下的识别准确率；记录状态栏 OCR 耗时、送识别图像数、缓存命中数与质量码。若 small 有误识别或锚点失配，先备份配置并评估回退 `PP-OCRv6_medium_rec`。
3. 根据实测周期与目标机 CPU 核数评估 `interval_ms`、`max_publish_delay_ms`、`stale_timeout_ms` 及 Paddle 线程配置；在 19 点负载下确认是否满足更新延迟要求。
4. 继续现场验收：托盘交互、锚点/点位重新框选、遮挡/最小化/DPI/RDP/弹窗截图、Modbus FC1/2/3/4 互通与防火墙绑定、长时运行稳定性（日志轮转、内存与句柄）、干净离线 Windows 10/11 x64 目标机依赖与许可归档。
5. 后续版本变更时同步更新版本号、发布文档、测试断言，并在提交后推送；发布标签必须使用小写 `v*` 才能触发 GitHub Actions。

## 10. 新窗口启动提示词

```text
请先阅读 handoff.md 与 README.md。本任务为 DCS-OCR v0.1.3：单画面、固定 ROI、PaddleOCR 数值识别、只读 Modbus TCP Server，仅支持数值点，DI 功能已移除且不恢复；全局 FC02 与 FC03 40001–40020 状态表保留，数值点默认 40021 + 2 × (ID - 1)，旧配置迁移备份不可覆盖。

当前关键事实：
- main 最新提交为 `031f1a2 更新使用教程并补充界面说明`；本地 main、x32 与 v0.1.3 均指向该提交；版本号在 pyproject.toml 与 dcs_ocr.__init__ 均为 0.1.3；工作区干净。`v0.1.3` 已重新推送，GitHub Actions 对 main 和 v0.1.3 的 Build and Release 均成功，Release 资产已更新（小写 v* 才会触发 CI）。
- 使用帮助中的《DCS-OCR 使用教程》已按最新界面更新（图标按钮/气泡提示、选择窗口、截图预览标注、保存配置位置、点位编辑、运行状态、高级设置、Modbus 地址和托盘说明）。
- dist/DCS-OCR/ 最新本地构建为 v0.1.3，EXE 45,405,500 bytes（2026-12-28 21:39:40）；当前 dist 配置实测为 19 个数值点、PP-OCRv6_small_rec、interval_ms=1000、max_publish_delay_ms=3000、stale_timeout_ms=5000、Modbus 启用 127.0.0.1:502；现场验收状态待确认。不要擅自覆盖 dist 配置或日志。
- 运行期无截图落盘；日志 RotatingFileHandler 2MB×6 个文件；UI 日志 500 行；事件队列 64；第三方 PaddleOCR/PaddleX 曾在开发环境做隔离探针，仅创建 HOME 空目录、不写文件/日志。
- tools/build_portable.ps1 成功构建后会删除 .tmp/pyinstaller-work-*，仅保留最新 3 份 .tmp/previous-release-*；当前 .tmp 无旧的 pyinstaller-work 或 previous-release 目录。
- 当前测试 104 项；完整 pytest 通过，UI 生命周期测试 21 项通过，CI 测试任务通过，git diff --check 通过。`.venv` 的 editable 安装路径若失效需使用 `PYTHONPATH=src` 或确认后修复。

边界：保留 models/PP-OCRv6_medium_rec 与 small 原文件；不覆盖用户 .venv、dist 的 config/logs、模型；不恢复 DI；不改 Modbus 语义；不宣称可控制 DCS 或保证实时/安全联锁；只发布完整 dist/DCS-OCR；不要运行时联网下载模型。下一步优先确认当前 19 点 small 配置与现场验收结果。未经用户明确授权不要删除备份、切换发布模型或覆盖配置。
```
