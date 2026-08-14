# Sample Dataset

这是一个最小 YOLO 示例数据集：

```text
sample_folder/
  images/test.png
  labels/test.txt
```

运行裁剪、增强或检查工具时，可以选择 `sample_folder/images` 或把 `sample_folder` 作为数据集根目录。

示例图由 `generate_sample.py` 生成，不使用实际采集数据。需要重新生成时运行：

```powershell
python .\sample_folder\generate_sample.py
```
