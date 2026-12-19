# DCS-OCR Handoff

更新日期：2026-12-19

> 本文件取代旧版 handoff。旧版中关于 `dist/DCS-OCR/config` 配置（7 点/medium/interval 2000）、`.tmp/previous-release-*` 备份路径的部分已过期，以本文件为准。

## 1. 项目目标

开发部署在 DCS 操作站 Windows 上的便携式只读采集软件：按固定周期截取一个当前组态画面，对固定 ROI 做 PaddleOCR 数值识别，并通过只读 Modbus TCP Server 提供点位值、有效状态、质量码和数据年龄。

首版范围：Windows 10/11 x64、Python 3.10–3.13 开发环境、CPU 推理、单画面、OCR 数值点。软件只做采集和只读发布，不承担控制、保护或安全联锁功能；截图成功不等于 DCS 源点位真实更新成功。

## 2. 当前进度

- 单画面 MVP 源码、测试、设计文档、模型准备脚本和便携构建脚本均已完成；版本 `v0.1.2`。旧 DI（颜色/吸管/去抖）功能已全部移除。
- `.venv` 为 Python 3.13.15 x64，已安装 PaddlePaddle 3.2.0、PaddleOCR 3.8.0、PaddleX 3.8.0、NumPy 2.3.5、OpenCV 4.10.0、pytest 9.2.0、PyInstaller 6.22.3。
- 已实现 ROI 像素缓存与分段计时；`models/PP-OCRv6_medium_rec/` 与 `models/PP-OCRv6_small_rec/` 均存在；UI“高级设置 → 识别模型”可切换 `models/` 下完整模型目录，保存后停止并重新启动采集生效。
- 最新发布包 `dist/DCS-OCR/` 构建于 2026-12-19 11:16:01（`v0.1.2`）：`DCS-OCR.exe` 45,395,329 bytes，发布目录约 768 MiB（805 MB 十进制），包含 medium 与 small 两套模型；主界面含“启动采集、停止采集、框选画面锚点、框选添加数值点、重新框选选中点位、删除选中点位、高级设置、截图预览、使用帮助、关于”；“关于”弹窗含名称、版本、GitHub 地址、作者标签及 `docs/二维码.png`。
- **当前 `dist/DCS-OCR/config/config.json` 实况（本窗口实测，与旧 handoff 记录不同）**：19 个数值点，`page.anchor_text=运行系统`，`capture.mode=window`、`window_title=运行系统`、`interval_ms=1000`、`max_publish_delay_ms=3000`、`stale_timeout_ms=5000`，`recognition.model_name=PP-OCRv6_small_rec`、`model_dir=models/PP-OCRv6_small_rec`，Modbus 已启用（`127.0.0.1:502`、unit_id=1）。`dist/DCS-OCR/logs/dcs-ocr.log` 仍为 18,881 bytes、最后修改 2026-12-16 19:07:54，未记录该配置之后的运行信息。
- **本轮增长审计与清理（2026-12-18）**：
  - 运行期未发现截图/日志无限膨胀：截图只在内存处理不落盘；磁盘日志 `RotatingFileHandler(maxBytes=2_000_000, backupCount=5)` 上限约 12 MB；UI 日志保留最近 500 行；采集事件队列上限 64（满时丢最旧）；OCR 缓存每轮替换只保留当前帧 ROI；配置备份为固定文件。
  - 第三方 OCR 库隔离实测（临时 HOME/cwd，medium 模型加载+多次识别）：cwd 无新增文件、模型目录无写入；HOME 仅创建 7 个空目录（`.cache/paddle/dataset`、`.paddlex/func_ret`、`.paddlex/locks`、`.paddlex/temp` 及其父目录）；Paddle/oneDNN 日志只输出 stderr，不写文件。
  - **发现并修复真实膨胀点**：`tools/build_portable.ps1` 每次构建新建 `pyinstaller-work-*`（约 0.9 GB）并保留旧发布备份 `previous-release-*`（约 0.75 GB），从不清理。清理前 `.tmp` 下 18 个目录合计约 15,080.8 MB。
  - 已修改构建脚本加入保留/清理策略，并在本次 `v0.1.2` 构建中验证：`pyinstaller-work-*` 自动删除，发布目录旧版本保留为 `.tmp/previous-release-20261219-111616`；`.tmp` 另有 `pytest-basetemp` 与两个 wheelhouse 目录。
- 工作区状态：本次版本更新涉及 `pyproject.toml`、`src/dcs_ocr/__init__.py`、`handoff.md` 与 `tools/build_portable.ps1`；`dist/`、`models/`、`.tmp/` 不进 Git。
- 真实 DCS 现场完整验收（当前 19 点配置下的截图场景、OCR 准确率与耗时、Modbus 互通、长时运行、干净离线目标机）尚未完成。

## 3. 已完成修改

- 基础功能：Tkinter UI、Win32 截图、PaddleOCR `TextRecognition` 封装、周期采集、质量状态、快照、只读 Modbus TCP Server（FC1/2/3/4，拒绝写功能码）、系统托盘、“使用帮助”和“关于”。
- 框选锚点/数值点及“重新框选选中点位”时主窗最小化，按窗口标题唯一匹配并 `PrintWindow` 截取指定窗口，取图后恢复主窗；未匹配或多匹配报错，不回退桌面截图。周期采集/预览仍遵循 `desktop/window` 截图来源。
- 仅数值点版本：新点默认 Holding Registers/FC03、float32、`scale=1`，主地址 `40021 + 2 × (ID - 1)`，有效/质量/年龄偏移 `+1000/+2000/+3000`。旧配置迁移备份 `config.json.pre-id-fc03.bak`/`config.json.pre-remove-di.bak` 并保留数值点映射；全局 FC02 与 FC03 40001–40020 状态表保留。
- ROI 缓存与分段计时：`AcquisitionService._ocr_cache` 以锚点/点位语义键保存图像签名与识别结果；状态事件包含 `capture_ms/crop_ms/ocr_ms/publish_ms/ocr_images/ocr_cache_hits`；状态栏显示分段耗时、送识别数和缓存命中数。
- 轻量模型与切换：新增官方 `models/PP-OCRv6_small_rec/`（保留 medium 原目录）；`tools/prepare_model.ps1` 支持 medium/small/tiny，目标目录存在时拒绝覆盖；`tools/build_portable.ps1` 按 `models/` 相对路径生成 `model-manifest.sha256` 并强制校验 small（若存在）。
- 长时运行加固：采集事件队列改为有界（64，丢弃最旧）；UI 事件轮询异常记录后继续调度；UI 日志文本框上限 500 行；磁盘日志使用 `RotatingFileHandler`（2 MB × 6 个文件）。
- README、`docs/设计方案.md`、`docs/开发与打包.md`、内置 `HELP_TEXT` 已说明 ROI 缓存、分段计时、模型准备/切换及回退注意事项。
- **本轮**：版本更新为 `v0.1.2`；`tools/build_portable.ps1` 从 `pyproject.toml` 读取并输出发布版本，同时保留 `$PrevReleaseKeep = 3` 与 `Invoke-BuildArtifactCleanup()` 清理策略。构建成功并完成发布复制后，删除所有 `pyinstaller-work-*`，并只保留最新 3 份 `previous-release-*`。清理失败不中断构建（`-ErrorAction SilentlyContinue`）。已实际清理历史目录，累计释放约 15.08 GB。
- 增长审计结论记录：运行期不保存截图、不写额外缓存文件；`PaddleOCR/PaddleX` 仅在用户 HOME 创建空目录；日志、UI 日志、事件队列、配置备份均有上限。

## 4. 关键文件

- `src/dcs_ocr/service.py`：周期截图、ROI 裁剪、OCR 像素缓存、分段计时、画面确认、质量状态、快照发布；事件队列上限 `EVENT_QUEUE_SIZE = 64`（line 17）。
- `src/dcs_ocr/ui.py`：配置界面、高级设置（延迟/超时/置信度/识别模型）、状态栏、帮助/关于窗口、托盘交互；`LOG_MAX_LINES = 500`（line 34），日志裁剪在 `_log()`（line 715）。
- `src/dcs_ocr/recognition.py`：PaddleOCR `TextRecognition` 封装与批量 `predict`。
- `src/dcs_ocr/capture.py`：Win32 桌面/指定窗口截图（仅内存，不写盘）。
- `src/dcs_ocr/config.py`：默认配置、校验、旧配置迁移/删除 DI 备份、模型路径。
- `src/dcs_ocr/modbus.py`、`src/dcs_ocr/snapshot.py`、`src/dcs_ocr/quality.py`：只读 Modbus Server、寄存器编码与状态快照、数值解析/质量码。
- `src/dcs_ocr/__main__.py`：日志配置；`RotatingFileHandler(logs/dcs-ocr.log, maxBytes=2_000_000, backupCount=5)`（line 13）。
- `src/dcs_ocr/tray.py`、`src/dcs_ocr/launcher.py`：托盘与启动入口（冻结 EXE 的 DLL 搜索路径配置）。
- `src/dcs_ocr/__init__.py`：`__version__ = "0.1.2"`。
- `models/PP-OCRv6_medium_rec/`：原 medium 模型（不得覆盖或删除）；`models/PP-OCRv6_small_rec/`：small 模型。
- `tools/build_portable.ps1`：便携打包脚本；本轮新增清理函数与调用，位于文件开头与末尾。`tools/prepare_model.ps1`：模型下载/准备。
- `tests/`：`test_service.py`、`test_ui_lifecycle.py`、`test_config.py`、`test_modbus.py`、`test_quality.py`、`test_tray.py`、`test_id_mapping.py` 等，共 104 项。
- `docs/设计方案.md`、`docs/开发与打包.md`、`README.md`：设计、打包与使用说明。
- `dist/DCS-OCR/`：最新 portable 发布包（含 `config/` 与 `logs/`；当前 config 为 19 点 small 配置）。
- `.tmp/`：当前保留 `.tmp/previous-release-20261219-111616`、`pytest-basetemp` 与两个 wheelhouse；没有 `pyinstaller-work-*` 目录。

## 5. 不能动的边界

- 保留 `models/PP-OCRv6_medium_rec/` 原文件，不覆盖、不重新下载；保留 `models/PP-OCRv6_small_rec/`。新增/切换模型前保留原目录以便回退；`tiny` 模型未获得下载授权。
- 不得删除/覆盖用户 `.venv`、`dist/DCS-OCR/config/`（当前 19 点 small 配置及四个备份文件）、`dist/DCS-OCR/logs/`、模型文件；需要重建发布包前确认目标 `DCS-OCR.exe` 未运行，并保留目标机原 `config/` 与 `logs/`。
- 本轮 `.tmp` 历史构建目录清理是用户明确授权的；构建脚本当前保留最新 3 份 `.tmp/previous-release-*`，不要移除该策略；若需保留更多备份，先与用户确认再调大 `$PrevReleaseKeep`。
- 不恢复已移除的 DI/颜色/吸管/去抖功能；不改动既有 Modbus 寄存器全局表、点位地址迁移和只读语义，除非用户明确授权。
- 不得将软件描述为可控制 DCS、保证源数据实时或可用于安全联锁；不得把截图成功等同于源点位真实更新。
- 不要擅自从 small 切回 medium 或覆盖 `dist/DCS-OCR/config/config.json`；当前配置已是 small（与旧 handoff 建议不同），变更现场配置或默认模型前先与用户确认并保留备份。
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

- **发布配置状态需与用户确认**：当前 `dist/DCS-OCR/config/config.json` 为 19 个数值点、`PP-OCRv6_small_rec`、`interval_ms=1000`、`max_publish_delay_ms=3000`、`stale_timeout_ms=5000`，与旧 handoff 记录的 7 点/medium/2000 不一致；日志无 2026-12-16 之后的新记录，无法据此证明该配置已完成真实验收。新窗口不要覆盖该配置，先核实用户意图与现场结果。
- `PP-OCRv6_small_rec` 在当前 19 点与真实 DCS 画面上的准确率、耗时未知；若出现误识别、锚点失配或跳变，应按旧约束评估切回 medium，但切换前保留配置备份并与用户确认。
- 19 点下每轮 OCR 负载比此前 7 点更大；缓存命中取决于 ROI 像素是否变化；目标机 CPU 核数与 Paddle 线程配置（默认 10 线程可能过订阅）尚未确认。
- 当前 `.tmp` 保留本次构建生成的 `previous-release-20261219-111616`；如需回退或重建发布包，仍应在安全位置显式备份当前 `dist/DCS-OCR/`（至少 `config/`、`logs/` 与 EXE）或通过 Git 源码重建。
- `tools/build_portable.ps1` 的清理逻辑已在 `v0.1.2` 完整构建中验证：构建成功、发布目录复制成功、`pyinstaller-work-*` 删除且旧发布备份保留，`dist/DCS-OCR/config` 与 `logs` 未被脚本删除。
- `README.md` 与 `docs/开发与打包.md` 已同步 `v0.1.2` 发布标签示例。
- 开发环境 `.venv\Lib\site-packages\__editable__.dcs_ocr-0.1.0.pth` 指向旧路径 `D:\Documents\Code\PaddleOCR-main\DCS-OCR\src`；直接运行 pytest 可能 `ModuleNotFoundError`，需继续用 `PYTHONPATH=src` 或确认后执行 `.venv\Scripts\python.exe -m pip install -e ".[dev]"` 修复。
- `tools/prepare_model.ps1` 使用 `Invoke-WebRequest`，此前沙箱曾报 TLS `SEC_E_NO_CREDENTIALS`；准备新模型时改用 Python `urllib` 并核对官方 SHA256。
- 现场 GUI 托盘、框选最小化恢复、真实 DCS 截图（前台/遮挡/最小化/DPI/RDP/弹窗）、Modbus 网络绑定/防火墙/接收端互通、长时运行（内存/句柄/日志轮转）、干净离线 Windows 10/11 x64 目标机依赖与运行库许可仍未完成。
- 发布目录约 768 MiB；模型来源/许可归档仍未补齐。第三方 OCR 库长时冻结 EXE 行为本轮只在开发环境做了短时隔离实测，未做长时间探针。

## 8. 已经跑过的测试

- **本窗口**：`PYTHONPATH=src .venv\Scripts\python.exe -m pytest`，退出码 0，共 104 项全部通过。
- **本窗口增长审计**：
  - 静态检查 `src/dcs_ocr/`：无截图落盘、无额外文件日志/临时文件写入；日志、UI 日志、事件队列、OCR 缓存、配置备份均有界。
  - 隔离探针：临时 HOME/cwd 下加载 `PP-OCRv6_medium_rec` 并对合成图 `123.45` 推理 4 次；识别结果正确（置信度约 0.999），cwd 无新增/变更文件，模型目录无新增文件，HOME 仅创建 7 个空目录（无文件）。
  - PowerShell 语法解析 `tools/build_portable.ps1` 通过。
  - 清理函数沙箱测试：5 个 `previous-release-*` 保留最新 3 个、旧 2 个删除；3 个 `pyinstaller-work-*` 全部删除。
  - 实际清理验证：清理前 18 个目录 15,080.8 MB；清理后目标目录数量 0；`.tmp` 仅剩 3 个非目标目录；`dist/DCS-OCR` 文件完好（约 768.1 MiB）。
- **历史记录（来自旧 handoff，本窗口未重跑）**：此前全量 pytest `104 passed`；ROI 缓存测试（不变跳过 OCR、单点变化只送该点、锚点变化触发重确认及质量码 4、OCR 异常不缓存下轮重试、事件含分段计时/送识别数/命中数）；模型选择测试；按钮顺序与关于弹窗测试；合成 ROI 基准（本机 i5-10210U：small 8 张约 323–387 ms、1 张约 53–70 ms；medium 8 张约 3.6–3.8 s、1 张约 0.6 s）。本窗口 `v0.1.2` 便携构建成功，EXE 45,395,329 bytes，medium/small 模型文件、`release-dependencies.txt`、`model-manifest.sha256` 均已生成。
- **现场反馈（用户描述，旧记录）**：7 点 medium 版本“送识别 7、缓存命中 0”、OCR 约 3000 ms；本机日志未保存该次现场记录。当前 19 点 small 配置的现场结果尚未记录。
- **未完成**：当前 19 点配置的现场准确率/耗时验收；长时冻结 EXE 稳定性与离线目标机验收。

## 9. 下一步计划

1. 先与用户确认当前 `dist/DCS-OCR/config/config.json`（19 点、small、interval 1000、maxDelay 3000、stale 5000、Modbus 502）是否为目标现场配置，以及是否已有真实现场试跑结果；在任何修改前备份 `dist/DCS-OCR/config/` 与 `logs/`。
2. 保留本次 `v0.1.2` 构建产物和 `.tmp/previous-release-20261219-111616` 回退目录；后续重建前确认 `DCS-OCR.exe` 未运行，并继续核对 `config/` 与 `logs/` 不被覆盖。
3. 完成真实 DCS 现场验收：对当前所有点位及中文锚点核对静态、变化、负号、小数点、边界值/告警颜色下的识别准确率；记录状态栏 OCR 耗时、送识别图像数、缓存命中数与质量码。若 small 有误识别或锚点失配，先备份配置并评估回退 `PP-OCRv6_medium_rec`。
4. 根据实测周期与目标机 CPU 核数评估 `interval_ms`、`max_publish_delay_ms`、`stale_timeout_ms` 及 Paddle 线程配置；在 19 点负载下确认是否满足更新延迟要求。
5. 继续现场验收：托盘交互、锚点/点位重新框选、遮挡/最小化/DPI/RDP/弹窗截图、Modbus FC1/2/3/4 互通与防火墙绑定、长时运行稳定性（日志轮转、内存与句柄）、干净离线 Windows 10/11 x64 目标机依赖与许可归档。
6. 视需要修复 `.venv` editable 安装路径（确认安全后执行 `pip install -e ".[dev]"`），并提交 `tools/build_portable.ps1` 修改（当前仅该文件有未提交 diff）。

## 10. 新窗口启动提示词

```text
请先阅读 handoff.md 与 README.md。本任务为 DCS-OCR v0.1.2：单画面、固定 ROI、PaddleOCR 数值识别、只读 Modbus TCP Server，仅支持数值点，DI 功能已移除且不恢复；全局 FC02 与 FC03 40001–40020 状态表保留，数值点默认 40021 + 2 × (ID - 1)，旧配置迁移备份不可覆盖。

当前关键事实：
- dist/DCS-OCR/ 已于 2026-12-19 11:16:01 构建为 `v0.1.2`，含 medium 与 small 两套模型；当前 dist 配置实测为 19 个数值点、PP-OCRv6_small_rec、interval_ms=1000、max_publish_delay_ms=3000、stale_timeout_ms=5000、Modbus 启用 127.0.0.1:502；现场验收状态待确认。不要擅自覆盖 dist 配置或日志。
- 运行期无截图落盘；日志 RotatingFileHandler 2MB×5 备份（约 12MB 上限）；UI 日志 500 行；事件队列 64；第三方 PaddleOCR/PaddleX 隔离实测仅创建 HOME 空目录、不写文件/日志。
- 已修改 tools/build_portable.ps1：成功构建后删除全部 `.tmp/pyinstaller-work-*`，仅保留最新 3 份 `.tmp/previous-release-*`；`v0.1.2` 完整构建已验证该逻辑，当前保留一份本次构建前的发布备份。
- 全量 pytest 本轮已跑：`PYTHONPATH=src .venv\Scripts\python.exe -m pytest`，退出码 0，104 项通过。`.venv` 的 editable pth 指向旧路径，需用 `PYTHONPATH=src` 或确认后修复 editable 安装。

边界：保留 models/PP-OCRv6_medium_rec 与 small 原文件；不覆盖用户 .venv、dist 的 config/logs、模型；不恢复 DI；不改 Modbus 语义；不宣称可控制 DCS 或保证实时/安全联锁；只发布完整 dist/DCS-OCR；不要运行时联网下载模型。下一步优先确认当前 19 点 small 配置与现场验收结果。未经用户明确授权不要删除备份、切换发布模型或覆盖配置。
```
