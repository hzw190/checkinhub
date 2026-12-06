[CmdletBinding()]
param(
    # 手动指定 workbuddy-desktop.info 路径
    [string]$Path,
    # 输出 JSON（手机号 -> AT/RT），否则输出一行 手机号:AT:RT
    [switch]$Json,
    # 手动指定 WorkBuddy.exe（默认自动查找；也可用环境变量 WORKBUDDY_EXE）
    [string]$Exe,
    # 手动指定手机号（默认从 accessToken 的 JWT 里取 preferred_username）
    [string]$Phone,
    [int]$TimeoutMs = 20000
)

$ErrorActionPreference = "Stop"

if (-not $Path) {
    $Path = $env:WORKBUDDY_AUTH_FILE
}
if (-not $Path) {
    if ($env:LOCALAPPDATA) {
        $Path = Join-Path $env:LOCALAPPDATA "CodeBuddyExtension\Data\Public\auth\workbuddy-desktop.info"
    } else {
        $Path = Join-Path ([Environment]::GetFolderPath("UserProfile")) "Library/Application Support/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info"
    }
}
if (-not (Test-Path -LiteralPath $Path)) {
    throw "找不到认证文件，请先登录 WorkBuddy 桌面端并进入主界面: $Path"
}
if (Test-Path -LiteralPath ($Path + ".logged-out")) {
    throw "认证文件带 .logged-out 标记，客户端当前处于登出状态；请先重新登录"
}

try {
    $data = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
} catch {
    throw "认证文件不是合法 JSON（可能正在被客户端写入），请稍后重试: $($_.Exception.Message)"
}

$auth = $data.auth
$access = if ($data.accessToken) { $data.accessToken } else { $auth.accessToken }
$refresh = if ($data.refreshToken) { $data.refreshToken } else { $auth.refreshToken }

function Test-EncryptedField($value) {
    if ($null -eq $value -or $value -is [string]) { return $false }
    if ($value -is [Array] -or $value -is [System.ValueType]) { return $false }
    $names = @($value.PSObject.Properties | ForEach-Object { $_.Name })
    if ($names -notcontains '$wbEncrypted' -or $names -notcontains 'envelope') { return $false }
    return ([string]$value.'$wbEncrypted' -eq '1' -and $value.envelope -is [string] -and $value.envelope.Length -gt 0)
}

$encrypted = @{}
foreach ($pair in @(@("accessToken", $access), @("refreshToken", $refresh))) {
    $name = $pair[0]
    $value = $pair[1]
    if ($null -eq $value) { throw "认证文件缺少 $name" }
    if ($value -is [string]) {
        if (-not $value.Trim()) { throw "认证文件中的 $name 为空" }
        continue
    }
    if (-not (Test-EncryptedField $value)) {
        throw "$name 既不是字符串也不是 `$wbEncrypted 信封，无法识别"
    }
    $encrypted[$name] = $value
}

# ---- 加密字段：借用 WorkBuddy 客户端自己的运行时解密 -------------------------
# 密钥只在客户端进程内存里，通过原生绑定 electron_browser_workbuddy_storage 现取。
# 不引入 Node/Python/第三方加密库，也不把密钥写进磁盘。
$decryptScript = @'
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
'@

function Get-WorkBuddyExeCandidates {
    param([string]$Explicit)

    $tries = New-Object System.Collections.Generic.List[string]
    if ($Explicit) { $tries.Add($Explicit) }
    foreach ($name in @('WORKBUDDY_EXE', 'WB_CHECKIN_WORKBUDDY_EXE')) {
        $v = [Environment]::GetEnvironmentVariable($name)
        if ($v) { $tries.Add($v) }
    }
    $proc = Get-Process -Name WorkBuddy, WorkBuddy-app -ErrorAction SilentlyContinue | Where-Object { $_.Path } | Select-Object -First 1
    if ($proc) { $tries.Add($proc.Path) }
    if ($env:LOCALAPPDATA) {
        $tries.Add((Join-Path $env:LOCALAPPDATA 'Programs\WorkBuddy\WorkBuddy.exe'))
        $tries.Add((Join-Path $env:LOCALAPPDATA 'WorkBuddy\WorkBuddy.exe'))
    }
    if ($env:ProgramFiles) {
        $tries.Add((Join-Path $env:ProgramFiles 'WorkBuddy\WorkBuddy.exe'))
    }
    $pf86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
    if ($pf86) { $tries.Add((Join-Path $pf86 'WorkBuddy\WorkBuddy.exe')) }
    foreach ($root in @(
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )) {
        foreach ($app in (Get-ItemProperty $root -ErrorAction SilentlyContinue)) {
            if ($app.DisplayName -notlike '*WorkBuddy*') { continue }
            if ($app.InstallLocation) { $tries.Add((Join-Path ([string]$app.InstallLocation) 'WorkBuddy.exe')) }
            if ($app.DisplayIcon) {
                $icon = ([string]$app.DisplayIcon -replace ',\s*-?\d+\s*$', '').Trim().Trim('"')
                if ([IO.Path]::GetFileName($icon) -ieq 'WorkBuddy.exe') { $tries.Add($icon) }
            }
        }
    }

    # 新版客户端（5.x）：根目录 WorkBuddy.exe 是 .NET 启动器，不响应
    # ELECTRON_RUN_AS_NODE；真正的 Electron 主程序在 versions/<ver>/WorkBuddy-app.exe。
    $electron = New-Object System.Collections.Generic.List[string]
    foreach ($candidate in $tries) {
        if (-not $candidate) { continue }
        $clean = ([string]$candidate).Trim().Trim('"')
        if (-not $clean) { continue }
        $dir = [IO.Path]::GetDirectoryName($clean)
        if (-not $dir) { continue }
        $versions = Join-Path $dir 'versions'
        if (-not (Test-Path -LiteralPath $versions -PathType Container)) { continue }
        $names = Get-ChildItem -LiteralPath $versions -Directory -ErrorAction SilentlyContinue |
            Sort-Object { try { [version]$_.Name } catch { [version]'0.0' } } -Descending
        foreach ($v in $names) {
            $exe = Join-Path $v.FullName 'WorkBuddy-app.exe'
            if (Test-Path -LiteralPath $exe -PathType Leaf) { $electron.Add($exe) }
        }
    }

    $all = @()
    $all += $electron.ToArray()
    $all += $tries.ToArray()
    $result = New-Object System.Collections.Generic.List[string]
    $seen = @{}
    foreach ($p in $all) {
        if (-not $p) { continue }
        $clean = ([string]$p).Trim().Trim('"')
        if (-not $clean -or -not (Test-Path -LiteralPath $clean -PathType Leaf)) { continue }
        $full = (Resolve-Path -LiteralPath $clean).Path
        $key = $full.ToLowerInvariant()
        if (-not $seen.ContainsKey($key)) {
            $seen[$key] = $true
            $result.Add($full)
        }
    }
    return $result
}

function Invoke-WorkBuddyDecrypt {
    param(
        [string]$ExePath,
        [string]$Payload,
        [int]$TimeoutMs
    )

    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($decryptScript))
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $ExePath
    $psi.Arguments = '-e "eval(Buffer.from(''' + $encoded + ''',''base64'').toString(''utf8''))"'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.EnvironmentVariables['ELECTRON_RUN_AS_NODE'] = '1'

    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $psi
    $stdout = ''
    $stderr = ''
    $exitCode = $null
    try {
        if (-not $process.Start()) { throw "无法启动客户端进程：$ExePath" }
        $outTask = $process.StandardOutput.ReadToEndAsync()
        $errTask = $process.StandardError.ReadToEndAsync()
        try { $process.StandardInput.Write($Payload) } catch { }
        try { $process.StandardInput.Close() } catch { }
        if (-not $process.WaitForExit($TimeoutMs)) {
            try { $process.Kill() } catch { }
            throw "调用客户端解密超时（${TimeoutMs}ms）：$ExePath"
        }
        $exitCode = $process.ExitCode
        try { $stdout = $outTask.GetAwaiter().GetResult() } catch { $stdout = '' }
        try { $stderr = $errTask.GetAwaiter().GetResult() } catch { $stderr = '' }
    } finally {
        $process.Dispose()
    }

    $reply = $null
    if ($stdout -and $stdout.Trim()) {
        try { $reply = $stdout.Trim() | ConvertFrom-Json -ErrorAction Stop } catch { $reply = $null }
    }
    if (-not $reply) {
        $tail = ''
        if ($stderr) { $tail = (($stderr.Trim() -split "`r?`n") | Select-Object -First 1) }
        if ($tail) { throw "客户端没有返回可解析的解密结果：$tail" }
        if ($null -ne $exitCode) { throw "客户端没有返回可解析的解密结果（退出码 $exitCode）" }
        throw "客户端没有返回可解析的解密结果"
    }
    if (-not $reply.ok) {
        switch ([string]$reply.error) {
            'RUNTIME_UNAVAILABLE' { throw "客户端没有提供解密密钥接口（electron_browser_workbuddy_storage）；请确认客户端版本，或用 WORKBUDDY_EXE 指向正确的那份安装" }
            'UNSUPPORTED_FORMAT' { throw "认证字段的加密格式无法识别（不是 `$wbEncrypted + envelope 结构）" }
            'UNSUPPORTED_SUITE' { throw "认证字段使用了不支持的加密套件（suite 不是 1）；客户端可能已升级，需要更新本脚本" }
            'KEY_MISMATCH' { throw "信封 keyId 与本机客户端密钥不匹配；可能认证文件来自另一份安装，或客户端已轮换密钥" }
            default { throw "解密失败：authTag 校验未通过（客户端密钥与认证文件不匹配，或字段被改写）" }
        }
    }
    return $reply
}

if ($encrypted.Count -gt 0) {
    $candidates = Get-WorkBuddyExeCandidates -Explicit $Exe
    if (-not $candidates -or $candidates.Count -eq 0) {
        throw "认证字段是加密的，但找不到 WorkBuddy 客户端。请设置环境变量 WORKBUDDY_EXE 指向客户端可执行文件后重试"
    }

    $payload = @{ fields = $encrypted } | ConvertTo-Json -Depth 10 -Compress
    $reply = $null
    $errors = @()
    foreach ($exePath in $candidates) {
        try {
            $reply = Invoke-WorkBuddyDecrypt -ExePath $exePath -Payload $payload -TimeoutMs $TimeoutMs
            break
        } catch {
            $errors += "$exePath -> $($_.Exception.Message)"
            $reply = $null
        }
    }
    if (-not $reply) {
        throw ("已找到 {0} 个客户端可执行文件，但都无法完成解密：`n{1}" -f $candidates.Count, (($errors | Select-Object -First 6) -join "`n"))
    }
    foreach ($p in $reply.result.PSObject.Properties) {
        $plain = [string]$p.Value
        if ($plain.Length -lt 16 -or $plain -match '[\x00-\x1F]') {
            throw "解密后的 $($p.Name) 结果不可信"
        }
        if ($p.Name -eq 'accessToken') { $access = $plain } else { $refresh = $plain }
    }
}

foreach ($pair in @(@("accessToken", $access), @("refreshToken", $refresh))) {
    $name = $pair[0]
    $value = [string]$pair[1]
    if ($value.Length -lt 16 -or $value -match '[\x00-\x1F]') {
        throw "$name 为空或格式不正确"
    }
}

$resolvedPhone = $null
if ($Phone) {
    if ($Phone -notmatch '^\+?[0-9]{5,20}$') { throw "指定的手机号格式不正确：$Phone" }
    $resolvedPhone = $Phone
} else {
    $segment = $access.Split(".")[1]
    if ($segment) {
        $segment = $segment.Replace("-", "+").Replace("_", "/")
        while ($segment.Length % 4) { $segment += "=" }
        try {
            $claims = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($segment)) | ConvertFrom-Json -ErrorAction Stop
            if ($claims.preferred_username -and ([string]$claims.preferred_username -match '^\+?[0-9]{5,20}$')) {
                $resolvedPhone = [string]$claims.preferred_username
            }
        } catch { }
    }
    if (-not $resolvedPhone) {
        foreach ($holder in @($data.account, $auth.account)) {
            if (-not $holder) { continue }
            if ([string]$holder.phoneNumber -match '^\+?[0-9]{5,20}$') { $resolvedPhone = [string]$holder.phoneNumber; break }
        }
    }
}
if (-not $resolvedPhone) {
    throw "accessToken 中缺少 preferred_username，无法确定手机号；可用 -Phone 手动指定"
}

if ($Json) {
    $out = [ordered]@{}
    $out[$resolvedPhone] = [ordered]@{ access_token = $access; refresh_token = $refresh }
    $out | ConvertTo-Json -Depth 5
} else {
    "$resolvedPhone`:$access`:$refresh"
}
