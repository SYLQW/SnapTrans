@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo 正在初始化虚拟环境...
    python -m venv .venv
    .venv\Scripts\pip.exe install -r requirements.txt
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0launch.pyw"
