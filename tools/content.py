# -*- coding: utf-8 -*-
"""content.py — 会员身份标识物料 单一内容正源：色板、文案、规格、变量表。

订单原词逐字保留（E233/E289）：会员空间平台 / 会员卡 / 门禁卡 / 胸卡 / 挂绳 /
桌牌 / 企业铭牌 / 会员 / 员工 / 访客 / 二维码占位 / 出血 / 有效期 / 批量生成。
全部文案与公司名虚构，无价格、无真实品牌/人名/联系方式/URL。
"""
from __future__ import annotations

# ---------------------------------------------------------------- units
MM = 1.0
PT = 0.352778  # 1pt in mm

# ---------------------------------------------------------------- palette
# cmyk 以 0..1 记；TAC = c+m+y+k（<=320% 约束在 verify_gates 校验）
PALETTE = {
    "navy":   {"hex": "#1F2A44", "cmyk": (0.544, 0.382, 0.0, 0.733)},   # 主色 #1F2A44
    "cream":  {"hex": "#E8DCC8", "cmyk": (0.0, 0.052, 0.138, 0.090)},   # 辅色 #E8DCC8
    "accent": {"hex": "#E4572E", "cmyk": (0.0, 0.618, 0.798, 0.106)},   # 强调色 #E4572E
    "paper":  {"hex": "#FFFFFF", "cmyk": (0.0, 0.0, 0.0, 0.0)},
    "ink":    {"hex": "#2B2B2B", "cmyk": (0.0, 0.0, 0.0, 0.83)},        # 正文黑（单 K）
}
TINTS = {  # (基色, tint 系数, 白纸成色 hex)
    "navy_t12":  ("navy", 0.12, "#E3E5EA"),
    "navy_t25":  ("navy", 0.25, "#C5CAD6"),
    "cream_t50": ("cream", 0.50, "#F3EFE4"),
    "accent_t10": ("accent", 0.10, "#FAF0EC"),
}

def tint_cmyk(color: str, k: float) -> tuple:
    c, m, y, kk = PALETTE[color]["cmyk"]
    return (c * k, m * k, y * k, kk * k)

# ---------------------------------------------------------------- fonts
FONT_FAMILY = "Noto Sans SC"
FONT_FILES = {
    400: "assets/fonts/NotoSansSC-400.ttf",
    500: "assets/fonts/NotoSansSC-500.ttf",
    700: "assets/fonts/NotoSansSC-700.ttf",
}
FONT_LICENSE = "SIL Open Font License 1.1（可商用开源中文黑体）"

LABEL = "会员空间平台"          # 占位文字标 logo（订单原词）
DISCLAIMER = "本模板全部内容为虚构示例，不含任何真实企业或个人信息"

# ---------------------------------------------------------------- 规格尺寸（mm）
CARD_W, CARD_H = 85.5, 54.0      # 会员卡/门禁卡（ISO/IEC 7810 ID-1）
CARD_BLEED = 2.0                 # 卡类出血 2mm（订单明文）
BADGE_W, BADGE_H = 54.0, 85.5    # 胸卡竖版
LANYARD_W, LANYARD_H = 20.0, 900.0   # 挂绳纹样：宽 20mm
NAMEPLATE_W, NAMEPLATE_H = 200.0, 80.0   # 三角桌牌每面
PLAQUE_W, PLAQUE_H = 300.0, 100.0        # 企业铭牌
OTHER_BLEED = 3.0                # 除卡外出血 3mm（订单明文）

# ---------------------------------------------------------------- 会员等级（3 档：颜色+图形双区分）
# color: 档位专属颜色；shape: 档位专属图形（圆/三角/方）——双编码，不只靠颜色
TIERS = [
    {"key": "t1", "name": "基础会员", "color": "cream", "shape": "circle", "chip_border": "navy"},
    {"key": "t2", "name": "进阶会员", "color": "navy",  "shape": "triangle", "chip_border": None},
    {"key": "t3", "name": "尊享会员", "color": "accent", "shape": "square", "chip_border": None},
]

# ---------------------------------------------------------------- 胸卡三类（色条+文字双区分）
BADGE_TYPES = [
    {"key": "member",  "label": "会员", "bar": "navy",  "bar_text": "paper"},
    {"key": "staff",   "label": "员工", "bar": "accent", "bar_text": "paper"},
    {"key": "visitor", "label": "访客", "bar": "cream", "bar_text": "navy"},
]

# ---------------------------------------------------------------- 卡背面使用说明（3–5 行占位）
CARD_NOTICES = [
    "使用说明一：仅限会员企业本人使用。",
    "使用说明二：入场请出示本卡。",
    "使用说明三：权限以会员等级为准。",
    "使用说明四：遗失请至前台挂失补办。",
    "使用说明五：到期请及时办理续期。",
]
QR_NOTE = "扫码进入会员门户（二维码占位）"

# ---------------------------------------------------------------- 名称自适应
NAME_MIN_CHARS, NAME_MAX_CHARS = 2, 20     # 订单明文 2–20 字
NAME_BASE_SIZE_PT = 26.0                    # 桌牌/铭牌企业名基准字号
NAME_MIN_SIZE_PT = 8.0                      # 收缩下限

def validate_name(name: str) -> str:
    """企业名 2–20 字硬闸：越界抛 ValueError（拒绝，非截断）。"""
    n = len(name)
    if not (NAME_MIN_CHARS <= n <= NAME_MAX_CHARS):
        raise ValueError(f"company name length {n} out of range [{NAME_MIN_CHARS},{NAME_MAX_CHARS}]")
    return name

# ---------------------------------------------------------------- 10 家虚构公司变量表
# （C09=10 字、C10=20 字、C01=2 字，覆盖 AC2 的 2/10/20 字样例）
COMPANIES = [
    ("C01", "栖云", "基础会员", "2027-12-31"),
    ("C02", "星野文创", "进阶会员", "2027-06-30"),
    ("C03", "沧澜智造", "基础会员", "2027-03-31"),
    ("C04", "长风数字科技", "进阶会员", "2027-09-30"),
    ("C05", "示例科技有限公司", "尊享会员", "2027-12-31"),
    ("C06", "青衡会计师事务所", "进阶会员", "2027-05-31"),
    ("C07", "样本生物（虚构）", "基础会员", "2027-08-31"),
    ("C08", "华章展览服务", "尊享会员", "2027-11-30"),
    ("C09", "示例数联科技有限公司", "进阶会员", "2027-04-30"),
    ("C10", "示例华彩纵横文化科技发展集团联合有限公司", "尊享会员", "2027-10-31"),
]

CSV_HEADER = "company_id,company_name,tier,valid_until,logo_note,char_count"

def csv_rows() -> list[str]:
    return [",".join([cid, name, tier, vu, "LOGO占位", str(len(name))])
            for cid, name, tier, vu in COMPANIES]

# ---------------------------------------------------------------- 材质与工艺（spec_sheet 数据正源）
MATERIALS = [
    ("会员卡/门禁卡", "350g PVC/PET 复合卡料", "四色胶印 CMYK；哑光覆膜 + 标志位局部 UV；卡面圆角 R3"),
    ("胸卡", "250g 合成纸（防水）", "四色胶印 CMYK；哑光覆膜；右上角打圆孔 ø5mm 配挂绳"),
    ("挂绳", "20mm 涤纶织带", "单面丝印重复文字标；涤纶锁扣 + 金属挂钩"),
    ("三角桌牌", "3mm 亚克力/PVC 板", "双面 UV 印刷；V 型折弯（或两面对粘）；成品立式等腰三角"),
    ("企业铭牌", "拉丝铝板 / 不锈钢板", "蚀刻填漆（主色）或 UV 直印；四角沉头螺丝孔"),
]
INK_LIMIT_TAC = 3.2  # 320%

# ---------------------------------------------------------------- 虚构层级样张有效期
SAMPLE_VALID_UNTIL = "2027-12-31"
SAMPLE_COMPANY = "示例科技有限公司"   # 订单原文点名风格
