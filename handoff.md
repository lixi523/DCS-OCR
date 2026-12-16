# DCS-OCR Handoff

更新日期：2026-12-16

## 1. 项目目标

开发一个部署在 DCS 操作站 Windows 上的便携式只读采集软件：按固定周期截取一个当前组态画面，对固定 ROI 做 PaddleOCR 数值识别，并通过 Modbus TCP Server 提供点位值、有效状态、质量码和数据年龄。首版目标 Windows 10/11 x64、CPU 推理；软件不是控制、保护或安全联锁系统。

## 2. 当前进度

- 单画面 MVP 源码、测试、设计文档和构建脚本已存在于 `DCS-OCR/`。
- 用户下载的 `models/PP-OCRv6_medium_rec/` 已在 Python 3.13 x64 环境中由 PaddleOCR 3.8.0 / PaddleX 3.8.0 / PaddlePaddle 3.2.0 成功加载，并在 CPU 上完成合成图单 ROI 和三 ROI 推理。
- `DCS-OCR/.venv` 已通过 wheelhouse 离线安装运行及开发依赖；`pip check` 无 broken requirements。
- `tools/build_portable.ps1` 已成功构建 onedir 包至 `dist/DCS-OCR/`；脚本会收集 `pypdfium2`，复制 `python-bidi`、`pypdfium2`、`opencv-contrib-python` metadata，检查关键文件并在 PyInstaller 非零退出时失败；若发布 EXE 正在运行则阻止覆盖。PyInstaller 临时工作区使用 `.tmp/pyinstaller-work-时间戳/`。
- 最新便携包（2026-12-16）在仅数值采集版基础上将“使用帮助”移至“截图预览”左侧，源码与冻结EXE顺序检查通过；EXE 45,386,038 bytes，构建任务 b6ceba628 exit 0。发布配置备份与1个日志、5个模型文件哈希核对通过。
- 默认 `max_publish_delay_ms` 从 900 调整为 2000，以容纳实测约 1004 ms 的采集周期；高级设置默认值、设计文档和发布配置同步更新。
- 新默认配置变更已通过完整 pytest（`48 passed in 0.84s`）及 `pip check`；隔离 Tk 编辑窗口对数值、新 DI 和旧 Discrete Input DI 的显示/保存检查通过。本轮便携包已重建并核验 EXE 内归档的默认配置生成器及 UI 模块。
- 默认地址现按点位 ID 计算：协议地址 `20 + 2 × (ID - 1)`，引用号 `40021 + 2 × (ID - 1)`；ID1=40021、ID2=40023。固定槽冲突/越界时提示，不再扫描空闲槽。新点仍为 float32、scale=1。
- 用户已明确授权重排所有既有点位并统一迁至 FC03，覆盖此前“不迁移”约定。首次加载未标记配置时验证迁移、保留原始 `config.json.pre-id-fc03.bak` 再原子保存，记录 `modbus.address_mapping_version: 1`。数值保留编码/倍率/字序，旧离散 DI 转 float32 0/1；后续手动改地址不会被重复迁移覆盖。迁移冲突/越界则原文件不变。
- 框选锚点、数值和 DI 的 ROI 时，主窗先最小化；ROI 路径强制按标题唯一匹配并用 `PrintWindow` 截指定窗口，不受 desktop/window 截图来源设置影响。取得图像后先恢复主窗再显示框选窗口；未匹配或多匹配时恢复并报错，不退回桌面截图。预览与周期采集来源逻辑不变。
- 应用内“使用帮助”提供非模态、可滚动、只读的完整教程，重复点击复用已有窗口。
- 已增加“重新框选选中点位”按钮，选中后复用指定窗口 ROI 流程，仅替换区域并保存；取消/失败不改配置。双击点位行继续打开参数编辑器。
- 当前版本仅支持 OCR 数值点；DI 创建按钮、颜色/吸管设置、识别/去抖模块与逐点离散发布已删除，README、设计和开发文档及内置帮助同步移除相关操作说明。
- load_config 发现旧 color_state 点时先验证剩余数值配置、保存原始字节至 config.json.pre-remove-di.bak 后原子保存；重复导入不同原配置使用编号备份，不覆盖原备份。剩余数值点 ID/ROI/映射/参数不变，清理分支不触发旧 ID 地址迁移。
- 全局 FC02 Discrete Inputs 与 FC03 40001–40020 状态表保留。发布配置已删除1个DI点（ID8 DI10），保留7个数值点，逐字段与构建前完全一致。完整94项测试、数值Tk编辑保存、语法和pip check通过。
- 仅数值采集版EXE归档验证无dcs_ocr.di、取色方法、DI按钮和帮助内容；提取冻结config执行删除/备份/二次加载验证通过。1个日志、5个模型及3份发布文档哈希核对通过。
- 删除前专用备份：`dist/DCS-OCR/config/config.json.pre-remove-di.bak`；完整config/logs备份：`.tmp/remove-di-release-backup-20261216-221302/`；当前保留的最新旧发布回退目录：`.tmp/previous-release-20261216-224227/`。其他较旧 previous-release 目录及可再生成的 PyInstaller 中间目录已清理。数值点ID、地址、ROI和参数均未重排。真实DCS现场验收尚未完成。
- 清理临时产物：删除16个旧 `pyinstaller-work-*` 构建目录、18个一次性 `.tmp/*.py`/`.ps1` 辅助脚本、10份过期 `previous-release-*` 副本及 pytest 缓存，约释放18.2 GB。保留最新回退包 `.tmp/previous-release-20261216-224227/`、各轮配置/日志备份、离线 wheelhouse、`.venv` 和模型；检查确认保留项完整。
- `.venv` 当前约0.87 GB、Python 3.13.15，`pip check` 通过。便携版运行不依赖它；源码测试和重建需要依赖环境。构建脚本使用 PATH 中的 `python`，打包时需先将 `.venv\Scripts` 放到 PATH 前端。
- 当前发布程序按钮顺序为“使用帮助”在“截图预览”左侧，见上方构建记录；DI 移除发布数据备份继续保留于 `.tmp/remove-di-release-backup-20261216-221302/`。
- 按 ID 固定 FC03 地址版已构建（任务 b10ed6c2b，exit 0）；EXE 45,393,121 bytes。EXE PYZ 提取执行验证 ID1/ID2 地址、旧数值/DI 迁移、原始备份和二次加载幂等，帮助包含 40001–40020 逐项点表。
- 发布配置当前 0 个点位；仅新增 `address_mapping_version: 1`，其余配置与构建前一致。原始配置在 `dist/DCS-OCR/config/config.json.pre-id-fc03.bak`，旧配置与普通备份另保留于 `.tmp/id-fc03-release-backup-20261216-213423/config/`；1 个日志及 5 个模型文件哈希一致，发布文档与源码一致。全量98项测试、语法和pip check通过；真实 DCS/Modbus 现场验收未进行。
- 本轮独立审查因指定模型不在可用注册表而未启动，只有作者自查及自动验证，不声称独立审查通过。

## 3. 已完成修改

- 新建 `DCS-OCR/` 项目，包含 Tkinter UI、Win32 截图、OCR/DI、周期采集、质量状态、快照和只读 Modbus TCP Server。
- 支持点位 ROI、页面锚点、识别阈值/范围、DI 颜色和去抖、采集周期/超时、Modbus 地址/数据类型/字节序等配置。
- 提供模型准备脚本 `tools/prepare_model.ps1` 与便携打包脚本 `tools/build_portable.ps1`。
- 本轮在 `.tmp/wheelhouse-py313-20261215-231306/` 下载 73 个运行 wheel，并通过 `pip install --no-index --find-links` 离线安装；开发测试/打包 wheel 位于 `.tmp/wheelhouse-dev-py313-20261215-232300/`。
- `tools/build_portable.ps1` 显式收集 `pypdfium2`，并复制 `python-bidi`、`pypdfium2`、`opencv-contrib-python` metadata。PaddleX 在创建文字 predictor 时会初始化 PDF reader，并通过 `importlib.metadata` 检查这三项；前两次发布缺少相应 metadata/模块，导致 OCR 未就绪。
- 2026-12-16 调整默认/高级设置 `max_publish_delay_ms` 为 2000 ms；在 `tests/test_config.py` 增加默认延迟回归测试，并更新 `docs/设计方案.md` 示例。现有发布配置只修改该延迟字段，保留 anchor、point、Modbus 等用户设置。
- 2026-12-16 新增 `src/dcs_ocr/tray.py`，使用 pystray 创建双击恢复、右键显示/退出菜单；托盘线程通过队列请求 Tk 主线程处理。关闭主窗改为隐藏；退出菜单停止采集和 Modbus 后退出。
- 锚点、数值和 DI 选区前最小化主窗，延迟 200 ms 截图；框选完成/取消及截图异常路径恢复主窗。`README.md` 已说明新交互。
- 2026-12-16 新点位默认配置改为统一 Holding Registers/FC03 float32 地址策略：协议地址从 20 开始、步长 2，对应引用号从 40021 开始；scale=1；minimum/maximum 默认 IEEE-754 float32 有限范围；有效/质量/年龄地址按主地址加 1000/2000/3000。DI 新点也走此映射，ON/OFF float32 值为 1.0/0.0。未自动迁移已有配置；旧 Discrete Input 与 Input Register 映射保持兼容。

## 4. 关键文件

- `DCS-OCR/src/dcs_ocr/launcher.py`：应用启动入口。
- `DCS-OCR/src/dcs_ocr/ui.py`：配置与运行界面。
- `DCS-OCR/src/dcs_ocr/service.py`：周期截图、识别、结果快照链路。
- `DCS-OCR/src/dcs_ocr/capture.py`：Windows 桌面/窗口截图。
- `DCS-OCR/src/dcs_ocr/recognition.py`：PaddleOCR `TextRecognition` 封装。
- `DCS-OCR/src/dcs_ocr/di.py`：颜色状态识别。
- `DCS-OCR/src/dcs_ocr/modbus.py`：只读 Modbus TCP Server，FC1/2/3/4。
- `DCS-OCR/src/dcs_ocr/config.py`：默认配置与校验；模型默认路径为 `models/PP-OCRv6_medium_rec`。
- `DCS-OCR/requirements-runtime.txt`、`DCS-OCR/requirements-dev.txt`：运行/开发依赖。
- `DCS-OCR/docs/设计方案.md`、`DCS-OCR/docs/开发与打包.md`：方案、安装和现场验收说明。
- `DCS-OCR/models/PP-OCRv6_medium_rec/`：用户下载模型。
- `DCS-OCR/tools/build_portable.ps1`：PyInstaller onedir 发布流程。

## 5. 不能动的边界

- 保留用户下载的 `DCS-OCR/models/PP-OCRv6_medium_rec/` 模型文件；不得清除、覆盖或重新下载，除非用户明确要求。
- 不要删除不完整的 `.venv`、`.tmp` 或其他现有文件作为“清理”；需要重建时先确认其内容与目标路径。
- 功能开发及发布内容限定在 `DCS-OCR/`，不要把 DCS 专用代码挪进 PaddleOCR 通用库。
- 不要将软件描述成可控制 DCS、保证源数据实时、或可用于安全联锁。
- 不要把截图成功等同于源点位真实更新成功。

## 6. 已经否掉的方案

- 首版不做多画面自动轮巡；仅采集一个配置画面，轮巡留待后续阶段。
- 首版不使用 Modbus Client 主动写远端 Server；当前只读 Modbus TCP Server，写功能码拒绝。
- DI 首选 ROI 颜色/图形变化识别，不将纯视觉 DI 当 OCR 文字处理。
- 固定 ROI 首版只需识别模型，不需要整屏文本检测模型。
- 不在运行中的发布程序联网下载模型；模型与运行依赖应随包携带。
- Windows 7 未纳入当前受支持首版；不能假定重新打包即可支持 Win7。
- 设计文档提到过 PySide6/Modbus 库作为建议，但实际实现为 Tkinter 和项目内 Modbus 代码；后续以代码为准，勿误认为建议已落地。

## 7. 当前风险点

- 用户打开 `build` 中间产物时出现 `Failed to load Python DLL ... build\\DCS-OCR\\_internal\\python313.dll`。该构建路径没有 `_internal` 运行时文件；应完整复制 `dist/DCS-OCR/`，不能复制 `build`。完整发布目录在仅含 Windows 系统路径的 `PATH` 下通过启动检查，且随包 `python313.dll` 可加载。
- 本轮发布目录为 783,869,157 bytes，点位默认配置版 EXE 为 45,383,948 bytes；目标仍限定为 Windows 10/11 x64。
- 实测 GUI 截图状态曾显示“截图 OK、画面 OK、OCR 就绪”，但采集耗时 1004 ms 超过原 900 ms 门限，点位质量码为 7（延迟）。门限已调整至 2000 ms，尚未通过新版 GUI 采集验证。
- 重建前日志还记录数值点 `tag2` 多轮被拒绝，原因是 OCR 结果未包含恰好一个数值；门限放宽后仍需验证点位 ROI/实际画面 OCR。日志现已随配置恢复，当前尾部时间为 2026-12-16 02:23:57，属于旧版运行记录。
- 上轮托盘版 GUI 启动已验证；本轮完成隔离 Tk 点位编辑/保存及 EXE 归档默认配置检查，未启动实际 DCS 采集。托盘、框选及真实点位读取的现场 GUI 验收仍待完成。
- Win32 `PrintWindow`/桌面截图对 DCS 前台、被遮挡、最小化、DPI、弹窗、锁屏和 RDP 场景的行为未实机验证。
- OCR 数值准确率、小数点/负号、特殊字体、颜色 DI 阈值、抖动与点位周期负荷仍需用实际 DCS 样本校准；合成图推理不能替代现场准确率验证。
- Modbus 互通、寄存器映射、网络绑定与防火墙规则需接收端验证。
- 发布目录大小已记录；运行库再分发许可、现场部署和目标机验收尚未完成。

## 8. 已经跑过的测试

- 本机 `.venv` 为 Python 3.13.15 x64；已安装 PaddlePaddle 3.2.0、PaddleOCR 3.8.0、PaddleX 3.8.0、NumPy 2.3.5、OpenCV 4.10.0、pytest 9.2.0、PyInstaller 6.22.3。
- 离线安装后 `pip check`：`No broken requirements found`。
- 先前完整 pytest：`23 passed in 0.75s`（新增延迟门限回归测试之前）。
- CPU 合成图推理：`123.45`、`-12.50`、`0.08` 三个 ROI 均精确匹配；置信度约为 `0.999998`、`0.999996`、`0.999984`，模型加载及 batch 总用时约 6.5 秒。该检查只验证推理链路，不代表真实 DCS 准确率。
- PyInstaller 完整构建成功；发布目录 `dist/DCS-OCR/` 含 EXE、模型、README、设计文档、开发打包文档、`release-dependencies.txt` 和 `model-manifest.sha256`。
- 发布包内 5 个模型文件的 SHA256 与源模型逐一一致；权重 SHA-256 为 `1b01c79a914587933f615569e75de54f2e638ebb5d3f3b3c1b38c24ede8c7319`。
- 最新发布目录包含并从其 `_internal` 成功读取 `python_bidi-0.6.12.dist-info`、`pypdfium2-5.15.2.dist-info`、`opencv_contrib_python-4.10.0.84.dist-info`；`cv2`、`pypdfium2`、PaddleOCR、PaddleX 模块也均从发布目录加载。
- 使用发布目录依赖与包内模型创建 CPU predictor 成功；合成图 `123.45` 识别成功，置信度 `0.999998`。这是 Python 3.13 探针直接加载发布目录模块的验证，未通过 GUI frozen EXE 按钮触发。
- 最新完整 pytest：`48 passed in 0.84s`，覆盖托盘单击/双击、选区恢复、float32 默认范围/倍率、两寄存器地址步进、状态偏移、DI float32 发布及旧 DI 配置兼容。
- `pip check`：`No broken requirements found`。`pystray 0.19.5` 和 Pillow 从虚拟环境导入成功。
- 2026-12-16 点位默认配置版便携包构建成功；EXE `dist/DCS-OCR/DCS-OCR.exe` 为 45,383,948 bytes。构建前的配置目录和日志已备份到 `.tmp/point-defaults-release-backup-20261216-121133/`，构建后 `config.json`、`config.json.bak` 和日志的 SHA256 与备份一致；没有迁移已有点位。
- 新版 `_internal` 含 `pystray/_win32.py`、`pystray/_util/win32.py`、`pystray-0.19.5.dist-info` 以及 OCR predictor 所需三个依赖 metadata；发布目录内 5 个模型文件 SHA256 与源模型相符。
- 从最终 EXE 的 PYZ 归档读取 `dcs_ocr.config` 并执行其默认映射生成器：float32、倍率 1、21/23 主地址及 1000/2000/3000 状态偏移检查通过；归档 UI 模块引用新默认生成器及 float32 范围常量。隔离 Tk 数值、新 DI、旧 DI 编辑窗口显示和保存检查通过；实际 DCS GUI 采集未运行。
- 上次旧版采集日志：2026-12-16 02:16 的 `TF_tag1` 与 02:23 的 `tag2` 多次报 `OCR result must contain exactly one numeric value`。该日志在重建前产生，不能视为新门限下结果。
- 冻结 EXE 隐藏窗口在受限 PATH 下启动后保持运行 10 秒，冒烟检查通过。
- 构建脚本占用保护已验证：发布 EXE 运行时重建会被拒绝，避免覆盖正在运行的包。

## 9. 下一步计划

1. 在新版 GUI 中验收托盘交互：关闭按钮隐藏到托盘、双击恢复、右键“显示窗口”和“退出”；验证锚点/数值点/已有点位重新框选时最小化且完成/取消后恢复。
2. 点击“启动采集”，确认状态是否保持“截图 OK / 画面 OK / OCR 就绪”，耗时不超过 2000 ms，且点位质量码为 0 并更新数值。
3. 若点位仍无效，检查运行新版产生的新日志和数值 ROI；区分延迟质量码 7、OCR 解析失败（必须恰好一个数值）、置信度/范围失败。当前恢复日志是旧版运行记录。
4. 在真实 DCS 样本上验证数值识别，并在干净离线 Windows 10/11 x64 目标机验证模型加载、日志和运行库依赖；合成图不能代替准确率验收。
5. 在真实操作站验证截图场景、数值识别、Modbus 地址/编码和长时间运行；完成运行库再分发许可与模型来源/许可归档，单列 Win7 结论（当前不支持）。

## 10. 新窗口启动提示词

请先阅读本 handoff 和 README。当前仅支持数值点，DI整套功能已移除；旧color_state点加载时专用备份后删除，数值点字段不变，不重排。保留全局FC02和40001–40020状态表。数值点默认40021+2*(ID-1)，双击编辑参数、重新框选只改ROI。历史关于DI/吸管/去抖的文档与备份不再代表当前功能，不恢复这些功能。发布清理和哈希验证结果以当前进度段为准。
