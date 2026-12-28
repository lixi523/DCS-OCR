from __future__ import annotations

import logging
import queue
import tkinter as tk
import unicodedata
from tkinter import messagebox, simpledialog, ttk

from PIL import Image, ImageDraw, ImageTk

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


class _Tooltip:
    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self._window = None
        self._after_id = None
        try:
            widget.bind("<Enter>", self._schedule, add="+")
            widget.bind("<Leave>", self._hide, add="+")
        except TypeError:
            widget.bind("<Enter>", self._schedule)
            widget.bind("<Leave>", self._hide)

    def _schedule(self, _event=None):
        self._cancel_schedule()
        self._after_id = self.widget.after(500, self._show)

    def _cancel_schedule(self):
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _show(self):
        self._after_id = None
        if self._window is not None:
            return
        window = tk.Toplevel(self.widget)
        window.wm_overrideredirect(True)
        window.attributes("-topmost", True)
        ttk.Label(window, text=self.text, relief="solid", borderwidth=1, padding=(4, 2)).pack()
        window.update_idletasks()
        x = self.widget.winfo_rootx() + (self.widget.winfo_width() - window.winfo_width()) // 2
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        window.geometry(f"+{x}+{y}")
        self._window = window

    def _hide(self, _event=None):
        self._cancel_schedule()
        if self._window is not None:
            self._window.destroy()
            self._window = None


def _build_start_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = 2 * scale
    draw.ellipse(
        (margin, margin, canvas_size - margin, canvas_size - margin),
        outline="#1f2937", width=2 * scale,
    )
    draw.polygon(
        (
            (int(canvas_size * 0.43), int(canvas_size * 0.29)),
            (int(canvas_size * 0.72), int(canvas_size * 0.50)),
            (int(canvas_size * 0.43), int(canvas_size * 0.71)),
        ),
        fill="#1f2937",
    )
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_stop_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = 2 * scale
    draw.ellipse(
        (margin, margin, canvas_size - margin, canvas_size - margin),
        outline="#1f2937", width=2 * scale,
    )
    square_margin = int(canvas_size * 0.39)
    square_end = int(canvas_size * 0.61)
    draw.rectangle(
        (square_margin, square_margin, square_end, square_end),
        fill="#1f2937",
    )
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_anchor_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    stroke = 2 * scale
    outer = 2 * scale
    inner = 7 * scale
    draw.rectangle(
        (outer, outer, canvas_size - outer, canvas_size - outer),
        outline="#1f2937", width=stroke,
    )
    draw.rectangle(
        (inner, inner, canvas_size - inner, canvas_size - inner),
        outline="#1f2937", width=stroke,
    )
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_numeric_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    outer = 3 * scale
    inner = int(canvas_size * 0.30)
    end = canvas_size - inner
    draw.line((outer, inner, outer, outer, inner, outer), fill=color, width=stroke, joint="curve")
    draw.line((end, outer, canvas_size - outer, outer, canvas_size - outer, inner), fill=color, width=stroke, joint="curve")
    draw.line((outer, end, outer, canvas_size - outer, inner, canvas_size - outer), fill=color, width=stroke, joint="curve")
    draw.line((end, canvas_size - outer, canvas_size - outer, canvas_size - outer, canvas_size - outer, end), fill=color, width=stroke, joint="curve")
    draw.rectangle((inner, inner, end, end), outline=color, width=stroke)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_edit_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    margin = 3 * scale
    draw.rectangle(
        (margin, margin, canvas_size - margin, canvas_size - margin),
        outline=color, width=stroke,
    )
    draw.line(
        (int(canvas_size * 0.28), int(canvas_size * 0.72),
         int(canvas_size * 0.43), int(canvas_size * 0.57),
         int(canvas_size * 0.76), int(canvas_size * 0.24)),
        fill=color, width=stroke, joint="curve",
    )
    draw.polygon(
        ((int(canvas_size * 0.72), int(canvas_size * 0.20)),
         (int(canvas_size * 0.80), int(canvas_size * 0.28)),
         (int(canvas_size * 0.76), int(canvas_size * 0.32))),
        fill=color,
    )
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_delete_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    left = int(canvas_size * 0.25)
    right = int(canvas_size * 0.75)
    top = int(canvas_size * 0.28)
    bottom = int(canvas_size * 0.86)
    draw.rectangle((left, top, right, bottom), outline=color, width=stroke)
    draw.rectangle((int(canvas_size * 0.20), int(canvas_size * 0.20), int(canvas_size * 0.80), int(canvas_size * 0.27)), fill=color)
    draw.rectangle((int(canvas_size * 0.40), int(canvas_size * 0.10), int(canvas_size * 0.60), int(canvas_size * 0.20)), fill=color)
    for x in (int(canvas_size * 0.38), int(canvas_size * 0.50), int(canvas_size * 0.62)):
        draw.line((x, int(canvas_size * 0.36), x, int(canvas_size * 0.78)), fill=color, width=stroke)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_settings_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    center = canvas_size // 2
    outer = int(canvas_size * 0.34)
    inner = int(canvas_size * 0.17)
    draw.ellipse((center - outer, center - outer, center + outer, center + outer), fill=color)
    draw.ellipse((center - inner, center - inner, center + inner, center + inner), fill=(0, 0, 0, 0))
    for angle in range(0, 360, 45):
        import math
        radians = math.radians(angle)
        x = center + int(math.cos(radians) * canvas_size * 0.42)
        y = center + int(math.sin(radians) * canvas_size * 0.42)
        draw.rectangle((x - scale * 2, y - scale * 2, x + scale * 2, y + scale * 2), fill=color)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_preview_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    left, top = 3 * scale, 3 * scale
    right, bottom = canvas_size - left, canvas_size - top
    draw.rectangle((left, top, right, bottom), outline=color, width=stroke)
    draw.ellipse((int(canvas_size * 0.22), int(canvas_size * 0.18), int(canvas_size * 0.38), int(canvas_size * 0.34)), fill=color)
    draw.line((int(canvas_size * 0.12), int(canvas_size * 0.72), int(canvas_size * 0.40), int(canvas_size * 0.46), int(canvas_size * 0.62), int(canvas_size * 0.68), int(canvas_size * 0.88), int(canvas_size * 0.42)), fill=color, width=stroke, joint="curve")
    draw.ellipse((int(canvas_size * 0.48), int(canvas_size * 0.50), int(canvas_size * 0.96), int(canvas_size * 0.92)), outline=color, width=stroke)
    draw.ellipse((int(canvas_size * 0.63), int(canvas_size * 0.65), int(canvas_size * 0.81), int(canvas_size * 0.83)), fill=color)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_help_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    margin = 2 * scale
    center = canvas_size // 2
    draw.ellipse((margin, margin, canvas_size - margin, canvas_size - margin), outline=color, width=stroke)
    draw.arc((int(canvas_size * 0.32), int(canvas_size * 0.22), int(canvas_size * 0.68), int(canvas_size * 0.66)), start=210, end=560, fill=color, width=stroke)
    draw.line((center, int(canvas_size * 0.58), center, int(canvas_size * 0.72)), fill=color, width=stroke)
    dot = int(canvas_size * 0.04)
    draw.ellipse((center - dot, int(canvas_size * 0.78) - dot, center + dot, int(canvas_size * 0.78) + dot), fill=color)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_about_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    margin = 2 * scale
    center = canvas_size // 2
    draw.ellipse((margin, margin, canvas_size - margin, canvas_size - margin), outline=color, width=stroke)
    draw.line((center, int(canvas_size * 0.40), center, int(canvas_size * 0.74)), fill=color, width=stroke)
    dot = int(canvas_size * 0.045)
    draw.ellipse((center - dot, int(canvas_size * 0.25) - dot, center + dot, int(canvas_size * 0.25) + dot), fill=color)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_save_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    margin = 2 * scale
    draw.rectangle((margin, margin, canvas_size - margin, canvas_size - margin), outline=color, width=stroke)
    draw.rectangle((int(canvas_size * 0.25), int(canvas_size * 0.12), int(canvas_size * 0.68), int(canvas_size * 0.38)), outline=color, width=stroke)
    draw.rectangle((int(canvas_size * 0.25), int(canvas_size * 0.58), int(canvas_size * 0.75), int(canvas_size * 0.88)), outline=color, width=stroke)
    draw.rectangle((int(canvas_size * 0.37), int(canvas_size * 0.64), int(canvas_size * 0.63), int(canvas_size * 0.82)), fill=color)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


def _build_choose_window_icon(size: int = 28):
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = "#1f2937"
    stroke = 2 * scale
    margin = 2 * scale
    top = int(canvas_size * 0.18)
    bottom = int(canvas_size * 0.78)
    draw.rectangle((margin, top, int(canvas_size * 0.88), bottom), outline=color, width=stroke)
    draw.rectangle((margin, top, int(canvas_size * 0.88), int(canvas_size * 0.34)), outline=color, width=stroke)
    draw.line(
        (int(canvas_size * 0.14), int(canvas_size * 0.25), int(canvas_size * 0.86), int(canvas_size * 0.25)),
        fill=color,
        width=stroke,
    )
    draw.line(
        (int(canvas_size * 0.58), int(canvas_size * 0.82), int(canvas_size * 0.82), int(canvas_size * 0.58)),
        fill=color,
        width=stroke,
        joint="curve",
    )
    draw.line(
        (int(canvas_size * 0.58), int(canvas_size * 0.82), int(canvas_size * 0.50), int(canvas_size * 0.64)),
        fill=color,
        width=stroke,
        joint="curve",
    )
    draw.line(
        (int(canvas_size * 0.58), int(canvas_size * 0.82), int(canvas_size * 0.76), int(canvas_size * 0.90)),
        fill=color,
        width=stroke,
        joint="curve",
    )
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))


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

提示：主界面操作栏按钮均为图标按钮，鼠标悬停会显示气泡提示；下文按气泡提示名称说明操作。

一、首次配置
1. 在“采集配置”的“截图来源”中选择 window 或 desktop。
2. window 模式下，填写“窗口标题”，或点击右侧“选择窗口”图标，在“选择 DCS 窗口”列表中双击目标窗口，或选中后点击“确定”；程序会自动回填窗口标题并将“截图来源”设为 window。
3. desktop 模式用于周期采集整张桌面。框选锚点、添加数值点或重新框选点位时，程序仍会按窗口标题截取唯一匹配的窗口；未填写或匹配到多个窗口时会提示候选标题，不会回退到桌面截图。
4. 设置“周期(ms)”后，点击“保存配置”图标保存当前设置；“保存配置”位于“高级设置”图标右侧。
5. 点击“截图预览”图标检查截图内容：红色框和“锚点”标注当前画面锚点，绿色框和 ID 编号标注各数值点 ROI。截图预览遵循当前“截图来源”。

二、设置画面锚点和点位
1. 先点击“框选画面锚点”图标，在目标画面中框选固定不变的标题文字，并输入程序应识别出的文字。
2. 点击“框选添加数值点”图标，框选只包含数字的 ROI，填写点位名称、允许最小值、允许最大值和 OCR 最小置信度。
3. 选中已有点位后点击“重新框选选中点位”图标只更新截图区域；双击点位行打开“点位设置”，可编辑数值范围、置信度、小数分隔符/位数、Modbus 数据类型与地址、缩放倍率、字序/字节序以及“纳入全局必采点”。
4. 点击“删除选中点位”图标前请确认当前选中行；完成框选并确认输入，或在“点位设置”中点击“应用”后，配置会自动保存；也可随时点击“保存配置”确认保存。
5. 框选时主窗口会先最小化；截图完成后恢复主窗口，再显示选区窗口。截图完成、取消或失败后都会恢复主窗口。

三、启动采集和排查状态
1. 保存配置后点击“启动”图标开始采集，点击“停止”图标结束采集；启动、停止图标位于操作栏最左侧。
2. “运行状态”框显示截图 OK/失败、画面 OK/未确认、必采点 OK/未通过、OCR 就绪/未就绪、耗时及分段统计；点位列表显示 ID、点位、类型、最近值、有效、质量码和年龄，列宽会按内容自动调整。
3. “截图 OK”表示已经取得图像；“画面 OK”表示锚点匹配当前画面；“OCR 就绪”表示识别模型已加载。
4. “必采点未通过”表示至少一个纳入全局必采点的点位当前无有效结果。截图成功不代表 OCR 数值一定有效。
5. 质量码为 0 表示有效。质量码 7 表示本轮发布耗时超过允许门限；质量码 4 通常表示画面锚点未匹配；其他错误请结合日志和点位 ROI 排查。
6. 每轮只对像素发生变化（或首次出现）的锚点/点位 ROI 执行 OCR；像素未变的 ROI 复用上次识别结果，状态栏会显示截图、裁剪、OCR、发布各段耗时以及送识别图像数和缓存命中数。
7. “高级设置”可调整允许发布延迟、点位超时、画面锚点置信度和识别模型；切换识别模型并应用后，需先“停止”再“启动”采集生效，并核对画面锚点和各点位数值是否仍正确。
8. 如果耗时仍经常超过门限，可在“高级设置”调整允许发布延迟；仍需确认实际 DCS 画面和 OCR 识别结果。

四、Modbus TCP 读取
1. 勾选“Modbus TCP Server”后的“启用”复选框，填写监听地址、端口和地址（Unit ID），点击“保存配置”后重新启动采集。
2. 默认监听地址为 127.0.0.1，端口为 1502；软件提供只读 FC1/FC2/FC3/FC4，不支持写入。
3. 新建数值点默认使用 Holding Registers/FC03、float32；每点占两个寄存器。引用主地址 = {point_1} + 2 × (ID - 1)，协议零基地址 = {point_address_for_id(1)} + 2 × (ID - 1)。ID1 = {point_1}，ID2 = {point_2}，ID3 = {point_3}；删除其他点位或修改其地址不会改变此默认公式。固定槽冲突时会提示，不会改派地址。
4. 例如 ID1 的值占 {point_1}、{format_register_address(point_address_for_id(1) + 1)}，对应 FC03 协议起始地址 {point_address_for_id(1)}（0014H）；默认大字序下高字在前。有效状态 {format_register_address(point_address_for_id(1) + 1000)}、质量码 {format_register_address(point_address_for_id(1) + 2000)}、数据年龄 {format_register_address(point_address_for_id(1) + 3000)}，各占一个 uint16 寄存器，分别为主地址 +1000、+2000、+3000。
5. 本版首次加载旧配置时，会先备份到 config.json.pre-id-fc03.bak，再把所有点位按 ID 迁移至 FC03。数值点保留原数据类型、倍率及字序；客户端需同步更新功能码和地址。之后手动编辑的映射不会被重复迁移覆盖。

全局寄存器点表（Holding Registers / FC03）
引用地址 | 协议地址 | 含义（均为 uint16；32 位字段按高字、低字组合）
{register_rows}
 {format_register_address(0)} 对应 FC03 协议地址 0（0000H）；全局保留区不可作为点位地址。

五、常见注意事项
- 主界面操作栏按钮均为图标按钮，鼠标悬停可查看名称；关闭主窗口会收入系统托盘，双击托盘图标可恢复窗口，右键菜单可显示窗口或退出。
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
        if purpose is None:
            page = self.app.config.get("page", {})
            anchor_region = page.get("anchor_region")
            if isinstance(anchor_region, (list, tuple)) and len(anchor_region) == 4:
                try:
                    anchor_x, anchor_y, anchor_width, anchor_height = (float(value) * scale for value in anchor_region)
                except (TypeError, ValueError):
                    pass
                else:
                    if anchor_width > 0 and anchor_height > 0:
                        canvas.create_rectangle(
                            anchor_x, anchor_y, anchor_x + anchor_width, anchor_y + anchor_height,
                            outline="#ff0000", width=2,
                        )
                        canvas.create_text(
                            anchor_x + 3, anchor_y + 3, text="锚点",
                            anchor="nw", fill="#ff0000",
                            font=("Segoe UI", 10, "bold"),
                        )
            points = page.get("points", [])
            for point in points:
                region = point.get("region")
                if not isinstance(region, (list, tuple)) or len(region) != 4:
                    continue
                try:
                    x, y, region_width, region_height = (float(value) * scale for value in region)
                except (TypeError, ValueError):
                    continue
                if region_width <= 0 or region_height <= 0:
                    continue
                canvas.create_rectangle(
                    x, y, x + region_width, y + region_height,
                    outline="#00ff00", width=2,
                )
                canvas.create_text(
                    x + 3, y + 3, text=f"ID{point.get('id', '?')}",
                    anchor="nw", fill="#ffff00",
                    font=("Segoe UI", 10, "bold"),
                )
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
        self.root.geometry("1x1")
        self.root.minsize(1, 1)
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
        self._fit_main_window()
        try:
            self._tray_controller = TrayController(self._tray_commands)
            self._tray_controller.start()
        except Exception as exc:
            self._tray_controller = None
            self._tray_error = str(exc)
        self.root.protocol("WM_DELETE_WINDOW", self._hide_to_tray)
        self.root.after(200, self._poll_events)

    def _fit_main_window(self):
        self.root.update_idletasks()
        width = max(460, self.root.winfo_reqwidth())
        height = max(480, self.root.winfo_reqheight())
        self.root.geometry(f"{width}x{height}")

    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=1)
        target = ttk.LabelFrame(self.root, text="采集配置")
        target.grid(row=0, column=0, sticky="ew", padx=8, pady=4)
        field_padx = 1
        field_pady = 2
        row0 = ttk.Frame(target)
        row0.grid(row=0, column=0, sticky="w")
        ttk.Label(row0, text="截图来源").pack(side="left", padx=(2, 1), pady=field_pady)
        self.mode_var = tk.StringVar()
        ttk.Combobox(row0, textvariable=self.mode_var, values=("window", "desktop"), state="readonly", width=8).pack(side="left", padx=(0, field_padx))
        ttk.Label(row0, text="窗口标题").pack(side="left", padx=field_padx)
        self.window_var = tk.StringVar()
        ttk.Entry(row0, textvariable=self.window_var, width=14).pack(side="left", padx=field_padx, ipadx=1)
        try:
            self.choose_window_icon = _build_choose_window_icon()
        except Exception:
            self.choose_window_icon = None
        choose_window_options = {"command": self._choose_window}
        if self.choose_window_icon is not None:
            choose_window_options["image"] = self.choose_window_icon
        else:
            choose_window_options["text"] = "选择窗口"
        self.choose_window_button = ttk.Button(row0, **choose_window_options)
        if self.choose_window_icon is not None:
            self.choose_window_button.image = self.choose_window_icon
        self.choose_window_tooltip = _Tooltip(self.choose_window_button, "选择窗口")
        self.choose_window_button.pack(side="left", padx=field_padx)
        ttk.Label(row0, text="周期(ms)").pack(side="left", padx=field_padx)
        self.interval_var = tk.StringVar()
        ttk.Entry(row0, textvariable=self.interval_var, width=5).pack(side="left", padx=field_padx)

        row1 = ttk.Frame(target)
        row1.grid(row=1, column=0, sticky="w")
        ttk.Label(row1, text="Modbus TCP Server").pack(side="left", padx=(2, field_padx), pady=field_pady)
        self.modbus_enabled_var = tk.BooleanVar()
        ttk.Checkbutton(row1, text="启用", variable=self.modbus_enabled_var).pack(side="left", padx=(0, field_padx))
        ttk.Label(row1, text="监听地址").pack(side="left", padx=field_padx)
        self.modbus_host_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.modbus_host_var, width=10).pack(side="left", padx=field_padx)
        ttk.Label(row1, text="端口").pack(side="left", padx=field_padx)
        self.modbus_port_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.modbus_port_var, width=4).pack(side="left", padx=field_padx)
        ttk.Label(row1, text="地址").pack(side="left", padx=field_padx)
        self.unit_id_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.unit_id_var, width=4).pack(side="left", padx=field_padx)

        actions = ttk.Frame(self.root)
        actions.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        try:
            self.start_icon = _build_start_icon()
        except Exception:
            self.start_icon = None
        start_options = {"command": self._start}
        if self.start_icon is not None:
            start_options["image"] = self.start_icon
        else:
            start_options["text"] = "启动采集"
        self.start_button = ttk.Button(actions, **start_options)
        if self.start_icon is not None:
            self.start_button.image = self.start_icon
        self.start_tooltip = _Tooltip(self.start_button, "启动")
        self.start_button.pack(side="left", padx=2)
        try:
            self.stop_icon = _build_stop_icon()
        except Exception:
            self.stop_icon = None
        stop_options = {"command": self._stop, "state": "disabled"}
        if self.stop_icon is not None:
            stop_options["image"] = self.stop_icon
        else:
            stop_options["text"] = "停止采集"
        self.stop_button = ttk.Button(actions, **stop_options)
        if self.stop_icon is not None:
            self.stop_button.image = self.stop_icon
        self.stop_tooltip = _Tooltip(self.stop_button, "停止")
        self.stop_button.pack(side="left", padx=2)
        try:
            self.anchor_icon = _build_anchor_icon()
        except Exception:
            self.anchor_icon = None
        anchor_options = {"command": lambda: self._select_region("anchor") }
        if self.anchor_icon is not None:
            anchor_options["image"] = self.anchor_icon
        else:
            anchor_options["text"] = "框选画面锚点"
        self.anchor_button = ttk.Button(actions, **anchor_options)
        if self.anchor_icon is not None:
            self.anchor_button.image = self.anchor_icon
        self.anchor_tooltip = _Tooltip(self.anchor_button, "框选画面锚点")
        self.anchor_button.pack(side="left", padx=2)
        try:
            self.numeric_icon = _build_numeric_icon()
        except Exception:
            self.numeric_icon = None
        numeric_options = {"command": lambda: self._select_region("numeric") }
        if self.numeric_icon is not None:
            numeric_options["image"] = self.numeric_icon
        else:
            numeric_options["text"] = "框选添加数值点"
        self.numeric_button = ttk.Button(actions, **numeric_options)
        if self.numeric_icon is not None:
            self.numeric_button.image = self.numeric_icon
        self.numeric_tooltip = _Tooltip(self.numeric_button, "框选添加数值点")
        self.numeric_button.pack(side="left", padx=2)
        try:
            self.edit_icon = _build_edit_icon()
        except Exception:
            self.edit_icon = None
        edit_options = {"command": self._reselect_selected_point_region}
        if self.edit_icon is not None:
            edit_options["image"] = self.edit_icon
        else:
            edit_options["text"] = "重新框选选中点位"
        self.edit_button = ttk.Button(actions, **edit_options)
        if self.edit_icon is not None:
            self.edit_button.image = self.edit_icon
        self.edit_tooltip = _Tooltip(self.edit_button, "重新框选选中点位")
        self.edit_button.pack(side="left", padx=2)
        try:
            self.delete_icon = _build_delete_icon()
        except Exception:
            self.delete_icon = None
        delete_options = {"command": self._delete_point}
        if self.delete_icon is not None:
            delete_options["image"] = self.delete_icon
        else:
            delete_options["text"] = "删除选中点位"
        self.delete_button = ttk.Button(actions, **delete_options)
        if self.delete_icon is not None:
            self.delete_button.image = self.delete_icon
        self.delete_tooltip = _Tooltip(self.delete_button, "删除选中点位")
        self.delete_button.pack(side="left", padx=2)
        try:
            self.settings_icon = _build_settings_icon()
        except Exception:
            self.settings_icon = None
        settings_options = {"command": self._advanced_settings}
        if self.settings_icon is not None:
            settings_options["image"] = self.settings_icon
        else:
            settings_options["text"] = "高级设置"
        self.settings_button = ttk.Button(actions, **settings_options)
        if self.settings_icon is not None:
            self.settings_button.image = self.settings_icon
        self.settings_tooltip = _Tooltip(self.settings_button, "高级设置")
        self.settings_button.pack(side="left", padx=2)
        try:
            self.save_icon = _build_save_icon()
        except Exception:
            self.save_icon = None
        save_options = {"command": self._save}
        if self.save_icon is not None:
            save_options["image"] = self.save_icon
        else:
            save_options["text"] = "保存配置"
        self.save_button = ttk.Button(actions, **save_options)
        if self.save_icon is not None:
            self.save_button.image = self.save_icon
        self.save_tooltip = _Tooltip(self.save_button, "保存配置")
        self.save_button.pack(side="left", padx=2)
        try:
            self.preview_icon = _build_preview_icon()
        except Exception:
            self.preview_icon = None
        preview_options = {"command": self._preview}
        if self.preview_icon is not None:
            preview_options["image"] = self.preview_icon
        else:
            preview_options["text"] = "截图预览"
        self.preview_button = ttk.Button(actions, **preview_options)
        if self.preview_icon is not None:
            self.preview_button.image = self.preview_icon
        self.preview_tooltip = _Tooltip(self.preview_button, "截图预览")
        self.preview_button.pack(side="left", padx=2)
        try:
            self.help_icon = _build_help_icon()
        except Exception:
            self.help_icon = None
        help_options = {"command": self._show_help}
        if self.help_icon is not None:
            help_options["image"] = self.help_icon
        else:
            help_options["text"] = "使用帮助"
        self.help_button = ttk.Button(actions, **help_options)
        if self.help_icon is not None:
            self.help_button.image = self.help_icon
        self.help_tooltip = _Tooltip(self.help_button, "使用帮助")
        self.help_button.pack(side="left", padx=2)
        try:
            self.about_icon = _build_about_icon()
        except Exception:
            self.about_icon = None
        about_options = {"command": self._show_about}
        if self.about_icon is not None:
            about_options["image"] = self.about_icon
        else:
            about_options["text"] = "关于"
        self.about_button = ttk.Button(actions, **about_options)
        if self.about_icon is not None:
            self.about_button.image = self.about_icon
        self.about_tooltip = _Tooltip(self.about_button, "关于")
        self.about_button.pack(side="left", padx=2)

        status_box = ttk.LabelFrame(self.root, text="运行状态")
        status_box.grid(row=2, column=0, sticky="ew", padx=8, pady=5)
        self.status_var = tk.StringVar(value="未启动")
        ttk.Label(status_box, textvariable=self.status_var).pack(anchor="w", padx=6, pady=5)

        columns = ("id", "name", "type", "value", "valid", "quality", "age")
        headers = ("ID", "点位", "类型", "最近值", "有效", "质量码", "年龄(s)")
        self._table_columns = columns
        self._table_headers = headers
        self.table = ttk.Treeview(self.root, columns=columns, show="headings", height=14)
        for column, title in zip(columns, headers):
            self.table.heading(column, text=title)
            self.table.column(column, anchor="center", stretch=False)
        self.table.grid(row=3, column=0, sticky="nsew", padx=8, pady=5)
        self.table.bind("<Double-1>", self._edit_point)
        self.log_text = tk.Text(self.root, width=1, height=6, state="disabled", wrap="word")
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
        self._fit_table_columns()

    def _fit_table_columns(self):
        for index, column in enumerate(self._table_columns):
            texts = [self._table_headers[index]]
            texts.extend(str(self.table.set(item, column) or "") for item in self.table.get_children())
            width = max(self._table_text_width(text) for text in texts) + 24
            self.table.column(column, width=max(52, width))

    @staticmethod
    def _table_text_width(text: str) -> int:
        return sum(14 if unicodedata.east_asian_width(char) in ("W", "F") else 8 for char in str(text))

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
        self._fit_table_columns()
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
