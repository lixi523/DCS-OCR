# DCS-OCR

Windows 桌面采集网关：从单个 DCS 组态画面识别文本数值，并通过只读 Modbus TCP Server 输出结果。

## 支持范围

- 首版目标：Windows 10/11 x64、Python 3.10–3.13 开发环境、CPU 推理。
- Windows 7 暂不列入可支持版本。仓库 PaddleOCR 依赖要求 Python 3.9 以上，而 Python 3.9 Windows 版要求 Windows 8.1 或更新系统；Win7 需要独立旧版技术栈评估。
- 后台截图限已登录的交互式桌面会话。DCS 窗口被遮挡、最小化、锁屏或 RDP 断开时的截图能力必须在目标 DCS 上单独验收。
- 首版仅处理一个配置画面；未知画面时该画面点位置无效。
- 本版仅支持 OCR 数值点（文本转数值）；DI 颜色/开关量识别及去抖功能已移除。加载旧配置时旧 `color_state` 点会先备份为 `config.json.pre-remove-di.bak` 再删除，数值点字段和 Modbus 映射保持不变。
- 网关默认只读服务，不承担控制、保护或安全联锁功能；截图成功不等于 DCS 源点位真实更新。

## 开发启动

先创建 Python 3.10–3.13 虚拟环境，再安装 PaddlePaddle CPU wheel 和应用依赖：

```powershell
python -m pip install -r requirements-runtime.txt
python -m pip install -e ".[dev]"
python -m dcs_ocr
```

运行 `tools\prepare_model.ps1` 默认将官方 `PP-OCRv6_medium_rec` 推理模型准备到 `models/PP-OCRv6_medium_rec/`；使用 `-ModelName PP-OCRv6_small_rec` 或 `-ModelName PP-OCRv6_tiny_rec` 可准备对应轻量档位到同名目录，脚本不会覆盖已存在的模型目录。模型目录缺失时界面仍可启动，但 OCR 采集不会就绪。开发环境需联网准备依赖和模型；发布软件运行时不应联网下载模型。模型切换前必须保留原模型目录，并在真实 DCS 画面上核对中文锚点、数字、负号和小数点的识别结果。

默认配置首次运行时从内置默认值开始。选择 DCS 窗口或桌面截图，先点击“框选画面锚点”框选目标画面的固定标题文字，再点击“框选添加数值点”添加数值点。选中已有点位后点击“重新框选选中点位”更新 ROI；双击点位行打开识别和 Modbus 参数编辑器。保存配置后点击“启动采集”开始，点击“停止采集”结束；点击“关于”可查看名称、版本、GitHub 地址和作者二维码。点击框选锚点、数值点或已有点位 ROI 时，主窗口会先最小化；程序按窗口标题筛选并只截取唯一匹配的指定窗口，不受“截图来源”中 desktop/window 设置影响；截图结束后恢复主窗口，再打开 ROI 框选。窗口没有匹配或匹配多个时会提示错误，不会回退为桌面截图。截图预览与周期采集仍遵循已选截图来源。关闭主窗口会将程序收入系统托盘；双击托盘图标恢复窗口，右键菜单可显示窗口或退出。

每轮只对首次出现或像素发生变化的锚点/点位 ROI 执行 OCR，像素未变的 ROI 复用上次识别结果；该缓存仅减少未变化 ROI 的识别量，若各点位数值每轮都在变化，OCR 耗时仍由送识别 ROI 数量和所选用模型决定。状态栏显示截图、裁剪、OCR、发布分段耗时以及“送识别 N、缓存命中 M”。若需降低 OCR 耗时，可在“高级设置”中切换识别模型或调整发布延迟/点位超时/锚点置信度；“识别模型”只列出 `models/` 下同时包含 `inference.json` 与 `inference.pdiparams` 的目录，切换并保存后需先停止再启动采集生效。`PP-OCRv6_small_rec` 为轻量档位，是否作为默认模型必须经过现场逐点准确率验收；当前发布配置默认仍为 `PP-OCRv6_medium_rec`。

## Modbus 地址约定

默认 Server 监听 `127.0.0.1:1502`，默认禁用；启用后可修改监听地址、端口及 Unit ID。网络访问时应只绑定受控网卡，并在防火墙限制客户端来源。

- Holding Registers `0–19` 为 FC03 全局状态和保留区；Input Registers `0–15` 为旧 FC04 全局区。
- Discrete Inputs `0–7` 保留全局状态。
- 点位地址配置内部保存协议零基地址；Holding Register 的常见引用号为 `40001 + 协议地址`，所以协议地址 `20` 显示为 `40021`。界面地址输入接受 `21`（一基简写）和 `40021`（引用号），配置文件仍保存协议零基地址。
- 本版只实现 FC1/FC2/FC3/FC4 读取功能；写入功能码被拒绝。
- 新建点位默认写入 Holding Registers/FC03，使用 float32。引用主地址按 `40021 + 2 × (ID - 1)` 分配（协议地址 `20 + 2 × (ID - 1)`）：ID1 = `40021`、ID2 = `40023`。每点预留两个寄存器；有效、质量码和数据年龄为主地址 `+1000/+2000/+3000`。固定槽冲突或越界时拒绝新增，不寻找其他空闲槽。
- 首次加载旧配置会将全部点位按 ID 迁移到 Holding Registers/FC03，原始配置备份为 `config.json.pre-id-fc03.bak`；数值点保留类型/倍率/字序。`modbus.address_mapping_version: 1` 标记完成，之后手动编辑的地址不被再次重排。旧客户端需同步更新功能码和地址。
- `byte_order` 可配置寄存器内字节序，`word_order` 可配置 32 位数据的寄存器顺序。

具体全局寄存器表、质量码和数据编码见 `docs/设计方案.md` 与 `docs/开发与打包.md`。

## 便携发布

使用完整 `dist/DCS-OCR/` 目录分发，不能只复制 EXE 或从构建临时目录运行。重建发布包：

```powershell
$env:Path = "D:\Documents\Code\DCS-OCR\.venv\Scripts;$env:Path"
.\tools\build_portable.ps1
```

构建脚本会保留上一版发布包到 `.tmp/previous-release-*`，并用新构建程序覆盖 `dist/DCS-OCR/` 程序文件，同时保留已有的 `config/` 与 `logs/`。发布包包含 `models/` 中已有的全部模型（当前为 medium 与 small），`model-manifest.sha256` 按相对路径列出模型文件供校验。更新目标机时先备份目标机原有 `config/config.json`，再将完整发布目录复制到 Windows 10/11 x64 机器运行 `DCS-OCR.exe`；现场默认模型为 `PP-OCRv6_medium_rec`，切换到 `PP-OCRv6_small_rec` 后必须完成准确率验证，异常时切回 medium。

## 自动构建与发布

GitHub Actions 工作流位于 `.github/workflows/build-release.yml`：推送到 `main` 或提交 Pull Request 时在 Windows runner 上运行测试；推送 `v*` 标签时在测试通过后准备官方模型、执行 PyInstaller 便携构建、生成 `DCS-OCR-<tag>-win64.zip` 并创建或更新对应的 GitHub Release。也可以在 Actions 页面手动触发 `workflow_dispatch`，仅执行测试、构建并上传工作流 artifact（不创建 Release）。发布标签版本必须与 `pyproject.toml` 和 `dcs_ocr.__version__` 一致，例如 `v0.1.1`。

## 验证

```powershell
python -m pytest
```

截图、DCS 窗口兼容性、PaddleOCR 实际推理和网络互通必须在 Windows 10/11 目标机器上验收；普通单元测试不能代替现场验证。模型档位切换后还应以真实 DCS 画面逐点核对锚点匹配、数值、负号、小数点及质量码。
