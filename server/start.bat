@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo 正在启动小狗撒尿联机服务器...
python server\app.py --host 0.0.0.0 --port 8765
pause
