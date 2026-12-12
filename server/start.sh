#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
echo "正在启动小狗撒尿联机服务器..."
exec python3 server/app.py --host 0.0.0.0 --port 8765
