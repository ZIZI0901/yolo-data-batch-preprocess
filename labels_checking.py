"""
功能:
    检查 YOLO 标签并生成便于人工核查的 LabelMe JSON 文件。

输入:
    数据集图片、YOLO 标签文件，以及可选的类别名称配置。

输出:
    将图片和对应 JSON 复制/生成到检查目录，供 LabelMe 或人工检查使用。

说明:
    支持解析检测或分割标签，并兼容常见的 data.yaml/data.txt 类别配置写法。
"""

from __future__ import annotations

import argparse
import ast
import base64
import json
import shutil
from pathlib import Path
from tkinter import Tk, filedialog

from PIL import Image


IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
}


def iter_image_files(images_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in images_dir.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def resolve_data_file(data_file: Path) -> Path:
    if data_file.is_file():
        return data_file

    candidates = [
        Path.cwd() / data_file,
        Path(__file__).resolve().parent / data_file,
    ]
    if data_file.name == "data.txt":
        candidates.extend(
            [
                Path.cwd() / "note_data.txt",
                Path(__file__).resolve().parent / "note_data.txt",
            ]
        )

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return data_file


def parse_inline_names(value: str) -> dict[int, str]:
    try:
        parsed = ast.literal_eval(value)
    except (SyntaxError, ValueError):
        return {}

    if isinstance(parsed, dict):
        names: dict[int, str] = {}
        for key, name in parsed.items():
            try:
                class_id = int(key)
            except (TypeError, ValueError):
                continue
            names[class_id] = str(name)
        return names

    if isinstance(parsed, (list, tuple)):
        return {index: str(name) for index, name in enumerate(parsed)}

    return {}


def load_class_names(data_file: Path) -> dict[int, str]:
    """Load YOLO class id -> name mapping. Missing config is allowed."""
    data_file = resolve_data_file(data_file)
    if not data_file.is_file():
        return {}

    names: dict[int, str] = {}
    in_names = False
    base_indent: int | None = None

    for raw_line in data_file.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("names:"):
            in_names = True
            base_indent = len(raw_line) - len(raw_line.lstrip())
            inline_value = stripped.split(":", 1)[1].strip()
            if inline_value:
                names.update(parse_inline_names(inline_value))
                in_names = False
            continue

        if not in_names:
            continue

        indent = len(raw_line) - len(raw_line.lstrip())
        if base_indent is not None and indent <= base_indent and not raw_line.lstrip().startswith("-"):
            in_names = False
            continue

        line = stripped
        if line.startswith("-"):
            names[len(names)] = line[1:].strip().strip("'\"")
            continue

        if ":" not in line:
            continue

        left, right = line.split(":", 1)
        try:
            class_id = int(left.strip().strip("'\""))
        except ValueError:
            continue
        names[class_id] = right.strip().strip("'\"")

    return names


def clamp(value: float, minimum: float, maximum: float) -> float:
    return min(max(value, minimum), maximum)


def label_line_to_shape(
    line: str,
    class_names: dict[int, str],
    image_width: int,
    image_height: int,
) -> dict | None:
    parts = line.split()
    if len(parts) < 5:
        return None

    try:
        class_id = int(float(parts[0]))
        values = [float(value) for value in parts[1:]]
    except ValueError:
        return None

    # YOLO detection: class cx cy w h, optionally followed by confidence.
    if len(values) in {4, 5}:
        cx, cy, width, height = values[:4]
        x1 = clamp((cx - width / 2) * image_width, 0.0, float(image_width))
        y1 = clamp((cy - height / 2) * image_height, 0.0, float(image_height))
        x2 = clamp((cx + width / 2) * image_width, 0.0, float(image_width))
        y2 = clamp((cy + height / 2) * image_height, 0.0, float(image_height))
        points = [[x1, y1], [x2, y2]]
        shape_type = "rectangle"
    else:
        # YOLO segmentation: class x1 y1 x2 y2 x3 y3 ...
        if len(values) < 6 or len(values) % 2 != 0:
            return None
        points = []
        for index in range(0, len(values), 2):
            x = clamp(values[index], 0.0, 1.0) * image_width
            y = clamp(values[index + 1], 0.0, 1.0) * image_height
            points.append([x, y])
        if len(points) < 3:
            return None
        shape_type = "polygon"

    return {
        "label": class_names.get(class_id, str(class_id)),
        "points": points,
        "group_id": None,
        "description": "",
        "shape_type": shape_type,
        "flags": {},
        "mask": None,
    }


def load_shapes(label_path: Path, class_names: dict[int, str], image_width: int, image_height: int) -> list[dict]:
    if not label_path.is_file():
        return []

    shapes = []
    for raw_line in label_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        shape = label_line_to_shape(line, class_names, image_width, image_height)
        if shape is not None:
            shapes.append(shape)
    return shapes


def image_to_base64(image_path: Path) -> str:
    return base64.b64encode(image_path.read_bytes()).decode("utf-8")


def make_labelme_json(
    image_path: Path,
    label_path: Path,
    class_names: dict[int, str],
    include_image_data: bool,
) -> dict:
    with Image.open(image_path) as image:
        image_width, image_height = image.size

    return {
        "version": "5.5.0",
        "flags": {},
        "shapes": load_shapes(label_path, class_names, image_width, image_height),
        "imagePath": image_path.name,
        "imageData": image_to_base64(image_path) if include_image_data else None,
        "imageHeight": image_height,
        "imageWidth": image_width,
    }


def convert_dataset(
    dataset_root: Path,
    data_file: Path,
    check_root: Path,
    include_image_data: bool = False,
) -> tuple[int, list[str]]:
    images_dir = dataset_root / "images"
    labels_dir = dataset_root / "labels"
    if not images_dir.is_dir():
        raise FileNotFoundError(f"Cannot find image directory: {images_dir}")

    class_names = load_class_names(data_file)
    output_dir = check_root / dataset_root.name
    output_dir.mkdir(parents=True, exist_ok=True)

    converted = 0
    missing_labels: list[str] = []
    for image_path in iter_image_files(images_dir):
        label_path = labels_dir / f"{image_path.stem}.txt"
        if not label_path.is_file():
            missing_labels.append(image_path.name)

        output_image_path = output_dir / image_path.name
        output_json_path = output_dir / f"{image_path.stem}.json"

        shutil.copy2(image_path, output_image_path)
        labelme_data = make_labelme_json(output_image_path, label_path, class_names, include_image_data)
        output_json_path.write_text(
            json.dumps(labelme_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        converted += 1

    return converted, missing_labels


def choose_dataset_folder() -> Path | None:
    root = Tk()
    root.withdraw()
    selected = filedialog.askdirectory(title="选择包含 images 的数据集文件夹，labels 可缺省")
    root.destroy()
    if not selected:
        return None
    return Path(selected)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="把 YOLO detection/segmentation labels 转成 LabelMe JSON，并复制图片到 check/原文件夹名称。"
    )
    parser.add_argument("dataset", nargs="?", help="包含 images 的数据集根目录；labels 目录可缺省；不传则弹窗选择")
    parser.add_argument("--data", default="data.txt", help="类别配置文件，默认 data.txt；不存在时自动尝试 note_data.txt")
    parser.add_argument("--check", default="check", help="输出根目录，默认 check")
    parser.add_argument(
        "--include-image-data",
        action="store_true",
        help="把图片内容写入 JSON 的 imageData；默认不写，LabelMe 会从同目录图片读取",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    dataset_root = Path(args.dataset) if args.dataset else choose_dataset_folder()
    if dataset_root is None:
        print("已取消。")
        return 1

    converted, missing = convert_dataset(
        dataset_root=dataset_root,
        data_file=Path(args.data),
        check_root=Path(args.check),
        include_image_data=args.include_image_data,
    )

    output_dir = Path(args.check) / dataset_root.name
    print(f"已生成 LabelMe JSON：{converted}")
    print(f"输出目录：{output_dir}")
    if missing:
        print(f"缺失标签或无 labels 目录：{len(missing)}")
        for name in missing[:30]:
            print(f"  {name}")
        if len(missing) > 30:
            print(f"  ... 还有 {len(missing) - 30} 个")
    else:
        print("缺失标签：0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
