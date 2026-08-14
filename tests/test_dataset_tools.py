from pathlib import Path

from batch_cropping import BatchCropper
from labels_checking import label_line_to_shape
from labels_matching import copy_matching_labels


def test_crop_detection_label_and_renormalize():
    result = BatchCropper.crop_detection_line(
        "0 0.5 0.5 0.4 0.4",
        image_size=(100, 100),
        crop_box=(25, 25, 75, 75),
    )

    assert result == "0 0.500000 0.500000 0.800000 0.800000"


def test_crop_detection_label_clips_at_crop_edge():
    result = BatchCropper.crop_detection_line(
        "2 0.2 0.5 0.4 0.4",
        image_size=(100, 100),
        crop_box=(25, 25, 75, 75),
    )

    assert result == "2 0.150000 0.500000 0.300000 0.800000"


def test_detection_label_can_be_converted_to_labelme_shape():
    shape = label_line_to_shape(
        "1 0.5 0.5 0.4 0.2",
        class_names={1: "target"},
        image_width=200,
        image_height=100,
    )

    assert shape["label"] == "target"
    assert shape["shape_type"] == "rectangle"
    assert shape["points"] == [[60.0, 40.0], [140.0, 60.0]]


def test_copy_matching_labels_reports_missing_files(tmp_path: Path):
    new_root = tmp_path / "new"
    old_root = tmp_path / "old"
    (new_root / "images").mkdir(parents=True)
    (old_root / "labels").mkdir(parents=True)
    (new_root / "images" / "matched.jpg").touch()
    (new_root / "images" / "missing.png").touch()
    (old_root / "labels" / "matched.txt").write_text("0 0.5 0.5 1 1", encoding="utf-8")

    copied, missing = copy_matching_labels(new_root, old_root)

    assert copied == 1
    assert missing == ["missing.png"]
    assert (new_root / "labels" / "matched.txt").read_text(encoding="utf-8") == "0 0.5 0.5 1 1"
