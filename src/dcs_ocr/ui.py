from __future__ import annotations

import logging
import queue
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from . import __version__
from .capture import WindowsCapture
from .config import (
    DEFAULT_POINT_ADDRESS,
    FLOAT32_MAX,
    GLOBAL_HOLDING_REGISTER_COUNT,
    INPUT_REGISTER_REFERENCE_BASE,
    REFERENCE_REGISTER_BASE,
    app_directory,
    default_point_modbus_mapping,
    format_register_address,
    load_config,
    parse_register_address,
    point_address_for_id,
    resource_directory,
    save_config,
    validate_config,
)
from .modbus import ModbusTcpServer
from .service import AcquisitionService
from .snapshot import SnapshotStore
from .tray import TrayController


APP_GITHUB_URL = "https://github.com/lixi523/DCS-OCR"
LOG_MAX_LINES = 500
logger = logging.getLogger(__name__)


def _build_help_text() -> str:
    point_1 = format_register_address(point_address_for_id(1))
    point_2 = format_register_address(point_address_for_id(2))
    point_3 = format_register_address(point_address_for_id(3))
    rows = [
        ("映射版本，当前为 1"),
        ("心跳 Heartbeat，16 位回绕计数"),
        ("帧序号 FrameSeq 高字"),
        ("帧序号 FrameSeq 低字"),
        ("当前画面 ID，未知画面为 0"),
        ("状态位：bit0 截图成功、bit1 画面匹配、bit2 必采点全部有效、bit3 OCR 模型就绪；1=是，0=否"),
        ("最近一轮采集耗时（ms），最大 65535"),
        ("快照发布 Unix 秒高字"),
        ("快照发布 Unix 秒低字"),
        ("当前配置点位数"),
        ("保留，返回 0"), ("保留，返回 0"), ("保留，返回 0"), ("保留，返回 0"),
        ("保留，返回 0"), ("保留，返回 0"), ("保留，返回 0"), ("保留，返回 0"),
        ("保留，返回 0"), ("保留，返回 0"),
    ]
    register_rows = "\n".join(
        f"{format_register_address(index - REFERENCE_REGISTER_BASE)} | {index - REFERENCE_REGISTER_BASE} | {meaning}"
        for index, meaning in zip(
            range(REFERENCE_REGISTER_BASE, REFERENCE_REGISTER_BASE + GLOBAL_HOLDING_REGISTER_COUNT), rows
        )
    )
    return f"""DCS-OCR 使用教程

一、首次配置
1. 在“截图来源”中选择 window 或 desktop。
2. window 模式下，点击“选择窗口”或填写“窗口标题包含”，确保只匹配一个 DCS 窗口。
3. desktop 模式用于周期采集整张桌面。框选锚点、新增数值点或重新框选点位时，请先填写窗口标题；框选操作会截取唯一匹配的窗口，未配置或匹配不唯一时会提示候选标题。
4. 点击“截图预览”检查截图内容；点击“保存配置”保存当前设置。

二、设置画面锚点和点位
1. 先点击“框选画面锚点”，在目标画面中框选固定不变的标题文字，并输入程序应识别出的文字。
2. 点击“框选添加数值点”，框选只包含数字的 ROI，填写点位名称、量程和 OCR 阈值。
3. 选中已有点位后点击“重新框选选中点位”只更新截图区域；双击点位行可编辑参数。
4. 框选时主窗口会先最小化；截图完成后恢复主窗口，再显示选区窗口。截图完成、取消或失败后都会恢复主窗口。
5. 点击“应用”保存参数修改。删除点位前请确认当前选择。

三、启动采集和排查状态
1. 保存配置后点击“启动采集”，点击“停止采集”结束采集。
2. “截图 OK”表示已经取得图像；“画面 OK”表示锚点匹配当前画面；“OCR 就绪”表示识别模型已加载。
3. “必采点未通过”表示至少一个 required 点位当前无有效结果。截图成功不代表 OCR 数值一定有效。
4. 质量码为 0 表示有效。质量码 7 表示本轮发布耗时超过允许门限；质量码 4 通常表示画面锚点未匹配；其他错误请结合日志和点位 ROI 排查。
5. 每轮只对像素发生变化（或首次出现）的锚点/点位 ROI 执行 OCR；像素未变的 ROI 复用上次识别结果，状态栏会显示截图、裁剪、OCR、发布各段耗时以及送识别图像数和缓存命中数。
6. “高级设置”中的“识别模型”可切换已放入 models 目录的识别模型（如 PP-OCRv6_small_rec）；切换并保存后需先“停止采集”再“启动采集”生效，并核对画面锚点和各点位数值是否仍正确。
7. 如果耗时仍经常超过门限，可在“高级设置”调整允许发布延迟；仍需确认实际 DCS 画面和 OCR 识别结果。

四、Modbus TCP 读取
1. 勾选“Modbus TCP Server 启用”，填写监听地址、端口和 Unit ID，点击“保存配置”后重新启动采集。
2. 默认监听地址为 127.0.0.1，端口为 1502；软件提供只读 FC1/FC2/FC3/FC4，不支持写入。
3. 新建数值点默认使用 Holding Registers/FC03、float32；每点占两个寄存器。引用主地址 = {point_1} + 2 × (ID - 1)，协议零基地址 = {point_address_for_id(1)} + 2 × (ID - 1)。ID1 = {point_1}，ID2 = {point_2}，ID3 = {point_3}；删除其他点位或修改其地址不会改变此默认公式。固定槽冲突时会提示，不会改派地址。
4. 例如 ID1 的值占 {point_1}、{format_register_address(point_address_for_id(1) + 1)}，对应 FC03 协议起始地址 {point_address_for_id(1)}（0014H）；默认大字序下高字在前。有效状态 {format_register_address(point_address_for_id(1) + 1000)}、质量码 {format_register_address(point_address_for_id(1) + 2000)}、数据年龄 {format_register_address(point_address_for_id(1) + 3000)}，各占一个 uint16 寄存器，分别为主地址 +1000、+2000、+3000。
5. 本版首次加载旧配置时，会先备份到 config.json.pre-id-fc03.bak，再把所有点位按 ID 迁移至 FC03。数值点保留原数据类型、倍率及字序；客户端需同步更新功能码和地址。之后手动编辑的映射不会被重复迁移覆盖。

全局寄存器点表（Holding Registers / FC03）
引用地址 | 协议地址 | 含义（均为 uint16；32 位字段按高字、低字组合）
{register_rows}
 {format_register_address(0)} 对应 FC03 协议地址 0（0000H）；全局保留区不可作为点位地址。

五、常见注意事项
- 发布版需要完整复制 dist/DCS-OCR 文件夹，不能只复制 EXE。
- 模型加载、真实 DCS 截图、OCR 准确率和 Modbus 客户端通信需要在目标 Windows 10/11 x64 机器上验证。
"""


HELP_TEXT = _build_help_text()


class RegionSelector:
    """Owns the minimize, capture, restore and configuration handoff flow."""

    def __init__(self, app: "DcsOcrApp"):
        self.app = app

    def select(self, purpose: str | tuple[str, int]) -> None:
        self.app.root.iconify()
        self.app.root.after(200, self.app._capture_region, purpose)

    def capture(self, purpose: str | tuple[str, int]) -> None:
        try:
            frame = self.app._get_region_frame()
            self.app._restore_window()
            self.app._show_frame(frame, purpose)
        except Exception as exc:
            self.app._restore_window()
            messagebox.showerror("截图失败", str(exc), parent=self.app.root)

    def finish(self, dialog, purpose: str | tuple[str, int], rect: list[int]) -> None:
        dialog.destroy()
        self.app._restore_window()
        self.app.root.after_idle(self.app._continue_region_setup, purpose, rect)

    def cancel(self, dialog) -> None:
        dialog.destroy()
        self.app._restore_window()

    def show_frame(self, frame, purpose: str | tuple[str, int] | None) -> None:
        from PIL import Image, ImageTk

        dialog = tk.Toplevel(self.app.root)
        dialog.title("截图预览" if purpose is None else "拖动鼠标框选区域")
        dialog.transient(self.app.root)
        if purpose is not None:
            dialog.protocol("WM_DELETE_WINDOW", lambda: self.app._cancel_region_selection(dialog))
        original_height, original_width = frame.shape[:2]
        scale = min(1400 / original_width, 850 / original_height, 1.0)
        width, height = int(original_width * scale), int(original_height * scale)
        image = Image.fromarray(frame).resize((width, height))
        photo = ImageTk.PhotoImage(image)
        canvas = tk.Canvas(dialog, width=width, height=height, cursor="crosshair" if purpose else "arrow")
        canvas.pack()
        canvas.create_image(0, 0, image=photo, anchor="nw")
        canvas.image = photo
        drag = {"x": None, "y": None, "rectangle": None}

        def begin(event):
            drag["x"], drag["y"] = event.x, event.y
            drag["rectangle"] = canvas.create_rectangle(event.x, event.y, event.x, event.y, outline="red", width=2)

        def move(event):
            if drag["rectangle"] is not None:
                canvas.coords(drag["rectangle"], drag["x"], drag["y"], event.x, event.y)

        def finish(event):
            if purpose is None or drag["x"] is None:
                return
            x1, x2 = sorted((drag["x"], event.x))
            y1, y2 = sorted((drag["y"], event.y))
            x, y = int(x1 / scale), int(y1 / scale)
            box_width, box_height = int((x2 - x1) / scale), int((y2 - y1) / scale)
            if box_width < 2 or box_height < 2:
                return
            self.app._finish_region_selection(dialog, purpose, [x, y, box_width, box_height])

        canvas.bind("<ButtonPress-1>", begin)
        canvas.bind("<B1-Motion>", move)
        canvas.bind("<ButtonRelease-1>", finish)


class DcsOcrApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"DCS-OCR {__version__}")
        self.root.geometry("1000x680")
        self.root.minsize(820, 540)
        self.app_dir = app_directory()
        self.config = load_config()
        self.service: AcquisitionService | None = None
        self.modbus: ModbusTcpServer | None = None
        self.store = SnapshotStore()
        self._tray_commands: queue.Queue[str] = queue.Queue()
        self._tray_controller: TrayController | None = None
        self._tray_error: str | None = None
        self._help_window = None
        self._region_selector = RegionSelector(self)
        self._build_ui()
        self._load_fields()
        try:
            self._tray_controller = TrayController(self._tray_commands)
            self._tray_controller.start()
        except Exception as exc:
            self._tray_controller = None
            self._tray_error = str(exc)
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)
        self.root.after(200, self._poll_events)

    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=1)
        target = ttk.LabelFrame(self.root, text="采集配置")
        target.grid(row=0, column=0, sticky="ew", padx=8, pady=6)
        for column in (1, 3, 6):
            target.columnconfigure(column, weight=1)
        ttk.Label(target, text="截图来源").grid(row=0, column=0, padx=5, pady=5)
        self.mode_var = tk.StringVar()
        ttk.Combobox(target, textvariable=self.mode_var, values=("window", "desktop"), state="readonly", width=11).grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Label(target, text="窗口标题包含").grid(row=0, column=2, padx=5)
        self.window_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.window_var).grid(row=0, column=3, sticky="ew", padx=4)
        ttk.Button(target, text="选择窗口", command=self._choose_window).grid(row=0, column=4, padx=4)
        ttk.Label(target, text="周期(ms)").grid(row=0, column=5, padx=5)
        self.interval_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.interval_var, width=9).grid(row=0, column=6, padx=4)
        ttk.Button(target, text="保存配置", command=self._save).grid(row=0, column=7, padx=5)

        ttk.Label(target, text="Modbus TCP Server").grid(row=1, column=0, padx=5, pady=5)
        self.modbus_enabled_var = tk.BooleanVar()
        ttk.Checkbutton(target, text="启用", variable=self.modbus_enabled_var).grid(row=1, column=1, sticky="w")
        ttk.Label(target, text="监听地址").grid(row=1, column=2, padx=5)
        self.modbus_host_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.modbus_host_var).grid(row=1, column=3, sticky="ew", padx=4)
        ttk.Label(target, text="端口").grid(row=1, column=4, padx=5)
        self.modbus_port_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.modbus_port_var, width=8).grid(row=1, column=5, sticky="w", padx=4)
        ttk.Label(target, text="Unit ID").grid(row=1, column=6, padx=5)
        self.unit_id_var = tk.StringVar()
        ttk.Entry(target, textvariable=self.unit_id_var, width=8).grid(row=1, column=7, sticky="w", padx=4)

        actions = ttk.Frame(self.root)
        actions.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        self.start_button = ttk.Button(actions, text="启动采集", command=self._start)
        self.start_button.pack(side="left", padx=2)
        self.stop_button = ttk.Button(actions, text="停止采集", command=self._stop, state="disabled")
        self.stop_button.pack(side="left", padx=2)
        ttk.Button(actions, text="框选画面锚点", command=lambda: self._select_region("anchor")).pack(side="left", padx=2)
        ttk.Button(actions, text="框选添加数值点", command=lambda: self._select_region("numeric")).pack(side="left", padx=2)
        ttk.Button(actions, text="重新框选选中点位", command=self._reselect_selected_point_region).pack(side="left", padx=2)
        ttk.Button(actions, text="删除选中点位", command=self._delete_point).pack(side="left", padx=2)
        ttk.Button(actions, text="高级设置", command=self._advanced_settings).pack(side="left", padx=2)
        ttk.Button(actions, text="截图预览", command=self._preview).pack(side="left", padx=2)
        ttk.Button(actions, text="使用帮助", command=self._show_help).pack(side="left", padx=2)
        ttk.Button(actions, text="关于", command=self._show_about).pack(side="left", padx=2)

        status_box = ttk.LabelFrame(self.root, text="运行状态")
        status_box.grid(row=2, column=0, sticky="ew", padx=8, pady=5)
        self.status_var = tk.StringVar(value="未启动")
        ttk.Label(status_box, textvariable=self.status_var).pack(anchor="w", padx=6, pady=5)

        columns = ("id", "name", "type", "value", "valid", "quality", "age")
        self.table = ttk.Treeview(self.root, columns=columns, show="headings", height=14)
        for column, title, width in zip(columns, ("ID", "点位", "类型", "最近值", "有效", "质量码", "年龄(s)"), (70, 180, 100, 170, 70, 90, 90)):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, anchor="center")
        self.table.grid(row=3, column=0, sticky="nsew", padx=8, pady=5)
        self.table.bind("<Double-1>", self._edit_point)
        self.log_text = tk.Text(self.root, height=6, state="disabled", wrap="word")
        self.log_text.grid(row=4, column=0, sticky="ew", padx=8, pady=5)
        self._refresh_points()

    def _load_fields(self):
        capture = self.config["capture"]
        self.mode_var.set(capture.get("mode", "window"))
        self.window_var.set(capture.get("window_title", ""))
        self.interval_var.set(str(capture.get("interval_ms", 1000)))
        self.modbus_enabled_var.set(bool(self.config["modbus"].get("enabled", False)))
        self.modbus_host_var.set(self.config["modbus"].get("host", "127.0.0.1"))
        self.modbus_port_var.set(str(self.config["modbus"].get("port", 1502)))
        self.unit_id_var.set(str(self.config["modbus"].get("unit_id", 1)))

    def _collect_fields(self):
        self.config["capture"].update({"mode": self.mode_var.get(), "window_title": self.window_var.get().strip(), "interval_ms": int(self.interval_var.get())})
        self.config["modbus"].update({"enabled": bool(self.modbus_enabled_var.get()), "host": self.modbus_host_var.get().strip(), "port": int(self.modbus_port_var.get()), "unit_id": int(self.unit_id_var.get())})
        return self.config

    def _center_dialog(self, dialog, width: int, height: int) -> None:
        self.root.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")

    def _show_help(self):
        if self._help_window is not None and self._help_window.winfo_exists():
            self._help_window.deiconify()
            self._help_window.lift()
            return

        dialog = tk.Toplevel(self.root)
        self._help_window = dialog
        dialog.title("DCS-OCR 使用教程")
        dialog.transient(self.root)
        self._center_dialog(dialog, 760, 620)

        content = tk.Frame(dialog)
        content.pack(fill="both", expand=True, padx=8, pady=8)
        scrollbar = ttk.Scrollbar(content, orient="vertical")
        text = tk.Text(content, wrap="word", state="normal", yscrollcommand=scrollbar.set)
        scrollbar.configure(command=text.yview)
        scrollbar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", HELP_TEXT)
        text.configure(state="disabled")

        def close():
            if self._help_window is dialog:
                self._help_window = None
            dialog.destroy()

        dialog.protocol("WM_DELETE_WINDOW", close)
        ttk.Button(dialog, text="关闭", command=close).pack(pady=(0, 8))

    def _show_about(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("关于 DCS-OCR")
        dialog.transient(self.root)
        dialog.grab_set()
        self._center_dialog(dialog, 392, 330)
        dialog.resizable(False, False)
        content = ttk.Frame(dialog)
        content.pack(fill="both", expand=True, padx=16, pady=14)
        ttk.Label(content, text="名称: DCS-OCR").grid(row=0, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(content, text=f"版本: v{__version__}").grid(row=1, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(content, text=f"地址: {APP_GITHUB_URL}").grid(row=2, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(content, text="作者：").grid(row=3, column=0, sticky="nw", pady=(8, 0))
        qr_path = resource_directory() / "docs" / "二维码.png"
        try:
            with Image.open(qr_path) as image:
                qr_image = image.copy()
            qr_image.thumbnail((150, 150), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(qr_image, master=dialog)
            qr_label = ttk.Label(content, image=photo)
            qr_label.image = photo
            qr_label.grid(row=3, column=1, sticky="w", padx=(16, 0), pady=(4, 0))
        except Exception:
            ttk.Label(content, text="二维码图片未能加载").grid(row=3, column=1, sticky="w", padx=(16, 0), pady=(8, 0))

    def _advanced_settings(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("采集高级设置")
        dialog.transient(self.root)
        dialog.grab_set()
        capture = self.config["capture"]
        variables = {}
        for row, (label, key, default) in enumerate((
            ("允许发布延迟(ms)", "max_publish_delay_ms", 2000),
            ("点位超时(ms)", "stale_timeout_ms", 5000),
        )):
            ttk.Label(dialog, text=label).grid(row=row, column=0, padx=8, pady=6, sticky="w")
            variable = tk.StringVar(value=str(capture.get(key, default)))
            ttk.Entry(dialog, textvariable=variable).grid(row=row, column=1, padx=8, pady=6)
            variables[key] = variable

        anchor_confidence = tk.StringVar(value=str(self.config["page"].get("anchor_min_confidence", 0.6)))
        ttk.Label(dialog, text="画面锚点置信度").grid(row=2, column=0, padx=8, pady=6, sticky="w")
        ttk.Entry(dialog, textvariable=anchor_confidence).grid(row=2, column=1, padx=8, pady=6)

        recognition = self.config.setdefault("recognition", {})
        current_model = recognition.get("model_name", "PP-OCRv6_medium_rec")
        model_choices = self._available_models()
        if current_model not in model_choices:
            model_choices.append(current_model)
        model_name = tk.StringVar(value=current_model)
        ttk.Label(dialog, text="识别模型").grid(row=3, column=0, padx=8, pady=6, sticky="w")
        ttk.Combobox(dialog, textvariable=model_name, values=model_choices, state="readonly", width=28).grid(row=3, column=1, padx=8, pady=6)

        def commit():
            try:
                for key, variable in variables.items():
                    self.config["capture"][key] = int(variable.get())
                self.config["page"]["anchor_min_confidence"] = float(anchor_confidence.get())
                self._apply_model_choice(model_name.get())
                if self._save():
                    dialog.destroy()
            except Exception as exc:
                messagebox.showerror("设置错误", str(exc), parent=dialog)

        ttk.Button(dialog, text="应用", command=commit).grid(row=4, column=0, columnspan=2, pady=8)

    @staticmethod
    def _available_models() -> list[str]:
        models_directory = resource_directory() / "models"
        if not models_directory.is_dir():
            return []
        choices = []
        for directory in sorted(models_directory.iterdir()):
            if not directory.is_dir():
                continue
            if (directory / "inference.json").is_file() and (directory / "inference.pdiparams").is_file():
                choices.append(directory.name)
        return choices

    def _apply_model_choice(self, name: str) -> None:
        name = str(name).strip()
        if not name:
            return
        recognition = self.config.setdefault("recognition", {})
        recognition["model_name"] = name
        recognition["model_dir"] = f"models/{name}"

    def _save(self):
        try:
            self.config = self._collect_fields()
            path = save_config(self.config)
            self._log(f"配置已保存：{path}")
            return True
        except Exception as exc:
            messagebox.showerror("配置错误", str(exc), parent=self.root)
            return False

    def _choose_window(self):
        try:
            windows = WindowsCapture().windows()
        except Exception as exc:
            messagebox.showerror("窗口枚举失败", str(exc), parent=self.root)
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("选择 DCS 窗口")
        dialog.transient(self.root)
        dialog.grab_set()
        listing = tk.Listbox(dialog, width=100, height=18)
        listing.pack(fill="both", expand=True, padx=8, pady=8)
        for window in windows:
            listing.insert("end", f"{window.title}   [{window.rect[2]}x{window.rect[3]}]")

        def choose(_event=None):
            selection = listing.curselection()
            if selection:
                self.window_var.set(windows[selection[0]].title)
                self.mode_var.set("window")
                dialog.destroy()

        listing.bind("<Double-1>", choose)
        ttk.Button(dialog, text="确定", command=choose).pack(pady=(0, 8))

    def _get_frame(self):
        if self.mode_var.get() == "desktop":
            return WindowsCapture().capture_desktop()
        return self._get_window_frame()

    def _get_window_frame(self):
        capture = WindowsCapture()
        title_filter = self.window_var.get().strip().casefold()
        if not title_filter:
            raise ValueError("请先选择 DCS 窗口或填写窗口标题")
        windows = [window for window in capture.windows() if title_filter in window.title.casefold()]
        if len(windows) != 1:
            titles = ", ".join(window.title for window in windows[:5]) or "（无）"
            raise ValueError(f"窗口标题匹配到 {len(windows)} 个窗口，请调整窗口标题。候选：{titles}")
        return capture.capture_window(windows[0].handle)

    def _get_region_frame(self):
        return self._get_window_frame()

    def _preview(self):
        try:
            self._show_frame(self._get_frame(), None)
        except Exception as exc:
            messagebox.showerror("截图失败", str(exc), parent=self.root)

    def _reselect_selected_point_region(self):
        selection = self.table.selection()
        if not selection:
            return
        point_id = int(self.table.item(selection[0], "values")[0])
        self._select_region(("point_region", point_id))

    def _select_region(self, purpose: str | tuple[str, int]):
        self._get_region_selector().select(purpose)

    def _capture_region(self, purpose: str | tuple[str, int]):
        self._get_region_selector().capture(purpose)

    def _get_region_selector(self) -> RegionSelector:
        selector = getattr(self, "_region_selector", None)
        if selector is None:
            selector = self._region_selector = RegionSelector(self)
        return selector

    def _restore_window(self):
        self.root.deiconify()
        self.root.lift()

    def _finish_region_selection(self, dialog, purpose: str | tuple[str, int], rect: list[int]):
        self._get_region_selector().finish(dialog, purpose, rect)

    def _cancel_region_selection(self, dialog):
        self._get_region_selector().cancel(dialog)

    def _continue_region_setup(self, purpose: str | tuple[str, int], rect: list[int]):
        if isinstance(purpose, tuple) and purpose[0] == "point_region":
            point_id = purpose[1]
            point = next((item for item in self.config["page"].get("points", [])
                          if int(item["id"]) == point_id), None)
            if point is None:
                return
            point["region"] = rect
            self._refresh_points()
            self._save()
        elif purpose == "anchor":
            text = simpledialog.askstring("画面锚点", "输入该区域应识别出的固定文字：", parent=self.root)
            if text:
                self.config["page"].update({"anchor_text": text.strip(), "anchor_region": rect})
                self._save()
        elif purpose == "numeric":
            self._add_point(rect)

    def _show_frame(self, frame, purpose: str | tuple[str, int] | None):
        self._get_region_selector().show_frame(frame, purpose)

    def _add_point(self, region: list[int]):
        if not self.config["page"].get("anchor_text"):
            messagebox.showwarning("需要画面锚点", "请先框选并设置画面标题/固定文字，避免在错误画面读取点位。", parent=self.root)
            return
        points = self.config["page"].setdefault("points", [])
        name = simpledialog.askstring("点位名称", "输入 DCS 点位名称：", parent=self.root)
        if not name or any(point["name"] == name.strip() for point in points):
            return
        point_id = max([int(point["id"]) for point in points] + [0]) + 1
        try:
            address = self._next_point_address()
        except ValueError as exc:
            messagebox.showerror("点位地址冲突", str(exc), parent=self.root)
            return
        low = simpledialog.askfloat("数值范围", "允许最小值：", parent=self.root, initialvalue=-FLOAT32_MAX)
        if low is None:
            return
        high = simpledialog.askfloat("数值范围", "允许最大值：", parent=self.root, initialvalue=FLOAT32_MAX)
        if high is None:
            return
        confidence = simpledialog.askfloat("OCR 阈值", "最小置信度（0~1）：", parent=self.root, initialvalue=0.8)
        if confidence is None:
            return
        mapping = default_point_modbus_mapping(address)
        mapping["value_address"] = address
        point = {"id": point_id, "name": name.strip(), "type": "numeric", "region": region,
                 "minimum": low, "maximum": high, "min_confidence": confidence,
                 "decimal_separator": ".", "modbus": mapping}
        points.append(point)
        self._refresh_points()
        self._save()

    def _next_point_address(self) -> int:
        occupied = set()
        for point in self.config["page"].get("points", []):
            mapping = point.get("modbus", {})
            table = mapping.get("value_table", "input_register")
            if table == "holding_register":
                address = int(mapping.get("value_address", 0))
                width = 2 if mapping.get("data_type", "float32") in ("int32", "uint32", "scaled_int32", "float32") else 1
                occupied.update(range(address, address + width))
                valid_address = mapping.get("valid_address")
                if valid_address is not None:
                    occupied.add(int(valid_address))
                for key in ("quality_address", "age_address"):
                    if mapping.get(key) is not None:
                        occupied.add(int(mapping[key]))

        point_id = max([int(point["id"]) for point in self.config["page"].get("points", [])] + [0]) + 1
        address = point_address_for_id(point_id)
        slots = {address, address + 1, address + 1000, address + 2000, address + 3000}
        if slots.intersection(occupied):
            raise ValueError(f"ID{point_id} 的固定地址 {format_register_address(address)} 或状态地址已被占用，请先修改冲突映射")
        return address

    def _delete_point(self):
        selection = self.table.selection()
        if not selection:
            return
        point_id = int(self.table.item(selection[0], "values")[0])
        self.config["page"]["points"] = [point for point in self.config["page"].get("points", []) if int(point["id"]) != point_id]
        self._refresh_points()
        self._save()

    def _edit_point(self, _event=None):
        selection = self.table.selection()
        if not selection:
            return
        point_id = int(self.table.item(selection[0], "values")[0])
        point = next(item for item in self.config["page"]["points"] if int(item["id"]) == point_id)
        mapping = point.setdefault("modbus", {})
        dialog = tk.Toplevel(self.root)
        dialog.title(f"点位设置：{point['name']}")
        dialog.transient(self.root)
        dialog.grab_set()
        variables = {}
        row = 0

        def add_entry(label, key, default, parent=point, value_type="str"):
            nonlocal row
            ttk.Label(dialog, text=label).grid(row=row, column=0, padx=8, pady=3, sticky="w")
            value = parent.get(key, default)
            if value_type == "address" and key in parent:
                value = format_register_address(value, reference_base)
            variable = tk.StringVar(value=str(value))
            ttk.Entry(dialog, textvariable=variable, width=26).grid(row=row, column=1, padx=8, pady=3)
            variables[(key, parent is mapping)] = (variable, value_type)
            row += 1

        add_entry("最小值", "minimum", -FLOAT32_MAX, value_type="float")
        add_entry("最大值", "maximum", FLOAT32_MAX, value_type="float")
        add_entry("最小置信度", "min_confidence", 0.8, value_type="float")
        ttk.Label(dialog, text="小数分隔符").grid(row=row, column=0, padx=8, pady=3, sticky="w")
        separator_var = tk.StringVar(value=point.get("decimal_separator", "."))
        ttk.Combobox(dialog, textvariable=separator_var, values=(".", ","), state="readonly", width=23).grid(row=row, column=1, padx=8, pady=3)
        variables[("decimal_separator", False)] = (separator_var, "str")
        row += 1
        add_entry("小数位数", "decimal_places", 1, value_type="int")

        register_table = mapping.get("value_table", "holding_register")
        reference_base = INPUT_REGISTER_REFERENCE_BASE if register_table == "input_register" else REFERENCE_REGISTER_BASE
        reference_prefix = str(reference_base)
        defaults = default_point_modbus_mapping(int(mapping.get("value_address", DEFAULT_POINT_ADDRESS)))
        ttk.Label(dialog, text="Modbus 数据类型").grid(row=row, column=0, padx=8, pady=3, sticky="w")
        type_var = tk.StringVar(value=mapping.get("data_type", "float32"))
        ttk.Combobox(dialog, textvariable=type_var,
                     values=("scaled_int16", "scaled_int32", "int16", "uint16", "int32", "uint32", "float32"),
                     state="readonly", width=23).grid(row=row, column=1, padx=8, pady=3)
        row += 1
        add_entry(f"数值地址（{reference_prefix}格式）", "value_address", format_register_address(defaults["value_address"], reference_base), mapping, "address")
        add_entry("缩放倍率", "scale", 1, mapping, "float")
        add_entry(f"有效状态地址（{reference_prefix}格式）", "valid_address", format_register_address(defaults["valid_address"], reference_base), mapping, "address")
        add_entry(f"质量码地址（{reference_prefix}格式）", "quality_address", format_register_address(defaults["quality_address"], reference_base), mapping, "address")
        add_entry(f"数据年龄地址（{reference_prefix}格式）", "age_address", format_register_address(defaults["age_address"], reference_base), mapping, "address")
        ttk.Label(dialog, text="32 位字序").grid(row=row, column=0, padx=8, pady=3, sticky="w")
        word_var = tk.StringVar(value=mapping.get("word_order", "big"))
        ttk.Combobox(dialog, textvariable=word_var, values=("big", "little"), state="readonly", width=23).grid(row=row, column=1, padx=8, pady=3)
        row += 1
        ttk.Label(dialog, text="寄存器内字节序").grid(row=row, column=0, padx=8, pady=3, sticky="w")
        byte_var = tk.StringVar(value=mapping.get("byte_order", "big"))
        ttk.Combobox(dialog, textvariable=byte_var, values=("big", "little"), state="readonly", width=23).grid(row=row, column=1, padx=8, pady=3)
        row += 1
        variables[("data_type", True)] = (type_var, "str")
        variables[("word_order", True)] = (word_var, "str")
        variables[("byte_order", True)] = (byte_var, "str")

        required_var = tk.BooleanVar(value=bool(point.get("required", True)))
        ttk.Checkbutton(dialog, text="纳入全局必采点", variable=required_var).grid(row=row, column=0, columnspan=2, padx=8, pady=5, sticky="w")
        row += 1

        def commit():
            try:
                for (key, in_mapping), (variable, value_type) in variables.items():
                    parent = mapping if in_mapping else point
                    raw = variable.get().strip()
                    if value_type == "address":
                        parsed = parse_register_address(raw, reference_base)
                    else:
                        parsed = raw
                    if value_type == "float":
                        parent[key] = float(parsed)
                    elif value_type in ("int", "address"):
                        parent[key] = int(parsed)
                    else:
                        parent[key] = raw
                point["required"] = required_var.get()
                if self._save():
                    self._refresh_points()
                    dialog.destroy()
            except Exception as exc:
                messagebox.showerror("点位设置错误", str(exc), parent=dialog)

        ttk.Button(dialog, text="应用", command=commit).grid(row=row, column=0, columnspan=2, pady=8)

    def _refresh_points(self):
        for item in self.table.get_children():
            self.table.delete(item)
        for point in self.config["page"].get("points", []):
            label = "OCR 数值"
            self.table.insert("", "end", values=(point["id"], point["name"], label, "", "否", 1, "--"))

    def _start(self):
        try:
            self.config = self._collect_fields()
            if self.config["capture"]["mode"] == "window" and not self.config["capture"].get("window_title", "").strip():
                raise ValueError("请先选择 DCS 窗口或填写窗口标题")
            validate_config(self.config)
            save_config(self.config)
            self.service = AcquisitionService(self.config, self.app_dir, self.store)
            if self.config["modbus"].get("enabled"):
                modbus = self.config["modbus"]
                self.modbus = ModbusTcpServer(modbus["host"], int(modbus["port"]), int(modbus.get("unit_id", 1)), self.store)
                self.modbus.start()
            self.service.start()
            self.start_button.configure(state="disabled")
            self.stop_button.configure(state="normal")
            self.status_var.set("采集启动中…")
        except Exception as exc:
            self._stop()
            messagebox.showerror("启动失败", str(exc), parent=self.root)

    def _stop(self):
        if self.service:
            self.service.stop()
            self.service = None
        if self.modbus:
            self.modbus.stop()
            self.modbus = None
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.status_var.set("已停止")

    def _poll_events(self):
        try:
            self._process_tray_commands()
            if self.service:
                while True:
                    try:
                        event = self.service.events.get_nowait()
                    except queue.Empty:
                        break
                    self._handle_event(event)
        except Exception as exc:
            error = str(exc)
            if error != getattr(self, "_last_poll_error", None):
                logger.exception("UI event polling failed")
                self._last_poll_error = error
        else:
            self._last_poll_error = None
        finally:
            try:
                self.root.after(200, self._poll_events)
            except tk.TclError:
                pass

    def _handle_event(self, event: dict):
        if event["type"] == "fatal":
            self._log(event["message"])
            self.status_var.set(f"采集不可用：{event['message']}")
            return
        if event["type"] == "warning":
            self._log(event["message"])
            return
        states = event.get("states", {})
        for item in self.table.get_children():
            values = list(self.table.item(item, "values"))
            point_id = int(values[0])
            state = states.get(point_id)
            if state:
                values[3] = "" if state.value is None else str(state.value)
                values[4] = "是" if state.valid else "否"
                values[5] = state.quality_code
                values[6] = state.age_seconds()
                self.table.item(item, values=values)
        self.status_var.set(
            f"帧 {event['frame_seq']} | 截图 {'OK' if event['capture_ok'] else '失败'} | "
            f"画面 {'OK' if event['page_match_ok'] else '未确认'} | 必采点 {'OK' if event['acquisition_ok'] else '未通过'} | "
            f"OCR {'就绪' if event['model_ready'] else '未就绪'} | {event['elapsed_ms']} ms"
            f"（截图 {event.get('capture_ms', 0)} / 裁剪 {event.get('crop_ms', 0)} / OCR {event.get('ocr_ms', 0)}"
            f" / 发布 {event.get('publish_ms', 0)}；送识别 {event.get('ocr_images', 0)}，缓存命中 {event.get('ocr_cache_hits', 0)}）"
            f" | {event['message']}"
        )

    def _log(self, message: str):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        line_count = int(self.log_text.index("end-1c").split(".")[0]) - 1
        if line_count > LOG_MAX_LINES:
            excess = line_count - LOG_MAX_LINES
            self.log_text.delete("1.0", f"{excess + 1}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _hide_to_tray(self):
        if self._tray_controller is None:
            messagebox.showerror("托盘不可用", f"无法收入系统托盘：{self._tray_error or '托盘初始化失败'}", parent=self.root)
            return
        self.root.withdraw()

    def _process_tray_commands(self):
        while True:
            try:
                command = self._tray_commands.get_nowait()
            except queue.Empty:
                return
            if command == "show":
                self._restore_window()
            elif command == "exit":
                self.close()
                return

    def close(self):
        self._stop()
        if self._tray_controller:
            self._tray_controller.stop()
            self._tray_controller = None
        self.root.destroy()


def main():
    root = tk.Tk()
    DcsOcrApp(root)
    root.mainloop()
