/**
 * CheckinHub Cookie Helper - 弹窗逻辑
 */

const STORAGE_KEY = "checkinhub";
const SITES = {
  bilibili: {
    label: "B站",
    login: "https://passport.bilibili.com/login",
    home: "https://www.bilibili.com",
    format(data) {
      return `SESSDATA=${data.SESSDATA}; bili_jct=${data.bili_jct}`;
    },
    copyLabel: "BILIBILI_ACCOUNTS",
  },
  netease: {
    label: "网易云",
    login: "https://music.163.com/#/login",
    home: "https://music.163.com",
    format(data, playlist) {
      return playlist ? `${data.cookie}|${playlist}` : data.cookie;
    },
    copyLabel: "NETEASE_ACCOUNTS",
  },
  tieba: {
    label: "贴吧",
    login: "https://passport.baidu.com/v2/?login&tpl=tb",
    home: "https://tieba.baidu.com",
    format(data) {
      return data.BDUSS;
    },
    copyLabel: "TIEBA_BDUSS",
  },
};

const DEFAULTS = {
  settings: { bilibili: true, netease: true, tieba: true, playlistId: "" },
  accounts: { bilibili: [], netease: [], tieba: [] },
};

let state = DEFAULTS;
let diagnostics = {};

async function loadState() {
  const stored = await chrome.storage.local.get(STORAGE_KEY);
  const value = stored[STORAGE_KEY] || {};
  state = {
    settings: { ...DEFAULTS.settings, ...(value.settings || {}) },
    accounts: { ...DEFAULTS.accounts, ...(value.accounts || {}) },
  };
}

async function saveState() {
  await chrome.storage.local.set({ [STORAGE_KEY]: state });
}

function formatTime(ts) {
  const date = new Date(ts);
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function setStatus(text, isError = false) {
  const node = document.getElementById("status");
  node.textContent = text;
  node.className = "status" + (isError ? " error" : "");
  if (text) {
    clearTimeout(setStatus.timer);
    setStatus.timer = setTimeout(() => {
      node.textContent = "";
    }, 3500);
  }
}

function formatForSite(siteKey, record) {
  const site = SITES[siteKey];
  return site.format(record.data, state.settings.playlistId);
}

function copyText(text) {
  return navigator.clipboard.writeText(text);
}

async function refreshFromCookies() {
  try {
    const response = await chrome.runtime.sendMessage({ type: "capture-all" });
    diagnostics = {};
    for (const [siteKey, value] of Object.entries(response?.result || {})) {
      if (value && value.missing) diagnostics[siteKey] = value;
    }
    await loadState();
    render();
  } catch (error) {
    setStatus("读取 Cookie 失败：" + error.message, true);
  }
}

function render() {
  for (const [siteKey, site] of Object.entries(SITES)) {
    const card = document.querySelector(`.card[data-site="${siteKey}"]`);
    if (!card) continue;

    const enabled = card.querySelector('[data-role="enabled"]');
    enabled.checked = Boolean(state.settings[siteKey]);

    const accounts = state.accounts[siteKey] || [];
    const dot = card.querySelector('[data-role="dot"]');
    const stateText = card.querySelector('[data-role="state"]');
    dot.classList.toggle("on", accounts.length > 0);
    if (accounts.length) {
      stateText.textContent = `已记录 ${accounts.length} 个`;
      stateText.title = "";
    } else {
      const diagnostic = diagnostics[siteKey];
      if (diagnostic && diagnostic.missing) {
        stateText.textContent = `未检测到（缺少 ${diagnostic.missing.join(" / ")}）`;
        stateText.title = diagnostic.found.length
          ? `已看到 Cookie：${diagnostic.found.join(", ")}`
          : "该域名下没有找到任何 Cookie";
      } else {
        stateText.textContent = "未检测到登录";
        stateText.title = "";
      }
    }

    const list = card.querySelector('[data-role="accounts"]');
    list.textContent = "";
    accounts.forEach((record, index) => {
      const item = document.createElement("li");

      const meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = `${record.id} · ${formatTime(record.ts)}`;
      item.appendChild(meta);

      const ops = document.createElement("span");
      ops.className = "ops";

      const copy = document.createElement("button");
      copy.textContent = "复制";
      copy.addEventListener("click", async () => {
        await copyText(formatForSite(siteKey, record));
        setStatus(`已复制 ${site.label} 凭据`);
      });
      ops.appendChild(copy);

      const remove = document.createElement("button");
      remove.textContent = "删除";
      remove.className = "danger";
      remove.addEventListener("click", async () => {
        state.accounts[siteKey].splice(index, 1);
        await saveState();
        render();
        setStatus(`已删除 ${site.label} 记录`);
      });
      ops.appendChild(remove);

      item.appendChild(ops);
      list.appendChild(item);
    });
  }

  document.getElementById("playlist").value = state.settings.playlistId || "";
}

function copyAll() {
  const blocks = [];
  for (const [siteKey, site] of Object.entries(SITES)) {
    const accounts = state.accounts[siteKey] || [];
    if (!accounts.length) continue;
    const lines = accounts.map((record) => formatForSite(siteKey, record));
    blocks.push(`=== ${site.copyLabel} ===\n${lines.join("\n")}`);
  }
  if (!blocks.length) {
    setStatus("还没有记录到任何账号，请先登录", true);
    return;
  }
  copyText(blocks.join("\n\n")).then(() => {
    setStatus("已复制全部凭据，粘贴到 GitHub Secrets 即可");
  });
}

function bindEvents() {
  for (const [siteKey, site] of Object.entries(SITES)) {
    const card = document.querySelector(`.card[data-site="${siteKey}"]`);

    card.querySelector('[data-role="enabled"]').addEventListener("change", async (event) => {
      state.settings[siteKey] = event.target.checked;
      await saveState();
      if (event.target.checked) {
        const response = await chrome.runtime.sendMessage({ type: "capture", site: siteKey });
        if (response?.record?.missing) diagnostics[siteKey] = response.record;
        else delete diagnostics[siteKey];
        await loadState();
        render();
      }
    });

    card.querySelector('[data-role="login"]').addEventListener("click", () => {
      chrome.tabs.create({ url: site.login });
    });

    card.querySelector('[data-role="home"]').addEventListener("click", () => {
      chrome.tabs.create({ url: site.home });
    });

    card.querySelector('[data-role="copy"]').addEventListener("click", async () => {
      const accounts = state.accounts[siteKey] || [];
      if (!accounts.length) {
        setStatus(`${site.label} 还没有记录，请先登录`, true);
        return;
      }
      await copyText(accounts.map((record) => formatForSite(siteKey, record)).join("\n"));
      setStatus(`已复制 ${site.label} 凭据`);
    });
  }

  document.getElementById("playlist").addEventListener("input", async (event) => {
    state.settings.playlistId = event.target.value.trim();
    await saveState();
    render();
  });

  document.getElementById("refresh").addEventListener("click", () => {
    refreshFromCookies().then(() => setStatus("已刷新"));
  });

  document.getElementById("copy-all").addEventListener("click", copyAll);

  document.getElementById("clear").addEventListener("click", async () => {
    if (!confirm("清空所有已记录的 Cookie？")) return;
    state.accounts = { bilibili: [], netease: [], tieba: [] };
    await saveState();
    render();
    setStatus("已清空");
  });
}

(async function init() {
  await loadState();
  bindEvents();
  render();
  await refreshFromCookies();
})();
