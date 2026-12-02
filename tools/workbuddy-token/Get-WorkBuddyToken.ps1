[CmdletBinding()]
param(
    [string]$Path,
    [switch]$Json
)

$ErrorActionPreference = "Stop"

if (-not $Path) {
    $Path = Join-Path $env:LOCALAPPDATA "CodeBuddyExtension\Data\Public\auth\workbuddy-desktop.info"
}
if (-not (Test-Path -LiteralPath $Path)) {
    throw "找不到认证文件，请先登录 WorkBuddy 桌面端并进入主界面: $Path"
}

$data = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
$auth = $data.auth
if (-not $auth) { throw "认证文件里没有 auth 字段" }

$access = if ($data.accessToken) { $data.accessToken } else { $auth.accessToken }
$refresh = if ($data.refreshToken) { $data.refreshToken } else { $auth.refreshToken }

foreach ($pair in @(@("accessToken", $access), @("refreshToken", $refresh))) {
    $name = $pair[0]
    $value = $pair[1]
    if ($null -eq $value) { throw "认证文件缺少 $name" }
    if ($value -isnot [string]) {
        throw "$name 是加密字段（`$wbEncrypted），当前 PowerShell 版无法解密，请用 Python 版或按上游 README 处理。"
    }
    if (-not $value) { throw "认证文件中的 $name 为空" }
}

$segment = $access.Split(".")[1]
if (-not $segment) { throw "accessToken 不是 JWT，无法解析手机号" }
$segment = $segment.Replace("-", "+").Replace("_", "/")
while ($segment.Length % 4) { $segment += "=" }
$claims = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($segment)) | ConvertFrom-Json

$phone = $claims.preferred_username
if (-not $phone) { throw "accessToken 中缺少 preferred_username，无法确定手机号" }

if ($Json) {
    $out = [ordered]@{}
    $out[$phone] = [ordered]@{ access_token = $access; refresh_token = $refresh }
    $out | ConvertTo-Json -Depth 5
} else {
    "$phone`:$access`:$refresh"
}
