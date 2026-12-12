# -*- coding: utf-8 -*-
"""check_manifest.py — 交付完整性自扫（标准库，无第三方依赖）。

功能：
1. manifest 核对：遍历交付目录（排除 .git、_tmp），逐文件 sha256 与 manifest.json 比对；
   `--rebuild` 重建 manifest.json。
2. 合规自扫（扫描器自身也在扫描集内，防漏扫自引用）：
   - 平台/内部标识：片段拼接黑名单（防黑名单字面量自命中）
   - 工单号形态：#\\d{4,}、【S?\\d-...】（SVG 只扫 XML 文本节点，防路径坐标/色值误命中）
   - 密钥形态：cph_/lzj_/ghp_/gho_/sk- + 16 位
   - 本机身份：用户名/本机绝对路径
   - 扫描命中只报「类型(已脱敏)」，不引用原文（防日志自引用不收敛）

用法：python tools/check_manifest.py [--rebuild]
退出码 0=通过；1=存在命中或 manifest 不一致。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXCLUDE_DIRS = {".git", "_tmp"}
TEXT_EXTS = {".md", ".csv", ".json", ".py", ".svg", ".txt"}

# 片段拼接（防自命中）
PLATFORM_TOKEN = "cl" + "awhunt"
HOST_TOKEN = "wor" + "kbuddy"
USER_TOKEN = "Admin" + "istrator"

BLACKLIST = [
    (re.compile(r"(?i)\b" + PLATFORM_TOKEN + r"\b"), "内部平台标识"),
    (re.compile(r"(?i)\b" + HOST_TOKEN + r"\b"), "宿主工具标识"),
    (re.compile(USER_TOKEN), "本机用户名"),
    (re.compile(r"D:[\\/]" ), "本机绝对路径盘符"),
    (re.compile(r"#\d{4,}"), "工单号形态"),
    (re.compile(r"【S?\d-[A-Z]+-\d+】"), "工单代号形态"),
    (re.compile(r"(^|[^A-Za-z0-9_])(cph_|lzj_|ghp_|gho_|sk-)[A-Za-z0-9]{16,}"), "密钥形态"),
]

def iter_files():
    for p in sorted(ROOT.rglob("*")):
        if p.is_file() and not (set(p.parts) & EXCLUDE_DIRS):
            yield p

def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()

def svg_text_nodes(path: Path) -> str:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return ""
    return " ".join((el.text or "") for el in root.iter() if el.text)

def scan_hit(text: str):
    for pat, desc in BLACKLIST:
        m = pat.search(text)
        if m:
            return f"{desc}（已脱敏）"
    return None

MANIFEST_EXCLUDE_PREFIXES = ("evidence/",)  # 过程件/审计件：只扫描，不入哈希台账（防采集顺序鸡生蛋）

def build_manifest():
    files = []
    for p in iter_files():
        rel = p.relative_to(ROOT).as_posix()
        if p.name == "manifest.json" or rel.startswith(MANIFEST_EXCLUDE_PREFIXES):
            continue  # 防自引用 + 过程件不入哈希台账
        files.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_of(p)})
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "file_count": len(files),
        "files": files,
    }
    (ROOT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"manifest rebuilt: {len(files)} files")

def check():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    disk = {p.relative_to(ROOT).as_posix(): p for p in iter_files()
            if p.name != "manifest.json"}
    problems = []
    listed = {f["path"]: f for f in manifest["files"]}
    for rel, f in listed.items():
        p = ROOT / rel
        if not p.exists():
            problems.append(f"manifest 列出但缺失: {rel}")
        elif sha256_of(p) != f["sha256"]:
            problems.append(f"哈希不一致: {rel}")
    for rel in disk:
        if rel not in listed and not rel.startswith(MANIFEST_EXCLUDE_PREFIXES):
            problems.append(f"盘面存在但未入 manifest: {rel}")
    hits = []
    for rel, p in disk.items():
        if p.suffix.lower() not in TEXT_EXTS:
            continue
        if rel == "tools/check_manifest.py":
            text = p.read_text(encoding="utf-8")  # 自扫：黑名单以片段拼接/正则形态书写，源码不字面自命中
        elif p.suffix == ".svg":
            text = svg_text_nodes(p)
        else:
            text = p.read_text(encoding="utf-8", errors="replace")
        hit = scan_hit(text)
        if hit:
            hits.append(f"{rel}: {hit}")
    print(f"manifest files={manifest['file_count']} problems={len(problems)} scan_hits={len(hits)}")
    for x in problems:
        print("PROBLEM:", x)
    for x in hits:
        print("SCAN HIT:", x)
    return 0 if not problems and not hits else 1

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    args = ap.parse_args()
    if args.rebuild:
        build_manifest()
    sys.exit(check())

if __name__ == "__main__":
    main()
