#!/usr/bin/env python3
"""Fetch/unpack a new Wuwa Tappo CN release, diff assets & features, check patch drift, and draft reports."""

from __future__ import annotations

import argparse
from update_report import validate_report, version_report
import ast
import base64
from datetime import datetime, timezone, timedelta
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import urllib.parse
import urllib.request


MAC_ROOT = Path(__file__).resolve().parents[1]
HOST_URL = "https://mc-wuwatappo.kurogames-global.com/app/json-host/latest_host.json"

ROUTE_RE = re.compile(r'\{path:"([^"\n]+)",name:"([^"\n]+)"')
API_RE = re.compile(r"""["'`](/?api/[a-zA-Z0-9_./-]+)["'`]""")
PLUGIN_RE = re.compile(r"""["'`](plugin:[a-zA-Z0-9_:|.-]+)["'`]""")
SOCKET_RE = re.compile(r'\.(?:on|off|emit)\("([a-zA-Z0-9_:-]{1,32})"\)')
CMD_RE = re.compile(r'\b[A-Za-z_$][\w$]{0,24}\("([a-z][a-z0-9]*(?:_[a-z0-9]+)+)"(?:,|\))')
APP_EVENT_RE = re.compile(r"""["'`]((?:tray|cat|pet|room|desktop|login|macos)-[a-z0-9-]+)["'`]""")
I18N_RE = re.compile(r'\b([a-z][a-z0-9_]{3,})(\$\d+)="([^"\n\\]{1,140})"')
ZH_ANCHOR_RE = re.compile(r'\b(?:setting_title|rooms_title)(\$\d+)="(?:设置|联机房间)"')
DATA_URI_RE = re.compile(r"data:image/([^;\s,\"')]+);base64,([A-Za-z0-9+/=]+)")
SOCKET_NOISE = {
    "decoded", "error", "open", "packet", "close", "poll", "pollComplete", "drain",
    "success", "data", "flush", "upgrading", "upgrade", "upgradeError", "heartbeat",
    "pong", "message", "handshake", "ping", "packetCreate", "connecting", "disconnect",
    "connect", "connect_error", "reconnect", "reconnect_attempt", "reconnect_error",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def logical_name(rel_path: str) -> str:
    return re.sub(r"-[A-Za-z0-9_-]{8}(\.[a-z0-9]+)$", r"\1", rel_path, flags=re.IGNORECASE)


def fetch_latest_installer(dest_dir: Path) -> tuple[str, Path, str]:
    host_url = f"{HOST_URL}?v={int(datetime.now(timezone.utc).timestamp() * 1000)}"
    with urllib.request.urlopen(host_url, timeout=20) as resp:
        manifest_url = json.loads(resp.read().decode("utf-8"))["url"]
    with urllib.request.urlopen(manifest_url, timeout=20) as resp:
        manifest = json.loads(resp.read().decode("utf-8"))
    version = manifest["version"].lstrip("v")
    pkg_url = manifest["platforms"]["windows-x86_64"]["url"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(urllib.parse.urlsplit(pkg_url).path).name or f"WuwaTappo-cn_{version}_x64-setup.exe"
    out_path = dest_dir / filename
    print(f"Downloading CN {version} from {pkg_url} ...")
    hasher = hashlib.sha256()
    with urllib.request.urlopen(pkg_url, timeout=300) as resp, out_path.open("wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
            out.write(chunk)
    data = out_path.read_bytes()
    if data[:2] != b"MZ":
        raise ValueError("Downloaded file does not have MZ executable header")
    expected_sha = manifest["platforms"]["windows-x86_64"].get("sha256")
    actual_sha = hasher.hexdigest()
    if expected_sha and expected_sha.lower() != actual_sha:
        raise ValueError(f"Installer SHA-256 mismatch: expected {expected_sha}, got {actual_sha}")
    return version, out_path, pkg_url


def parse_pe(data: bytes) -> dict:
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError("Invalid PE header")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe : pe + 4] != b"PE\0\0":
        raise ValueError("Invalid PE signature")
    num_sec = struct.unpack_from("<H", data, pe + 6)[0]
    opt_sz = struct.unpack_from("<H", data, pe + 20)[0]
    opt_off = pe + 24
    magic = struct.unpack_from("<H", data, opt_off)[0]
    is64 = magic == 0x20B
    image_base = struct.unpack_from("<Q", data, opt_off + 24)[0] if is64 else struct.unpack_from("<I", data, opt_off + 28)[0]
    tbl = opt_off + opt_sz
    sections = []
    for i in range(num_sec):
        off = tbl + 40 * i
        name = data[off : off + 8].split(b"\0")[0].decode("latin1")
        vsz, va, rsz, roff = struct.unpack_from("<IIII", data, off + 8)
        sections.append((name, va, max(vsz, rsz), roff, rsz))

    def rva_to_off(rva: int) -> int | None:
        for _, va, span, roff, rsz in sections:
            if va <= rva < va + span:
                pos = roff + (rva - va)
                if pos < roff + rsz:
                    return pos
        return None

    def va_to_off(va: int) -> int | None:
        return rva_to_off(va - image_base) if va >= image_base else None

    def off_to_va(off: int) -> int | None:
        for _, va, _, roff, rsz in sections:
            if roff <= off < roff + rsz:
                return image_base + va + (off - roff)
        return None

    rsrc = next((s for s in sections if s[0] == ".rsrc"), None)
    version_evidence = None
    description = ""
    if rsrc:
        r_end = min(len(data), rsrc[3] + rsrc[4])
        v_idx = data.find(struct.pack("<I", 0xFEEF04BD), rsrc[3], r_end)
        if v_idx >= 0:
            info = struct.unpack_from("<6I", data, v_idx)
            fv = ".".join(map(str, [info[2] >> 16, info[2] & 0xFFFF, info[3] >> 16, info[3] & 0xFFFF]))
            pv = ".".join(map(str, [info[4] >> 16, info[4] & 0xFFFF, info[5] >> 16, info[5] & 0xFFFF]))
            version_evidence = {"offset": hex(v_idx), "fileVersion": fv, "productVersion": pv}
            region = data[v_idx : min(r_end, v_idx + 4096)]
            for key in ("FileDescription", "ProductName"):
                pos = region.find(key.encode("utf-16le"))
                if pos >= 0:
                    chunk = region[pos : pos + 160].decode("utf-16le", "ignore").replace("\x00", " ")
                    description += " " + chunk

    # Parse PE imports
    imports: dict[str, list[str]] = {}
    dir_off = opt_off + (112 if is64 else 96)
    imp_rva, imp_sz = struct.unpack_from("<II", data, dir_off + 8)
    imp_off = rva_to_off(imp_rva) if imp_rva and imp_sz else None
    while imp_off is not None and imp_off + 20 <= len(data):
        ilt_rva, _, _, name_rva, iat_rva = struct.unpack_from("<IIIII", data, imp_off)
        if name_rva == 0:
            break
        imp_off += 20
        noff = rva_to_off(name_rva)
        if noff is None:
            continue
        dll = data[noff : data.find(b"\0", noff)].decode("ascii", "replace").lower()
        funcs = set()
        toff = rva_to_off(ilt_rva or iat_rva)
        while toff is not None:
            val = struct.unpack_from("<Q" if is64 else "<I", data, toff)[0]
            toff += 8 if is64 else 4
            if val == 0:
                break
            flag = (1 << 63) if is64 else 0x80000000
            if val & flag:
                funcs.add(f"#{val & 0xFFFF}")
            else:
                foff = rva_to_off(val & 0x7FFFFFFF)
                if foff is not None:
                    funcs.add(data[foff + 2 : data.find(b"\0", foff + 2)].decode("ascii", "replace"))
        imports[dll] = sorted(funcs)

    return {
        "is64": is64,
        "sections": sections,
        "va_to_off": va_to_off,
        "off_to_va": off_to_va,
        "versionEvidence": version_evidence,
        "description": description.lower(),
        "imports": imports,
    }


def find_tauri_table(data: bytes, pe_info: dict) -> list[dict]:
    rdata = next((s for s in pe_info["sections"] if s[0] == ".rdata"), None)
    if not rdata:
        return []
    r_start, r_end = rdata[3], min(len(data), rdata[3] + rdata[4])
    stride = 8 if pe_info["is64"] else 4
    entry_sz = stride * 4
    fmt = "<QQQQ" if pe_info["is64"] else "<IIII"
    pat_fmt = "<QQ" if pe_info["is64"] else "<II"

    def valid(off: int) -> bool:
        if off < r_start or off + entry_sz > r_end:
            return False
        p_va, p_len, d_va, d_len = struct.unpack_from(fmt, data, off)
        if not (2 <= p_len <= 512 and 1 <= d_len <= 50 * 1024 * 1024):
            return False
        po = pe_info["va_to_off"](p_va)
        do = pe_info["va_to_off"](d_va)
        if po is None or do is None or po + p_len > len(data) or do + d_len > len(data):
            return False
        s = data[po : po + p_len]
        return s.startswith(b"/") and all(32 <= b < 127 for b in s)

    pos = r_start
    while pos < r_end:
        idx = data.find(b"/index.html", pos, r_end)
        if idx < 0:
            break
        pos = idx + 1
        tva = pe_info["off_to_va"](idx)
        if tva is None:
            continue
        t_idx = data.find(struct.pack(pat_fmt, tva, 11), r_start, r_end)
        if t_idx >= 0 and valid(t_idx):
            s = t_idx
            while valid(s - entry_sz):
                s -= entry_sz
            e = t_idx + entry_sz
            while valid(e):
                e += entry_sz
            if e - s >= entry_sz * 2:
                entries = []
                for off in range(s, e, entry_sz):
                    p_va, p_len, d_va, d_len = struct.unpack_from(fmt, data, off)
                    po = pe_info["va_to_off"](p_va)
                    do = pe_info["va_to_off"](d_va)
                    entries.append(
                        {
                            "path": data[po : po + p_len].decode("ascii"),
                            "compressedOffset": hex(do),
                            "compressedOffsetInt": do,
                            "compressedSize": d_len,
                        }
                    )
                return entries
    return []


def extract_tauri_with_node(exe_path: Path, entries: list[dict], frontend_dir: Path) -> list[dict]:
    frontend_dir.mkdir(parents=True, exist_ok=True)
    node_script = r"""
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
const crypto = require("crypto");
const [exePath, outDir, metaJson] = process.argv.slice(1);
const entries = JSON.parse(fs.readFileSync(metaJson, "utf8"));
const exe = fs.readFileSync(exePath);
const out = [];
for (const e of entries) {
  const dec = zlib.brotliDecompressSync(exe.subarray(e.compressedOffsetInt, e.compressedOffsetInt + e.compressedSize));
  const clean = e.path.replace(/^\/+/, "");
  const dest = path.resolve(outDir, clean);
  if (!dest.startsWith(path.resolve(outDir) + path.sep)) throw new Error("Unsafe path: " + e.path);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.writeFileSync(dest, dec);
  out.push({
    path: e.path,
    compressedOffset: e.compressedOffset,
    compressedSize: e.compressedSize,
    size: dec.length,
    sha256: crypto.createHash("sha256").update(dec).digest("hex"),
  });
}
process.stdout.write(JSON.stringify(out));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
        json.dump(entries, tf)
        tf_path = Path(tf.name)
    try:
        res = subprocess.run(
            ["node", "-e", node_script, str(exe_path), str(frontend_dir), str(tf_path)],
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(res.stdout)
    finally:
        tf_path.unlink(missing_ok=True)


def unpack_nsis_installer(installer_path: Path, out_dir: Path) -> tuple[Path, Path | None]:
    out_dir.mkdir(parents=True, exist_ok=True)
    data = installer_path.read_bytes()
    magic = b"\xef\xbe\xad\xdeNullsoftInst"
    idx = data.find(magic)
    if idx < 4:
        raise ValueError("NSIS magic not found in installer")
    hdr_start = idx - 4
    _, _, _, archive_len = struct.unpack_from("<I16sII", data, hdr_start)
    stream = data[hdr_start + 28 : min(len(data), hdr_start + archive_len)]
    props = stream[:5]
    lc = props[0] % 9
    rem = props[0] // 9
    lp = rem % 5
    pb = rem // 5
    dict_size = struct.unpack_from("<I", props, 1)[0]
    dec = lzma.LZMADecompressor(
        format=lzma.FORMAT_RAW,
        filters=[{"id": lzma.FILTER_LZMA1, "lc": lc, "lp": lp, "pb": pb, "dict_size": dict_size}],
    )
    buf = bytearray()
    pos = 5
    pe_blocks: list[tuple[bytes, dict, list[dict]]] = []

    def drain() -> None:
        off = 0
        while off + 4 <= len(buf):
            sz = struct.unpack_from("<I", buf, off)[0]
            if sz == 0:
                off += 4
                continue
            if off + 4 + sz > len(buf):
                break
            payload = bytes(buf[off + 4 : off + 4 + sz])
            off += 4 + sz
            if sz >= 1024 * 1024 and payload[:2] == b"MZ":
                pe = parse_pe(payload)
                tbl = find_tauri_table(payload, pe)
                pe_blocks.append((payload, pe, tbl))
        if off:
            del buf[:off]

    while pos < len(stream) and not dec.eof:
        chunk = stream[pos : min(len(stream), pos + 1024 * 1024)]
        pos += len(chunk)
        out = dec.decompress(chunk)
        if out:
            buf.extend(out)
            drain()
    drain()

    main_item = next((x for x in pe_blocks if x[2] and "uninstaller" not in x[1]["description"]), None)
    if not main_item:
        main_item = next((x for x in pe_blocks if "uninstaller" not in x[1]["description"]), pe_blocks[0])
    uninst_item = next((x for x in pe_blocks if x is not main_item and "uninstaller" in x[1]["description"]), None)

    main_path = out_dir / "WuwaTappo.exe"
    main_path.write_bytes(main_item[0])
    uninst_path = None
    if uninst_item:
        uninst_path = out_dir / "uninstall.exe"
        uninst_path.write_bytes(uninst_item[0])
    return main_path, uninst_path


def extract_feature_signals(frontend_dir: Path, pe_imports: dict[str, list[str]]) -> dict:
    assets_dir = frontend_dir / "assets"
    routes, apis, plugins, sockets, cmds, events = set(), set(), set(), set(), set(), set()
    i18n: dict[str, str] = {}
    bundles: dict[str, str] = {}
    inline_hashes: set[str] = set()
    media_files: dict[str, str] = {}

    for p in sorted(frontend_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(frontend_dir).as_posix()
        data = p.read_bytes()
        if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif", ".woff2", ".ico"}:
            media_files[logical_name(rel)] = sha256_bytes(data)
        if p.suffix.lower() in {".js", ".css", ".html", ".svg"}:
            text = data.decode("utf-8", errors="replace")
            for m in DATA_URI_RE.finditer(text):
                inline_hashes.add(sha256_bytes(base64.b64decode(m.group(2), validate=True)))

    for p in sorted(assets_dir.glob("*")):
        if p.suffix in {".js", ".css"}:
            bundles[logical_name(p.name)] = p.name
        if p.suffix != ".js":
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in ROUTE_RE.finditer(txt):
            routes.add(f"{m.group(1)} ({m.group(2)})")
        for m in API_RE.finditer(txt):
            apis.add(m.group(1).lstrip("/"))
        for m in PLUGIN_RE.finditer(txt):
            plugins.add(m.group(1))
        for m in SOCKET_RE.finditer(txt):
            if m.group(1) not in SOCKET_NOISE:
                sockets.add(m.group(1))
        for m in CMD_RE.finditer(txt):
            cmds.add(m.group(1))
        for m in APP_EVENT_RE.finditer(txt):
            events.add(m.group(1))
        zh_anchor = ZH_ANCHOR_RE.search(txt)
        zh_suffix = zh_anchor.group(1) if zh_anchor else None
        for m in I18N_RE.finditer(txt):
            key, suffix, val = m.group(1), m.group(2), m.group(3)
            if zh_suffix:
                if suffix == zh_suffix:
                    i18n[key] = val
            elif re.search(r"[\u4e00-\u9fff]", val) and not re.search(r"[\u3040-\u30ff\uac00-\ud7af]", val):
                i18n[key] = val

    return {
        "bundles": bundles,
        "mediaFiles": media_files,
        "inlineHashes": sorted(inline_hashes),
        "routes": sorted(routes),
        "apis": sorted(apis),
        "plugins": sorted(plugins),
        "sockets": sorted(sockets),
        "cmds": sorted(cmds),
        "events": sorted(events),
        "i18n": i18n,
        "peImports": pe_imports,
    }


def check_prepare_original_drift(frontend_dir: Path) -> list[dict]:
    prepare_py = MAC_ROOT / "scripts/prepare-original.py"
    if not prepare_py.exists():
        return []
    tree = ast.parse(prepare_py.read_text(encoding="utf-8"))

    # Map current logical bundle names in frontend/assets/
    assets_dir = frontend_dir / "assets"
    js_texts = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in sorted(assets_dir.glob("*.js"))}

    targets: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "replace":
            if len(node.args) >= 3 and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                reason = node.args[2].value if isinstance(node.args[2], ast.Constant) else "entry patch"
                targets.append((node.args[0].value, str(reason)))
        elif isinstance(node, ast.Tuple) and len(node.elts) == 3:
            if all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
                before, _, reason = (e.value for e in node.elts)
                if len(before) >= 6:
                    targets.append((before, reason))

    results = []
    for needle, reason in targets:
        matches = [(name, txt.count(needle)) for name, txt in js_texts.items() if needle in txt]
        if len(matches) == 1 and matches[0][1] == 1:
            file_name, status = matches[0][0], "OK"
        elif not matches:
            file_name, status = "未匹配", "MISSING"
        else:
            total = sum(c for _, c in matches)
            file_name, status = ", ".join(n for n, _ in matches), f"MULTI({total})"
        results.append(
            {
                "file": file_name,
                "reason": reason,
                "status": status,
                "needle": needle[:70] + ("…" if len(needle) > 70 else ""),
            }
        )
    return results


def highest_recovered_version(output_root: Path) -> str | None:
    rec_dir = output_root / "recovered"
    if not rec_dir.exists():
        return None
    versions = []
    for p in rec_dir.iterdir():
        if p.is_dir() and p.name.startswith("wuwa-tappo-cn-"):
            ver = p.name.removeprefix("wuwa-tappo-cn-")
            try:
                versions.append((tuple(int(x) for x in ver.split(".")), ver))
            except ValueError:
                pass
    return max(versions)[1] if versions else None


def push_telegram_changelog(md_path: Path, version: str, base_ver: str | None, summary_line: str) -> None:
    token = os.environ.get("TG_BOT_TOKEN")
    chat_id = os.environ.get("TG_CHAT_ID")
    if not token or not chat_id:
        raise ValueError("TG_BOT_TOKEN and TG_CHAT_ID must be set to use --push-tg")
    text = (
        f"<b>Wuwa Tappo · 本地同步完成</b>\n\n"
        f"<b>版本</b> <code>{base_ver or 'baseline'} → {version}</code>\n"
        f"{summary_line}\n\n"
        f"已生成本地逆向报告与补丁漂移清单。"
    )
    payload = json.dumps({"chat_id": chat_id, "parse_mode": "HTML", "text": text}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        if not body.get("ok"):
            raise RuntimeError("Telegram API rejected notification")


def render_sync_report(report: dict) -> str:
    validate_report(report, "upstream-sync", allow_legacy=False)
    version, base_ver = report["version"], report["previousVersion"]
    manifest = report["manifest"]
    assets_audit = report["assetsAudit"]
    if assets_audit:
        validate_report(assets_audit, "asset-audit")
        if assets_audit["version"] != version:
            raise ValueError("Nested asset audit version differs from sync report")
    curr_sig, prev_sig = report["currentFeatures"], report["previousFeatures"]
    drift = report["patchDrift"]
    drift_broken = [item for item in drift if item["status"] != "OK"]
    today = datetime.fromisoformat(report["generatedAt"].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    lines = [
        f"# Wuwa Tappo 国服 {version} 同步与适配分析",
        "",
        f"- 分析日期：{today}",
        f"- 对照基线：{base_ver or '无'} → {version}",
        f"- 来源：{report['source']['location']}",
        f"- 安装包 SHA-256：`{report['source']['installerSha256'] or '未提供安装包样本'}`",
        f"- 核对范围：`{json.dumps(report['coverage'], ensure_ascii=False)}`",
        f"- 主程序 `WuwaTappo.exe` SHA-256：`{manifest['sourceSha256']}`",
        f"- Tauri 前端资源：{report['resourceCount']} 项",
        "",
        "## 素材核对摘要",
        "",
    ]
    if assets_audit:
        ind = assets_audit["independentDiff"]
        inl = assets_audit["inlineDiff"]
        lines.append(f"- 独立图片与字体（{ind['totalCurr']}）：+{len(ind['added'])} / -{len(ind['removed'])} / ~{len(ind['changed'])}")
        lines.append(f"- Base64 内联图片（{inl['totalCurr']} 唯一）：+{len(inl['added'])} / -{len(inl['removed'])}")
        if assets_audit.get("remote"):
            rem = assets_audit["remote"]
            lines.append(f"- 线上公开图鉴（{rem['atlasCount']}）：+{len(rem['addedItems'])} / -{len(rem['removedItems'])} / ~{len(rem['changedItems'])}")
    else:
        lines.append("- 未检测到`vendor/wuwa-tappo-assets` 子模块，跳过素材脚本审计。")

    lines.extend(["", "## 前端功能与原生导入差异", ""])
    if prev_sig:
        added_apis = sorted(set(curr_sig["apis"]) - set(prev_sig["apis"]))
        added_sockets = sorted(set(curr_sig["sockets"]) - set(prev_sig["sockets"]))
        added_routes = sorted(set(curr_sig["routes"]) - set(prev_sig["routes"]))
        added_cmds = sorted(set(curr_sig["cmds"]) - set(prev_sig["cmds"]))
        added_i18n = sorted((k, v) for k, v in curr_sig["i18n"].items() if k not in prev_sig["i18n"])
        added_dlls = sorted(set(curr_sig["peImports"]) - set(prev_sig["peImports"])) if prev_sig["peImports"] else []
        lines.append(f"- 新增 HTTP API（{len(added_apis)}）：`{', '.join(added_apis) or '无'}`")
        lines.append(f"- 新增 Socket.IO 事件（{len(added_sockets)}）：`{', '.join(added_sockets) or '无'}`")
        lines.append(f"- 新增路由（{len(added_routes)}）：`{', '.join(added_routes) or '无'}`")
        lines.append(f"- 新增 Tauri 命令线索（{len(added_cmds)}）：`{', '.join(added_cmds[:20]) or '无'}`")
        lines.append(f"- 新增原生 DLL（{len(added_dlls)}）：`{', '.join(added_dlls) or '无'}`")
        lines.append(f"- 新增中文文案（{len(added_i18n)}）：")
        for k, v in added_i18n[:25]:
            lines.append(f"  - `{k}`: {v}")
    else:
        lines.append("- 无本地基线前端，跳过对比。")

    lines.extend(["", "## `prepare-original.py` 补丁漂移检查", ""])
    lines.append(f"共检查 {len(drift)} 条原版前端补丁，其中 **{len(drift_broken)}** 条需要迁移更新：")
    lines.append("")
    lines.append("| 目标文件 | 状态 | 补丁说明 |")
    lines.append("| --- | --- | --- |")
    for d in drift:
        lines.append(f"| `{d['file']}` | `{d['status']}` | {d['reason']} |")

    lines.extend([
        "",
        "## 后续步骤",
        "",
        "1. 在 `wuwa-tappo-assets` 完成素材归档及 `verify-assets.py` 检查。",
        "2. 按上方功能差异与漂移表更新 `scripts/prepare-original.py`、`scripts/check-repository.py`、`scripts/verify-original-port.py`、`original-adapter/` 和 `native/`。",
        "3. 更新 `package.json`（`version` 与 `macosBuild`）及 `CHANGELOG.md`。",
        "4. 审查并提交源码与发布说明，完成验收后运行 `python3 scripts/release-macos.py --push --publish`。",
        "",
    ])

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="拉取并解包 Wuwa Tappo 国服新版，生成素材与功能逆向 Changelog")
    parser.add_argument("--render-report", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--fetch", action="store_true", help="从官方更新入口拉取最新安装包")
    src.add_argument("--installer", type=Path, help="本地安装包路径 (.exe)")
    src.add_argument("--exe", type=Path, help="已提取的 WuwaTappo.exe 路径")
    parser.add_argument("--version", help="目标版本号（使用 --exe 时必填，使用安装包时可自动读取）")
    parser.add_argument("--base-version", help="用于对照的上一版本（默认取 recovered/ 最新版本）")
    parser.add_argument("--output-root", type=Path, default=MAC_ROOT, help="输出根目录（默认为仓库根目录，测试可指向临时目录）")
    parser.add_argument("--remote-assets", action="store_true", help="同步核对线上公开图鉴与 CDN")
    parser.add_argument("--write-assets-changelog", action="store_true", help="将素材核对结果写入 vendor/wuwa-tappo-assets/changelog/")
    parser.add_argument("--push-tg", action="store_true", help="向 Telegram 推送本次同步摘要")
    parser.add_argument("--no-write-recovered", action="store_true", help="只输出报告，不写入 recovered/ 目录")
    args = parser.parse_args()
    if args.render_report:
        text = render_sync_report(json.loads(args.render_report.read_text(encoding="utf-8")))
        if args.markdown_out:
            args.markdown_out.write_text(text, encoding="utf-8")
        else:
            print(text, end="")
        return
    if not (args.fetch or args.installer or args.exe):
        parser.error("one of --fetch, --installer or --exe is required")

    output_root = args.output_root.expanduser().resolve()
    base_ver = args.base_version or highest_recovered_version(MAC_ROOT)

    temp_work = Path(tempfile.mkdtemp(prefix="wuwa-sync-"))
    try:
        installer_url = None
        installer_path = args.installer.expanduser().resolve() if args.installer else None
        uninstaller_path = None
        if args.fetch:
            version, installer_path, installer_url = fetch_latest_installer(temp_work / "download")
        elif installer_path:
            pe_inst = parse_pe(installer_path.read_bytes())
            version = args.version or (pe_inst["versionEvidence"]["fileVersion"].rsplit(".", 1)[0] if pe_inst["versionEvidence"] else "")
            if not version:
                raise SystemExit("无法从安装包识别版本号，请通过 --version 指定")
        else:
            exe_input = args.exe.expanduser().resolve()
            pe_exe = parse_pe(exe_input.read_bytes())
            version = args.version or (pe_exe["versionEvidence"]["fileVersion"].rsplit(".", 1)[0] if pe_exe["versionEvidence"] else "")
            if not version:
                raise SystemExit("请通过 --version 指定版本号")

        if args.no_write_recovered:
            work_base = temp_work
        else:
            work_base = output_root

        exe_dir = work_base / "WuwaTappo" / version
        if installer_path:
            main_exe_path, uninstaller_path = unpack_nsis_installer(installer_path, exe_dir)
        else:
            exe_dir.mkdir(parents=True, exist_ok=True)
            main_exe_path = exe_dir / "WuwaTappo.exe"
            if args.exe.resolve() != main_exe_path.resolve():
                shutil.copy2(args.exe, main_exe_path)

        main_bytes = main_exe_path.read_bytes()
        pe_info = parse_pe(main_bytes)
        entries = find_tauri_table(main_bytes, pe_info)
        if not entries:
            raise SystemExit("未在 WuwaTappo.exe 中定位到 Tauri 资源表")

        rec_dir = work_base / "recovered" / f"wuwa-tappo-cn-{version}"
        frontend_dir = rec_dir / "frontend"
        if frontend_dir.exists():
            shutil.rmtree(frontend_dir)
        resources = extract_tauri_with_node(main_exe_path, entries, frontend_dir)

        try:
            rel_source = main_exe_path.relative_to(work_base).as_posix()
        except ValueError:
            rel_source = f"WuwaTappo/{version}/WuwaTappo.exe"

        manifest = {
            "source": rel_source,
            "sourceSha256": sha256_bytes(main_bytes),
            "compression": "brotli",
            "resourceCount": len(resources),
            "resources": resources,
            "sourceVersion": version,
            "versionEvidence": pe_info["versionEvidence"],
        }
        (rec_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # Run assets audit if sibling wuwa-tappo-assets exists
        assets_audit = None
        audit_script = MAC_ROOT / "vendor/wuwa-tappo-assets/scripts/audit-assets.py"
        prev_frontend = (MAC_ROOT / "recovered" / f"wuwa-tappo-cn-{base_ver}" / "frontend") if base_ver else None
        if audit_script.exists():
            audit_json = temp_work / "assets-audit.json"
            cmd = [
                "python3", str(audit_script),
                "--version", version,
                "--frontend", str(frontend_dir),
                "--main-exe", str(main_exe_path),
                "--json-out", str(audit_json),
                "--sample-source", installer_url or str(installer_path or args.exe),
            ]
            if prev_frontend and prev_frontend.exists():
                cmd += ["--prev-frontend", str(prev_frontend)]
            if installer_path:
                cmd += ["--installer", str(installer_path)]
            if installer_url:
                cmd += ["--installer-url", installer_url]
            if uninstaller_path:
                cmd += ["--uninstaller", str(uninstaller_path)]
            if args.remote_assets:
                cmd.append("--remote")
            if args.write_assets_changelog:
                cmd.append("--write-changelog")
            subprocess.run(cmd, check=True)
            assets_audit = json.loads(audit_json.read_text(encoding="utf-8"))

        # Feature diff + patch drift
        curr_sig = extract_feature_signals(frontend_dir, pe_info["imports"])
        prev_sig = None
        if prev_frontend and prev_frontend.exists():
            prev_exe = MAC_ROOT / "WuwaTappo" / base_ver / "WuwaTappo.exe"
            prev_imports = parse_pe(prev_exe.read_bytes())["imports"] if prev_exe.exists() else {}
            prev_sig = extract_feature_signals(prev_frontend, prev_imports)

        drift = check_prepare_original_drift(frontend_dir)
        drift_broken = [d for d in drift if d["status"] != "OK"]

        report = version_report({
            "version": version, "previousVersion": base_ver, "manifest": manifest,
            "resourceCount": len(resources), "assetsAudit": assets_audit,
            "currentFeatures": curr_sig, "previousFeatures": prev_sig, "patchDrift": drift,
        }, "upstream-sync", {
            "kind": "installer" if installer_path else "executable",
            "location": installer_url or str(installer_path or args.exe),
            "installerSha256": sha256_bytes(installer_path.read_bytes()) if installer_path else None,
            "mainExeSha256": manifest["sourceSha256"],
        }, assets_audit["coverage"] if assets_audit and "coverage" in assets_audit else {
            "bundled": "checked", "peIcons": "skipped", "publicAtlas": "skipped", "cdnContent": "skipped",
        })
        serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        report_text = render_sync_report(json.loads(serialized))
        build_dir = output_root / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        tag = f"{version}-{stamp}-{report['source']['installerSha256'] or report['source']['mainExeSha256']}"
        changelog_out = build_dir / f"upstream-changelog-{tag}.md"
        changelog_out.with_suffix(".json").write_text(serialized, encoding="utf-8")
        changelog_out.write_text(report_text, encoding="utf-8")
        if not args.no_write_recovered:
            analysis_out = rec_dir / "ANALYSIS.md"
            if analysis_out.exists():
                analysis_out = rec_dir / f"ANALYSIS-{stamp}.md"
            analysis_out.write_text(report_text, encoding="utf-8")

        summary_line = f"Tauri 资源 {len(resources)} 项，补丁漂移 {len(drift_broken)}/{len(drift)}。"
        if args.push_tg:
            push_telegram_changelog(changelog_out, version, base_ver, summary_line)

        print(f"Sync complete: {changelog_out}")
        print(summary_line)
    finally:
        shutil.rmtree(temp_work, ignore_errors=True)


if __name__ == "__main__":
    main()
