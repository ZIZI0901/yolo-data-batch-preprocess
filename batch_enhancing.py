"""
功能:
    提供批量图像增强工具，并同步复制对应 YOLO 标签。

输入:
    用户选择的图片文件或图片文件夹、增强参数配置，以及图片对应的标签文件。

输出:
    将增强后的图片和原标签保存到指定输出目录的 images 与 labels 子目录。

说明:
    支持加载/保存增强配置、e0 默认增强、无增强重置和自适应增强预览。
"""

from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path
from tkinter import (
    BOTH,
    BOTTOM,
    BooleanVar,
    HORIZONTAL,
    LEFT,
    RIGHT,
    Button,
    Canvas,
    Checkbutton,
    Frame,
    Label,
    Scale,
    Scrollbar,
    Tk,
    DoubleVar,
    IntVar,
    filedialog,
    messagebox,
    simpledialog,
)

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, ImageStat, ImageTk


IMAGE_TYPES = (
    "*.jpg",
    "*.jpeg",
    "*.png",
    "*.bmp",
    "*.tif",
    "*.tiff",
    "*.webp",
)
IMAGE_EXTENSIONS = {pattern.replace("*", "").lower() for pattern in IMAGE_TYPES}
CONFIG_DIR = Path(__file__).resolve().parent / "config" / "enhance"
DEFAULT_CONFIG_NAME = "e0"
DEFAULT_CONFIG = {
    "brightness": 1.0,
    "contrast": 1.10,
    "saturation": 1.0,
    "sharpness": 1.35,
    "gamma": 1.0,
    "autocontrast": 0.30,
    "blur": 0.0,
    "denoise": 1,
    "jpeg_quality": 100,
}
NO_ENHANCE_CONFIG = {
    "brightness": 1.0,
    "contrast": 1.0,
    "saturation": 1.0,
    "sharpness": 1.0,
    "gamma": 1.0,
    "autocontrast": 0.0,
    "blur": 0.0,
    "denoise": 0,
    "jpeg_quality": 100,
}
DEFAULT_ADAPTIVE_CONFIG = {
    "brightness": {
        "enabled": False,
        "dark_threshold": 80,
        "dark_gain": 1.20,
        "bright_threshold": 190,
        "bright_gain": 0.85,
    },
    "contrast": {
        "enabled": False,
        "low_std_threshold": 35,
        "gain": 1.20,
    },
    "sharpness": {
        "enabled": False,
        "low_edge_threshold": 12,
        "gain": 1.40,
    },
}


class BatchEnhancer:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title("批量图像增强")

        self.files: list[Path] = []
        self.first_image: Image.Image | None = None
        self.original_tk_image: ImageTk.PhotoImage | None = None
        self.enhanced_tk_image: ImageTk.PhotoImage | None = None
        self.loaded_config_name = DEFAULT_CONFIG_NAME
        self.processing = False
        self.batch_state: dict | None = None

        self.sliders: dict[str, Scale] = {}
        self.adaptive_vars: dict[str, dict[str, BooleanVar | IntVar | DoubleVar]] = {}

        self.info = Label(root, text="", anchor="w")
        self.info.pack(fill="x", padx=10, pady=(10, 4))

        main_area = Frame(root)
        main_area.pack(fill=BOTH, expand=True, padx=10, pady=4)

        adaptive_panel = self.create_scrollable_panel(main_area, width=300)
        adaptive_panel["outer"].pack(side=LEFT, fill="y", padx=(0, 10))
        self.create_adaptive_controls(adaptive_panel["content"])

        preview_area = Frame(main_area, bg="#222222")
        preview_area.pack(side=LEFT, fill=BOTH, expand=True)

        Label(preview_area, text="增强效果", bg="#222222", fg="#ffffff", anchor="w").pack(fill="x")
        self.enhanced_canvas = Canvas(preview_area, bg="#222222", highlightthickness=0)
        self.enhanced_canvas.pack(fill=BOTH, expand=True)
        Label(preview_area, text="原图", bg="#222222", fg="#ffffff", anchor="w").pack(fill="x", pady=(8, 0))
        self.original_canvas = Canvas(preview_area, bg="#222222", highlightthickness=0)
        self.original_canvas.pack(fill=BOTH, expand=True)

        controls_panel = self.create_scrollable_panel(main_area, width=340)
        controls_panel["outer"].pack(side=RIGHT, fill="y", padx=(10, 0))
        controls = controls_panel["content"]
        self.create_slider(controls, "brightness", "亮度", 50, 150, 1)
        self.create_slider(controls, "contrast", "对比度", 50, 180, 1)
        self.create_slider(controls, "saturation", "饱和度", 0, 180, 1)
        self.create_slider(controls, "sharpness", "锐化", 50, 250, 1)
        self.create_slider(controls, "gamma", "Gamma", 50, 200, 1)
        self.create_slider(controls, "autocontrast", "自动对比", 0, 100, 1)
        self.create_slider(controls, "blur", "模糊", 0, 50, 1)
        self.create_slider(controls, "denoise", "降噪", 0, 3, 1)
        self.create_slider(controls, "jpeg_quality", "JPEG质量", 30, 100, 1)
        self.create_slider(controls, "preview_scale", "预览缩放", 40, 100, 1)
        self.sliders["preview_scale"].set(100)

        buttons = Frame(root)
        buttons.pack(fill="x", side=BOTTOM, padx=10, pady=(4, 10))
        Button(buttons, text="选择图片", command=self.choose_files).pack(side=LEFT)
        Button(buttons, text="选择文件夹(全选)", command=self.choose_folder).pack(side=LEFT, padx=(8, 0))
        Button(buttons, text="加载配置", command=self.load_config_dialog).pack(side=LEFT, padx=(8, 0))
        Button(buttons, text="重置e0", command=lambda: self.load_config(DEFAULT_CONFIG_NAME)).pack(side=LEFT, padx=(8, 0))
        Button(buttons, text="重置无增强", command=self.reset_no_enhance).pack(side=LEFT, padx=(8, 0))
        Button(buttons, text="生成增强 Enter", command=self.generate_all).pack(side=RIGHT)

        root.bind("<Return>", lambda _event: self.generate_all())
        root.bind("<Escape>", lambda _event: root.destroy())

        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        self.ensure_default_config()
        self.load_config(DEFAULT_CONFIG_NAME)
        self.info.config(text="已加载 e0。请选择图片，或选择文件夹自动加载全部图片。")

    def create_slider(self, parent: Frame, key: str, label: str, start: int, end: int, resolution: int) -> None:
        row = Frame(parent)
        row.pack(fill="x", pady=(0, 8))
        Label(row, text=label, width=10, anchor="w").pack(anchor="w")
        slider = Scale(
            row,
            from_=start,
            to=end,
            orient=HORIZONTAL,
            resolution=resolution,
            showvalue=True,
            command=lambda _value: self.refresh_preview(),
        )
        slider.pack(fill="x")
        self.sliders[key] = slider

    def create_scrollable_panel(self, parent: Frame, width: int) -> dict[str, Frame | Canvas]:
        outer = Frame(parent, width=width)
        outer.pack_propagate(False)
        canvas = Canvas(outer, width=width, highlightthickness=0)
        y_scrollbar = Scrollbar(outer, orient="vertical", command=canvas.yview)
        content = Frame(canvas)
        content.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=content, anchor="nw", width=width - 18)
        canvas.configure(yscrollcommand=y_scrollbar.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        y_scrollbar.pack(side=RIGHT, fill="y")
        return {"outer": outer, "canvas": canvas, "content": content}

    def create_adaptive_controls(self, parent: Frame) -> None:
        Label(parent, text="自适应方案", anchor="w").pack(fill="x", pady=(0, 10))
        self.create_adaptive_brightness(parent)
        self.create_adaptive_contrast(parent)
        self.create_adaptive_sharpness(parent)

    def create_adaptive_module(self, parent: Frame, key: str, title: str) -> Frame:
        box = Frame(parent, relief="groove", borderwidth=1)
        box.pack(fill="x", pady=(0, 10))
        Label(box, text=title, anchor="w").pack(fill="x", padx=8, pady=(8, 2))
        enabled = BooleanVar(value=False)
        Checkbutton(box, text="启用", variable=enabled, command=self.refresh_preview).pack(anchor="w", padx=8)
        self.adaptive_vars[key] = {"enabled": enabled}
        return box

    def create_value_slider(
        self,
        parent: Frame,
        module: str,
        key: str,
        label: str,
        start: float,
        end: float,
        resolution: float,
        default: float,
    ) -> None:
        row = Frame(parent)
        row.pack(fill="x", padx=8, pady=(0, 6))
        Label(row, text=label, anchor="w").pack(anchor="w")
        variable = DoubleVar(value=default) if isinstance(default, float) else IntVar(value=int(default))
        slider = Scale(
            row,
            from_=start,
            to=end,
            orient=HORIZONTAL,
            resolution=resolution,
            variable=variable,
            showvalue=True,
            command=lambda _value: self.refresh_preview(),
        )
        slider.pack(fill="x")
        self.adaptive_vars[module][key] = variable

    def create_adaptive_brightness(self, parent: Frame) -> None:
        box = self.create_adaptive_module(parent, "brightness", "自适应亮度")
        defaults = DEFAULT_ADAPTIVE_CONFIG["brightness"]
        self.create_value_slider(box, "brightness", "dark_threshold", "暗阈值", 0, 255, 1, defaults["dark_threshold"])
        self.create_value_slider(box, "brightness", "dark_gain", "暗图倍率", 0.5, 2.0, 0.01, defaults["dark_gain"])
        self.create_value_slider(box, "brightness", "bright_threshold", "亮阈值", 0, 255, 1, defaults["bright_threshold"])
        self.create_value_slider(box, "brightness", "bright_gain", "亮图倍率", 0.3, 1.5, 0.01, defaults["bright_gain"])

    def create_adaptive_contrast(self, parent: Frame) -> None:
        box = self.create_adaptive_module(parent, "contrast", "自适应对比度")
        defaults = DEFAULT_ADAPTIVE_CONFIG["contrast"]
        self.create_value_slider(box, "contrast", "low_std_threshold", "低对比阈值", 0, 100, 1, defaults["low_std_threshold"])
        self.create_value_slider(box, "contrast", "gain", "增强倍率", 0.5, 2.0, 0.01, defaults["gain"])

    def create_adaptive_sharpness(self, parent: Frame) -> None:
        box = self.create_adaptive_module(parent, "sharpness", "自适应锐化")
        defaults = DEFAULT_ADAPTIVE_CONFIG["sharpness"]
        self.create_value_slider(box, "sharpness", "low_edge_threshold", "低边缘阈值", 0, 80, 1, defaults["low_edge_threshold"])
        self.create_value_slider(box, "sharpness", "gain", "锐化倍率", 0.5, 3.0, 0.01, defaults["gain"])

    def choose_files(self) -> None:
        patterns = " ".join(IMAGE_TYPES)
        selected = filedialog.askopenfilenames(
            title="选择要批量增强的图片",
            filetypes=[
                ("图片文件", patterns),
                ("所有文件", "*.*"),
            ],
        )
        if selected:
            self.set_files([Path(name) for name in selected])

    def choose_folder(self) -> None:
        selected = filedialog.askdirectory(title="选择图片文件夹，程序会自动全选其中图片")
        if not selected:
            return

        folder = Path(selected)
        files = sorted(
            path
            for path in folder.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        )
        if not files:
            messagebox.showwarning("没有图片", f"该文件夹内没有支持的图片文件：\n{folder}")
            return
        self.set_files(files)

    def set_files(self, files: list[Path]) -> None:
        self.files = files
        try:
            self.first_image = ImageOps.exif_transpose(Image.open(self.files[0])).convert("RGB")
        except Exception as exc:
            messagebox.showerror("打开失败", f"无法打开第一张图片：\n{self.files[0]}\n\n{exc}")
            return
        self.info.config(text=f"已选择 {len(self.files)} 张，当前配置：{self.loaded_config_name}。调整滑动条后可生成。")
        self.refresh_preview()

    def ensure_default_config(self) -> None:
        path = self.config_path(DEFAULT_CONFIG_NAME)
        if not path.exists():
            self.save_config_file(path, DEFAULT_CONFIG)

    def load_config_dialog(self) -> None:
        selected = filedialog.askopenfilename(
            title="选择增强配置",
            initialdir=CONFIG_DIR,
            filetypes=[("JSON配置", "*.json"), ("所有文件", "*.*")],
        )
        if selected:
            self.load_config(Path(selected).stem)

    def load_config(self, name: str) -> None:
        path = self.config_path(name)
        if not path.exists():
            messagebox.showwarning("配置不存在", f"找不到配置：{path}")
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            messagebox.showerror("配置读取失败", f"{path}\n\n{exc}")
            return

        config = DEFAULT_CONFIG | {key: data.get(key, DEFAULT_CONFIG[key]) for key in DEFAULT_CONFIG}
        self.set_config_to_sliders(config)
        self.set_adaptive_config(data.get("adaptive", {}))
        self.loaded_config_name = name
        self.info.config(text=f"已加载配置：{name}")
        self.refresh_preview()

    def reset_no_enhance(self) -> None:
        self.set_config_to_sliders(NO_ENHANCE_CONFIG)
        self.set_adaptive_config(
            {
                module: {"enabled": False}
                for module in DEFAULT_ADAPTIVE_CONFIG
            }
        )
        self.loaded_config_name = "none"
        self.info.config(text="已重置为无增强。")
        self.refresh_preview()

    def config_path(self, name: str) -> Path:
        return CONFIG_DIR / f"{name}.json"

    @staticmethod
    def save_config_file(path: Path, config: dict) -> None:
        path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    def current_config(self) -> dict:
        return {
            "brightness": self.sliders["brightness"].get() / 100.0,
            "contrast": self.sliders["contrast"].get() / 100.0,
            "saturation": self.sliders["saturation"].get() / 100.0,
            "sharpness": self.sliders["sharpness"].get() / 100.0,
            "gamma": self.sliders["gamma"].get() / 100.0,
            "autocontrast": self.sliders["autocontrast"].get() / 100.0,
            "blur": self.sliders["blur"].get() / 10.0,
            "denoise": int(self.sliders["denoise"].get()),
            "jpeg_quality": int(self.sliders["jpeg_quality"].get()),
            "adaptive": self.current_adaptive_config(),
        }

    def current_basic_config(self) -> dict:
        config = self.current_config()
        config.pop("adaptive", None)
        return config

    def current_adaptive_config(self) -> dict:
        adaptive: dict = {}
        for module, values in self.adaptive_vars.items():
            adaptive[module] = {}
            for key, variable in values.items():
                adaptive[module][key] = variable.get()
        return adaptive

    def set_adaptive_config(self, adaptive: dict) -> None:
        for module, defaults in DEFAULT_ADAPTIVE_CONFIG.items():
            loaded = adaptive.get(module, {}) if isinstance(adaptive, dict) else {}
            variables = self.adaptive_vars[module]
            variables["enabled"].set(bool(loaded.get("enabled", defaults["enabled"])))
            for key, default in defaults.items():
                if key == "enabled":
                    continue
                variables[key].set(loaded.get(key, default))

    def set_config_to_sliders(self, config: dict) -> None:
        self.sliders["brightness"].set(round(config["brightness"] * 100))
        self.sliders["contrast"].set(round(config["contrast"] * 100))
        self.sliders["saturation"].set(round(config["saturation"] * 100))
        self.sliders["sharpness"].set(round(config["sharpness"] * 100))
        self.sliders["gamma"].set(round(config["gamma"] * 100))
        self.sliders["autocontrast"].set(round(config["autocontrast"] * 100))
        self.sliders["blur"].set(round(config["blur"] * 10))
        self.sliders["denoise"].set(int(config["denoise"]))
        self.sliders["jpeg_quality"].set(int(config["jpeg_quality"]))

    def refresh_preview(self) -> None:
        if self.first_image is None:
            return

        self.root.after_idle(self.draw_preview)

    def draw_preview(self) -> None:
        if self.first_image is None:
            return

        effective_config, notes = self.effective_config_for_image(self.first_image, self.current_config())
        enhanced_image = self.apply_enhancement(self.first_image, effective_config)
        if notes:
            self.info.config(text=f"当前预览：{'；'.join(notes)}")
        self.root.update_idletasks()
        panel_w = 360
        screen_w = max(620, self.root.winfo_screenwidth() - panel_w - 160)
        screen_h = max(420, self.root.winfo_screenheight() - 170)
        label_h = 48
        gap_h = 8
        available_each_h = max(160, (screen_h - label_h - gap_h) // 2)
        img_w, img_h = enhanced_image.size
        scale = min(screen_w / img_w, available_each_h / img_h, 1.0)
        scale *= self.sliders["preview_scale"].get() / 100.0
        display_w = max(1, int(img_w * scale))
        display_h = max(1, int(img_h * scale))
        original_preview = self.first_image.resize((display_w, display_h), Image.Resampling.LANCZOS)
        enhanced_preview = enhanced_image.resize((display_w, display_h), Image.Resampling.LANCZOS)
        self.original_tk_image = ImageTk.PhotoImage(original_preview)
        self.enhanced_tk_image = ImageTk.PhotoImage(enhanced_preview)
        canvas_h = display_h * 2 + label_h + gap_h
        self.enhanced_canvas.config(width=display_w, height=display_h)
        self.original_canvas.config(width=display_w, height=display_h)
        self.enhanced_canvas.delete("all")
        self.original_canvas.delete("all")
        self.enhanced_canvas.create_image(0, 0, anchor="nw", image=self.enhanced_tk_image)
        self.original_canvas.create_image(0, 0, anchor="nw", image=self.original_tk_image)
        window_w = min(display_w + panel_w + 50, self.root.winfo_screenwidth() - 40)
        window_h = min(canvas_h + 110, self.root.winfo_screenheight() - 40)
        self.root.geometry(f"{window_w}x{window_h}")

    @classmethod
    def apply_enhancement(cls, image: Image.Image, config: dict) -> Image.Image:
        result = image.convert("RGB")
        if config["denoise"] > 0:
            for _ in range(int(config["denoise"])):
                result = result.filter(ImageFilter.MedianFilter(size=3))
        if config["autocontrast"] > 0:
            contrasted = ImageOps.autocontrast(result)
            result = Image.blend(result, contrasted, config["autocontrast"])
        if config["gamma"] != 1.0:
            result = cls.apply_gamma(result, config["gamma"])
        if config["brightness"] != 1.0:
            result = ImageEnhance.Brightness(result).enhance(config["brightness"])
        if config["contrast"] != 1.0:
            result = ImageEnhance.Contrast(result).enhance(config["contrast"])
        if config["saturation"] != 1.0:
            result = ImageEnhance.Color(result).enhance(config["saturation"])
        if config["sharpness"] != 1.0:
            result = ImageEnhance.Sharpness(result).enhance(config["sharpness"])
        if config["blur"] > 0:
            result = result.filter(ImageFilter.GaussianBlur(radius=config["blur"]))
        if config["jpeg_quality"] < 100:
            buffer = io.BytesIO()
            result.save(buffer, format="JPEG", quality=int(config["jpeg_quality"]))
            buffer.seek(0)
            result = Image.open(buffer).convert("RGB")
        return result

    @classmethod
    def effective_config_for_image(cls, image: Image.Image, config: dict) -> tuple[dict, list[str]]:
        effective = DEFAULT_CONFIG | {key: config.get(key, DEFAULT_CONFIG[key]) for key in DEFAULT_CONFIG}
        adaptive = config.get("adaptive", {})
        stats = cls.image_stats(image)
        notes: list[str] = []

        brightness_rule = adaptive.get("brightness", {}) if isinstance(adaptive, dict) else {}
        if brightness_rule.get("enabled", False):
            median = stats["median"]
            dark_threshold = float(brightness_rule.get("dark_threshold", DEFAULT_ADAPTIVE_CONFIG["brightness"]["dark_threshold"]))
            bright_threshold = float(brightness_rule.get("bright_threshold", DEFAULT_ADAPTIVE_CONFIG["brightness"]["bright_threshold"]))
            if median < dark_threshold:
                gain = float(brightness_rule.get("dark_gain", DEFAULT_ADAPTIVE_CONFIG["brightness"]["dark_gain"]))
                effective["brightness"] *= gain
                notes.append(f"亮度中位数 {median:.1f}，暗图倍率 {gain:.2f}")
            elif median > bright_threshold:
                gain = float(brightness_rule.get("bright_gain", DEFAULT_ADAPTIVE_CONFIG["brightness"]["bright_gain"]))
                effective["brightness"] *= gain
                notes.append(f"亮度中位数 {median:.1f}，亮图倍率 {gain:.2f}")

        contrast_rule = adaptive.get("contrast", {}) if isinstance(adaptive, dict) else {}
        if contrast_rule.get("enabled", False):
            stddev = stats["stddev"]
            threshold = float(contrast_rule.get("low_std_threshold", DEFAULT_ADAPTIVE_CONFIG["contrast"]["low_std_threshold"]))
            if stddev < threshold:
                gain = float(contrast_rule.get("gain", DEFAULT_ADAPTIVE_CONFIG["contrast"]["gain"]))
                effective["contrast"] *= gain
                notes.append(f"对比标准差 {stddev:.1f}，对比倍率 {gain:.2f}")

        sharpness_rule = adaptive.get("sharpness", {}) if isinstance(adaptive, dict) else {}
        if sharpness_rule.get("enabled", False):
            edge_mean = stats["edge_mean"]
            threshold = float(sharpness_rule.get("low_edge_threshold", DEFAULT_ADAPTIVE_CONFIG["sharpness"]["low_edge_threshold"]))
            if edge_mean < threshold:
                gain = float(sharpness_rule.get("gain", DEFAULT_ADAPTIVE_CONFIG["sharpness"]["gain"]))
                effective["sharpness"] *= gain
                notes.append(f"边缘强度 {edge_mean:.1f}，锐化倍率 {gain:.2f}")

        return effective, notes

    @staticmethod
    def image_stats(image: Image.Image) -> dict[str, float]:
        gray = image.convert("L")
        stat = ImageStat.Stat(gray)
        histogram = gray.histogram()
        total = sum(histogram)
        halfway = total / 2
        cumulative = 0
        median = 0
        for value, count in enumerate(histogram):
            cumulative += count
            if cumulative >= halfway:
                median = value
                break
        edge = gray.filter(ImageFilter.FIND_EDGES)
        edge_mean = ImageStat.Stat(edge).mean[0]
        return {
            "median": float(median),
            "stddev": float(stat.stddev[0]),
            "edge_mean": float(edge_mean),
        }

    @staticmethod
    def apply_gamma(image: Image.Image, gamma: float) -> Image.Image:
        gamma = max(gamma, 0.01)
        inv_gamma = 1.0 / gamma
        table = [min(255, max(0, round(((value / 255.0) ** inv_gamma) * 255))) for value in range(256)]
        return image.point(table * 3)

    def generate_all(self) -> None:
        if self.processing:
            return
        if not self.files:
            messagebox.showwarning("未选择图片", "请先选择图片或图片文件夹。")
            return

        config_name = self.ask_config_name()
        if config_name is None:
            return

        config = self.current_config()
        config_path = self.config_path(config_name)
        if config_path.exists():
            replace = messagebox.askyesno("配置已存在", f"配置 {config_name} 已存在，是否用当前参数替换？")
            if replace:
                self.save_config_file(config_path, config)
        else:
            self.save_config_file(config_path, config)

        self.loaded_config_name = config_name
        suffix = "_" + self.suffix_token(config_name)
        output_root = self.ask_output_root(self.suffix_token(config_name))
        if output_root is None:
            return
        output_images_dir = output_root / "images"
        output_labels_dir = output_root / "labels"
        output_images_dir.mkdir(parents=True, exist_ok=True)
        output_labels_dir.mkdir(parents=True, exist_ok=True)

        self.processing = True
        self.batch_state = {
            "index": 0,
            "saved": 0,
            "failed": [],
            "config": config,
            "suffix": suffix,
            "output_root": output_root,
            "output_images_dir": output_images_dir,
            "output_labels_dir": output_labels_dir,
        }
        self.info.config(text=f"开始生成 {suffix}，共 {len(self.files)} 张。输出到：{output_root}")
        self.root.after(10, self.process_next_image)

    def ask_config_name(self) -> str | None:
        value = simpledialog.askstring(
            "增强配置名称",
            "请输入配置名称，例如 e0、e1、e0-norm。输出后缀会使用 - 前面的记号：",
            initialvalue=self.loaded_config_name,
            parent=self.root,
        )
        if value is None:
            return None
        value = value.strip()
        if not value:
            messagebox.showwarning("名称为空", "配置名称不能为空。")
            return self.ask_config_name()
        invalid_chars = set('<>:"/\\|?*')
        if any(char in invalid_chars for char in value):
            messagebox.showwarning("名称不合法", '配置名称不能包含 <>:"/\\|?* 这些字符。')
            return self.ask_config_name()
        return value

    @staticmethod
    def suffix_token(config_name: str) -> str:
        return config_name.split("-", 1)[0].strip()

    def ask_output_root(self, token: str) -> Path | None:
        default_root = Path(__file__).resolve().parent / "new_data" / f"temp_{token}"
        use_default = messagebox.askyesnocancel(
            "输出目录",
            f"是否输出到默认目录？\n\n{default_root}\n\n是：使用默认目录\n否：输入其他外层目录\n取消：不生成",
            parent=self.root,
        )
        if use_default is None:
            return None
        if use_default:
            return default_root

        selected = filedialog.askdirectory(
            title="选择输出外层目录，程序会自动创建 images 和 labels",
            initialdir=default_root.parent,
            parent=self.root,
        )
        if selected:
            return Path(selected)

        value = simpledialog.askstring(
            "输出外层目录",
            "未选择文件夹。也可以手动输入输出外层目录，程序会自动在里面创建 images 和 labels：",
            initialvalue=str(default_root),
            parent=self.root,
        )
        if value is None:
            return None
        value = value.strip().strip('"')
        if not value:
            messagebox.showwarning("目录为空", "输出目录不能为空。")
            return self.ask_output_root(token)
        return Path(value)

    def process_next_image(self) -> None:
        if self.batch_state is None:
            self.processing = False
            return

        state = self.batch_state
        index = state["index"]
        if index >= len(self.files):
            self.finish_batch()
            return

        image_path = self.files[index]
        state["index"] = index + 1
        self.info.config(text=f"正在增强 {index + 1}/{len(self.files)}：{image_path.name}")

        try:
            label_path = self.find_label_path(image_path)
            if label_path is None:
                state["failed"].append(f"{image_path.name}: 未找到对应标签")
            else:
                output_image_path = state["output_images_dir"] / f"{image_path.stem}{state['suffix']}{image_path.suffix}"
                output_label_path = state["output_labels_dir"] / f"{image_path.stem}{state['suffix']}.txt"
                with Image.open(image_path) as opened:
                    image = ImageOps.exif_transpose(opened).convert("RGB")
                    effective_config, _notes = self.effective_config_for_image(image, state["config"])
                    enhanced = self.apply_enhancement(image, effective_config)
                    self.save_image(enhanced, output_image_path, effective_config)
                    enhanced.close()
                    image.close()
                shutil.copy2(label_path, output_label_path)
                state["saved"] += 1
        except Exception as exc:
            state["failed"].append(f"{image_path.name}: {exc}")

        self.root.after(1, self.process_next_image)

    def finish_batch(self) -> None:
        if self.batch_state is None:
            self.processing = False
            return

        state = self.batch_state
        self.batch_state = None
        self.processing = False

        saved = state["saved"]
        failed = state["failed"]
        output_root = state["output_root"]
        self.info.config(text=f"增强完成：成功 {saved} 张，失败 {len(failed)} 张。")
        message = f"完成：已生成 {saved} 张增强图片。\n输出目录：{output_root}"
        if failed:
            message += "\n\n以下文件未处理：\n" + "\n".join(failed[:20])
            if len(failed) > 20:
                message += f"\n... 还有 {len(failed) - 20} 个"
        messagebox.showinfo("增强完成", message)

    @staticmethod
    def find_label_path(image_path: Path) -> Path | None:
        image_dir = image_path.parent
        if image_dir.name == "images":
            candidate = image_dir.parent / "labels" / f"{image_path.stem}.txt"
            if candidate.exists():
                return candidate
        candidate = image_dir / f"{image_path.stem}.txt"
        if candidate.exists():
            return candidate
        return None

    @staticmethod
    def save_image(image: Image.Image, path: Path, config: dict) -> None:
        suffix = path.suffix.lower()
        if suffix in {".jpg", ".jpeg"}:
            image.save(path, quality=int(config["jpeg_quality"]))
        else:
            image.save(path)


def main() -> int:
    root = Tk()
    BatchEnhancer(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
