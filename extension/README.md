# CheckinHub Cookie Helper

登录 B站 / 网易云 / 贴吧后自动记录 Cookie，一键复制到 CheckinHub。数据只保存在本机浏览器。

## 安装（Chrome / Edge）

1. 解压 `checkinhub-extension.zip`，得到 `checkinhub-extension/` 目录。
2. 打开 `chrome://extensions`（Edge 为 `edge://extensions`）。
3. 右上角开启「开发者模式」。
4. 点击「加载已解压的扩展程序」，选择 `checkinhub-extension/` 目录。
5. 固定扩展图标到工具栏，点击即可使用。

## 使用

1. 三个站点默认都开启「记录」；不需要的站点可以关掉。
2. 点对应站点的「扫码 / 网页登录」：
   - B站：`passport.bilibili.com`，默认扫码，可切换账号密码；
   - 网易云：`music.163.com` 登录页，默认扫码，可切换手机号/邮箱；
   - 贴吧：百度通行证，支持扫码或账号密码。
3. 登录成功后扩展自动记录，弹窗显示「已记录 N 个」。
4. 点单站「复制」，或底部「复制全部」，粘贴到 GitHub Secrets 或发给 AI 配置。

## 复制出来的格式

```text
=== BILIBILI_ACCOUNTS ===
SESSDATA=...; bili_jct=...

=== NETEASE_ACCOUNTS ===
MUSIC_U=...; __csrf=...|歌单ID

=== TIEBA_BDUSS ===
...
```

- 多账号：退出后登录另一个账号，扩展会追加一条（按账号 ID 去重）。
- 网易云歌单 ID 在弹窗底部填写，可选。
- 每个站点最多保留 10 个账号快照。

## 安全

- 扩展只使用 `cookies`、`storage`、`tabs` 权限，不发起任何网络请求，不上传数据。
- `SESSDATA` / `MUSIC_U` / `BDUSS` 是 HttpOnly Cookie，网页 JS 读不到，但扩展的 `chrome.cookies` API 可以读取。
- 复制出来的内容等同登录凭证，不要发到公开群聊或提交到仓库。
- 不再使用时，点「清空记录」或直接移除扩展。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 显示「未检测到登录」 | 确认已登录，点「刷新」；检查该站点的「记录」开关是否开启 |
| 登录后没有自动记录 | 有些站点会延迟写入 Cookie，回到扩展点一次「刷新」 |
| 复制后签到仍提示 Cookie 无效 | 确认复制的是完整字段；B站需要 `SESSDATA` 和 `bili_jct` 同时存在 |
| 切换账号后旧账号还在 | 旧快照会保留，方便多账号；不需要时点「删除」 |
