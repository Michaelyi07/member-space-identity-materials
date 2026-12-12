# verification_log — 真实运行记录

> 本文件记录交付验证的真实执行：命令、原始输出、环境与版本。原始完整输出（未删节）见 `evidence/verification_raw_output.txt`；五道闸逐条 JSON 结果见 `evidence/gates.json`；依赖版本清单见 `evidence/env_versions.txt`。

## 一、环境与版本

| 项 | 值 |
|---|---|
| OS | Windows-10-10.0.19045-SP0 |
| Python | 3.13.14（独立 venv） |
| reportlab | 5.1.3 |
| pymupdf | 2.2 |
| fontTools | 4.69.1 |
| pillow | 13.0.0 |
| 运行日期 | 2026-12-12 |

## 二、执行序列与原始输出

以下命令在交付仓库根目录执行（`<venv-python>` 为 venv 内 python）。原始输出逐字节存于 `evidence/verification_raw_output.txt`，关键摘录如下（省略号处为长行截断，完整内容以原始文件为准）。

### 1. 字体子集构建

```text
$ <venv-python> tools/fonts_build.py
charset chars=587
NotoSansSC-400.ttf  210KB  ok
NotoSansSC-500.ttf  210KB  ok
NotoSansSC-700.ttf  210KB  ok
```

### 2. 全量构建（SVG + CMYK 印刷 PDF + 300dpi 印前截图）

```text
$ <venv-python> tools/build_all.py
BUILD OK
```

产出（实盘清点）：SVG 矢量源 43 件（模板 13 + 批量 30）、印刷 PDF 26 件（模板 6 + 批量 20）、300dpi 印前截图 43 张、变量表 CSV 1 份。

### 3. 五道验证闸

```text
$ <venv-python> tools/verify_gates.py
[PASS] G1_card: card_front_print.pdf: trim=85.50x54.00mm==85.5x54.0=True; media==bleed(±0.1pt)=True; ... tiers==3 dual-coded: colors=['cream','navy','accent'] distinct=3; shapes=['circle','triangle','square'] distinct=3 -> True; back notices=5 in[3,5]=True; qr_placeholder=True; front_vars=True; label=True
[PASS] G2_name: len=1 rejected=True; len=21 rejected=True; AC2 samples ['C01','C09','C10'] lens=[2,10,20]==[2,10,20]=True; C01(2字)@nameplate: size=26.0pt width=18.34<=box120.0=True; C09(10字)@nameplate: size=26.0pt width=91.72<=box120.0=True; C10(20字)@nameplate: size=17.0pt width=119.94<=box120.0=True; ... sample render files exist=True
[PASS] G3_batch: csv rows==10 fictional=True; batch nameplate==10 & plaque==10 -> True; pages: nameplate==2/plaque==1 all=True; batch svg==30 -> True
[PASS] G4_print: card_front_print.pdf: trim==85.5x54.0 media==bleed bleed=2.0mm -> True; rgb_ops=0 k_ops>0=True; fonts==0=True; raster==0=True; outputintent=True; ... C10_plaque_print.pdf: trim==300.0x100.0 media==bleed bleed=3.0mm -> True; ...; palette==#1F2A44/#E8DCC8/#E4572E -> True; max TAC=165.9%<=320% -> True; prepress png dpi==300 all -> True
[PASS] G5_compliance: 手机号: hits=0; 座机号: hits=0; 邮箱: hits=0; URL: hits=0; real_brand_hits=0; fictional disclaimer present=True
ALL PASS
```

（G4 逐文件段共 26 段全部 True，完整内容见原始输出文件。）

### 4. 文件台账核对 + 合规自扫

```text
$ <venv-python> tools/check_manifest.py
manifest files=126 problems=0 scan_hits=0
```

## 三、验收标准 → 证据对照

| 验收标准 | 证据（命令/产物） |
|---|---|
| 1. 会员卡 85.5×54mm，3 档以颜色+图形区分 | G1（TrimBox 数值断言锚声明值 85.5×54；3 档颜色集合与图形集合各自互异）；卡面 3 档样张 `assets/print/card_front_print.pdf` p2–p4 |
| 2. 企业名 2–20 字自适应不溢出（含 2/10/20 字样例） | G2（1 字/21 字输入被拒绝；2/10/20 字样例在卡/胸卡/桌牌/铭牌四类盒宽下实测字距宽度 ≤ 盒宽；样例批量渲染件实存 C01/C09/C10） |
| 3. 10 家虚构公司批量桌牌+铭牌 | G3（CSV 10 行真读驱动；`assets/print/batch/` 10 桌牌（各 2 面）+10 铭牌；SVG 30 件对应） |
| 4. 出血卡 2mm 其余 3mm，材质工艺注明 | G4（26 个印刷 PDF 逐页断言：TrimBox==声明成品尺寸、(MediaBox−TrimBox)/2==2mm(卡)/3mm(其余)、MediaBox==BleedBox）；材质与工艺表 `docs/spec_sheet.md` |

## 四、口径说明

- 印刷 PDF 文字为字形轮廓（真转曲）：G4 断言每个印刷 PDF 页面字体资源数 ==0；文本语料核对经同源 SVG 文本节点（G5），SVG 与 PDF 由同一元素模型发射。
- 「300 dpi」口径：交付物全矢量（G4 断言零栅格对象），分辨率无关；分辨率证据由 `assets/prepress/` 印前截图 PNG 元数据 dpi=(300,300) 承载（G4 断言）。
- 印前截图为 RGB 预览（供核对版式），印刷色以印刷 PDF 的 DeviceCMYK 数值 + SWOP OutputIntent 为准；此差异已在 spec_sheet 第二节注明。
- 字体/ICC 源路径可用环境变量 `NOTOSANS_SC_VF` / `SWOP_ICC_PATH` 覆盖（默认为 Windows 系统字体与系统 ICC）。
