# Cookie 助手（Android）

CheckinHub Cookie Helper 的 Android 版：在手机里打开 B站 / 网易云 / 贴吧 / 淘宝闪购的官方页面完成登录，App 自动读取 WebView 里的登录 Cookie，回到首页即可一键复制四站汇总。

原生 Kotlin + Jetpack Compose，最低 Android 8.0（API 26），不依赖 WebView 之外的网络库，也没有后台服务、账号体系或上传接口。

## 使用

1. 首页四个入口对应四个平台，点任意一个进入官方登录页。
2. 页面顶部是「返回 / 平台登录 / 刷新抓取」，底部状态栏显示「等待登录…」。
3. 在官方页面完成登录后，App 每秒检查一次必需 Cookie；集齐后底部变成「已获取到 Cookie」，约 1.4 秒后自动回到首页。
4. 首页卡片会显示「已登录」、Cookie 项数和脱敏账号标识。点底部「复制全部 Cookie」得到汇总文本。
5. 右上角「设置」里可以填网易云歌单 ID（复制时附带 `|歌单ID`），也可以清除本机全部登录状态。

进入页面时如果本来就已经登录，会直接显示「已获取到 Cookie」，不会立刻退出；按左上角或底部「返回首页」即可。

## 汇总格式

与浏览器扩展的 `复制全部` 完全一致，块之间空一行：

```text
=== BILIBILI_ACCOUNTS ===
SESSDATA=...; bili_jct=...

=== NETEASE_ACCOUNTS ===
MUSIC_U=...; __csrf=...|3011604420

=== TIEBA_BDUSS ===
...

=== ELEME_COOKIES ===
SID=...; cookie2=...; unb=...; ...
```

判定登录所需字段：

| 平台 | 必需 Cookie | 复制内容 |
| --- | --- | --- |
| B站 | `SESSDATA`、`bili_jct` | `SESSDATA`、`bili_jct` |
| 网易云 | `MUSIC_U` | 全部 Cookie，可附歌单 ID |
| 贴吧 | `BDUSS` | 仅 `BDUSS` 的值 |
| 淘宝闪购 | `SID`、`cookie2` | 与扩展「淘宝闪购」卡片相同的字段列表；同名 Cookie 优先用 ele.me 域 |

## 构建

需要 JDK 17 与 Android SDK（`platforms;android-35`、`build-tools;35.0.0`、`platform-tools`）。在 `local.properties` 里写入 `sdk.dir=...`，然后：

```powershell
# Windows
.\gradlew.bat :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
& "$env:ANDROID_HOME\platform-tools\adb.exe" install -r .\app\build\outputs\apk\debug\app-debug.apk
```

```sh
# macOS / Linux
./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

APK 输出在 `app/build/outputs/apk/debug/app-debug.apk`，是调试签名包。依赖仓库访问不稳定时可设置 `COOKIE_APP_ASIA_MIRRORS=1` 优先使用阿里云镜像。

根目录 `package.json` 只提供 pnpm 命令别名和包管理器守卫，构建本身不需要 Node.js。

## 数据与安全

- Cookie 只存在于 App 私有目录里的 WebView Cookie 存储中，不额外复制到 SharedPreferences；App 没有上传逻辑。
- `android:allowBackup="false"`，并排除云备份与设备迁移，避免 Cookie 被系统备份带走。
- 复制到剪贴板时，Android 13+ 会标记为敏感内容，系统预览不显示明文。
- 登录页只允许 http/https 留在 WebView，拦截 `tbopen://`、`alipays://` 等唤起官方 App 的 scheme；关闭文件访问和地理位置。
- 清空登录状态会同时清除 WebView Cookie 与 WebStorage，操作前有二次确认。

Cookie 等同登录凭据：不要粘贴到聊天工具、日志或公开仓库里。

## 已知限制

- 平台在 WebView 内可能要求短信、滑块或设备验证；如果官方页面拒绝 WebView 登录，只能改用官方 App / 浏览器，App 无法绕过平台的风控。
- 登录状态只按必需 Cookie 是否存在判断，不会向平台校验会话是否仍然有效；Cookie 过期后需要重新进入页面登录。
- App 只覆盖上述四个平台，一次只保留每个平台当前登录的账号（扩展支持多账号历史，App 不保存历史）。
- 淘宝闪购登录依赖 ele.me H5 页面；如果页面改版或强制跳转官方 App，抓取规则需要同步调整。
- 目前只完成本地构建、单元测试与 Lint，登录链路需要在真机上用本人账号验收。

## 目录

```text
app/src/main/java/local/checkinhub/cookie/
├── MainActivity.kt          首页与四站抓取状态
├── LoginActivity.kt         承载 WebView 登录页
├── cookie/                  平台规则、Cookie 合并、复制格式
└── ui/                      首页、登录页、主题
app/src/test/                 Cookie 解析与格式化单元测试
```
