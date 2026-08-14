"""Generate the synthetic image used by the sample YOLO dataset."""

from pathlib import Path

from PIL import Image, ImageDraw


def main() -> None:
    width, height = 720, 480
    image = Image.new("RGB", (width, height), "#181818")
    draw = ImageDraw.Draw(image)

    draw.line((120, 360, 520, 180), fill="#888888", width=20)
    draw.ellipse((486, 146, 554, 214), fill="#eeeeee")
    draw.ellipse((508, 168, 532, 192), fill="#ffffff")

    output = Path(__file__).resolve().parent / "images" / "test.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    print(f"Generated {output}")


if __name__ == "__main__":
    main()
