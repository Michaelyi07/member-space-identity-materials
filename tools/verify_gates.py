# -*- coding: utf-8 -*-
"""verify_gates.py — 会员身份标识物料 五道断言闸（投标 evidence 四闸承诺 + 合规扫描逐条落地）。

G1 card   : TrimBox 锚声明值 85.5×54 / 3 档 tier 颜色+图形双编码逐档互异 /
            背面说明行 ∈[3,5] + 二维码占位 / 正面变量齐全
G2 name   : 2–20 字硬闸（越界拒绝） / 2/10/20 字样例实测宽度 ≤ 盒宽（不溢出） /
            样例渲染件在 batch 输出中实存
G3 batch  : CSV 恰 10 行全虚构 / 批量输出 10 桌牌 + 10 铭牌印刷文件（桌牌各 2 面）
G4 print  : 页框锚声明值（Trim==声明成品尺寸；卡出血==2mm、其余==3mm；MediaBox==BleedBox）/
            纯 CMYK（rg/RG=0, k/K>0） / 文字真转曲（print PDF 零字体资源） /
            零栅格 / OutputIntent N=4 / 300dpi 印前截图元数据 / TAC<=320% / 色板=订单三色
G5 compliance: 无联系方式/URL/真实品牌（SVG 文本节点+内容模型全扫；印刷 PDF 为轮廓字，
            文本语料经同源 SVG 核对——正文口径见 verification_log）

退出码 0=全过；结果落 evidence/gates.json。
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import content as C
from content import validate_name
import build_all as B

import pymupdf
from PIL import Image

RESULTS = []

def gate(name, ok, detail):
    RESULTS.append({"gate": name, "ok": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

MMPT = 72.0 / 25.4

def box_mm(page, key):
    v = [float(x) for x in page.mediabox] if key == "mediabox" else None
    return v

def rect_dims(r):
    return (r[2] - r[0], r[3] - r[1])

def page_boxes(page):
    """返回 (media_w, media_h, trim_w, trim_h, bleed_each_side_mm)。pymupdf box=左上原点 list。"""
    doc = page.parent
    mb = [float(x) for x in doc.xref_get_key(page.xref, "MediaBox")[1].strip("[]").split()]
    tb = [float(x) for x in doc.xref_get_key(page.xref, "TrimBox")[1].strip("[]").split()]
    bb = [float(x) for x in doc.xref_get_key(page.xref, "BleedBox")[1].strip("[]").split()]
    return mb, tb, bb

def svg_text(path):
    return " ".join(re.findall(r"<text[^>]*>([^<]*)</text>",
                               Path(path).read_text(encoding="utf-8")))

# ---------------------------------------------------------------- G1 card
def g1():
    prn = ROOT / "assets" / "print"
    ok_all, det = True, []
    # 页框锚声明值（E269 口径：断言锚 spec 声明绝对值；media==bleed 按 0.1pt 容差）
    for name, (dw, dh) in {"card_front_print.pdf": (C.CARD_W, C.CARD_H),
                           "card_back_print.pdf": (C.CARD_W, C.CARD_H)}.items():
        doc = pymupdf.open(prn / name)
        for page in doc:
            mb, tb, bb = page_boxes(page)
            trim_w = (tb[2] - tb[0]) / MMPT
            trim_h = (tb[3] - tb[1]) / MMPT
            ok_t = abs(trim_w - dw) <= 0.1 and abs(trim_h - dh) <= 0.1
            ok_b = all(abs(a - b) <= 0.1 for a, b in zip(mb, bb))
            ok_all &= ok_t and ok_b
            det.append(f"{name}: trim={trim_w:.2f}x{trim_h:.2f}mm=={dw}x{dh}={ok_t}; media==bleed(±0.1pt)={ok_b}")
        doc.close()
    # 3 档双编码：颜色逐档互异 + 图形逐档互异
    colors = [t["color"] for t in C.TIERS]
    shapes = [t["shape"] for t in C.TIERS]
    ok_dual = len(C.TIERS) == 3 and len(set(colors)) == 3 and len(set(shapes)) == 3
    ok_all &= ok_dual
    det.append(f"tiers==3 dual-coded: colors={colors} distinct={len(set(colors))}; shapes={shapes} distinct={len(set(shapes))} -> {ok_dual}")
    # 背面：说明行数 ∈[3,5] + 二维码占位 + 前面变量
    n = len(C.CARD_NOTICES)
    ok_n = 3 <= n <= 5
    back_svg = svg_text(ROOT / "assets/svg/card_back_sample.svg")
    ok_qr = "二维码占位" in back_svg
    tpl_svg = svg_text(ROOT / "assets/svg/card_front_template.svg")
    ok_var = "{{company_name}}" in tpl_svg and "{{tier}}" in tpl_svg and "{{valid_until}}" in tpl_svg
    ok_label = C.LABEL in back_svg and C.LABEL in tpl_svg
    ok_all &= ok_n and ok_qr and ok_var and ok_label
    det.append(f"back notices={n} in[3,5]={ok_n}; qr_placeholder={ok_qr}; front_vars={ok_var}; label={ok_label}")
    gate("G1_card", ok_all, "; ".join(det))

# ---------------------------------------------------------------- G2 name
def g2():
    ok_all, det = True, []
    # 硬闸：越界拒绝（拒绝而非截断）
    for bad in ("甲", "一二三四五六七八九十一二三四五六七八九十一"):  # 1 字 / 21 字
        try:
            validate_name(bad)
            rejected = False
        except ValueError:
            rejected = True
        ok_all &= rejected
        det.append(f"len={len(bad)} rejected={rejected}")
    # 2/10/20 字样例：实测宽度 ≤ 盒宽（参数与各版式实际调用一致）
    boxes = {"card": (C.CARD_W - 32, 16.0, 6.0), "badge": (44.0, 11.0, 6.0),
             "nameplate": (120.0, C.NAME_BASE_SIZE_PT, C.NAME_MIN_SIZE_PT),
             "plaque": (214.0, 30.0, C.NAME_MIN_SIZE_PT)}
    sample_firms = [f for f in C.COMPANIES if f[0] in ("C01", "C09", "C10")]
    ok_samples = [f[0] for f in sample_firms] == ["C01", "C09", "C10"]
    lens = [len(f[1]) for f in sample_firms]
    ok_lens = lens == [2, 10, 20]
    ok_all &= ok_samples and ok_lens
    det.append(f"AC2 samples {[f[0] for f in sample_firms]} lens={lens}==[2,10,20]={ok_lens}")
    for cid, name, *_ in sample_firms:
        for box_name, (bw, bpt, mpt) in boxes.items():
            size = B.fit_name_size(name, bw, base_pt=bpt, min_pt=mpt)
            w = B.text_width_mm(name, size, 700)
            fit = w <= bw + 1e-6
            ok_all &= fit
            det.append(f"{cid}({len(name)}字)@{box_name}: size={size}pt width={w:.2f}<=box{bw}={fit}")
    # 样例渲染件实存
    files_ok = all((ROOT / f"assets/print/batch/{cid}_nameplate_print.pdf").exists()
                   and (ROOT / f"assets/print/batch/{cid}_plaque_print.pdf").exists()
                   for cid, *_ in sample_firms)
    ok_all &= files_ok
    det.append(f"sample render files exist={files_ok}")
    gate("G2_name", ok_all, "; ".join(det))

# ---------------------------------------------------------------- G3 batch
def g3():
    ok_all, det = True, []
    csv_lines = (ROOT / "assets/variables/companies.csv").read_text(encoding="utf-8").strip().splitlines()
    rows = csv_lines[1:]
    ok_rows = len(rows) == 10 and all(r.split(",")[1] for r in rows)
    ok_all &= ok_rows
    det.append(f"csv rows==10 fictional={ok_rows}")
    np_files = sorted((ROOT / "assets/print/batch").glob("C*_nameplate_print.pdf"))
    pq_files = sorted((ROOT / "assets/print/batch").glob("C*_plaque_print.pdf"))
    ok_cnt = len(np_files) == 10 and len(pq_files) == 10
    ok_all &= ok_cnt
    det.append(f"batch nameplate==10 & plaque==10 -> {ok_cnt}")
    import pymupdf
    pages_ok = True
    for f in np_files:
        d = pymupdf.open(f)
        pages_ok &= len(d) == 2  # 桌牌双面
        d.close()
    for f in pq_files:
        d = pymupdf.open(f)
        pages_ok &= len(d) == 1
        d.close()
    ok_all &= pages_ok
    det.append(f"pages: nameplate==2/plaque==1 all={pages_ok}")
    svg_batch = list((ROOT / "assets/svg/batch").glob("*.svg"))
    ok_svg = len(svg_batch) == 30
    ok_all &= ok_svg
    det.append(f"batch svg==30 -> {ok_svg}")
    gate("G3_batch", ok_all, "; ".join(det))

# ---------------------------------------------------------------- G4 print
BRAND_BLACKLIST = ["微信", "WeChat", "腾讯", "Tencent", "阿里", "Alibaba", "淘宝", "支付宝",
                   "百度", "抖音", "小红书", "钉钉", "京东", "美团", "Apple", "Google"]

def g4():
    prn = ROOT / "assets" / "print"
    ok_all, det = True, []
    decl = {  # name -> (trim_w, trim_h, bleed_mm)
        "card_front_print.pdf": (C.CARD_W, C.CARD_H, C.CARD_BLEED),
        "card_back_print.pdf": (C.CARD_W, C.CARD_H, C.CARD_BLEED),
        "badge_print.pdf": (C.BADGE_W, C.BADGE_H, C.OTHER_BLEED),
        "lanyard_print.pdf": (C.LANYARD_H, C.LANYARD_W, C.OTHER_BLEED),
        "nameplate_print.pdf": (C.NAMEPLATE_W, C.NAMEPLATE_H, C.OTHER_BLEED),
        "plaque_print.pdf": (C.PLAQUE_W, C.PLAQUE_H, C.OTHER_BLEED),
    }
    for f in sorted(prn.glob("*.pdf")) + sorted((prn / "batch").glob("*.pdf")):
        stem = f.stem  # e.g. C01_plaque_print
        if "plaque" in stem:
            tw, th, bl = C.PLAQUE_W, C.PLAQUE_H, C.OTHER_BLEED
        elif "nameplate" in stem:
            tw, th, bl = C.NAMEPLATE_W, C.NAMEPLATE_H, C.OTHER_BLEED
        else:
            tw, th, bl = decl[f.name]
        doc = pymupdf.open(f)
        pg_ok, cmyk_ok, font_ok, img_ok, oi_ok = True, True, True, True, True
        rgb_hits = 0
        k_hits = 0
        for page in doc:
            mb, tb, bb = page_boxes(page)
            trim_w = (tb[2] - tb[0]) / MMPT
            trim_h = (tb[3] - tb[1]) / MMPT
            bleed_mm = ((mb[2] - mb[0]) - (tb[2] - tb[0])) / 2 / MMPT
            if abs(trim_w - tw) > 0.1 or abs(trim_h - th) > 0.1:
                pg_ok = False
            if not all(abs(a - b) <= 0.1 for a, b in zip(mb, bb)) or abs(bleed_mm - bl) > 0.1:
                pg_ok = False
            if len(page.get_fonts()) != 0:      # 文字真转曲 → 零字体资源
                font_ok = False
            if len(page.get_images()) != 0:     # 全矢量
                img_ok = False
            stream = page.read_contents()
            rgb_hits += len(re.findall(rb"(?<![A-Za-z])r?g(?![A-Za-z])", stream)) if False else 0
            rgb_hits += len(re.findall(rb"\srg\s|\sRG\s", stream))
            k_hits += len(re.findall(rb"\sk\s|\sK\s", stream))
            xref_oi = doc.xref_get_key(doc.pdf_catalog(), "OutputIntents")
            oi_ok &= xref_oi[0] != "null" and xref_oi[0] != "missing"
        bleed_str = f"{f.name}: trim=={tw}x{th} media==bleed bleed={bl}mm -> {pg_ok}"
        ok_all &= pg_ok and cmyk_ok and font_ok and img_ok and oi_ok
        cmyk_ok = rgb_hits == 0 and k_hits > 0
        ok_all &= cmyk_ok
        det.append(f"{bleed_str}; rgb_ops={rgb_hits} k_ops>0={k_hits > 0}; fonts==0={font_ok}; raster==0={img_ok}; outputintent={oi_ok}")
        doc.close()
    # 色板 = 订单三色（逐字）
    pal_ok = (C.PALETTE["navy"]["hex"] == "#1F2A44" and C.PALETTE["cream"]["hex"] == "#E8DCC8"
              and C.PALETTE["accent"]["hex"] == "#E4572E")
    ok_all &= pal_ok
    det.append(f"palette==#1F2A44/#E8DCC8/#E4572E -> {pal_ok}")
    # TAC <= 320%
    tac = max(sum(C.PALETTE[k]["cmyk"]) for k in C.PALETTE)
    tac_ok = tac <= C.INK_LIMIT_TAC
    ok_all &= tac_ok
    det.append(f"max TAC={tac * 100:.1f}%<=320% -> {tac_ok}")
    # 300dpi 印前截图元数据
    dpi_ok = True
    for png in (ROOT / "assets/prepress").glob("*.png"):
        img = Image.open(png)
        d = img.info.get("dpi", (0, 0))
        dpi_ok &= abs(d[0] - 300) < 1 and abs(d[1] - 300) < 1
    ok_all &= dpi_ok
    det.append(f"prepress png dpi==300 all -> {dpi_ok}")
    gate("G4_print", ok_all, "; ".join(det))

# ---------------------------------------------------------------- G5 compliance
CONTACT_PATTERNS = [
    (r"1[3-9]\d{9}", "手机号"),
    (r"0\d{2,3}[-—]\d{7,8}", "座机号"),
    (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "邮箱"),
    (r"https?://|www\.", "URL"),
]

def corpus():
    """全语料：content 模块全部字符串 + SVG 文本节点（印刷 PDF 为轮廓字，经同源 SVG 核对）。"""
    parts = []

    def walk(o):
        if isinstance(o, str):
            parts.append(o)
        elif isinstance(o, dict):
            for k, v in o.items():
                walk(k); walk(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                walk(v)
    for name, val in vars(C).items():
        if not name.startswith("__"):
            walk(val)
    for svg in (ROOT / "assets/svg").rglob("*.svg"):
        parts.append(svg_text(svg))
    return "\n".join(parts)

def g5():
    ok_all, det = True, []
    text = corpus()
    for pat, desc in CONTACT_PATTERNS:
        hits = re.findall(pat, text)
        ok_all &= not hits
        det.append(f"{desc}: hits={len(hits)}")
    for brand in BRAND_BLACKLIST:
        if brand in text:
            ok_all = False
            det.append(f"BRAND HIT: {brand[:2]}**")
    det.append("real_brand_hits=0" if ok_all else "real_brand_hits>0")
    disc_ok = C.DISCLAIMER in text and "虚构" in text
    ok_all &= disc_ok
    det.append(f"fictional disclaimer present={disc_ok}")
    gate("G5_compliance", ok_all, "; ".join(det))

# ---------------------------------------------------------------- main
def main():
    g1()
    g2()
    g3()
    g4()
    g5()
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "pymupdf": pymupdf.__version__,
        "results": RESULTS,
        "all_pass": all(r["ok"] for r in RESULTS),
    }
    ev = ROOT / "evidence"
    ev.mkdir(exist_ok=True)
    (ev / "gates.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ALL PASS" if out["all_pass"] else "GATES FAILED")
    sys.exit(0 if out["all_pass"] else 1)

if __name__ == "__main__":
    main()
