/**
 * CheckinHub Cookie Helper - 后台脚本
 *
 * 只做一件事：当 B站 / 网易云 / 贴吧的 Cookie 变化时，把登录需要的字段
 * 保存到 chrome.storage.local。数据不会离开本机。
 */

const SITES = {
  bilibili: {
    label: "B站",
    domains: ["bilibili.com"],
    urls: ["https://www.bilibili.com/"],
    required: ["SESSDATA", "bili_jct"],
    pick: ["SESSDATA", "bili_jct", "DedeUserID"],
    idField: "DedeUserID",
  },
  netease: {
    label: "网易云",
    domains: ["music.163.com", "163.com"],
    urls: ["https://music.163.com/"],
    required: ["MUSIC_U"],
    pick: null, // 保存完整 Cookie
    idField: "MUSIC_U",
  },
  tieba: {
    label: "贴吧",
    domains: ["tieba.baidu.com", "baidu.com"],
    urls: ["https://tieba.baidu.com/"],
    required: ["BDUSS"],
    pick: ["BDUSS"],
    idField: "BDUSS",
  },
};

const STORAGE_KEY = "checkinhub";
const DEFAULTS = {
  settings: { bilibili: true, netease: true, tieba: true, playlistId: "" },
  accounts: { bilibili: [], netease: [], tieba: [] },
};

async function loadState() {
  const stored = await chrome.storage.local.get(STORAGE_KEY);
  const state = stored[STORAGE_KEY] || {};
  return {
    settings: { ...DEFAULTS.settings, ...(state.settings || {}) },
    accounts: { ...DEFAULTS.accounts, ...(state.accounts || {}) },
  };
}

async function saveState(state) {
  await chrome.storage.local.set({ [STORAGE_KEY]: state });
}

function matchesSite(domain, site) {
  const clean = String(domain || "").replace(/^\./, "").toLowerCase();
  return site.domains.some((base) => clean === base || clean.endsWith("." + base));
}

function siteOfDomain(domain) {
  for (const [key, site] of Object.entries(SITES)) {
    if (matchesSite(domain, site)) return key;
  }
  return null;
}

function maskId(value) {
  const text = String(value || "");
  if (text.length <= 6) return text;
  return "…" + text.slice(-6);
}

async function capture(siteKey) {
  const site = SITES[siteKey];
  if (!site) return null;

  const state = await loadState();
  if (!state.settings[siteKey]) return null;

  // 按 URL 查询最可靠：会自动包含父域（如 .163.com / .baidu.com）的 Cookie
  const seen = new Set();
  const cookies = [];
  for (const url of site.urls || ["https://" + site.domains[0] + "/"]) {
    const list = await chrome.cookies.getAll({ url });
    for (const cookie of list) {
      const key = cookie.name + "|" + cookie.domain + "|" + cookie.path;
      if (!seen.has(key)) {
        seen.add(key);
        cookies.push(cookie);
      }
    }
  }
  const map = {};
  for (const cookie of cookies) {
    // 同名 Cookie 可能有多个域/路径，优先保留根路径
    if (!(cookie.name in map) || cookie.path === "/") {
      map[cookie.name] = cookie.value;
    }
  }
  if (!site.required.every((name) => map[name])) {
    return {
      missing: site.required.filter((name) => !map[name]),
      found: Object.keys(map).slice(0, 15),
      foundDomains: cookies.slice(0, 10).map((cookie) => cookie.name + "@" + cookie.domain),
    };
  }

  let data;
  let idValue;
  if (site.pick === null) {
    data = {
      cookie: cookies.map((cookie) => `${cookie.name}=${cookie.value}`).join("; "),
    };
    idValue = map[site.idField] || "";
  } else {
    data = {};
    for (const name of site.pick) {
      if (map[name]) data[name] = map[name];
    }
    idValue = map[site.idField] || Object.values(data)[0] || "";
  }

  const id = maskId(idValue);
  const accounts = state.accounts[siteKey] || [];
  const existing = accounts.find((item) => item.id === id);
  const record = { id, ts: Date.now(), data };
  if (existing) {
    existing.ts = record.ts;
    existing.data = record.data;
  } else {
    accounts.unshift(record);
    state.accounts[siteKey] = accounts.slice(0, 10);
  }
  await saveState(state);
  return record;
}

const timers = {};

function scheduleCapture(siteKey) {
  if (timers[siteKey]) clearTimeout(timers[siteKey]);
  timers[siteKey] = setTimeout(() => {
    capture(siteKey).catch(() => {});
    delete timers[siteKey];
  }, 800);
}

chrome.cookies.onChanged.addListener((info) => {
  const siteKey = siteOfDomain(info.cookie.domain);
  if (siteKey) scheduleCapture(siteKey);
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  (async () => {
    if (message?.type === "capture") {
      const record = await capture(message.site);
      sendResponse({ ok: true, record });
      return;
    }
    if (message?.type === "capture-all") {
      const result = {};
      for (const key of Object.keys(SITES)) {
        result[key] = await capture(key);
      }
      sendResponse({ ok: true, result });
      return;
    }
    sendResponse({ ok: false });
  })();
  return true;
});

chrome.runtime.onInstalled.addListener(() => {
  loadState().then((state) => saveState(state));
});
