# DCS-OCR

Windows 桌面采集网关：从单个 DCS 组态画面识别文本数值，并通过只读 Modbus TCP Server 输出结果。

## 支持范围

- 首版目标：Windows 10/11 x64、Python 3.10–3.13 开发环境、CPU 推理。
- Windows 7 暂不列入可支持版本。仓库 PaddleOCR 依赖要求 Python 3.9 以上，而 Python 3.9 Windows 版要求 Windows 8.1 或更新系统；Win7 需要独立旧版技术栈评估。
- 后台截图限已登录的交互式桌面会话。DCS 窗口被遮挡、最小化、锁屏或 RDP 断开时的截图能力必须在目标 DCS 上单独验收。
- 首版仅处理一个配置画面；未知画面时该画面点位置无效。
- 网关默认只读服务，不承担控制、保护或安全联锁功能。

## 开发启动

先创建 Python 3.10–3.13 虚拟环境，再安装 PaddlePaddle CPU wheel 和应用依赖：

```powershell
python -m pip install -r requirements-runtime.txt
python -m pip install -e ".[dev]"
python -m dcs_ocr
```

运行 `tools\prepare_model.ps1` 将官方 `PP-OCRv6_medium_rec` 推理模型准备到 `models/PP-OCRv6_medium_rec/`。模型目录缺失时界面仍可启动，但 OCR 采集不会就绪。开发环境需联网准备依赖和模型；发布软件运行时不应联网下载模型。

默认配置首次运行时从内置默认值开始。选择 DCS 窗口或桌面截图，先框选目标画面的固定标题文字作为锚点，然后添加数值点。选中已有点位后点击“重新框选选中点位”更新 ROI；双击点位行打开识别和 Modbus 参数编辑器。保存配置后启动采集。点击框选锚点、数值点或已有点位 ROI 时，主窗口会先最小化；程序按窗口标题筛选并只截取唯一匹配的指定窗口，不受“截图来源”中 desktop/window 设置影响；截图结束后恢复主窗口，再打开 ROI 框选。窗口没有匹配或匹配多个时会提示错误，不会回退为桌面截图。截图预览与周期采集仍遵循已选截图来源。关闭主窗口会将程序收入系统托盘；双击托盘图标恢复窗口，右键菜单可显示窗口或退出。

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

## 验证

```powershell
python -m pytest
```

截图、DCS 窗口兼容性、PaddleOCR 实际推理和网络互通必须在 Windows 10/11 目标机器上验收；普通单元测试不能代替现场验证。
