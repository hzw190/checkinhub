# 工具包：获取签到凭据

这个文件夹里有三个工具，专门解决「凭据从哪来」：

| 工具 | 用途 | 能拿到 |
| --- | --- | --- |
| [`extension/`](extension/) | 浏览器扩展，登录后自动记下 Cookie | B站、网易云、贴吧、淘宝闪购 |
| [`cookie-app/`](cookie-app/) | Android App，同样的五个站点，适合手机上操作 | 同上，可一键复制全部 |
| [`workbuddy-token/`](workbuddy-token/) | 本机脚本，读取 WorkBuddy 客户端登录信息 | `手机号:AT:RT` |

这些工具都只在本机工作：扩展不发起网络请求，App 不上传数据，脚本只读本机文件，都不会上传任何东西。

---

## 一、浏览器扩展（推荐）

![CheckinHub 扩展界面：五个站点卡片，带登录、复制、清空按钮](../docs/extension-popup.png)

### 安装

1. 打开浏览器的扩展管理页：
   - Edge：地址栏输入 `edge://extensions`
   - Chrome：地址栏输入 `chrome://extensions`
2. 打开「开发者模式」开关。
3. 点「加载已解压的扩展程序」。
4. 选择本仓库的 `tools/extension/` 文件夹。
5. 点工具栏的拼图图标，把 CheckinHub 固定出来，以后点一下就能打开。

> 如果你拿到的是 `checkinhub-extension.zip`，先解压，再选择解压出来的文件夹，效果一样。

### 使用（三步）

1. **登录**：点扩展图标 → 点某一站的「登录」（点图标或名字也可以）→ 浏览器打开对应官网 → 完成登录。
2. **确认记录**：回到扩展，卡片上出现绿点和「已记录 1 个」，说明 Cookie 已经存下来了。
3. **复制**：点该站右侧「复制」，或点底部「复制全部」；各站内容分别填到 GitHub Secrets 的 `BILIBILI_ACCOUNTS`、`NETEASE_ACCOUNTS`、`TIEBA_BDUSS`、`ELEME_COOKIES`。

| 站点 | 打开的官网 | 登录后需要的字段 |
| --- | --- | --- |
| B站 | `bilibili.com` | `SESSDATA`、`bili_jct` |
| 网易云 | `music.163.com` | `MUSIC_U`、`__csrf`（整段 Cookie） |
| 贴吧 | `tieba.baidu.com` | `BDUSS` |
| 淘宝闪购 | `h5.ele.me` | `SID`、`cookie2`（淘宝或饿了么账号登录都可以） |

**淘宝闪购卡片**：点「登录」直接打开 `h5.ele.me`，用淘宝或饿了么账号登录。卡片必须同时有 `SID` 和 `cookie2` 才算记录完成；缺任意一个会显示「缺 SID」或「缺 cookie2」。「复制」得到的是：

```text
SID=...; cookie2=...; unb=...; _tb_token_=...; ...
```

这份 Cookie 直接填到 `ELEME_COOKIES`（一行一个账号，可写 `备注#cookie`）。幸运星脚本会自动申领 `_m_h5_tk`，所以扩展拿到的 App 形态 Cookie 通常也能用；如果写接口一直失败，改用 `tb.ele.me` H5 端抓到的完整 Cookie。

### 复制出来的格式

```text
=== BILIBILI_ACCOUNTS ===
SESSDATA=xxxx; bili_jct=yyyy

=== NETEASE_ACCOUNTS ===
MUSIC_U=xxxx; __csrf=yyyy; ...

=== TIEBA_BDUSS ===
xxxx

=== ELEME_COOKIES ===
SID=xxxx; cookie2=xxxx; unb=xxxx; _tb_token_=xxxx; ...
```

复制全部时会带 `=== 名字 ===` 这样的分隔行。往 GitHub 里填的时候，只粘对应那段下面的内容，分隔行不要粘。

几个细节：

- **多账号**：退出当前账号，登录另一个账号，扩展会自动追加一条（同一账号不会重复），每个站点最多保留 10 条。
- **网易云歌单**：弹窗底部「网易云歌单 ID」可填可不填。填了以后复制出来是 `Cookie|歌单ID`，用于听歌打卡任务。
- **清空**：每张卡片右边的垃圾桶只清这一站；底部「清空记录」清全部。

### 常见问题

| 现象 | 处理 |
| --- | --- |
| 一直显示「未检测到登录」 | 确认登录的是当前这个浏览器、当前这个用户配置文件；登录后点一次「重新获取」 |
| 换了浏览器登录还是不行 | `edge://extensions` → CheckinHub → 详细信息 → 网站访问权限，确认允许访问该站点（不要选「单击时」） |
| 登录了但没自动记录 | Cookie 有时会晚几秒写入，点「重新获取」即可 |
| 复制后签到提示 Cookie 无效 | 可能是旧快照，先点垃圾桶清空该站，重新登录后再复制 |
| 换账号后旧账号还在 | 这是给多账号用的；不需要就在对应卡片点垃圾桶 |

### 安全

- 扩展只申请 `cookies`、`storage`、`tabs` 三个权限，不联网、不上传数据；淘宝卡片只读取 `taobao.com` / `tmall.com` / `ele.me` / `eleme.hk` 的 Cookie。
- 复制出来的内容等于账号的登录凭证，不要发到群里，也不要提交到代码仓库。
- 不想用了：点「清空记录」，或在扩展管理页移除。

### Android 版（可选）

不方便用电脑时，[`cookie-app/`](cookie-app/) 提供同样功能的 Android App：在手机 WebView 里登录 B站 / 网易云 / 贴吧 / 淘宝闪购，回到首页即可一键复制四站汇总，格式与扩展的「复制全部」一致。构建与使用见 [`cookie-app/README.md`](cookie-app/README.md)。

---

## 二、手动获取 Cookie（不用扩展）

不想装扩展，或者临时在别的电脑上操作时，可以用开发者工具手动复制。

![在 Application → Cookies 里找到对应 Cookie 并复制 Value](../docs/manual-cookie.png)

通用步骤：

1. 在浏览器登录对应网站。
2. 按 `F12` 打开开发者工具，切到 **Application（应用）**。
3. 左侧展开 **Storage（存储）→ Cookies**，点对应站点（`https://www.bilibili.com`、`https://music.163.com`、`https://tieba.baidu.com`）。
4. 找到需要的 Cookie，双击 **Value** 列，复制整段值。

各平台需要的值：

| 平台 | 需要的 Cookie | 填成什么格式 |
| --- | --- | --- |
| B站 | `SESSDATA`、`bili_jct` | `SESSDATA=值; bili_jct=值`（也支持 `值\|值`） |
| 网易云 | `MUSIC_U`、`__csrf` | `MUSIC_U=值; __csrf=值` |
| 贴吧 | `BDUSS` | 只填值，不要带 `BDUSS=` |
| 饿了么幸运星 | `SID`、`cookie2`、`unb`、`_m_h5_tk` 等 | 整段 Cookie 一行；多账号换行，可写 `备注#cookie` |

每个值是做什么的：

- **SESSDATA**：B站登录凭证，失效后所有 B 站任务都会失败。
- **bili_jct**：B站 CSRF 令牌，投币、签到等写操作要用，要和 SESSDATA 成对。
- **MUSIC_U**：网易云登录凭证（HttpOnly），`document.cookie` 读不到。
- **__csrf**：网易云 CSRF 令牌，签到、领奖等写接口需要。
- **BDUSS**：百度账号登录凭证（HttpOnly），贴吧签到必需；中间可能带 `~`，不要删。
- **SID / cookie2 / unb**：饿了么/淘宝登录凭证。幸运星脚本会自动申领 `_m_h5_tk`；如果写接口持续 405，改用 `tb.ele.me` H5 端 Cookie。

> 如果 Application 面板里没有对应站点，先在网页上刷新一次；仍然找不到，就改用 **Network（网络）** 面板，刷新后从请求头的 `Cookie:` 里复制整行。

---

## 三、WorkBuddy Token 脚本

WorkBuddy 的凭据不是 Cookie，而是客户端里的 `手机号:AT:RT`。这个脚本只读本机的登录文件，不联网、不改配置。

### 前置条件

- 本机安装过 WorkBuddy 桌面端，并至少登录过一次。
- 有 Python 3（Windows 也可以直接用 PowerShell 版本，系统自带）。
- 新版客户端（5.6+）会把字段存成 `$wbEncrypted` 信封，脚本会自动解密：调用本机
  WorkBuddy 客户端自己的运行时取密钥，不需要额外安装加密库，也不需要客户端正在运行。

### 用法

```bash
# 跨平台，输出一行：手机号:AT:RT
python tools/workbuddy-token/get_workbuddy_token.py

# JSON 格式（手机号、AT、RT 分开）
python tools/workbuddy-token/get_workbuddy_token.py --json

# Windows PowerShell（不需要 Python）
powershell -ExecutionPolicy Bypass -File tools/workbuddy-token/Get-WorkBuddyToken.ps1

# 客户端装在非默认路径时（两个版本都支持）
python tools/workbuddy-token/get_workbuddy_token.py --exe "E:\Program Files\WorkBuddy\WorkBuddy.exe"
```

把输出的整行 `手机号:AT:RT` 填进 `WORKBUDDY_REFRESH_TOKEN`。

### 登录文件位置

| 系统 | 路径 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\CodeBuddyExtension\Data\Public\auth\workbuddy-desktop.info` |
| macOS | `~/Library/Application Support/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` |
| Linux | `~/.config/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` |

### 常见问题

| 现象 | 处理 |
| --- | --- |
| 找不到登录文件 | 先打开 WorkBuddy 桌面端登录一次 |
| 提示「找不到 WorkBuddy 客户端」 | 装在非默认路径：用 `--exe`（Python）或环境变量 `WORKBUDDY_EXE` 指定可执行文件 |
| 提示 `KEY_MISMATCH` / `UNSUPPORTED_SUITE` | 认证文件与本机客户端不匹配：确认用的是同一份安装；客户端升级后需更新脚本 |
| 输出为空 | 确认只登录了一个账号，重新登录一次再运行 |

---

## 四、凭据对照表

| 平台 | GitHub Secret | 来源 |
| --- | --- | --- |
| WorkBuddy | `WORKBUDDY_REFRESH_TOKEN` | 本文件夹 `workbuddy-token/` 脚本 |
| 贴吧 | `TIEBA_BDUSS` | 扩展「复制」，或手动取 `BDUSS` |
| B站 | `BILIBILI_ACCOUNTS` | 扩展「复制」，或手动拼 `SESSDATA=...; bili_jct=...` |
| 网易云 | `NETEASE_ACCOUNTS` | 扩展「复制」，或手动拼接 `MUSIC_U` 与 `__csrf` |
| 饿了么幸运星 | `ELEME_COOKIES` | 扩展「淘宝闪购」卡片「复制」，或手动拼接整段 Cookie |

多账号就一行一个，不要用逗号分隔。
