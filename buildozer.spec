# -------------------------------------------------------------------------
# 小狗撒尿 DogTracks —— Buildozer 配置（Android / APK）
#
#   1. 安装 buildozer（建议在 Linux 或 WSL2 中构建）
#   2. buildozer -v android debug
#   3. APK 输出在 bin/ 目录
#
# 说明：python-for-android 对 Python 版本有要求，建议使用 buildozer 默认
# 的 python3（p4a 会自行下载对应解释器）。详细步骤见 docs/打包APK.md。
# -------------------------------------------------------------------------

[app]

title = 小狗撒尿
package.name = dogtracks
package.domain = org.dogtracks

source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,otf,ttf,json,txt,md
source.exclude_dirs = tests, tools, shots, docs, data, server, .git, .idea, venv, __pycache__
source.exclude_patterns = *.pyc, 要求.txt, *.bak.json, *.broken.json

version = 0.0.1

# 依赖：Kivy 负责 UI；requests 用于可选的北斗 HTTP 位置服务；
# pyjnius 由 python-for-android 提供，用于调用安卓 LocationManager。
requirements = python3,kivy==2.3.1,requests,pyjnius

orientation = portrait
fullscreen = 0

# 定位相关权限：ACCESS_FINE_LOCATION 让 GNSS（含北斗）可用
android.permissions = ACCESS_FINE_LOCATION,ACCESS_COARSE_LOCATION,INTERNET,ACCESS_NETWORK_STATE
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = True
android.private_storage = True

# 使用 SDL2 引导（Kivy 官方推荐）
p4a.bootstrap = sdl2

icon.filename = %(source.dir)s/assets/icon-512.png
presplash.filename = %(source.dir)s/assets/presplash.png

[buildozer]

log_level = 2
warn_on_root = 1
