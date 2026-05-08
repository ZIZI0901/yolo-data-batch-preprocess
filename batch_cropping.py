"""
功能:
    提供批量同区域裁剪工具，并同步裁剪 YOLO 标签。

输入:
    用户选择的图片文件或图片文件夹，以及图片对应的 labels 目录中的 YOLO 标签文件。

输出:
    将裁剪后的图片和标签保存到 new_data/temp_crop/images 与 new_data/temp_crop/labels。

说明:
    支持 YOLO 分割标签和检测标签；裁剪边缘目标时会修正坐标，并丢弃面积过小的边缘残留目标。
"""

from __future__ import annotations

import sys
from pathlib import Path
from tkinter import BOTH, BOTTOM, LEFT, RIGHT, Button, Canvas, Frame, Label, Tk, filedialog, messagebox, simpledialog

from PIL import Image, ImageOps, ImageTk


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
DEFAULT_MIN_EDGE_CROP_AREA = 256.0
CLASS_MIN_EDGE_CROP_AREA = {
    12: 2000.0,
    6: 1200.0,
    10: 1500.0,
}


class BatchCropper:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title("批量同区域裁剪")

        self.files: list[Path] = []
        self.first_image: Image.Image | None = None
        self.tk_image: ImageTk.PhotoImage | None = None
        self.scale = 1.0
        self.aspect_ratio = 16.0 / 9.0
        self.aspect_ratio_text = "16:9"
        self.output_suffix = "_x"
        self.image_offset = (0, 0)
        self.drag_start: tuple[int, int] | None = None
        self.crop_rect_canvas: tuple[int, int, int, int] | None = None
        self.rect_id: int | None = None
        self.processing = False
        self.batch_state: dict | None = None

        self.info = Label(root, text="", anchor="w")
        self.info.pack(fill="x", padx=10, pady=(10, 4))

        self.canvas = Canvas(root, bg="#222222", cursor="crosshair")
        self.canvas.pack(fill=BOTH, expand=True, padx=10, pady=4)
        self.canvas.bind("<ButtonPress-1>", self.start_drag)
        self.canvas.bind("<B1-Motion>", self.update_drag)
        self.canvas.bind("<ButtonRelease-1>", self.end_drag)

        buttons = Frame(root)
        buttons.pack(fill="x", side=BOTTOM, padx=10, pady=(4, 10))
        Button(buttons, text="选择图片", command=self.choose_files).pack(side=LEFT)
        Button(buttons, text="选择文件夹(全选)", command=self.choose_folder).pack(side=LEFT, padx=(8, 0))
        Button(buttons, text="修改比例", command=self.change_aspect_ratio).pack(side=LEFT, padx=(8, 0))
        Button(buttons, text="开始裁剪 Enter", command=self.crop_all).pack(side=RIGHT)
        Button(buttons, text="重新框选 R", command=self.reset_selection).pack(side=RIGHT, padx=(0, 8))

        root.bind("<Return>", lambda _event: self.crop_all())
        root.bind("<Escape>", lambda _event: root.destroy())
        root.bind("r", lambda _event: self.reset_selection())
        root.bind("R", lambda _event: self.reset_selection())

        self.info.config(text="请点击“选择图片”手动多选，或点击“选择文件夹(全选)”自动加载文件夹内全部图片。")

    def choose_files(self) -> None:
        patterns = " ".join(IMAGE_TYPES)
        selected = filedialog.askopenfilenames(
            title="选择要批量裁剪的图片",
            filetypes=[
                ("图片文件", patterns),
                ("所有文件", "*.*"),
            ],
        )
        if not selected:
            return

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
        if not self.change_aspect_ratio():
            if not self.first_image:
                self.root.destroy()
            return
        self.load_first_image()

    def change_aspect_ratio(self) -> bool:
        while True:
            value = simpledialog.askstring(
                "裁剪框比例",
                "请输入裁剪框宽高比例，例如 1:1、16:9、4/3 或 1.5：",
                initialvalue=self.aspect_ratio_text,
                parent=self.root,
            )
            if value is None:
                return False

            parsed = self.parse_aspect_ratio(value)
            if parsed is None:
                messagebox.showwarning("比例格式不正确", "请输入类似 1:1、16:9、4/3 或 1.5 的宽高比例。")
                continue

            self.aspect_ratio = parsed
            self.aspect_ratio_text = value.strip()
            self.reset_selection()
            if self.files:
                self.info.config(text=f"当前裁剪比例：{self.aspect_ratio_text}。请在第一张图上拖出裁剪区域。")
            return True

    @staticmethod
    def parse_aspect_ratio(value: str) -> float | None:
        text = value.strip().replace("：", ":")
        if not text:
            return None
        try:
            if ":" in text:
                left, right = text.split(":", 1)
                width = float(left.strip())
                height = float(right.strip())
                ratio = width / height
            elif "/" in text:
                left, right = text.split("/", 1)
                width = float(left.strip())
                height = float(right.strip())
                ratio = width / height
            else:
                ratio = float(text)
        except ValueError:
            return None
        if ratio <= 0:
            return None
        return ratio

    def load_first_image(self) -> None:
        try:
            self.first_image = ImageOps.exif_transpose(Image.open(self.files[0]))
        except Exception as exc:
            messagebox.showerror("打开失败", f"无法打开第一张图片：\n{self.files[0]}\n\n{exc}")
            self.root.destroy()
            return

        self.root.update_idletasks()
        screen_w = max(600, self.root.winfo_screenwidth() - 160)
        screen_h = max(420, self.root.winfo_screenheight() - 220)
        img_w, img_h = self.first_image.size
        self.scale = min(screen_w / img_w, screen_h / img_h, 1.0)
        display_w = max(1, int(img_w * self.scale))
        display_h = max(1, int(img_h * self.scale))

        preview = self.first_image.resize((display_w, display_h), Image.Resampling.LANCZOS)
        self.tk_image = ImageTk.PhotoImage(preview)

        self.canvas.config(width=display_w, height=display_h)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.tk_image)
        self.image_offset = (0, 0)
        self.rect_id = None
        self.crop_rect_canvas = None
        self.root.geometry(f"{min(display_w + 40, screen_w + 40)}x{min(display_h + 110, screen_h + 120)}")
        self.info.config(
            text=f"已选择 {len(self.files)} 张，裁剪比例 {self.aspect_ratio_text}。请在第一张图上拖出裁剪区域，松开后按 Enter 开始。"
        )

    def start_drag(self, event) -> None:
        self.drag_start = self.clamp_to_image(event.x, event.y)
        self.crop_rect_canvas = None
        if self.rect_id is not None:
            self.canvas.delete(self.rect_id)
        x, y = self.drag_start
        self.rect_id = self.canvas.create_rectangle(x, y, x, y, outline="#00ff66", width=2)

    def update_drag(self, event) -> None:
        if self.drag_start is None or self.rect_id is None:
            return
        x1, y1, x2, y2 = self.ratio_rect_from_event(event.x, event.y)
        self.canvas.coords(self.rect_id, x1, y1, x2, y2)

    def end_drag(self, event) -> None:
        if self.drag_start is None:
            return
        x1, y1, x2, y2 = self.ratio_rect_from_event(event.x, event.y)
        left, right = sorted((x1, x2))
        top, bottom = sorted((y1, y2))
        if right - left < 2 or bottom - top < 2:
            self.reset_selection()
            return
        self.crop_rect_canvas = (left, top, right, bottom)
        if self.rect_id is not None:
            self.canvas.coords(self.rect_id, left, top, right, bottom)
        self.info.config(text="裁剪区域已选定。按 Enter 或点击“开始裁剪 Enter”。按 R 可重新框选。")

    def reset_selection(self) -> None:
        self.drag_start = None
        self.crop_rect_canvas = None
        if self.rect_id is not None:
            self.canvas.delete(self.rect_id)
            self.rect_id = None
        if self.files:
            self.info.config(text=f"当前裁剪比例：{self.aspect_ratio_text}。请重新在第一张图上拖出裁剪区域。")

    def clamp_to_image(self, x: int, y: int) -> tuple[int, int]:
        if self.tk_image is None:
            return (x, y)
        return (
            min(max(0, x), self.tk_image.width()),
            min(max(0, y), self.tk_image.height()),
        )

    def ratio_rect_from_event(self, x: int, y: int) -> tuple[int, int, int, int]:
        if self.drag_start is None:
            return (0, 0, 0, 0)

        start_x, start_y = self.drag_start
        end_x, end_y = self.clamp_to_image(x, y)
        raw_w = end_x - start_x
        raw_h = end_y - start_y
        sign_x = 1 if raw_w >= 0 else -1
        sign_y = 1 if raw_h >= 0 else -1
        abs_w = abs(raw_w)
        abs_h = abs(raw_h)

        if abs_w == 0 and abs_h == 0:
            return (start_x, start_y, start_x, start_y)
        if abs_h == 0:
            height = abs_w / self.aspect_ratio
            width = abs_w
        elif abs_w == 0:
            width = abs_h * self.aspect_ratio
            height = abs_h
        elif abs_w / abs_h > self.aspect_ratio:
            height = abs_h
            width = height * self.aspect_ratio
        else:
            width = abs_w
            height = width / self.aspect_ratio

        max_w = self.tk_image.width() - start_x if sign_x > 0 else start_x
        max_h = self.tk_image.height() - start_y if sign_y > 0 else start_y
        if width > max_w:
            width = max_w
            height = width / self.aspect_ratio
        if height > max_h:
            height = max_h
            width = height * self.aspect_ratio

        return (
            start_x,
            start_y,
            int(round(start_x + sign_x * width)),
            int(round(start_y + sign_y * height)),
        )

    def canvas_rect_to_image_rect(self) -> tuple[int, int, int, int] | None:
        if self.crop_rect_canvas is None:
            return None
        left, top, right, bottom = self.crop_rect_canvas
        box = (
            int(round(left / self.scale)),
            int(round(top / self.scale)),
            int(round(right / self.scale)),
            int(round(bottom / self.scale)),
        )
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        return box

    def crop_all(self) -> None:
        if self.processing:
            return

        box = self.canvas_rect_to_image_rect()
        if box is None:
            messagebox.showwarning("未选择区域", "请先在第一张图片上拖出裁剪区域。")
            return

        suffix = self.ask_output_suffix()
        if suffix is None:
            return

        output_root = Path(__file__).resolve().parent / "new_data" / "temp_crop"
        output_images_dir = output_root / "images"
        output_labels_dir = output_root / "labels"
        output_images_dir.mkdir(parents=True, exist_ok=True)
        output_labels_dir.mkdir(parents=True, exist_ok=True)

        self.processing = True
        self.batch_state = {
            "box": box,
            "suffix": suffix,
            "output_images_dir": output_images_dir,
            "output_labels_dir": output_labels_dir,
            "index": 0,
            "saved": 0,
            "failed": [],
        }
        self.info.config(text=f"开始裁剪，共 {len(self.files)} 张。处理过程中窗口会保持响应。")
        self.root.after(10, self.process_next_image)

    def process_next_image(self) -> None:
        if self.batch_state is None:
            self.processing = False
            return

        state = self.batch_state
        index = state["index"]
        if index >= len(self.files):
            self.finish_batch()
            return

        file_path = self.files[index]
        state["index"] = index + 1
        self.info.config(text=f"正在裁剪 {index + 1}/{len(self.files)}：{file_path.name}")

        try:
            with Image.open(file_path) as opened:
                image = ImageOps.exif_transpose(opened)
                crop_box = self.fit_box_to_image(state["box"], image.size)
                if crop_box is None:
                    state["failed"].append(f"{file_path.name}: 图片尺寸小于裁剪区域")
                else:
                    label_path = self.find_label_path(file_path)
                    if label_path is None:
                        state["failed"].append(f"{file_path.name}: 未找到对应标签")
                    else:
                        label_text = self.crop_label_file(label_path, image.size, crop_box)
                        cropped = image.crop(crop_box)
                        output_image_path = state["output_images_dir"] / f"{file_path.stem}{state['suffix']}{file_path.suffix}"
                        output_label_path = state["output_labels_dir"] / f"{file_path.stem}{state['suffix']}.txt"
                        self.save_image(cropped, output_image_path)
                        output_label_path.write_text(label_text, encoding="utf-8")
                        cropped.close()
                        state["saved"] += 1
                image.close()
        except Exception as exc:
            state["failed"].append(f"{file_path.name}: {exc}")

        self.root.after(1, self.process_next_image)

    def finish_batch(self) -> None:
        if self.batch_state is None:
            self.processing = False
            return

        state = self.batch_state
        saved = state["saved"]
        failed = state["failed"]
        output_images_dir = state["output_images_dir"]
        output_labels_dir = state["output_labels_dir"]
        self.batch_state = None
        self.processing = False

        self.info.config(text=f"裁剪完成：成功 {saved} 张，失败 {len(failed)} 张。")
        message = f"完成：已裁剪 {saved} 张。\n图片目录：{output_images_dir}\n标签目录：{output_labels_dir}"
        if failed:
            message += "\n\n以下文件未处理：\n" + "\n".join(failed[:20])
            if len(failed) > 20:
                message += f"\n... 还有 {len(failed) - 20} 个"
        messagebox.showinfo("裁剪完成", message)

    def ask_output_suffix(self) -> str | None:
        value = simpledialog.askstring(
            "输出后缀",
            "请输入裁剪后文件名后缀：",
            initialvalue=self.output_suffix,
            parent=self.root,
        )
        if value is None:
            return None
        value = value.strip()
        if not value:
            messagebox.showwarning("后缀为空", "后缀不能为空。")
            return self.ask_output_suffix()
        invalid_chars = set('<>:"/\\|?*')
        if any(char in invalid_chars for char in value):
            messagebox.showwarning("后缀不合法", '后缀不能包含 <>:"/\\|?* 这些字符。')
            return self.ask_output_suffix()
        self.output_suffix = value
        return value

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

    def crop_label_file(
        self,
        label_path: Path,
        image_size: tuple[int, int],
        crop_box: tuple[int, int, int, int],
    ) -> str:
        lines: list[str] = []
        for raw_line in label_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            cropped = self.crop_label_line(line, image_size, crop_box)
            if cropped is not None:
                lines.append(cropped)
        return "\n".join(lines) + ("\n" if lines else "")

    @classmethod
    def crop_label_line(
        cls,
        line: str,
        image_size: tuple[int, int],
        crop_box: tuple[int, int, int, int],
    ) -> str | None:
        parts = line.split()
        if len(parts) == 5:
            return cls.crop_detection_line(line, image_size, crop_box)
        return cls.crop_segmentation_line(line, image_size, crop_box)

    @classmethod
    def crop_detection_line(
        cls,
        line: str,
        image_size: tuple[int, int],
        crop_box: tuple[int, int, int, int],
    ) -> str | None:
        parts = line.split()
        if len(parts) != 5:
            return None

        class_id = parts[0]
        try:
            x_center, y_center, width, height = [float(value) for value in parts[1:]]
        except ValueError:
            return None

        if width <= 0 or height <= 0:
            return None

        image_w, image_h = image_size
        box_w = width * image_w
        box_h = height * image_h
        abs_x_center = x_center * image_w
        abs_y_center = y_center * image_h
        obj_left = abs_x_center - box_w / 2.0
        obj_top = abs_y_center - box_h / 2.0
        obj_right = abs_x_center + box_w / 2.0
        obj_bottom = abs_y_center + box_h / 2.0

        left, top, right, bottom = crop_box
        clipped_left = max(obj_left, left)
        clipped_top = max(obj_top, top)
        clipped_right = min(obj_right, right)
        clipped_bottom = min(obj_bottom, bottom)
        if clipped_right <= clipped_left or clipped_bottom <= clipped_top:
            return None

        was_clipped_by_edge = (
            clipped_left != obj_left
            or clipped_top != obj_top
            or clipped_right != obj_right
            or clipped_bottom != obj_bottom
        )
        clipped_area = (clipped_right - clipped_left) * (clipped_bottom - clipped_top)
        if was_clipped_by_edge and clipped_area < cls.edge_area_threshold(class_id):
            return None

        crop_w = right - left
        crop_h = bottom - top
        new_x_center = ((clipped_left + clipped_right) / 2.0 - left) / crop_w
        new_y_center = ((clipped_top + clipped_bottom) / 2.0 - top) / crop_h
        new_width = (clipped_right - clipped_left) / crop_w
        new_height = (clipped_bottom - clipped_top) / crop_h

        values = (
            min(max(new_x_center, 0.0), 1.0),
            min(max(new_y_center, 0.0), 1.0),
            min(max(new_width, 0.0), 1.0),
            min(max(new_height, 0.0), 1.0),
        )
        return f"{class_id} " + " ".join(f"{value:.6f}" for value in values)

    @classmethod
    def crop_segmentation_line(
        cls,
        line: str,
        image_size: tuple[int, int],
        crop_box: tuple[int, int, int, int],
    ) -> str | None:
        parts = line.split()
        if len(parts) < 7 or len(parts[1:]) % 2 != 0:
            return None

        class_id = parts[0]
        try:
            values = [float(value) for value in parts[1:]]
        except ValueError:
            return None

        image_w, image_h = image_size
        polygon = [
            (values[index] * image_w, values[index + 1] * image_h)
            for index in range(0, len(values), 2)
        ]
        if cls.polygon_fully_inside_box(polygon, crop_box):
            clipped = polygon
            was_clipped_by_edge = False
        else:
            clipped = cls.clip_polygon_to_box(polygon, crop_box)
            was_clipped_by_edge = True
        clipped = cls.clean_polygon(clipped)
        if len(clipped) < 3:
            return None
        if was_clipped_by_edge and cls.should_drop_small_edge_polygon(clipped, cls.edge_area_threshold(class_id)):
            return None

        left, top, right, bottom = crop_box
        crop_w = right - left
        crop_h = bottom - top
        coords: list[str] = []
        for x, y in clipped:
            nx = min(max((x - left) / crop_w, 0.0), 1.0)
            ny = min(max((y - top) / crop_h, 0.0), 1.0)
            coords.append(f"{nx:.6f}")
            coords.append(f"{ny:.6f}")
        return f"{class_id} {' '.join(coords)}"

    @staticmethod
    def polygon_fully_inside_box(
        polygon: list[tuple[float, float]],
        box: tuple[int, int, int, int],
    ) -> bool:
        left, top, right, bottom = box
        return all(left <= x <= right and top <= y <= bottom for x, y in polygon)

    @staticmethod
    def edge_area_threshold(class_id: str) -> float:
        try:
            numeric_class_id = int(float(class_id))
        except ValueError:
            return DEFAULT_MIN_EDGE_CROP_AREA
        return CLASS_MIN_EDGE_CROP_AREA.get(numeric_class_id, DEFAULT_MIN_EDGE_CROP_AREA)

    @classmethod
    def should_drop_small_edge_polygon(cls, polygon: list[tuple[float, float]], min_area: float) -> bool:
        min_x, min_y, max_x, max_y = cls.polygon_bounds(polygon)
        if (max_x - min_x) * (max_y - min_y) < min_area:
            return True
        return cls.polygon_area(polygon) < min_area

    @staticmethod
    def polygon_bounds(polygon: list[tuple[float, float]]) -> tuple[float, float, float, float]:
        xs = [point[0] for point in polygon]
        ys = [point[1] for point in polygon]
        return min(xs), min(ys), max(xs), max(ys)

    @staticmethod
    def polygon_area(polygon: list[tuple[float, float]]) -> float:
        area = 0.0
        for index, (x1, y1) in enumerate(polygon):
            x2, y2 = polygon[(index + 1) % len(polygon)]
            area += x1 * y2 - x2 * y1
        return abs(area) / 2.0

    @classmethod
    def clip_polygon_to_box(
        cls,
        polygon: list[tuple[float, float]],
        box: tuple[int, int, int, int],
    ) -> list[tuple[float, float]]:
        left, top, right, bottom = box
        clipped = polygon
        clipped = cls.clip_polygon_edge(clipped, lambda point: point[0] >= left, lambda a, b: cls.intersect_x(a, b, left))
        clipped = cls.clip_polygon_edge(clipped, lambda point: point[0] <= right, lambda a, b: cls.intersect_x(a, b, right))
        clipped = cls.clip_polygon_edge(clipped, lambda point: point[1] >= top, lambda a, b: cls.intersect_y(a, b, top))
        clipped = cls.clip_polygon_edge(clipped, lambda point: point[1] <= bottom, lambda a, b: cls.intersect_y(a, b, bottom))
        return clipped

    @staticmethod
    def clip_polygon_edge(polygon, inside, intersection):
        if not polygon:
            return []
        output = []
        previous = polygon[-1]
        previous_inside = inside(previous)
        for current in polygon:
            current_inside = inside(current)
            if current_inside:
                if not previous_inside:
                    output.append(intersection(previous, current))
                output.append(current)
            elif previous_inside:
                output.append(intersection(previous, current))
            previous = current
            previous_inside = current_inside
        return output

    @staticmethod
    def intersect_x(a: tuple[float, float], b: tuple[float, float], x: float) -> tuple[float, float]:
        ax, ay = a
        bx, by = b
        if bx == ax:
            return (x, ay)
        ratio = (x - ax) / (bx - ax)
        return (x, ay + ratio * (by - ay))

    @staticmethod
    def intersect_y(a: tuple[float, float], b: tuple[float, float], y: float) -> tuple[float, float]:
        ax, ay = a
        bx, by = b
        if by == ay:
            return (ax, y)
        ratio = (y - ay) / (by - ay)
        return (ax + ratio * (bx - ax), y)

    @staticmethod
    def clean_polygon(polygon: list[tuple[float, float]]) -> list[tuple[float, float]]:
        cleaned: list[tuple[float, float]] = []
        for point in polygon:
            if not cleaned or abs(cleaned[-1][0] - point[0]) > 1e-6 or abs(cleaned[-1][1] - point[1]) > 1e-6:
                cleaned.append(point)
        if len(cleaned) > 1 and abs(cleaned[0][0] - cleaned[-1][0]) <= 1e-6 and abs(cleaned[0][1] - cleaned[-1][1]) <= 1e-6:
            cleaned.pop()
        return cleaned

    @staticmethod
    def fit_box_to_image(box: tuple[int, int, int, int], size: tuple[int, int]) -> tuple[int, int, int, int] | None:
        left, top, right, bottom = box
        width, height = size
        fitted = (min(left, width), min(top, height), min(right, width), min(bottom, height))
        if fitted[2] <= fitted[0] or fitted[3] <= fitted[1]:
            return None
        return fitted

    @staticmethod
    def save_image(image: Image.Image, path: Path) -> None:
        suffix = path.suffix.lower()
        if suffix in {".jpg", ".jpeg"} and image.mode in {"RGBA", "LA", "P"}:
            image = image.convert("RGB")
        image.save(path)

def main() -> int:
    root = Tk()
    BatchCropper(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
