"""中文字体注册。

优先用随包分发的 Noto Sans SC（SIL OFL 1.1），其次找系统里的中文字体。
把字体注册成 Kivy 默认的 'Roboto'，这样 Label / TextInput 不需要逐个指定字体。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional, Tuple

from kivy.core.text import LabelBase

from .. import config

FONT_REGULAR: str = ""
FONT_BOLD: str = ""
_registered = False


def _candidates() -> List[Tuple[Path, Optional[Path]]]:
    assets = config.assets_dir() / "fonts"
    win = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    return [
        (assets / "NotoSansSC-Regular.otf", assets / "NotoSansSC-Bold.otf"),
        (win / "Noto Sans SC (TrueType).otf", win / "Noto Sans SC Bold (TrueType).otf"),
        (win / "msyh.ttc", win / "msyhbd.ttc"),
        (win / "simhei.ttf", win / "simhei.ttf"),
        (win / "Deng.ttf", win / "Dengb.ttf"),
        (Path("/system/fonts/NotoSansCJK-Regular.ttc"), Path("/system/fonts/NotoSansCJK-Bold.ttc")),
        (Path("/System/Library/Fonts/PingFang.ttc"), Path("/System/Library/Fonts/PingFang.ttc")),
        (Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
         Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")),
    ]


def register_fonts(force: bool = False) -> str:
    """注册字体，返回实际使用的字体路径；找不到中文字体时返回空串。"""
    global FONT_REGULAR, FONT_BOLD, _registered
    if _registered and not force:
        return FONT_REGULAR
    for regular, bold in _candidates():
        if regular.exists() and regular.stat().st_size > 0:
            FONT_REGULAR = str(regular)
            FONT_BOLD = str(bold) if bold and bold.exists() else str(regular)
            break
    if not FONT_REGULAR:
        _registered = True
        return ""
    LabelBase.register(
        name="Roboto",
        fn_regular=FONT_REGULAR,
        fn_bold=FONT_BOLD,
        fn_italic=FONT_REGULAR,
        fn_bolditalic=FONT_BOLD,
    )
    _registered = True
    return FONT_REGULAR
