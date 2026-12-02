# CheckinHub

每天自动签到：**WorkBuddy、百度贴吧、B站、网易云音乐**。

一个仓库、一个 GitHub Actions 工作流就能跑完，不需要服务器，也不需要一直开着电脑。

- 凭证只保存在你自己仓库的 Secrets 里
- 哪个平台没配置就自动跳过，不会让工作流失败
- 支持多账号，一行一个账号
- 带一个浏览器扩展，登录后自动记录 Cookie，不用手动翻开发者工具

## 每天做什么

| 平台 | 自动完成 | 需要的 Secret |
| --- | --- | --- |
| WorkBuddy | 每日签到、成长任务、互动玩法、统一领奖、Token 自动续期 | `WORKBUDDY_REFRESH_TOKEN` |
| 百度贴吧 | 关注的所有贴吧签到，失败的自动重试一轮 | `TIEBA_BDUSS` |
| B站 | 大会员签到、经验、权益，粉丝牌点亮，银瓜子换币，观看与投币 | `BILIBILI_ACCOUNTS` |
| 网易云音乐 | 黑胶乐签、云贝签到与领奖、听歌打卡、免费听 | `NETEASE_ACCOUNTS` |

## 三步开始

### 第 1 步：准备仓库

新建一个仓库（推荐 **Private**），把本项目代码推上去。已经有仓库的跳过这一步。

### 第 2 步：添加 Secrets

打开仓库页面：`Settings → Secrets and variables → Actions → New repository secret`，按下表添加。

**只填你在用的平台就行**，没填的平台会自动跳过。

| Secret | 格式 | 怎么拿 |
| --- | --- | --- |
| `WORKBUDDY_REFRESH_TOKEN` | 一行 `手机号:AT:RT` | 运行 `tools/workbuddy-token/` 里的脚本 |
| `TIEBA_BDUSS` | 一行一个 BDUSS | 扩展复制，或手动取 |
| `BILIBILI_ACCOUNTS` | 一行 `SESSDATA=...; bili_jct=...` | 扩展复制，或手动拼 |
| `NETEASE_ACCOUNTS` | 一行完整 Cookie | 扩展复制，或手动取 |

具体怎么取，见下面的「获取凭据」，完整教程在 **[tools/README.md](tools/README.md)**。

### 第 3 步：跑一次

1. 打开仓库的 `Actions` 页面。
2. 左侧选 `Daily Check-in`。
3. 右侧点 `Run workflow`，平台选 `all`，然后运行。
4. 看到每个平台都有一段日志、最后是成功，就配置好了。

之后它会按计划自动运行，不用再管。

## 获取凭据

### 方式一：浏览器扩展（推荐）

1. 打开 `edge://extensions`（Chrome 为 `chrome://extensions`），开启「开发者模式」。
2. 点「加载已解压的扩展程序」，选择本仓库的 `tools/extension/` 文件夹。
3. 点扩展图标，点某站的「登录」，在打开的官网里完成登录。
4. 卡片显示「已记录 1 个」后，点「复制」或「复制全部」。

安装步骤、复制格式、排查方法都在 **[tools/README.md](tools/README.md)**。

### 方式二：手动从浏览器复制

1. 登录对应网站，按 `F12` → `Network` → 刷新页面。
2. 点第一条发往该站点的请求 → `Headers` → `Request Headers` → 复制 `Cookie:` 整行。
3. 按平台取字段：
   - **B站**：取 `SESSDATA` 和 `bili_jct`，拼成 `SESSDATA=值; bili_jct=值`。
   - **网易云**：整行 Cookie 原样粘贴，确认包含 `MUSIC_U` 和 `__csrf`。
   - **贴吧**：只取 `BDUSS` 的值，不要带 `BDUSS=`，值中间的 `~` 要保留。

### WorkBuddy Token

```bash
python tools/workbuddy-token/get_workbuddy_token.py
# 输出：手机号:AT:RT
```

前提是本机登录过 WorkBuddy 桌面端。Windows 也可以直接用 `tools/workbuddy-token/Get-WorkBuddyToken.ps1`，不需要 Python。

## 可选配置

| 名称 | 作用 | 不填会怎样 |
| --- | --- | --- |
| `STATE_REPO` | 私有状态仓库，保存 WorkBuddy 轮换后的 Token | 每次运行后 Token 不保存，下次要重新填 |
| `STATE_REPO_TOKEN` | 对 `STATE_REPO` 有 Contents 读写权限的 fine-grained PAT | 同上 |
| `NETEASE_API_BASE` | 自己的网易云 API 实例地址 | 工作流会临时启动一个，跑完销毁 |

想保存 WorkBuddy 轮换后的 Token：

1. 新建一个 **Private** 仓库，比如 `checkinhub-state`。
2. 创建一个 fine-grained PAT，只授权这个仓库，权限选 **Contents: Read and write**。
3. 在本仓库添加 `STATE_REPO`（填 `用户名/仓库名`）和 `STATE_REPO_TOKEN`（填 PAT）。

B站每天最多投 5 枚币，账号到 6 级后自动停止。想调整的话，在 `.github/workflows/daily.yml` 的 `env` 里加一行 `BILIBILI_COIN_MAX: "10"`（设 `0` 关闭）。

## 定时

- 每天两次：北京时间 **06:30** 和 **12:30**（UTC 22:30 / 04:30），重复执行不会重复签到。
- 也可以在 Actions 页面手动运行，并选择只跑某一个平台。
- 网易云用到的加密服务只在运行期间临时启动，跑完即销毁，Cookie 不会离开 GitHub。
- 如果仓库 60 天没有任何提交，GitHub 可能暂停定时任务；去 Actions 页面点一次 `Enable` 即可恢复。

## 本地运行

```bash
python -m pip install -r requirements.txt
cp .env.example .env         # 按需填写
set -a; source .env; set +a  # Windows Git Bash / Linux / macOS

python -m checkin --list     # 只看配置状态
python -m checkin all        # 全部平台
python -m checkin tieba      # 只跑单个平台
python -m checkin --dry-run  # 只读，不发写请求
python -m checkin --query    # 只查 WorkBuddy 积分/成长
python -m checkin --refresh  # 只刷新 WorkBuddy Token
python -m unittest discover -s tests
```

> 本地跑 WorkBuddy 会真实完成任务并轮换 Token。只想验证登录态时用 `--query`。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 某个平台显示「未配置，跳过」 | 对应的 Secret 是空的，补上即可 |
| 贴吧提示「BDUSS 失效或获取 tbs 失败」 | 重新复制 BDUSS，注意不要带多余空格或引号 |
| B站提示「Cookie 无效或未登录」 | `SESSDATA` 过期了，重新登录后更新 Secret |
| B站粉丝牌全部点亮失败 | 直播间没开播属正常；也可能是风控，隔天会自动重试 |
| 网易云请求失败 | 看日志里有没有 `api-enhanced ready`；如果填了 `NETEASE_API_BASE`，检查那个实例是否可达 |
| WorkBuddy 续期失败 | RT 失效了，重新运行 Token 脚本并更新 Secret |
| 扩展一直显示「未检测到登录」 | 确认登录的是同一个浏览器配置文件；到扩展详情里允许该站点的网站访问权限 |
| 两个仓库同时跑 WorkBuddy | 不要这样做：同一账号的 RT 会互相覆盖 |

## 目录结构

```text
checkin/                    签到主程序（Python）
  __main__.py               命令行入口：all / 单平台 / --list / --dry-run
  common.py                 环境变量、Session、日志、账号解析
  workbuddy/                auth.py（Token 池） client.py（API） tasks.py（任务）
  tieba.py
  bilibili.py
  netease.py
.github/workflows/daily.yml 唯一的定时工作流
tools/                      获取凭据的工具
  extension/                浏览器扩展：登录后自动记录 Cookie
  workbuddy-token/          WorkBuddy Token 提取脚本（Python / PowerShell）
  README.md                 扩展与脚本的完整教程
state/                      本地运行时生成，已 gitignore
tests/                      单元测试
```

## 安全说明

- Cookies 和 Token 只存在两个地方：你浏览器的本地存储，和 GitHub 仓库的 Secrets。
- 工作流日志不会打印任何凭证。
- 建议使用私有仓库；如果公开，至少确保 Secrets 里没有可被读取的内容（Secrets 本身不会暴露）。
