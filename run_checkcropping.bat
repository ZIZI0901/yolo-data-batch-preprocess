@echo off
echo 开始执行批处理流程...

REM 1. 运行 batch_crop.bat（必须用 call，否则执行后不会回来）
call batch_crop.bat
if errorlevel 1 (
    echo batch_crop.bat 执行出错，流程终止。
    pause
    exit /b
)

REM 2. 运行 labels_checking.py
echo 正在运行 labels_checking.py...
python labels_checking.py
if errorlevel 1 (
    echo labels_checking.py 执行出错，流程终止。
    pause
    exit /b
)

REM 3. 运行 labelme_enter.bat
call labelme_enter.bat
if errorlevel 1 (
    echo labelme_enter.bat 执行出错，流程终止。
    pause
    exit /b
)

echo 全部任务完成！
pause