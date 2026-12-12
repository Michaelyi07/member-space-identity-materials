# -*- coding: utf-8 -*-
"""build_all.py — 会员身份标识物料 全量构建：SVG 矢量源 + 印刷 PDF(CMYK/出血) + 300dpi 印前截图。

架构（内容模型 → SVG / PDF 双发射，母版与 PDF 同源）：
- 布局坐标以 TrimBox 原点为基准（元素允许 -bleed..W+bleed 做出血延伸）；
- 印刷 PDF 文字用 fontTools 字形轮廓真转曲（ReportLab 贝塞尔路径）→ PDF 内零字体资源；
- TrimBox=成品尺寸、MediaBox=BleedBox=成品+出血（卡 2mm / 其余 3mm，断言锚声明值见 verify_gates）。
- 批量渲染以 assets/variables/companies.csv 为数据源（读表驱动，见 load_companies）。

运行环境：独立 venv（reportlab + pymupdf + PIL + fonttools），见 README reproduction 步骤。
"""
from __future__ import annotations

import html
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import content as C
from content import PT, validate_name

from reportlab.lib.colors import CMYKColor
from reportlab.pdfgen import canvas as rl_canvas

MMPT = 72.0 / 25.4  # mm -> pt

# ================================================================ font measurement (fontTools)
_FT_FONTS: dict[int, object] = {}

def ft_font(weight: int):
    if weight not in _FT_FONTS:
        from fontTools.ttLib import TTFont
        p = ROOT / C.FONT_FILES[weight]
        _FT_FONTS[weight] = TTFont(str(p))
    return _FT_FONTS[weight]

def cmap_has(weight: int, ch: str) -> bool:
    return ord(ch) in ft_font(weight).getBestCmap()

def advance_units(weight: int, s: str) -> int:
    """字符串在字库中的实测 advance（font units）——自适应与对齐的唯一宽度口径。"""
    f = ft_font(weight)
    cmap = f.getBestCmap()
    glyph_order = f.getGlyphOrder()
    hmtx = f["hmtx"]
    upem = f["head"].unitsPerEm
    total = 0
    for ch in s:
        gname = cmap.get(ord(ch))
        if gname is None:
            raise KeyError(f"char {ch!r} missing in weight {weight} subset")
        total += hmtx[gname][0]
    return total, upem  # type: ignore

def text_width_mm(s: str, size_pt: float, weight: int = 700) -> float:
    units, upem = advance_units(weight, s)
    return units / upem * size_pt * PT

def fit_name_size(name: str, max_w_mm: float, base_pt: float = C.NAME_BASE_SIZE_PT,
                  min_pt: float = C.NAME_MIN_SIZE_PT, weight: int = 700) -> float:
    """企业名自适应：2–20 字闸 + 实测宽度收缩字号，保证 rendered_width <= max_w。"""
    validate_name(name)
    size = base_pt
    while text_width_mm(name, size, weight) > max_w_mm and size > min_pt:
        size = round(size - 0.25, 2)
    assert text_width_mm(name, size, weight) <= max_w_mm, f"name {name!r} overflow at min size"
    return size

# ================================================================ element model
def el_rect(x, y, w, h, fill=None, stroke=None, sw=0.0, r=0.0, dash=None):
    return {"t": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill, "stroke": stroke, "sw": sw, "r": r, "dash": dash}

def el_line(x1, y1, x2, y2, color="navy", sw=0.4, dash=None):
    return {"t": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": color, "sw": sw, "dash": dash}

def el_text(x, y, s, size=10.0, weight=400, color="ink", align="l"):
    return {"t": "text", "x": x, "y": y, "s": s, "size": size, "weight": weight, "color": color, "align": align}

def el_poly(points, fill, stroke=None, sw=0.0):
    return {"t": "poly", "pts": list(points), "fill": fill, "stroke": stroke, "sw": sw}

def el_circle(cx, cy, r, fill=None, stroke=None, sw=0.0, dash=None):
    return {"t": "circle", "cx": cx, "cy": cy, "r": r, "fill": fill, "stroke": stroke, "sw": sw, "dash": dash}

def el_qr(x, y, size):
    return {"t": "qr", "x": x, "y": y, "s": size}

def hexv(color_key: str, tint_k: float | None = None) -> str:
    base = C.PALETTE[color_key]["hex"] if color_key in C.PALETTE else color_key
    if not tint_k:
        return base
    rgb = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(v + (255 - v) * (1 - tint_k)):02X}" for v in rgb)

def color_of(key: str):
    """解析色 key：支持 TINTS 名（如 cream_t50）与原生色名。返回 (base_key, tint|None)。"""
    if key in C.TINTS:
        b, k, _ = C.TINTS[key]
        return b, k
    return key, None

def baseline_y(y_top: float, size_pt: float) -> float:
    return y_top + size_pt * 0.82 * PT

# ================================================================ layouts（Trim 原点坐标系）
def _tier_icon(shape: str, cx: float, cy: float, s: float, fill: str):
    """档位专属图形：circle / triangle / square（s = 外接边长 mm）。"""
    h = s / 2
    if shape == "circle":
        return el_circle(cx, cy, h, fill=fill)
    if shape == "triangle":
        return el_poly([(cx, cy - h), (cx + h, cy + h * 0.8), (cx - h, cy + h * 0.8)], fill=fill)
    if shape == "square":
        return el_rect(cx - h, cy - h, s, s, fill=fill, r=s * 0.18)
    raise ValueError(shape)

def _tier_chip(tier_name: str | None, tier: dict, x: float, y: float):
    """等级章：色 + 图形双编码（章底色=档位色，图形=档位专属形状）。宽 20mm 高 8.5mm。"""
    els = []
    border = tier.get("chip_border")
    els.append(el_rect(x, y, 20, 8.5, fill=tier["color"], stroke=border, sw=0.4 if border else 0, r=1.2))
    icon_fill = "navy" if tier["color"] == "cream" else "paper"
    els.append(_tier_icon(tier["shape"], x + 3.4, y + 4.25, 4.2, icon_fill))
    txt_color = "navy" if tier["color"] == "cream" else "paper"
    label = tier_name if tier_name else "{{tier}}"
    els.append(el_text(x + 6.6, y + 2.2, label, size=7.5, weight=500, color=txt_color))
    return els

def card_front_elements(tier_key: str | None = None):
    """会员卡正面。tier_key=None → 模板（变量占位）；否则该档位填充样张。"""
    els = []
    els.append(el_rect(-C.CARD_BLEED, -C.CARD_BLEED, C.CARD_W + 2 * C.CARD_BLEED, C.CARD_H + 2 * C.CARD_BLEED, fill="paper"))
    els.append(el_rect(-C.CARD_BLEED, -C.CARD_BLEED, C.CARD_W + 2 * C.CARD_BLEED, 18, fill="navy"))
    els.append(el_rect(-C.CARD_BLEED, 16.8, C.CARD_W + 2 * C.CARD_BLEED, 1.2, fill="accent"))
    els.append(el_text(6, 4.6, C.LABEL, size=11, weight=500, color="paper"))
    els.append(el_text(C.CARD_W - 6, 5.0, "会员卡 / 门禁卡", size=7, weight=400, color="cream", align="r"))
    tier = C.TIERS[0] if tier_key is None else next(t for t in C.TIERS if t["key"] == tier_key)
    els += _tier_chip(None if tier_key is None else tier["name"], tier, C.CARD_W - 26, 21.0)
    name = "{{company_name}}" if tier_key is None else C.SAMPLE_COMPANY
    size = fit_name_size(name, C.CARD_W - 32, base_pt=16.0, min_pt=6.0) if tier_key is not None else 16.0
    els.append(el_text(6, 23.5, name, size=size, weight=700, color="navy"))
    els.append(el_text(6, 34.0, "MEMBER IDENTITY CARD", size=6.5, weight=400, color="navy_t25"))
    valid = "{{valid_until}}" if tier_key is None else C.SAMPLE_VALID_UNTIL
    els.append(el_text(6, 44.5, "有效期至 " + valid, size=8.5, weight=500, color="ink"))
    els.append(el_line(6, 49.8, C.CARD_W - 6, 49.8, color="navy_t25", sw=0.3))
    return els

def card_back_elements(filled: bool = False):
    """会员卡背面：3–5 行占位使用说明 + 二维码占位。"""
    els = []
    els.append(el_rect(-C.CARD_BLEED, -C.CARD_BLEED, C.CARD_W + 2 * C.CARD_BLEED, C.CARD_H + 2 * C.CARD_BLEED, fill="paper"))
    els.append(el_rect(-C.CARD_BLEED, -C.CARD_BLEED, C.CARD_W + 2 * C.CARD_BLEED, 14, fill="navy"))
    els.append(el_text(6, 3.2, C.LABEL, size=8.5, weight=500, color="paper"))
    els.append(el_text(C.CARD_W - 6, 3.2, "背面", size=7, weight=400, color="cream", align="r"))
    els.append(el_text(6, 8.6, C.DISCLAIMER, size=5.5, weight=400, color="cream"))
    # 使用说明（左列，宽 50mm）
    y = 21.0
    for i, note in enumerate(C.CARD_NOTICES):
        els.append(el_text(6, y + i * 5.2, note, size=8, weight=400, color="ink"))
    # 二维码占位（右列）
    els.append(el_qr(59.5, 21.0, 20))
    note = C.QR_NOTE if filled else "{{qr_note}}"
    els.append(el_text(C.CARD_W / 2, 47.5, note, size=7, weight=500, color="accent", align="c"))
    return els

def badge_elements(badge_key: str | None = None):
    """胸卡竖版 54×85.5：三类以色条+文字双区分（会员/员工/访客）。None=会员模板占位。"""
    bt = C.BADGE_TYPES[0] if badge_key is None else next(b for b in C.BADGE_TYPES if b["key"] == badge_key)
    els = []
    els.append(el_rect(-C.OTHER_BLEED, -C.OTHER_BLEED, C.BADGE_W + 2 * C.OTHER_BLEED, C.BADGE_H + 2 * C.OTHER_BLEED, fill="paper"))
    els.append(el_rect(-C.OTHER_BLEED, -C.OTHER_BLEED, C.BADGE_W + 2 * C.OTHER_BLEED, 18, fill=bt["bar"]))
    els.append(el_text(C.BADGE_W / 2, 5.5, bt["label"] if badge_key else "{{badge_type}}",
                       size=14, weight=700, color=bt["bar_text"], align="c"))
    els.append(el_text(C.BADGE_W / 2, 24, C.LABEL, size=11, weight=700, color="navy", align="c"))
    # 照片占位
    els.append(el_rect(14, 36, 26, 30, fill="cream_t50", stroke="navy", sw=0.4, r=1.0, dash="3,2"))
    els.append(el_text(C.BADGE_W / 2, 48, "照片占位", size=7, weight=400, color="navy_t25", align="c"))
    # 企业名变量（自适应）
    name = "{{company_name}}" if badge_key is None else C.SAMPLE_COMPANY
    size = fit_name_size(name, 44.0, base_pt=11.0, min_pt=6.0) if badge_key else 11.0
    els.append(el_text(C.BADGE_W / 2, 72, name, size=size, weight=500, color="navy", align="c"))
    els.append(el_rect(-C.OTHER_BLEED, C.BADGE_H - 7, C.BADGE_W + 2 * C.OTHER_BLEED, 10, fill="cream_t50"))
    els.append(el_text(C.BADGE_W / 2, C.BADGE_H - 4.2, "会员空间平台 · 胸卡", size=6.5, weight=400, color="navy", align="c"))
    return els

def lanyard_elements():
    """挂绳纹样：宽 20mm，重复占位文字 logo（900mm 循环 20 单元）。"""
    els = []
    els.append(el_rect(-C.OTHER_BLEED, -C.OTHER_BLEED, C.LANYARD_H + 2 * C.OTHER_BLEED, C.LANYARD_W + 2 * C.OTHER_BLEED, fill="cream"))
    cell = 45.0
    n = int(C.LANYARD_H / cell)
    for i in range(n):
        x = i * cell
        els.append(el_text(x + cell / 2, 7.2, C.LABEL, size=10.5, weight=700, color="navy", align="c"))
        # 单元分隔菱形
        els.append(el_poly([(x + cell - 1.6, C.LANYARD_W / 2 - 1.6), (x + cell, C.LANYARD_W / 2),
                            (x + cell - 1.6, C.LANYARD_W / 2 + 1.6), (x + cell - 3.2, C.LANYARD_W / 2)], fill="accent"))
    return els

def nameplate_elements(face: str, company: str | None = None):
    """三角桌牌每面 200×80。face='A'|'B'（双面同版）；company=None → 模板占位。"""
    els = []
    els.append(el_rect(-C.OTHER_BLEED, -C.OTHER_BLEED, C.NAMEPLATE_W + 2 * C.OTHER_BLEED, C.NAMEPLATE_H + 2 * C.OTHER_BLEED, fill="paper"))
    els.append(el_rect(5, 5, C.NAMEPLATE_W - 10, C.NAMEPLATE_H - 10, fill=None, stroke="navy_t25", sw=0.5, r=1.5))
    # logo 占位（圆）
    els.append(el_circle(36, 30, 12, fill=None, stroke="navy_t25", sw=0.5, dash="4,3"))
    els.append(el_text(36, 27.5, "LOGO占位", size=7, weight=400, color="navy_t25", align="c"))
    name = company if company else "{{company_name}}"
    size = fit_name_size(name, 120.0) if company else C.NAME_BASE_SIZE_PT
    els.append(el_text(110, 32, name, size=size, weight=700, color="navy", align="c"))
    els.append(el_rect(70, 52, 80, 1.1, fill="accent"))
    els.append(el_text(C.NAMEPLATE_W - 10, 70, C.LABEL, size=8, weight=500, color="navy_t25", align="r"))
    els.append(el_text(10, 8, f"三角桌牌 · 面{face}", size=6.5, weight=400, color="navy_t25"))
    return els

def plaque_elements(company: str | None = None):
    """企业铭牌 300×100。company=None → 模板占位。"""
    els = []
    els.append(el_rect(-C.OTHER_BLEED, -C.OTHER_BLEED, C.PLAQUE_W + 2 * C.OTHER_BLEED, C.PLAQUE_H + 2 * C.OTHER_BLEED, fill="paper"))
    els.append(el_rect(6, 6, C.PLAQUE_W - 12, C.PLAQUE_H - 12, fill=None, stroke="navy_t25", sw=0.5, r=1.5))
    els.append(el_rect(6, 6, C.PLAQUE_W - 12, 10, fill="navy"))
    els.append(el_text(C.PLAQUE_W - 14, 8.2, C.LABEL, size=6.5, weight=500, color="paper", align="r"))
    els.append(el_circle(40, 42, 14, fill=None, stroke="navy_t25", sw=0.5, dash="4,3"))
    els.append(el_text(40, 39, "LOGO占位", size=7.5, weight=400, color="navy_t25", align="c"))
    name = company if company else "{{company_name}}"
    size = fit_name_size(name, 214.0, base_pt=30.0) if company else 30.0
    els.append(el_text(68, 38, name, size=size, weight=700, color="navy", align="l"))
    els.append(el_rect(68, 60, 124, 1.2, fill="accent"))
    return els

# ================================================================ SVG emitter（可编辑矢量源，活字）
def emit_svg(elements, w, h, path, bleed=0.0):
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w + 2 * bleed}mm" height="{h + 2 * bleed}mm" '
             f'viewBox="{-bleed} {-bleed} {w + 2 * bleed} {h + 2 * bleed}" font-family="{C.FONT_FAMILY}">']
    for e in elements:
        t = e["t"]
        if t == "rect":
            fill = hexv(*color_of(e["fill"])) if e.get("fill") else "none"
            stroke = hexv(*color_of(e["stroke"])) if e.get("stroke") else "none"
            dash = f' stroke-dasharray="{e["dash"]}"' if e.get("dash") else ""
            parts.append(f'<rect x="{e["x"]}" y="{e["y"]}" width="{e["w"]}" height="{e["h"]}" rx="{e["r"]}" '
                         f'fill="{fill}" stroke="{stroke}" stroke-width="{e["sw"]}"{dash}/>')
        elif t == "line":
            dash = f' stroke-dasharray="{e["dash"]}"' if e.get("dash") else ""
            parts.append(f'<line x1="{e["x1"]}" y1="{e["y1"]}" x2="{e["x2"]}" y2="{e["y2"]}" '
                         f'stroke="{hexv(*color_of(e["color"]))}" stroke-width="{e["sw"]}"{dash}/>')
        elif t == "text":
            anchor = {"l": "start", "c": "middle", "r": "end"}[e["align"]]
            by = baseline_y(e["y"], e["size"])
            parts.append(f'<text x="{e["x"]}" y="{by:.3f}" font-size="{e["size"] * PT:.3f}" font-weight="{e["weight"]}" '
                         f'fill="{hexv(*color_of(e["color"]))}" text-anchor="{anchor}">{html.escape(e["s"])}</text>')
        elif t == "poly":
            pts = " ".join(f"{px},{py}" for px, py in e["pts"])
            fill = hexv(*color_of(e["fill"])) if e.get("fill") else "none"
            stroke = hexv(*color_of(e["stroke"])) if e.get("stroke") else "none"
            parts.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{e["sw"]}"/>')
        elif t == "circle":
            fill = hexv(*color_of(e["fill"])) if e.get("fill") else "none"
            stroke = hexv(*color_of(e["stroke"])) if e.get("stroke") else "none"
            dash = f' stroke-dasharray="{e["dash"]}"' if e.get("dash") else ""
            parts.append(f'<circle cx="{e["cx"]}" cy="{e["cy"]}" r="{e["r"]}" fill="{fill}" stroke="{stroke}" '
                         f'stroke-width="{e["sw"]}"{dash}/>')
        elif t == "qr":
            x, y, s = e["x"], e["y"], e["s"]
            t25 = hexv(*color_of("navy_t25"))
            parts.append(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" fill="none" stroke="{C.PALETTE["navy"]["hex"]}" '
                         f'stroke-width="0.6" stroke-dasharray="3,2"/>')
            for cx, cy in ((x + 1.5, y + 1.5), (x + s - 7.5, y + 1.5), (x + 1.5, y + s - 7.5)):
                parts.append(f'<rect x="{cx}" y="{cy}" width="6" height="6" fill="none" stroke="{t25}" stroke-width="0.5"/>')
            parts.append(f'<text x="{x + s / 2}" y="{y + s / 2 + 1.5}" font-size="7" font-weight="500" fill="{t25}" '
                         f'text-anchor="middle">二维码占位</text>')
    parts.append("</svg>")
    Path(path).write_text("\n".join(parts), encoding="utf-8")

# ================================================================ PDF emitter（文字真转曲）
from fontTools.pens.basePen import BasePen
from fontTools.pens.transformPen import TransformPen
from fontTools.misc.transform import Transform

class _RLPen(BasePen):
    """fontTools → reportlab bezier path。BasePen 默认把 TrueType 二次曲线分解为三次 curveTo。"""
    def __init__(self, glyph_set, path):
        super().__init__(glyph_set)
        self.path = path
    def _moveTo(self, p):
        self.path.moveTo(p[0], p[1])
    def _lineTo(self, p):
        self.path.lineTo(p[0], p[1])
    def _curveToOne(self, p1, p2, p3):
        self.path.curveTo(p1[0], p1[1], p2[0], p2[1], p3[0], p3[1])
    def _closePath(self):
        self.path.close()

def draw_outlined_text(c, e, page_h_pt):
    """把文本按字形轮廓画进 reportlab（无字体资源，等效全转曲）。"""
    weight = e["weight"] if e["weight"] in C.FONT_FILES else 400
    f = ft_font(weight)
    cmap = f.getBestCmap()
    glyph_set = f.getGlyphSet()
    hmtx = f["hmtx"]
    upem = f["head"].unitsPerEm
    size_mm_per_pt = e["size"] * PT
    scale = size_mm_per_pt / upem * MMPT  # font units -> pt
    total_mm = text_width_mm(e["s"], e["size"], weight)
    if e["align"] == "l":
        x0 = e["x"]
    elif e["align"] == "c":
        x0 = e["x"] - total_mm / 2
    else:
        x0 = e["x"] - total_mm
    base_y_pt = page_h_pt - baseline_y(e["y"], e["size"]) * MMPT
    base_key, tint = color_of(e["color"])
    c.setFillColor(rl_color(base_key, tint))
    acc = 0.0
    for ch in e["s"]:
        gname = cmap.get(ord(ch))
        if gname is None:
            raise KeyError(f"char {ch!r} missing in weight {weight} subset")
        adv = hmtx[gname][0]
        if ch != " ":
            glyph = glyph_set[gname]
            t = Transform(scale, 0, 0, scale, (x0 + acc / upem * size_mm_per_pt) * MMPT, base_y_pt)
            p = c.beginPath()
            glyph.draw(TransformPen(_RLPen(glyph_set, p), t))
            c.drawPath(p, stroke=0, fill=1)
        acc += adv
    return total_mm

def rl_color(base_key, tint):
    if base_key == "paper" and (tint is None or tint >= 1.0):
        return CMYKColor(0, 0, 0, 0)
    if tint is None:
        c_, m_, y_, k_ = C.PALETTE[base_key]["cmyk"]
    else:
        c_, m_, y_, k_ = C.tint_cmyk(base_key, tint)
    return CMYKColor(c_, m_, y_, k_)

def _shift(elements, off):
    out = []
    for e in elements:
        e = dict(e)
        t = e["t"]
        if t == "rect":
            e["x"] += off; e["y"] += off
        elif t == "line":
            e["x1"] += off; e["y1"] += off; e["x2"] += off; e["y2"] += off
        elif t == "text":
            e["x"] += off; e["y"] += off
        elif t == "poly":
            e["pts"] = [(px + off, py + off) for px, py in e["pts"]]
        elif t == "circle":
            e["cx"] += off; e["cy"] += off
        elif t == "qr":
            e["x"] += off; e["y"] += off
        out.append(e)
    return out

def _dash_list(dash) -> list[float] | None:
    """'3,2' 字符串（SVG 风格）→ [3.0, 2.0]；已是列表则原样返回。"""
    if dash is None:
        return None
    if isinstance(dash, str):
        return [float(v) for v in dash.split(",")]
    return list(dash)

def emit_pdf(elements, w_mm, h_mm, path, bleed_mm=0.0):
    """页面 = trim + 四边 bleed（元素整体平移）；TrimBox 由 postprocess 回设为中央 trim 区。"""
    if bleed_mm:
        elements = _shift(elements, bleed_mm)
        w_mm += 2 * bleed_mm
        h_mm += 2 * bleed_mm
    c = rl_canvas.Canvas(str(path), pagesize=(w_mm * MMPT, h_mm * MMPT), pageCompression=1)
    page_h_pt = h_mm * MMPT
    for e in elements:
        t = e["t"]
        if t == "rect":
            c.saveState()
            if e.get("fill"):
                c.setFillColor(rl_color(*color_of(e["fill"])))
            if e.get("stroke"):
                c.setStrokeColor(rl_color(*color_of(e["stroke"])))
                c.setLineWidth(e["sw"] * MMPT)
                if e.get("dash"):
                    c.setDash([v * MMPT for v in _dash_list(e["dash"])], 0)
            x, y = e["x"] * MMPT, (h_mm - e["y"] - e["h"]) * MMPT
            w_, h_ = e["w"] * MMPT, e["h"] * MMPT
            if e.get("r"):
                c.roundRect(x, y, w_, h_, e["r"] * MMPT, stroke=1 if e.get("stroke") else 0, fill=1 if e.get("fill") else 0)
            else:
                c.rect(x, y, w_, h_, stroke=1 if e.get("stroke") else 0, fill=1 if e.get("fill") else 0)
            c.restoreState()
        elif t == "line":
            c.saveState()
            c.setStrokeColor(rl_color(*color_of(e["color"])))
            c.setLineWidth(e["sw"] * MMPT)
            if e.get("dash"):
                c.setDash([v * MMPT for v in _dash_list(e["dash"])], 0)
            p = c.beginPath()
            p.moveTo(e["x1"] * MMPT, (h_mm - e["y1"]) * MMPT)
            p.lineTo(e["x2"] * MMPT, (h_mm - e["y2"]) * MMPT)
            c.drawPath(p, stroke=1, fill=0)
            c.restoreState()
        elif t == "text":
            draw_outlined_text(c, e, page_h_pt)
        elif t == "poly":
            c.saveState()
            if e.get("fill"):
                c.setFillColor(rl_color(*color_of(e["fill"])))
            if e.get("stroke"):
                c.setStrokeColor(rl_color(*color_of(e["stroke"])))
                c.setLineWidth(e["sw"] * MMPT)
            p = c.beginPath()
            pts = e["pts"]
            p.moveTo(pts[0][0] * MMPT, (h_mm - pts[0][1]) * MMPT)
            for px, py in pts[1:]:
                p.lineTo(px * MMPT, (h_mm - py) * MMPT)
            p.close()
            c.drawPath(p, stroke=1 if e.get("stroke") else 0, fill=1 if e.get("fill") else 0)
            c.restoreState()
        elif t == "circle":
            c.saveState()
            if e.get("fill"):
                c.setFillColor(rl_color(*color_of(e["fill"])))
            if e.get("stroke"):
                c.setStrokeColor(rl_color(*color_of(e["stroke"])))
                c.setLineWidth(e["sw"] * MMPT)
                if e.get("dash"):
                    c.setDash([v * MMPT for v in _dash_list(e["dash"])], 0)
            c.circle(e["cx"] * MMPT, (h_mm - e["cy"]) * MMPT, e["r"] * MMPT,
                     stroke=1 if e.get("stroke") else 0, fill=1 if e.get("fill") else 0)
            c.restoreState()
        elif t == "qr":
            x, y, s = e["x"], e["y"], e["s"]
            c.saveState()
            c.setStrokeColor(rl_color("navy", None)); c.setLineWidth(0.6 * MMPT)
            c.setDash([3 * MMPT, 2 * MMPT], 0)
            c.rect(x * MMPT, (h_mm - y - s) * MMPT, s * MMPT, s * MMPT, stroke=1, fill=0)
            c.setDash([], 0)
            c.setStrokeColor(rl_color(*color_of("navy_t25"))); c.setLineWidth(0.5 * MMPT)
            for cx, cy in ((x + 1.5, y + 1.5), (x + s - 7.5, y + 1.5), (x + 1.5, y + s - 7.5)):
                c.rect(cx * MMPT, (h_mm - cy - 6) * MMPT, 6 * MMPT, 6 * MMPT, stroke=1, fill=0)
            # 占位字（转曲）
            draw_outlined_text(c, {"x": x + s / 2, "y": y + s / 2 - 1.6, "s": "二维码占位", "size": 7,
                                   "weight": 500, "color": "navy_t25", "align": "c"}, page_h_pt)
            c.restoreState()
    c.showPage()
    c.save()

def postprocess(path, trim_w, trim_h, bleed_mm):
    """TrimBox=中央成品尺寸（锚声明值）；BleedBox=MediaBox；SWOP CMYK OutputIntent。"""
    import pymupdf
    doc = pymupdf.open(path)
    b = bleed_mm * MMPT
    for page in doc:
        w, h = page.rect.width, page.rect.height
        doc.xref_set_key(page.xref, "TrimBox", f"[{b:.2f} {b:.2f} {w - b:.2f} {h - b:.2f}]")
        doc.xref_set_key(page.xref, "BleedBox", f"[0 0 {w:.2f} {h:.2f}]")
    icc = Path(os.environ.get("SWOP_ICC_PATH",
                              "C:/Windows/System32/spool/drivers/color/RSWOP.icm")).read_bytes()
    x = doc.get_new_xref()
    doc.update_object(x, "<< /N 4 >>")
    doc.update_stream(x, icc)
    intent = (f"<< /Type /OutputIntent /S /GTS_PDFX /OutputConditionIdentifier (US Web Coated SWOP) "
              f"/Info (US Web Coated SWOP CMYK) /RegistryName (http://www.color.org) /DestOutputProfile {x} 0 R >>")
    doc.xref_set_key(doc.pdf_catalog(), "OutputIntents", f"[{intent}]")
    # 文字已全部转曲：清掉 reportlab 默认塞进资源表的未使用字体（转曲=零字体资源）
    for page in doc:
        doc.xref_set_key(page.xref, "Resources/Font", "<<>>")
    doc.saveIncr()
    doc.close()

def merge_pdf(files, out):
    import pymupdf
    doc = pymupdf.open()
    for f in files:
        src = pymupdf.open(f)
        doc.insert_pdf(src)
        src.close()
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()

# ================================================================ build
PRINT_JOBS = []  # (pdf_name, [(page_name, elements, w, h, bleed)], trim_w, trim_h, bleed)

def _reg(name, pages, w, h, bleed):
    PRINT_JOBS.append((name, pages, w, h, bleed))

def register_jobs():
    _reg("card_front_print.pdf",
         [("card_front_template", card_front_elements(None)),
          *[("card_front_" + t["key"], card_front_elements(t["key"])) for t in C.TIERS]],
         C.CARD_W, C.CARD_H, C.CARD_BLEED)
    _reg("card_back_print.pdf",
         [("card_back_template", card_back_elements(False)),
          ("card_back_sample", card_back_elements(True))],
         C.CARD_W, C.CARD_H, C.CARD_BLEED)
    _reg("badge_print.pdf",
         [("badge_" + b["key"], badge_elements(b["key"])) for b in C.BADGE_TYPES],
         C.BADGE_W, C.BADGE_H, C.OTHER_BLEED)
    _reg("lanyard_print.pdf", [("lanyard_pattern", lanyard_elements())],
         C.LANYARD_H, C.LANYARD_W, C.OTHER_BLEED)
    _reg("nameplate_print.pdf",
         [("nameplate_faceA", nameplate_elements("A")), ("nameplate_faceB", nameplate_elements("B"))],
         C.NAMEPLATE_W, C.NAMEPLATE_H, C.OTHER_BLEED)
    _reg("plaque_print.pdf", [("plaque_template", plaque_elements())],
         C.PLAQUE_W, C.PLAQUE_H, C.OTHER_BLEED)

def load_companies():
    """批量数据源 = companies.csv（读表驱动）。逐行校验：id/name 非空、char_count 一致、
    tier ∈ 等级名集合、valid_until 形如 YYYY-MM-DD。返回 [(cid, name, tier, valid_until)]。"""
    import csv as _csv
    path = ROOT / "assets" / "variables" / "companies.csv"
    tier_names = {t["name"] for t in C.TIERS}
    out = []
    with open(path, encoding="utf-8", newline="") as fh:
        for row in _csv.DictReader(fh):
            cid, name = row["company_id"].strip(), row["company_name"].strip()
            tier, vu = row["tier"].strip(), row["valid_until"].strip()
            cc = int(row["char_count"])
            assert cid and name and tier and vu, f"csv row incomplete: {row}"
            assert cc == len(name), f"char_count mismatch: {cid} {name!r}"
            validate_name(name)
            assert tier in tier_names, f"unknown tier {tier!r} in {cid}"
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", vu), f"bad date {vu!r} in {cid}"
            out.append((cid, name, tier, vu))
    assert len(out) == 10, f"expected 10 companies, got {len(out)}"
    return out

def main():
    svg_dir = ROOT / "assets" / "svg"
    prn_dir = ROOT / "assets" / "print"
    pre_dir = ROOT / "assets" / "prepress"
    var_dir = ROOT / "assets" / "variables"
    for p in (svg_dir, svg_dir / "batch", prn_dir, prn_dir / "batch", pre_dir, var_dir, prn_dir / "_tmp"):
        p.mkdir(parents=True, exist_ok=True)

    register_jobs()
    global TMP_DIR
    TMP_DIR = prn_dir / "_tmp"

    # --- 变量表 CSV（批量生成数据源）
    csv_lines = [C.CSV_HEADER] + C.csv_rows()
    (var_dir / "companies.csv").write_text("\n".join(csv_lines) + "\n", encoding="utf-8")

    # --- 模板 SVG + 模板 PDF
    for name, pages, w, h, bleed in PRINT_JOBS:
        tmp_files = []
        for i, (page_name, els) in enumerate(pages):
            emit_svg(els, w, h, svg_dir / f"{page_name}.svg", bleed)
            f = TMP_DIR / f"{page_name}.pdf"
            emit_pdf(els, w, h, f, bleed)
            tmp_files.append(f)
        if len(tmp_files) > 1:
            merge_pdf(tmp_files, prn_dir / name)
            for f in tmp_files:
                f.unlink()
        else:
            tmp_files[0].replace(prn_dir / name)
        postprocess(prn_dir / name, w, h, bleed)

    # --- 批量：读 companies.csv → 10 家虚构公司 → 桌牌（2 面）+ 铭牌（各 1 文件）
    for cid, name, _tier, _vu in load_companies():
        validate_name(name)
        pages_np = [(f"batch/{cid}_nameplate_faceA", nameplate_elements("A", name)),
                    (f"batch/{cid}_nameplate_faceB", nameplate_elements("B", name))]
        tmp = []
        for pn, els in pages_np:
            emit_svg(els, C.NAMEPLATE_W, C.NAMEPLATE_H, svg_dir / f"{pn}.svg", C.OTHER_BLEED)
            f = TMP_DIR / f"{pn.replace(chr(47), chr(95))}.pdf"
            emit_pdf(els, C.NAMEPLATE_W, C.NAMEPLATE_H, f, C.OTHER_BLEED)
            tmp.append(f)
        merge_pdf(tmp, prn_dir / "batch" / f"{cid}_nameplate_print.pdf")
        for f in tmp:
            f.unlink()
        postprocess(prn_dir / "batch" / f"{cid}_nameplate_print.pdf", C.NAMEPLATE_W, C.NAMEPLATE_H, C.OTHER_BLEED)

        emit_svg(plaque_elements(name), C.PLAQUE_W, C.PLAQUE_H, svg_dir / f"batch/{cid}_plaque.svg", C.OTHER_BLEED)
        pf = TMP_DIR / f"{cid}_plaque.pdf"
        emit_pdf(plaque_elements(name), C.PLAQUE_W, C.PLAQUE_H, pf, C.OTHER_BLEED)
        pf.replace(prn_dir / "batch" / f"{cid}_plaque_print.pdf")
        postprocess(prn_dir / "batch" / f"{cid}_plaque_print.pdf", C.PLAQUE_W, C.PLAQUE_H, C.OTHER_BLEED)

    # --- 300dpi 印前截图（分辨率证据）
    from PIL import Image as PILImage
    import pymupdf
    dpi = 300
    all_pdfs = sorted(prn_dir.glob("*.pdf")) + sorted((prn_dir / "batch").glob("*.pdf"))
    for pdf in all_pdfs:
        doc = pymupdf.open(pdf)
        rel = pdf.relative_to(prn_dir)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72))
            out_name = f"{str(rel.with_suffix('')).replace('/', '__').replace(chr(92), '__')}_p{i + 1:02d}_300dpi.png"
            img = PILImage.frombytes("RGB", (pix.width, pix.height), pix.samples)
            img.save(str(pre_dir / out_name), dpi=(dpi, dpi))
        doc.close()

    print("BUILD OK")

if __name__ == "__main__":
    main()
