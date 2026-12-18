# DCS-OCR Handoff

更新日期：2026-12-18

## 1. 项目目标

开发部署在 DCS 操作站 Windows 上的便携式只读采集软件：按固定周期截取一个当前组态画面，对固定 ROI 做 PaddleOCR 数值识别，并通过只读 Modbus TCP Server 提供点位值、有效状态、质量码和数据年龄。

首版范围：Windows 10/11 x64、Python 3.10–3.13 开发环境、CPU 推理、单画面、OCR 数值点。软件只做采集和只读发布，不承担控制、保护或安全联锁功能；截图成功不等于 DCS 源点位真实更新成功。

## 2. 当前进度

- 单画面 MVP 源码、测试、设计文档、模型准备脚本和便携构建脚本均已完成。当前版本仅支持 OCR 数值点；旧 DI（颜色/吸管/去抖）功能已全部移除。
- `.venv` 为 Python 3.13.15 x64，已安装 PaddlePaddle 3.2.0、PaddleOCR 3.8.0、PaddleX 3.8.0、NumPy 2.3.5、OpenCV 4.10.0、pytest 9.2.0、PyInstaller 6.22.3；此前 `pip check` 通过。
- 2026-12-18 已实现 ROI 像素缓存与分段计时：锚点和点位 ROI 像素与上次完全一致时跳过 OCR，复用上次 `(text, score)`；仅首次或变化的 ROI 送入 `recognize_many`；OCR 异常不写缓存并下轮重试；锚点变化仍触发重新确认。
- 现场运行反馈（7 个点位、medium 模型）：状态栏约“送识别 7、缓存命中 0”，OCR 约 3000 ms。说明该画面各点位数值每轮都在变化，缓存几乎不减少工作量；主要耗时仍是 CPU OCR 推理。
- 2026-12-18 已新增官方轻量模型 `models/PP-OCRv6_small_rec/`（保留 `models/PP-OCRv6_medium_rec/` 原目录不动）；UI“高级设置 → 识别模型”可选择 `models/` 下的完整模型目录，保存后停止并重新启动采集生效。
- 合成 ROI 基准（开发机 i5-10210U、4 核 8 线程，CPU）：`small` 批量 8 张约 323–387 ms、单张约 53–70 ms；`medium` 批量 8 张约 3.6–3.8 s、单张约 0.6 s。合成中文锚点“运行系统”、负数、小数点样本上两模型输出一致且置信度 1.0；真实 DCS 画面上的 `small` 准确率与耗时尚未验收。
- 最新发布包 `dist/DCS-OCR/`（2026-12-18 22:05，v0.1.1）已构建：EXE 45,392,291 bytes、发布目录约 805 MB，包含 medium 与 small 两套模型；上一版备份在 `.tmp/previous-release-20261218-220610/`。主界面按钮依次为“启动采集、停止采集、框选画面锚点、框选添加数值点、重新框选选中点位、删除选中点位、高级设置、截图预览、使用帮助、关于”；“关于”弹窗显示“名称: DCS-OCR / 版本: v0.1.1 / 地址: https://github.com/lixi523/DCS-OCR / 作者：”及 `docs/二维码.png` 二维码图片（打包到 `_internal/docs/二维码.png`），宽度 392（原 560 的 70%），已删除弹窗内“关闭”按钮；帮助与关于弹窗均相对主窗口居中。全量测试 `104 passed`。
- 最新发布配置仍默认使用 `PP-OCRv6_medium_rec`，未在未验收前改为 small；仓库内 `dist/DCS-OCR/config/config.json` 为 7 个点位、`interval_ms=2000`、`max_publish_delay_ms=5000`、`stale_timeout_ms=5000`。重建后配置和日志与备份哈希一致。
- 真实 DCS 现场完整验收（截图场景、数值准确率、Modbus 互通、长时运行、干净离线目标机）尚未完成。

## 3. 已完成修改

- Tkinter UI、Win32 截图、OCR 封装、周期采集、质量状态、快照、只读 Modbus TCP Server（FC1/2/3/4，拒绝写功能码）、系统托盘与“使用帮助”。
- 框选锚点/数值点及“重新框选选中点位”时主窗先最小化，按窗口标题唯一匹配并 `PrintWindow` 截取指定窗口，取得图像后恢复主窗；未匹配或多匹配报错，不回退桌面截图。周期采集/预览仍遵循 `desktop/window` 截图来源。
- 仅数值点版本：新点默认 Holding Registers/FC03、float32、`scale=1`，主地址按 `40021 + 2 × (ID - 1)`，有效/质量/年龄为 `+1000/+2000/+3000`。首次加载旧配置迁移至 FC03 并备份为 `config.json.pre-id-fc03.bak`，记录 `address_mapping_version: 1`；旧 `color_state` 点加载时备份 `config.json.pre-remove-di.bak` 后删除，保留数值点字段与映射不变。
- 全局 FC02 Discrete Inputs 和 FC03 Holding Registers 40001–40020 状态表保留；`max_publish_delay_ms` 默认调到 2000（现场随后在发布配置中改为 5000）。
- 2026-12-18 ROI 缓存与分段计时：`AcquisitionService._ocr_cache` 以锚点/点位语义键保存图像签名与识别结果；状态事件新增 `capture_ms`、`crop_ms`、`ocr_ms`、`publish_ms`、`ocr_images`、`ocr_cache_hits`；状态栏显示分段耗时、送识别图像数和缓存命中数；调试日志记录 `Cycle timing`。
- 2026-12-18 新增 `models/PP-OCRv6_small_rec/`（`inference.json` 208,004 bytes、`inference.pdiparams` 21,074,618 bytes、`inference.yml` 150,579 bytes；权重 SHA256 `406e1e689c9a7fbb04178007a3fe10cf852afe7bf8bb3bc6dbb9d532b13bd907`）。
- `tools/prepare_model.ps1` 支持 `-ModelName PP-OCRv6_medium_rec|PP-OCRv6_small_rec|PP-OCRv6_tiny_rec`，目标目录已存在时拒绝覆盖；`tools/build_portable.ps1` 会校验并按 `models/` 相对路径登记所有模型文件，若存在 small 目录则强制检查包内 small 模型文件。
- UI“高级设置 → 识别模型”列出同时含 `inference.json` 和 `inference.pdiparams` 的模型目录；切换后写入 `recognition.model_name` 与 `recognition.model_dir`，需重新启动采集生效。
- UI 按钮顺序调整为“启动采集、停止采集、框选画面锚点、框选添加数值点、重新框选选中点位、删除选中点位、高级设置、截图预览、使用帮助、关于”，原“停止”改为“停止采集”、原“添加数值点”改为“框选添加数值点”；新增“关于”弹窗（名称、带 v 前缀的版本、GitHub 地址、作者标签及 `docs/二维码.png` 二维码图片），标题和版本读取 `dcs_ocr.__version__`。
- 2026-12-18 长时运行加固：采集事件队列改为有界（上限 64，满时丢弃最旧事件）；UI 事件轮询异常时记录并继续调度；界面日志文本框仅保留最近 500 行。磁盘日志已有 `RotatingFileHandler`（2 MB × 6 个文件）上限，截图不落盘。
- 文档同步：`README.md`、`docs/设计方案.md`、`docs/开发与打包.md`、内置 `HELP_TEXT` 已说明 ROI 缓存、分段计时、模型准备参数和模型切换及回退注意事项。

## 4. 关键文件

- `src/dcs_ocr/service.py`：周期截图、ROI 裁剪、OCR 像素缓存、分段计时、画面确认、质量状态和快照发布。
- `src/dcs_ocr/ui.py`：配置界面、高级设置（发布延迟/点位超时/锚点置信度/识别模型）、状态栏、帮助窗口、托盘交互。
- `src/dcs_ocr/recognition.py`：PaddleOCR `TextRecognition` 封装，批量 `predict`。
- `src/dcs_ocr/capture.py`：Windows 桌面/指定窗口 `PrintWindow` 截图。
- `src/dcs_ocr/config.py`：默认配置、校验、旧配置迁移/删除 DI 备份、模型默认路径。
- `src/dcs_ocr/modbus.py`、`src/dcs_ocr/snapshot.py`、`src/dcs_ocr/quality.py`：只读 Modbus Server、寄存器编码与状态快照、数值解析/质量码。
- `src/dcs_ocr/tray.py`、`src/dcs_ocr/launcher.py`：托盘与启动入口（冻结 EXE 的 DLL 搜索路径配置）。
- `models/PP-OCRv6_medium_rec/`：原 medium 模型（不得覆盖或删除）。`models/PP-OCRv6_small_rec/`：新增 small 模型。
- `tools/build_portable.ps1`：PyInstaller onedir 便携打包脚本；`tools/prepare_model.ps1`：模型下载/准备脚本。
- `tests/`：`test_service.py`（含新增 4 项缓存/计时测试）、`test_ui_lifecycle.py`（含模型选择辅助测试）等。
- `docs/设计方案.md`、`docs/开发与打包.md`、`README.md`、`dist/DCS-OCR/`：设计与使用文档、最新发布包。
- `.tmp/previous-release-20261218-200748/`：最新回退发布包；`.tmp/previous-release-20261218-194336/` 为再上一版备份。

## 5. 不能动的边界

- 保留 `models/PP-OCRv6_medium_rec/` 原文件；不得清除、覆盖或重新下载该模型，除非用户明确要求。新增或切换模型前需保留原目录以便回退；`tiny` 模型目前未获得下载授权。
- 不得删除或覆盖用户已有的 `.venv`、`.tmp`、发布配置、日志和备份；需要清理或重建前先核对路径与内容。重建发布包前确认目标 `DCS-OCR.exe` 未运行，并保留目标机原 `config/` 与 `logs/`。
- 功能开发与发布内容限定在本项目内，不要把 DCS 专用代码放入 PaddleOCR 通用库。
- 不得将软件描述为可控制 DCS、保证源数据实时或可用于安全联锁；不得把“截图成功”等同于源点位真实更新。
- 不得在未用真实 DCS 画面验证准确率前，将发布配置默认模型从 medium 改为 small/tiny；模型切换必须保留回退路径。
- 不恢复已移除的 DI/颜色/吸管/去抖功能；不改动既有 Modbus 寄存器全局表、点位地址迁移和只读语义，除非用户明确授权。
- 现场只能发布完整 `dist/DCS-OCR/` 目录，不能复制 `build` 或仅复制 EXE；不要把发布程序改成运行时联网下载模型。

## 6. 已经否掉的方案

- 首版不做多画面自动轮巡，只采集一个配置画面。
- 不使用 Modbus Client 主动写远端 Server；当前只读 Server，写功能码拒绝。
- 不再使用 DI 颜色/图形识别、吸管取色和去抖模块（整套 DI 已移除）。
- 固定 ROI 首版不做整屏文字检测，只需要识别模型。
- 不在运行中的发布程序联网下载模型；模型随发布包携带。
- Windows 7 不纳入受支持首版，不能假定重新打包即可支持 Win7。
- 设计文档中曾提过 PySide6/第三方 Modbus 库作为建议，但实际实现为 Tkinter 和项目内 Modbus 代码，后续以代码为准。
- 仅靠调大 `max_publish_delay_ms` 不提高更新速度，只放宽超期判无效门限；不能把它当性能优化。
- 通过对 ROI 裁得更紧来降低 OCR 时间不可行：识别预处理会把每张图最小输入宽度固定到 320，成本主要取决于送识别图像数量与模型本身。
- 在当前 7 个点位每轮都变化的场景下，单靠像素缓存无法进一步提高速度，必须减少每张图的推理成本（换轻量模型、调线程或后续专用识别方案）。

## 7. 当前风险点

- 真实 DCS 上 `PP-OCRv6_small_rec` 的准确率未知：必须用现场 7 个点位（含负号、小数点、边界值）和中文锚点“运行系统”逐项核对；出现误识别、锚点失配或跳变时立即切回 medium。
- 当前 7 个点位每轮像素都变化，缓存命中为 0；“送识别 7、缓存命中 0”来自用户现场反馈，锚点是否也变化未单独记录。若换 small 后耗时仍不理想，还需测目标机 CPU 核数、推理线程配置和每轮实际送识别图像数。
- 当前发布配置 `max_publish_delay_ms=5000`、`stale_timeout_ms=5000`、`interval_ms=2000`。切换 small 后周期可能降到远低于 1 s，需重新评估这三个值（例如恢复更严格的发布延迟并给超时留余量），避免门限过宽或边界抖动。
- 开发环境 `.venv\Lib\site-packages\__editable__.dcs_ocr-0.1.0.pth` 目前指向旧路径 `D:\Documents\Code\PaddleOCR-main\DCS-OCR\src`，直接运行 pytest 可能报 `ModuleNotFoundError: dcs_ocr`。本轮测试使用 `$env:PYTHONPATH='src'`；新窗口可继续这样跑，或在确认安全后用 `.venv\Scripts\python.exe -m pip install -e ".[dev]"` 修正可编辑安装。完整 pytest 在受限沙箱下可能因临时目录权限失败，必要时在可写临时目录或放开沙箱权限下运行。
- `tools/prepare_model.ps1` 使用 PowerShell `Invoke-WebRequest`；当前机器沙箱环境下该调用出现 TLS `SEC_E_NO_CREDENTIALS`，本轮 small 模型通过 Python `urllib` 下载。若后续用脚本准备其他模型失败，先检查网络/TLS 或使用 Python 下载并核对官方 archive SHA256。
- 现场 GUI 托盘、框选最小化恢复、真实 DCS 截图（前台/遮挡/最小化/DPI/RDP/弹窗）仍未完成实机验收；OCR 准确率、颜色/字体、长时间运行内存句柄和失败恢复仍需现场确认。
- Win32 `PrintWindow`/桌面截图行为、Modbus 网络绑定/防火墙/接收端互通、干净离线 Windows 10/11 x64 目标机运行时依赖和运行库再分发许可尚未完成。
- 发布目录约 805 MB（两套模型），需确认目标机磁盘与复制完整性；模型来源/许可归档仍需补齐。

## 8. 已经跑过的测试

- 最新全量 pytest（2026-12-18，新增按钮重排和“关于”弹窗测试后）：`101 passed`。此前 ROI 缓存版本为 `98 passed`；本轮测试需通过 `PYTHONPATH=src` 指向源码。
- ROI 缓存测试覆盖：全部 ROI 未变化时 OCR 调用次数不增加且结果有效；仅一个点位变化时只送该点；锚点变化触发重新确认、失配使点位质量码 4、恢复后重新有效；OCR 异常不写缓存并下轮重试；状态事件包含分段耗时、送识别数和缓存命中数。
- 模型选择测试覆盖：`_apply_model_choice` 更新 `recognition.model_name/model_dir`；`_available_models` 只列出同时含 `inference.json` 和 `inference.pdiparams` 的目录；帮助文本包含识别模型说明。
- 按钮/关于弹窗测试覆盖：操作栏按钮顺序与文本、原“添加数值点”不再出现、“关于”弹窗标题与名称/版本/GitHub/作者标签、二维码路径与图片加载引用及关闭按钮。
- 合成 ROI 基准（本机 i5-10210U、4 核 8 线程）：`small` 8 张约 323–387 ms、1 张约 53–70 ms；`medium` 8 张约 3.6–3.8 s、1 张约 0.6 s。合成中文锚点“运行系统”、`-12.50`、`0.08`、`1234.5`、`987.6`、`45.67` 两模型均识别正确，置信度约 1.0；仅证明推理链路，不代表真实 DCS 准确率。
- 现场已运行过的 medium 版本反馈：7 个点位、状态栏“送识别 7、缓存命中 0”、OCR 约 3000 ms；该记录来自用户描述，日志未在本机保存（本地 `dist/DCS-OCR/logs/dcs-ocr.log` 仍是 2026-12-16 旧记录）。
- 便携构建：2026-12-18 20:07 构建成功；EXE 45,389,838 bytes、发布目录 805,333,724 bytes；上一版备份 `.tmp/previous-release-20261218-200748/`。构建后核对 `config` 与日志 SHA256 与备份一致；`model-manifest.sha256` 8 个模型文件与打包/源文件逐一匹配；冻结 PYZ 中 `dcs_ocr.ui` 含“识别模型”选择相关字节码常量。
- 历史发布核验：冻结 EXE 隐藏窗口启动 10 秒冒烟、`_internal` 依赖/三维 metadata、模型 SHA256、旧配置迁移/删除 DI 备份、Modbus 单元测试、托盘/选区生命周期测试等此前均通过（详见旧 handoff 与 `tests/`）。

## 9. 下一步计划

1. **现场试跑 small**：备份目标机 `config/` 后用最新 `dist/DCS-OCR/` 覆盖程序目录；停止采集，在“高级设置 → 识别模型”选择 `PP-OCRv6_small_rec` 并应用，重新启动采集。记录状态栏 OCR 耗时、送识别图像数/缓存命中数、各点位值、锚点匹配情况和质量码。
2. **准确率与耗时验收**：逐点比对 7 个点位在静态、变化、负号、小数点、边界值及告警颜色下的识别结果；若 small 全部正确且耗时满足要求，再决定是否将发布配置默认模型改为 small 并同步文档/帮助；若出现任一错误或锚点失配，切回 `PP-OCRv6_medium_rec`，不要改配置默认值。
3. 若 small 速度仍不够或准确率不可接受：确认目标机 CPU 物理核/逻辑核与使用需求，评估设置 `cpu_threads`（Paddle 静态推理默认 10 线程可能过订阅）；随后可在获得明确授权后评估 `PP-OCRv6_tiny_rec`，或基于真实 DCS 样本做专用数字识别/模型微调。
4. 根据新周期调整采集参数：测试 small 下实际周期，评估 `interval_ms=2000`、`max_publish_delay_ms=5000`、`stale_timeout_ms=5000` 是否应恢复更严格值并保留超时余量。
5. 继续现场验收：托盘交互、锚点/点位重新框选、遮挡/最小化/DPI/RDP/弹窗截图、Modbus FC1/2/3/4 互通与地址编码、防火墙绑定、长时间稳定性、干净离线 Windows 10/11 x64 目标机运行库与许可归档。

## 10. 新窗口启动提示词

请先阅读本 handoff 和 README。当前仅支持 OCR 数值点，DI 功能已移除且不恢复；全局 FC02 与 FC03 40001–40020 状态表保留，数值点默认 `40021 + 2 × (ID - 1)`，旧配置迁移与 `config.json.pre-*` 备份不可覆盖。当前已实现 ROI 像素缓存和分段计时，但现场 7 个点位每轮都在变化（用户反馈“送识别 7、缓存命中 0”，OCR 约 3000 ms）；已新增官方 `PP-OCRv6_small_rec` 模型、UI 模型选择入口并重建最新 `dist/DCS-OCR/`（含 medium 和 small），但 small 尚未经过真实 DCS 准确率验收，发布配置仍默认 medium。请先确认目标机现场试跑 small 的准确率、OCR 耗时和目标机 CPU 信息；未经验证不得把 small 设为默认，不得删除/覆盖 medium 模型、用户配置、日志或 `.venv`/`.tmp` 备份。需要重建发布包时先把 `.venv\Scripts` 放到 PATH 前端并运行 `tools\build_portable.ps1`；测试使用 `PYTHONPATH=src` 的 `python -m pytest`。构建/配置/寄存器等以当前进度和最新测试结果为准。
