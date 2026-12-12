"""生成应用图标与启动图（Buildozer / 桌面用）。

    python tools/make_icon.py

只依赖 Pillow（HPND 许可，见 docs/依赖与开源协议.md）。
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

BG = (10, 16, 20, 255)
AMBER = (255, 194, 75, 255)
AMBER_HI = (255, 214, 128, 255)
CREAM = (246, 227, 196, 255)
MUZZLE = (255, 245, 230, 255)
EAR = (150, 101, 66, 255)
DARK = (39, 26, 20, 255)
PINK = (255, 159, 178, 255)


def draw_icon(size: int = 1024) -> Image.Image:
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s, s), radius=int(s * 0.24), fill=BG)

    # 柔光
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i in range(12, 0, -1):
        r = s * (0.30 + i * 0.018)
        gd.ellipse((s / 2 - r, s * 0.52 - r, s / 2 + r, s * 0.52 + r),
                   fill=(255, 194, 75, 5))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    cx, cy = s * 0.5, s * 0.54
    r = s * 0.33

    # 领地色圆盘
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=AMBER)
    d.ellipse((cx - r * 0.92, cy - r * 0.94, cx + r * 0.92, cy + r * 0.9), fill=AMBER_HI)

    # 耳朵（三角，先画，露在头顶两侧）
    ear_w, ear_h = r * 0.52, r * 0.72
    d.polygon([(cx - r * 0.78, cy - r * 0.18), (cx - r * 0.9, cy - r * 0.95),
               (cx - r * 0.3, cy - r * 0.6)], fill=EAR)
    d.polygon([(cx + r * 0.78, cy - r * 0.18), (cx + r * 0.9, cy - r * 0.95),
               (cx + r * 0.3, cy - r * 0.6)], fill=EAR)

    # 头
    hw, hh = r * 0.68, r * 0.6
    d.ellipse((cx - hw, cy - hh, cx + hw, cy + hh), fill=CREAM)
    # 嘴部
    d.ellipse((cx - hw * 0.62, cy - hh * 0.15, cx + hw * 0.62, cy + hh * 0.68), fill=MUZZLE)

    # 眼睛
    eye_r = r * 0.095
    for sx in (-1, 1):
        ex = cx + sx * r * 0.26
        ey = cy - r * 0.12
        d.ellipse((ex - eye_r, ey - eye_r * 1.1, ex + eye_r, ey + eye_r * 1.1), fill=DARK)
        d.ellipse((ex - eye_r * 0.3, ey - eye_r * 0.7, ex + eye_r * 0.25, ey - eye_r * 0.05),
                  fill=(255, 255, 255, 235))

    # 鼻子
    nose_w, nose_h = r * 0.15, r * 0.12
    d.ellipse((cx - nose_w, cy + r * 0.02, cx + nose_w, cy + r * 0.02 + nose_h * 2), fill=DARK)
    # 嘴巴
    d.line([(cx - r * 0.24, cy + r * 0.26), (cx - r * 0.11, cy + r * 0.33),
            (cx, cy + r * 0.2), (cx + r * 0.11, cy + r * 0.33),
            (cx + r * 0.24, cy + r * 0.26)], fill=DARK,
           width=max(3, int(s * 0.012)), joint="curve")
    # 舌头
    d.ellipse((cx - r * 0.06, cy + r * 0.3, cx + r * 0.08, cy + r * 0.45), fill=PINK)
    # 腮红
    for sx in (-1, 1):
        d.ellipse((cx + sx * r * 0.46 - r * 0.11, cy + r * 0.12,
                   cx + sx * r * 0.46 + r * 0.11, cy + r * 0.27), fill=(255, 159, 178, 110))

    # 底部三个小爪点
    for dx in (-0.09, 0.0, 0.09):
        pr = s * 0.014
        d.ellipse((s * (0.5 + dx) - pr, s * 0.9 - pr, s * (0.5 + dx) + pr, s * 0.9 + pr),
                  fill=(242, 247, 248, 160))
    return img


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    icon = draw_icon(1024)
    icon.resize((512, 512), Image.LANCZOS).save(os.path.join(ASSETS, "icon-512.png"))
    icon.resize((128, 128), Image.LANCZOS).save(os.path.join(ASSETS, "icon-128.png"))

    splash = Image.new("RGBA", (1080, 1920), BG)
    logo = icon.resize((420, 420), Image.LANCZOS)
    splash.alpha_composite(logo, (330, 620))
    d = ImageDraw.Draw(splash)
    try:
        font = ImageFont.truetype(os.path.join(ASSETS, "fonts", "NotoSansSC-Regular.otf"), 92)
    except Exception:
        font = ImageFont.load_default()
    d.text((540, 1140), "小狗撒尿 · DogTracks", fill=(242, 247, 248, 240), anchor="mm", font=font)
    splash.convert("RGB").save(os.path.join(ASSETS, "presplash.png"))
    print("icons written to", ASSETS)


if __name__ == "__main__":
    main()
