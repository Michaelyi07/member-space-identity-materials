# -*- coding: utf-8 -*-
"""fonts_build.py — 从系统 Noto Sans SC VF 实例化 400/500/700 静态字重，
并按 content.py 全部文案字符集子集化（仓库体积闸：单文件 <=2MB）。

运行：venv python tools/fonts_build.py
"""
from __future__ import annotations

import os
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import content as C
from fontTools import varLib
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

VF_SRC = Path(os.environ.get("NOTOSANS_SC_VF", "C:/Windows/Fonts/NotoSansSC-VF.ttf"))
OUT_DIR = ROOT / "assets" / "fonts"
WEIGHTS = [400, 500, 700]


def collect_strings(obj, acc: set):
    if isinstance(obj, str):
        acc.update(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            collect_strings(k, acc)
            collect_strings(v, acc)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            collect_strings(v, acc)
    elif isinstance(obj, (int, float, bool)) or obj is None:
        pass
    else:
        pass


def build_charset() -> str:
    import ast
    acc: set = set()
    # 1) content 模块运行时值（变量表/文案正源）
    for name, val in vars(C).items():
        if name.startswith("__"):
            continue
        collect_strings(val, acc)
    # 2) 全部 tools/*.py 的字符串字面量（版式文案如「背面」「照片占位」在 build_all.py）
    self_name = Path(__file__).name
    for py in (ROOT / "tools").glob("*.py"):
        if py.name == self_name or py.name == "_charset.py":
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                collect_strings(node.value, acc)
    # 基础保险集：ASCII 可打印 + 常用中文标点 + 全角标点
    acc.update(string.printable.replace("\t\n\r\x0b\x0c", ""))
    acc.update("，。、；：！？「」『』（）《》—…·【】％＋－×＊／")
    acc.update("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
    return "".join(sorted(acc))


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cs = build_charset()
    (ROOT / "tools" / "_charset.txt").write_text(cs, encoding="utf-8")
    print(f"charset chars={len(cs)}")
    for w in WEIGHTS:
        f = TTFont(str(VF_SRC))
        instantiateVariableFont(f, {"wght": w}, updateFontNames=True)
        tmp = OUT_DIR / f"_inst_{w}.ttf"
        f.save(str(tmp))
        f.close()
        # 子集化：按字符集裁剪
        from fontTools.subset import Subsetter, Options, load_font, save_font
        opts = Options()
        opts.layout_features = []          # 印刷物料无需 OpenType 特性
        opts.drop_tables += ["DSIG"]
        opts.name_IDs = [1, 2, 3, 4, 6]
        opts.glyph_names = False
        font = load_font(str(tmp), opts)
        ss = Subsetter(options=opts)
        ss.populate(text=cs)
        ss.subset(font)
        out = OUT_DIR / f"NotoSansSC-{w}.ttf"
        save_font(font, str(out), opts)
        font.close()
        tmp.unlink()
        size_kb = out.stat().st_size / 1024
        assert size_kb < 2048, f"font {out.name} too big: {size_kb:.0f}KB"
        print(f"NotoSansSC-{w}.ttf  {size_kb:.0f}KB  ok")


if __name__ == "__main__":
    main()
