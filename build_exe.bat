@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在安装 PyInstaller 并打包单文件 SnapTrans.exe ...
.venv\Scripts\pip.exe install pyinstaller
.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name SnapTrans launch.pyw
echo.
echo 打包完成！可执行文件位于 dist\SnapTrans.exe
pause
