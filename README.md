# CheckinHub

四个平台的每日签到合并到一个仓库、一个 GitHub Actions 工作流。主程序是 Python（唯一依赖 `requests`），网易云在 CI 内临时启动 Node 版 api-enhanced 做加密，不常驻、不需要你提供服务器。

| 平台 | 每日内容 | 凭证 |
| --- | --- | --- |
| WorkBuddy | 签到、成长任务、互动玩法、统一领奖、Token 自动续期 | `WORKBUDDY_REFRESH_TOKEN` |
| 贴吧 | 全部关注贴吧签到（失败重试一轮） | `TIEBA_BDUSS` |
| B站 | 大会员签到/经验/权益、粉丝牌点亮、银瓜子换币、主站观看、首页推荐投币 | `BILIBILI_ACCOUNTS` |
| 网易云 | 黑胶乐签、云贝签到+领奖、听歌打卡、免费听 | `NETEASE_ACCOUNTS` |

已删除所有推送（Server酱 / PushPlus / 企业微信）、扫码登录页、Web 控制面板、Vercel 后台、桌面端任务与直播挂机。

## 目录结构

```text
checkin/
  __main__.py       CLI：all / 单平台 / --list / --dry-run / --query / --refresh
  common.py         环境变量、Session、日志、账号解析
  workbuddy/        auth.py（Token 池） client.py（API） tasks.py（任务）
  tieba.py
  bilibili.py
  netease.py
.github/workflows/daily.yml
extension/          浏览器扩展：登录后自动记录 Cookie
scripts/            WorkBuddy Token 提取脚本（Python / PowerShell）
state/              本地运行时生成 workbuddy_tokens.json（已 gitignore，不提交）
tests/test_core.py
```

> WorkBuddy 轮换后的 Token 不会提交到本仓库，而是写入你私有的「状态仓库」（见下文）。

## 配置 Secrets

在仓库 `Settings → Secrets and variables → Actions` 添加。**未填写的平台会自动跳过，不会让工作流失败。**

| Secret | 格式 | 获取方式 |
| --- | --- | --- |
| `WORKBUDDY_REFRESH_TOKEN` | 每行 `手机号:AT:RT` | 见旧项目 `workbuddy-deploy` 的 README；或本仓库 `state/workbuddy_tokens.json` 已迁移 |
| `TIEBA_BDUSS` | 每行一个 BDUSS | Edge/Chrome DevTools → Application → Cookies → `tieba.baidu.com` → 复制 `BDUSS` 的 **Cookie Value**。注意值中间可能带 `~`，是值的一部分 |
| `BILIBILI_ACCOUNTS` | 每行 `SESSDATA\|bili_jct` | 登录 bilibili.com 后从 DevTools Cookies 取 `SESSDATA` 与 `bili_jct` |
| `NETEASE_ACCOUNTS` | 每行 `cookie\|playlist_id` | 从 music.163.com DevTools 复制完整 Cookie（必须含 `MUSIC_U` 和 `__csrf`）；歌单 ID 可留空 |
| `NETEASE_API_BASE` | 可选，如 `https://api.example.com` | 默认不需要：工作流会自动临时启动 api-enhanced。只有想用自己的外部实例时才填 |
| `STATE_REPO` | 可选，如 `你的用户名/checkinhub-state` | 私有状态仓库，用于保存 WorkBuddy 轮换后的 Token |
| `STATE_REPO_TOKEN` | 可选 | 对 `STATE_REPO` 有 Contents 读写权限的 fine-grained PAT；不填则每次运行后 Token 不持久化 |

多账号就多写几行。字段分隔符是 `|`，不要用逗号。

### 私有状态仓库（只影响 WorkBuddy 自动续期）

WorkBuddy 每次运行都会轮换 refresh token。为了不在公开仓库里存 Token：

1. 新建一个 **Private** 仓库，例如 `checkinhub-state`。
2. 创建一个 fine-grained PAT，只授权这个仓库，权限选 **Contents: Read and write**。
3. 把 PAT 存成本仓库的 `STATE_REPO_TOKEN`，`STATE_REPO` 填 `用户名/仓库名`。
4. 工作流会 clone 状态仓库，运行结束后把新的 `workbuddy_tokens.json` 提交回去。

没有配置这两个 Secret 时，WorkBuddy 仍能用 `WORKBUDDY_REFRESH_TOKEN` 运行，但轮换后的 Token 不会保存，下一次需要重新填 Secret。

B站自动投币默认每天最多 5 枚（投币经验 50/天），账号到 6 级后自动停止；可用环境变量 `BILIBILI_COIN_MAX` 调整（设 0 关闭）。

## 浏览器扩展：登录后自动记录 Cookie

`extension/` 是一个 Chrome / Edge 扩展（Manifest V3），用来替代手动翻 DevTools：

1. 打开 `chrome://extensions`（Edge 为 `edge://extensions`），开启「开发者模式」。
2. 点击「加载已解压的扩展程序」，选择本仓库的 `extension/` 目录。
3. 点扩展图标，三个站点默认都开启「记录」。
4. 点对应站点的「扫码 / 网页登录」：
   - B站：`passport.bilibili.com`，默认扫码，可切换账号密码；
   - 网易云：`music.163.com` 登录页，默认扫码，可切换手机号/邮箱；
   - 贴吧：百度通行证登录页，支持扫码或账号密码。
5. 登录成功后扩展会自动记录 Cookie，弹窗里显示「已记录 N 个」。
6. 点单站「复制」或底部「复制全部」，粘贴到 GitHub Secrets 或发给 AI 配置。

说明：

- 扩展只在本机读写 `chrome.storage.local`，不发起任何网络请求，也不会上传 Cookie。
- 扩展使用 `chrome.cookies` API，可以读取 `SESSDATA` / `MUSIC_U` / `BDUSS` 这类 HttpOnly Cookie（网页 JS 读不到）。
- 每个站点最多保留 10 个账号快照；切换账号重新登录会自动追加。
- 网易云歌单 ID 可以直接在弹窗底部填写，复制时会拼成 `cookie|playlist_id`。
- 关闭某个站点的「记录」后，该站点不再自动保存。

## WorkBuddy Token 提取脚本（跨平台）

仓库自带两个只读本机文件的脚本，不联网、不修改客户端：

```bash
# 跨平台（Windows / macOS / Linux），需要 Python 3
python scripts/get_workbuddy_token.py
# 输出：手机号:AT:RT

python scripts/get_workbuddy_token.py --json

# Windows PowerShell
powershell -ExecutionPolicy Bypass -File scripts/Get-WorkBuddyToken.ps1
```

认证文件位置：

- Windows：`%LOCALAPPDATA%\CodeBuddyExtension\Data\Public\auth\workbuddy-desktop.info`
- macOS：`~/Library/Application Support/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info`
- Linux：`~/.config/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info`

如果字段是 `$wbEncrypted` 加密格式，脚本会提示当前客户端版本需要运行时解密，此时请按 WorkBuddy 上游 README 处理。

## 本地运行

```bash
python -m pip install -r requirements.txt
cp .env.example .env         # 填写需要的平台
set -a; source .env; set +a  # Windows Git Bash / Linux / macOS

python -m checkin --list     # 只看配置状态
python -m checkin tieba      # 单平台
python -m checkin all        # 全部
python -m checkin --dry-run  # 只读，不发写请求
python -m checkin workbuddy --query   # 只查询 WorkBuddy 积分/成长
python -m checkin --refresh  # 只刷新 WorkBuddy Token
python -m unittest discover -s tests  # 单测
```

> 本地跑 WorkBuddy 会真实完成任务并轮换 RT。只是想验证登录态时用 `--query`。

## 定时与状态

- 每天 UTC 22:30 / 04:30（北京 06:30 / 12:30）各跑一次，所有接口幂等。
- 也可以在 Actions 页面手动 `Run workflow`，选择单个平台。
- 网易云：工作流在 job 内临时启动 `@neteasecloudmusicapienhanced/api@4.41.1`，`NETEASE_API_BASE=http://127.0.0.1:3000`，跑完随 runner 销毁；没有常驻服务，Cookie 不离开 CI。
- WorkBuddy 轮换后的 Token 写入私有状态仓库（`STATE_REPO`），本仓库不留任何 Token。
- 公开仓库的定时工作流如果 60 天没有任何提交可能被 GitHub 停用，届时在 Actions 页面点一次 `Enable` 即可；配置了状态仓库的项目通常每 10 天会有一次 Token 提交。

## 排错

| 现象 | 处理 |
| --- | --- |
| 某平台显示「未配置，跳过」 | 对应 Secret 为空 |
| 贴吧「BDUSS 失效或获取 tbs 失败」 | 重新复制 BDUSS；确认没有多余空格/引号 |
| B站「Cookie 无效或未登录」 | `SESSDATA` 过期，重新登录后更新 |
| B站点亮全部失败 | 直播间未开播属正常；也可能是 WBI 风控，隔天重试 |
| 网易云请求失败 | 看日志里 `api-enhanced ready` 是否出现；若你填了 `NETEASE_API_BASE`，检查该实例是否可达、版本是否 ≥ 4.40.0；Cookie 需完整 |
| WorkBuddy 续期失败 | RT 已失效，重新登录桌面端获取新的 `手机号:AT:RT` 并更新 Secret |
| 两个仓库同时跑 WorkBuddy | **必须避免**：同一账号的 RT 会互相覆盖。旧仓库已归档 |

## 上游与许可

任务流程参考/改写自 `hzw190/workbuddy-auto`、`LuoSue/TiebaSignIn-1`、`yu-echo/bilibili-medal-optimized`、`NeteaseCloudMusicApiEnhanced/NCMAutoDaily`（AGPL-3.0-only）。本仓库为私有仓库，不对外分发；如需公开请按上游许可证处理。
