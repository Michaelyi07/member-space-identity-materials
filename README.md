# Member Identity Materials — 会员身份标识物料模板集

会员空间平台（虚构项目背景）新会员入驻身份标识物料：会员卡/门禁卡正背面、三类胸卡（会员/员工/访客）与挂绳纹样、三角桌牌、企业铭牌——模板 + 印刷文件 + 10 家虚构公司批量样例 + 可编辑矢量源 + 材质工艺规范 + 自动化验证闸。

> 全部内容为虚构示例，不含任何真实企业或个人信息；交付内容不含任何客户名。
> GitHub 仓库地址中的账户名为发布账号标识（平台交付标准要求公开仓库+正文写明地址），非交付内容人名。

## 交付物清单

| 类别 | 路径 | 内容 |
|---|---|---|
| 可编辑矢量源 | `assets/svg/` | 卡面正/背（模板+3 档样张）、三类胸卡、挂绳纹样、桌牌面A/B、铭牌模板 + 批量 30 件 |
| 印刷 PDF（CMYK） | `assets/print/` | card_front/card_back（出血 2mm）、badge/lanyard/nameplate/plaque（出血 3mm）；批量子目录 20 文件 |
| 批量样例 | `assets/print/batch/` | 10 家虚构公司 × (桌牌 2 面版 + 铭牌) = 20 个印刷文件 |
| 印前截图 | `assets/prepress/` | 全部印刷页 300dpi PNG（分辨率证据） |
| 变量表 | `assets/variables/companies.csv` | 10 家虚构公司（含 2/10/20 字样例） |
| 规范文档 | `docs/spec_sheet.md` | 材质、后道工艺、页框/出血/TAC/字体口径 |
| 验证记录 | `docs/verification_log.md` | 真实运行命令与原始输出、环境与版本 |
| 验证闸结果 | `evidence/gates.json` | G1–G5 五道断言闸逐条结果 |
| 文件台账 | `manifest.json` | 全部交付文件 sha256 台账 |

## 设计口径（对应验收标准）

1. **会员卡 85.5×54 mm，3 档等级颜色+图形双区分**：基础会员（米色+圆形）/ 进阶会员（藏青+三角）/ 尊享会员（橘红+方形）；正面=文字标 logo「会员空间平台」+企业名变量+等级章+有效期变量；背面=5 行占位使用说明+二维码占位。
2. **企业名 2–20 字自适应不溢出**：`fit_name_size()` 以字库实测字距（hmtx advance）收缩字号至入盒，越界输入被 `validate_name()` 拒绝；2 字（栖云）/10 字/20 字样例均在批量输出中实存（C01/C09/C10）。
3. **10 家虚构公司批量**：`companies.csv`（真读表驱动，`load_companies()` 逐行校验 char_count/tier/valid_until）→ 10 桌牌（各 2 面）+ 10 铭牌印刷文件。
4. **出血符合规格（卡 2mm，其余 3mm）+ 材质工艺注明**：全部印刷 PDF TrimBox=成品尺寸、MediaBox=BleedBox=成品+出血（断言锚声明值）；材质与工艺见 `docs/spec_sheet.md`。

## 构建与验证（ reproduction 步骤）

环境：Python 3.13.14 / Windows 10（依赖见 `evidence/env_versions.txt`；仅需 reportlab、pymupdf、pillow、fonttools）。字体与 ICC 源可用环境变量覆盖：`NOTOSANS_SC_VF`（Noto Sans SC 可变字体路径）、`SWOP_ICC_PATH`（CMYK ICC 路径）；非 Windows 环境复现时需指向本机等价文件。

```bash
python -m venv <venv> && <venv>/Scripts/python -m pip install reportlab pymupdf pillow fonttools
# 1) 字体子集（从系统 Noto Sans SC VF 实例化 400/500/700 并按文案字符集裁剪）
<venv>/python tools/fonts_build.py
# 2) 全量构建：SVG + CMYK 印刷 PDF（含页框/OutputIntent 后处理）+ 300dpi 印前截图
<venv>/python tools/build_all.py
# 3) 五道验证闸（G1 卡面/G2 名称自适应/G3 批量/G4 印刷口径/G5 合规）
<venv>/python tools/verify_gates.py
# 4) 文件台账核对 + 合规自扫
<venv>/python tools/check_manifest.py
```

预期终态：步骤 2 输出 `BUILD OK`；步骤 3 逐闸 `[PASS]` 且终行 `ALL PASS`（原始输出见 `docs/verification_log.md`）；步骤 4 退出码 0。

## Verification vs rebuild — 依赖边界

- **验收验证完全离线可跑**：verify_gates.py 与 check_manifest.py 只读仓库内文件（字体已随仓库交付于 `assets/fonts/`，闸口直接读取已交付的印刷 PDF/SVG），零 ICC 依赖、零系统字体依赖、零网络调用。
- **仅重新生成印刷 PDF**（build_all.py 步骤 2 的 OutputIntent 后处理）需要一个 CMYK ICC：环境变量 `SWOP_ICC_PATH` 提供路径（默认指向 Windows 系统 ICC；非 Windows 指向本机任一 GTS_PDFX 兼容 profile）。
- **仅重新裁剪字体子集**（fonts_build.py）需要 Noto Sans SC 可变字体：环境变量 `NOTOSANS_SC_VF`。
- 字体与 ICC 默认路径均为可被环境变量覆盖的缺省值（配置自环境变量读取，与本项目统一技术约定一致）。

## 字体许可

Noto Sans SC，SIL Open Font License 1.1（可商用）；仓库内仅含按交付文案字符集子集化的三个字重（各 ~161KB），OFL 允许再分发。

## 印刷 PDF 口径说明

印刷 PDF 为 PDF 1.4 + GTS_PDFX OutputIntent（US Web Coated SWOP，N=4 CMYK）+ 纯 DeviceCMYK 内容流；未做完整 PDF/X-4 认证（验收标准第 4 条要求的口径为 CMYK + 出血，已逐页断言满足）。

## 目录结构

```
assets/fonts/     Noto Sans SC 400/500/700 子集（TTF）
assets/svg/       可编辑矢量源（活字）+ batch/ 批量 30 件
assets/print/     CMYK 印刷 PDF + batch/ 批量 20 文件
assets/prepress/  300dpi 印前截图（43 张）
assets/variables/ companies.csv 变量表
docs/             spec_sheet.md / verification_log.md
evidence/         gates.json / env_versions.txt
tools/            content.py(单一正源) / fonts_build.py / build_all.py / verify_gates.py / check_manifest.py
```
