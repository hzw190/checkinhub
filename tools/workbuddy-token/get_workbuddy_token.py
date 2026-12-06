#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨平台读取 WorkBuddy 桌面端登录凭据。

输出一行 `手机号:AT:RT` 或 `--json`。只读取本机文件，不联网、不修改客户端。

新版客户端会把 accessToken / refreshToken 存成
`{"$wbEncrypted":1,"envelope":"..."}` 信封（AES-256-GCM）。此时脚本会借用
WorkBuddy 自己的运行时（ELECTRON_RUN_AS_NODE=1 + 原生绑定）解出明文：
密钥只在客户端进程内存里，不落盘、不进命令行，也不依赖第三方加密库。
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

RELATIVE = Path("CodeBuddyExtension") / "Data" / "Public" / "auth" / "workbuddy-desktop.info"
PHONE_RE = re.compile(r"^\+?[0-9]{5,20}$")

# 在客户端进程内执行；只从 stdin 收字段、从 stdout 回结果。
DECRYPT_JS = r"""
try {
  const crypto = require('crypto');
  function u32(n) { const b = Buffer.alloc(4); b.writeUInt32BE(n); return b; }
  function lp(s) { const b = Buffer.from(s, 'utf8'); return Buffer.concat([u32(b.length), b]); }
  function aad(env) {
    return Buffer.concat([
      Buffer.from('WB-AAD\0', 'ascii'), Buffer.from([1]),
      lp('WBEV1'), lp('sym-v1'), u32(env.suite), lp(env.keyId),
      Buffer.from([2]), Buffer.from([0]), Buffer.from([0])
    ]);
  }
  function open(env, key) {
    const d = crypto.createDecipheriv('aes-256-gcm', key, Buffer.from(env.nonce, 'base64'), { authTagLength: 16 });
    d.setAAD(aad(env));
    d.setAuthTag(Buffer.from(env.authTag, 'base64'));
    return Buffer.concat([d.update(Buffer.from(env.ciphertext, 'base64')), d.final()]).toString('utf8');
  }
  let input = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', function (s) { input += s; });
  process.stdin.on('end', function () {
    let key = null;
    try {
      const req = JSON.parse(input);
      const binding = process._linkedBinding('electron_browser_workbuddy_storage');
      if (!binding || typeof binding.loggerGet !== 'function') throw Error('RUNTIME_UNAVAILABLE');
      const cfg = JSON.parse(binding.loggerGet());
      if (!cfg || cfg.version !== 1 || typeof cfg.atRestSecretKey !== 'string') throw Error('RUNTIME_UNAVAILABLE');
      key = crypto.createHash('sha256').update(cfg.atRestSecretKey, 'utf8').digest();
      const kid = crypto.createHash('sha256').update(key).digest('hex').slice(0, 16);
      const out = {};
      for (const name of Object.keys(req.fields)) {
        const v = req.fields[name];
        if (typeof v === 'string') { out[name] = v; continue; }
        if (!v || v['$wbEncrypted'] !== 1 || typeof v.envelope !== 'string') throw Error('UNSUPPORTED_FORMAT');
        const env = JSON.parse(Buffer.from(v.envelope, 'base64').toString('utf8'));
        if (!env || typeof env !== 'object') throw Error('UNSUPPORTED_FORMAT');
        if (env.suite !== 1) throw Error('UNSUPPORTED_SUITE');
        if (typeof env.nonce !== 'string' || typeof env.authTag !== 'string' || typeof env.ciphertext !== 'string') throw Error('UNSUPPORTED_FORMAT');
        if (env.keyId !== kid) throw Error('KEY_MISMATCH');
        out[name] = open(env, key);
      }
      process.stdout.write(JSON.stringify({ ok: true, result: out }));
    } catch (e) {
      const msg = String((e && e.message) || e);
      const allowed = ['RUNTIME_UNAVAILABLE', 'UNSUPPORTED_FORMAT', 'UNSUPPORTED_SUITE', 'KEY_MISMATCH'];
      process.stdout.write(JSON.stringify({ ok: false, error: allowed.indexOf(msg) >= 0 ? msg : 'DECRYPT_FAILED' }));
    } finally {
      if (key) { key.fill(0); }
    }
  });
} catch (e) {
  process.stdout.write(JSON.stringify({ ok: false, error: 'RUNTIME_UNAVAILABLE' }));
}
"""

DECRYPT_ERRORS = {
    "RUNTIME_UNAVAILABLE": "客户端没有提供解密密钥接口（electron_browser_workbuddy_storage）；请确认客户端版本，或用 --exe / WORKBUDDY_EXE 指定正确的那份安装",
    "UNSUPPORTED_FORMAT": "认证字段的加密格式无法识别（不是 $wbEncrypted + envelope 结构）",
    "UNSUPPORTED_SUITE": "认证字段使用了不支持的加密套件（suite 不是 1）；客户端可能已升级，需要更新本脚本",
    "KEY_MISMATCH": "信封 keyId 与本机客户端密钥不匹配；可能认证文件来自另一份安装，或客户端已轮换密钥",
    "DECRYPT_FAILED": "解密失败：authTag 校验未通过（客户端密钥与认证文件不匹配，或字段被改写）",
}


class TokenError(RuntimeError):
    """凭据读取/解密失败。"""


def default_path() -> Path:
    override = os.environ.get("WORKBUDDY_AUTH_FILE")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / RELATIVE
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / RELATIVE
    return Path.home() / ".config" / RELATIVE


def decode_claims(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


def is_encrypted(value) -> bool:
    return (
        isinstance(value, dict)
        and value.get("$wbEncrypted") == 1
        and isinstance(value.get("envelope"), str)
        and bool(value.get("envelope"))
    )


def _clean(path) -> str:
    return str(path).strip().strip('"') if path else ""


def _win_candidates():
    out = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        out.append(os.path.join(local, "Programs", "WorkBuddy", "WorkBuddy.exe"))
        out.append(os.path.join(local, "WorkBuddy", "WorkBuddy.exe"))
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(var)
        if base:
            out.append(os.path.join(base, "WorkBuddy", "WorkBuddy.exe"))
    try:
        import winreg
    except ImportError:
        return out
    roots = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for root, sub in roots:
        try:
            with winreg.OpenKey(root, sub) as key:
                index = 0
                while True:
                    try:
                        name = winreg.EnumKey(key, index)
                    except OSError:
                        break
                    index += 1
                    try:
                        with winreg.OpenKey(key, name) as entry:
                            def read(field):
                                try:
                                    return winreg.QueryValueEx(entry, field)[0]
                                except OSError:
                                    return None
                            display = read("DisplayName") or ""
                            if "workbuddy" not in str(display).lower():
                                continue
                            location = read("InstallLocation")
                            if location:
                                out.append(os.path.join(_clean(location), "WorkBuddy.exe"))
                            icon = _clean(read("DisplayIcon"))
                            icon = re.sub(r",\s*-?\d+\s*$", "", icon)
                            if icon and os.path.basename(icon).lower() == "workbuddy.exe":
                                out.append(icon)
                    except OSError:
                        continue
        except OSError:
            continue
    # 新版客户端（5.x）：根目录 WorkBuddy.exe 是 .NET 启动器，不响应
    # ELECTRON_RUN_AS_NODE；真正的 Electron 主程序在 versions/<ver>/WorkBuddy-app.exe。
    electron = []
    for candidate in list(out):
        versions = os.path.join(os.path.dirname(candidate), "versions")
        try:
            names = sorted(os.listdir(versions), key=_version_key, reverse=True)
        except OSError:
            continue
        for name in names:
            exe = os.path.join(versions, name, "WorkBuddy-app.exe")
            if os.path.isfile(exe):
                electron.append(exe)
    return electron + out


def _mac_candidates():
    out = []
    app = os.environ.get("WORKBUDDY_APP_PATH")
    if app:
        base = Path(app)
        for name in ("WorkBuddy", "Electron"):
            out.append(str(base / "Contents" / "MacOS" / name))
    for root in ("/Applications", str(Path.home() / "Applications")):
        for name in ("WorkBuddy", "Electron"):
            out.append(os.path.join(root, "WorkBuddy.app", "Contents", "MacOS", name))
    return out


def _linux_candidates():
    out = []
    found = shutil.which("workbuddy")
    if found:
        out.append(found)
    out += [
        "/opt/WorkBuddy/workbuddy",
        "/usr/lib/workbuddy/workbuddy",
        "/usr/share/workbuddy/workbuddy",
    ]
    return out


def _version_key(name: str) -> tuple:
    """把 5.12.3 这类目录名转成可比较的元组，避免 5.9 排到 5.12 前面。"""
    parts = re.findall(r"\d+", name)
    return tuple(int(part) for part in parts) if parts else (0,)


def find_client_exes(explicit: str | None = None) -> list[str]:
    """返回所有看起来可用的客户端可执行文件（去重，按优先级）。

    新版客户端根目录的 WorkBuddy.exe 只是 .NET 启动器，不响应
    ELECTRON_RUN_AS_NODE；真正的 Electron 在 versions/<ver>/WorkBuddy-app.exe，
    因此候选里会优先放这些版本目录下的主程序。
    """
    candidates = []
    if explicit:
        candidates.append(explicit)
    for var in ("WORKBUDDY_EXE", "WB_CHECKIN_WORKBUDDY_EXE"):
        value = os.environ.get(var)
        if value:
            candidates.append(value)
    if sys.platform == "win32":
        candidates += _win_candidates()
    elif sys.platform == "darwin":
        candidates += _mac_candidates()
    else:
        candidates += _linux_candidates()
    seen = set()
    found = []
    for item in candidates:
        path = _clean(item)
        if not path or not os.path.isfile(path):
            continue
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        found.append(path)
    return found


def find_client_exe(explicit: str | None = None) -> str | None:
    exes = find_client_exes(explicit)
    return exes[0] if exes else None


def decrypt_fields(fields: dict, exe: str, timeout: int = 20) -> dict:
    payload = json.dumps({"fields": fields})
    env = dict(os.environ)
    env["ELECTRON_RUN_AS_NODE"] = "1"
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [exe, "-e", DECRYPT_JS],
            input=payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            **kwargs,
        )
    except subprocess.TimeoutExpired:
        raise TokenError("调用客户端解密超时（%ss）：%s" % (timeout, exe))
    except OSError as exc:
        raise TokenError("无法启动客户端：%s（%s）" % (exe, exc))

    stdout = (proc.stdout or "").strip()
    reply = None
    if stdout:
        try:
            reply = json.loads(stdout)
        except ValueError:
            reply = None
    if not isinstance(reply, dict):
        tail = (proc.stderr or "").strip().splitlines()
        if tail:
            raise TokenError("客户端没有返回可解析的解密结果：%s" % tail[0])
        raise TokenError("客户端没有返回可解析的解密结果（退出码 %s）" % proc.returncode)
    if not reply.get("ok"):
        code = str(reply.get("error"))
        raise TokenError(DECRYPT_ERRORS.get(code, DECRYPT_ERRORS["DECRYPT_FAILED"]))

    result = reply.get("result")
    if not isinstance(result, dict):
        raise TokenError("客户端返回的解密结果格式不正确")
    plain = {}
    for name, value in result.items():
        text = value if isinstance(value, str) else ""
        if len(text) < 16 or any(ord(ch) < 32 for ch in text):
            raise TokenError("解密后的 %s 结果不可信" % name)
        plain[name] = text
    return plain


def read_session(path: Path, exe: str | None, phone: str | None, timeout: int):
    if not path.exists():
        raise TokenError("找不到认证文件：%s\n请先安装并登录 WorkBuddy 桌面端，进入主界面后再运行。" % path)
    if Path(str(path) + ".logged-out").exists():
        raise TokenError("认证文件带 .logged-out 标记，客户端当前处于登出状态；请先重新登录")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise TokenError("读取失败：%s" % exc)

    auth = data.get("auth") or {}
    access = data.get("accessToken") or auth.get("accessToken")
    refresh = data.get("refreshToken") or auth.get("refreshToken")

    encrypted = {}
    for name, value in (("accessToken", access), ("refreshToken", refresh)):
        if value is None:
            raise TokenError("认证文件缺少 %s" % name)
        if isinstance(value, str):
            if not value.strip():
                raise TokenError("认证文件中的 %s 为空" % name)
            continue
        if not is_encrypted(value):
            raise TokenError("%s 既不是字符串也不是 $wbEncrypted 信封，无法识别" % name)
        encrypted[name] = value

    if encrypted:
        clients = find_client_exes(exe)
        if not clients:
            raise TokenError(
                "认证字段是加密的，但找不到 WorkBuddy 客户端。"
                "请用 --exe 或环境变量 WORKBUDDY_EXE 指定可执行文件后重试"
            )
        plain = None
        errors = []
        for client in clients:
            try:
                plain = decrypt_fields(encrypted, client, timeout)
                break
            except TokenError as err:
                # 旧版启动器/错误安装不会响应 Node 模式，继续尝试下一个候选。
                errors.append("%s -> %s" % (client, err))
        if plain is None:
            raise TokenError(
                "已找到 %d 个客户端可执行文件，但都无法完成解密：\n%s"
                % (len(clients), "\n".join(errors[:6]))
            )
        if "accessToken" in plain:
            access = plain["accessToken"]
        if "refreshToken" in plain:
            refresh = plain["refreshToken"]

    for name, value in (("accessToken", access), ("refreshToken", refresh)):
        if not isinstance(value, str) or len(value) < 16 or any(ord(ch) < 32 for ch in value):
            raise TokenError("%s 为空或格式不正确" % name)

    if phone:
        if not PHONE_RE.match(phone):
            raise TokenError("指定的手机号格式不正确：%s" % phone)
        resolved = phone
    else:
        resolved = decode_claims(access).get("preferred_username")
        resolved = str(resolved) if resolved and PHONE_RE.match(str(resolved)) else None
        if not resolved:
            for holder in (data.get("account"), auth.get("account")):
                if not isinstance(holder, dict):
                    continue
                candidate = str(holder.get("phoneNumber") or "")
                if PHONE_RE.match(candidate):
                    resolved = candidate
                    break
    if not resolved:
        raise TokenError("accessToken 中缺少 preferred_username，无法确定手机号；可用 --phone 手动指定")

    return resolved, access, refresh


def main() -> int:
    parser = argparse.ArgumentParser(description="读取 WorkBuddy 桌面端 AT/RT（支持 $wbEncrypted 加密字段）")
    parser.add_argument("--file", help="手动指定 workbuddy-desktop.info 路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON（手机号 -> AT/RT）")
    parser.add_argument("--exe", help="手动指定 WorkBuddy 客户端可执行文件")
    parser.add_argument("--phone", help="手动指定手机号（默认从 accessToken 的 JWT 取）")
    parser.add_argument("--timeout", type=int, default=20, help="调用客户端解密的超时秒数（默认 20）")
    args = parser.parse_args()

    path = Path(args.file) if args.file else default_path()
    try:
        phone, access, refresh = read_session(path, args.exe, args.phone, args.timeout)
    except TokenError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({phone: {"access_token": access, "refresh_token": refresh}}, ensure_ascii=False, indent=2))
    else:
        print("%s:%s:%s" % (phone, access, refresh))
    return 0


if __name__ == "__main__":
    sys.exit(main())
