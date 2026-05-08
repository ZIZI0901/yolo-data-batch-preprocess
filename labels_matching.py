"""
功能:
    按图片文件名从旧数据集中查找并复制对应标签到新数据集。

输入:
    新数据目录中的 images 子目录，以及旧数据目录中的 labels 子目录。

输出:
    在新数据目录的 labels 子目录中生成与图片同名的标签文件。

说明:
    用于图片已筛选或增强后，快速补齐与原始图片同名的 YOLO 标签。
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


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


def copy_matching_labels(new_root: Path, old_root: Path, overwrite: bool = True) -> tuple[int, list[str]]:
    new_images_dir = new_root / "images"
    new_labels_dir = new_root / "labels"
    old_labels_dir = old_root / "labels"

    if not new_images_dir.is_dir():
        raise FileNotFoundError(f"找不到新数据图片目录：{new_images_dir}")
    if not old_labels_dir.is_dir():
        raise FileNotFoundError(f"找不到旧数据标签目录：{old_labels_dir}")

    new_labels_dir.mkdir(parents=True, exist_ok=True)

    copied = 0
    missing: list[str] = []
    for image_path in iter_image_files(new_images_dir):
        source_label = old_labels_dir / f"{image_path.stem}.txt"
        target_label = new_labels_dir / f"{image_path.stem}.txt"

        if not source_label.exists():
            missing.append(image_path.name)
            continue
        if target_label.exists() and not overwrite:
            continue

        shutil.copy2(source_label, target_label)
        copied += 1

    return copied, missing


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="根据 new_data/images 中的图片 ID，从 old_data/labels 复制同名标签到 new_data/labels。"
    )
    parser.add_argument("--new", default="new_data/pending_data", help="新数据根目录，默认 new_data/pending_data")
    parser.add_argument("--old", default="old_data_det", help="旧数据根目录，默认 old_data_det")
    parser.add_argument("--no-overwrite", action="store_true", help="如果目标标签已存在，则不要覆盖")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    new_root = Path(args.new)
    old_root = Path(args.old)

    copied, missing = copy_matching_labels(new_root, old_root, overwrite=not args.no_overwrite)

    print(f"已复制标签：{copied}")
    if missing:
        print(f"缺失标签：{len(missing)}")
        for name in missing[:30]:
            print(f"  {name}")
        if len(missing) > 30:
            print(f"  ... 还有 {len(missing) - 30} 个")
    else:
        print("缺失标签：0")

    print(f"输出目录：{new_root / 'labels'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
