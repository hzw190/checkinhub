/**
 * CheckinHub Cookie Helper - 后台脚本
 *
 * 只做一件事：当 B站 / 网易云 / 贴吧 / 淘宝的 Cookie 变化时，把登录需要的字段
 * 保存到 chrome.storage.local。数据不会离开本机。
 */

const SITES = {
  bilibili: {
    label: "B站",
    domains: ["bilibili.com"],
    urls: ["https://www.bilibili.com/", "https://passport.bilibili.com/"],
    required: ["SESSDATA", "bili_jct"],
    pick: ["SESSDATA", "bili_jct", "DedeUserID"],
    idField: "DedeUserID",
  },
  netease: {
    label: "网易云",
    domains: ["music.163.com", "163.com"],
    urls: ["https://music.163.com/", "https://www.163.com/"],
    required: ["MUSIC_U"],
    pick: null, // 保存完整 Cookie
    idField: "MUSIC_U",
  },
  tieba: {
    label: "贴吧",
    domains: ["tieba.baidu.com", "baidu.com"],
    urls: ["https://tieba.baidu.com/", "https://passport.baidu.com/"],
    required: ["BDUSS"],
    pick: ["BDUSS"],
    idField: "BDUSS",
  },
  taobao: {
    label: "淘宝闪购",
    domains: ["taobao.com", "tmall.com", "ele.me", "eleme.hk"],
    urls: [
      "https://h5.ele.me/",
      "https://tb.ele.me/",
      "https://www.ele.me/",
      "https://passport.ele.me/",
      "https://www.taobao.com/",
      "https://login.taobao.com/",
      "https://i.taobao.com/",
      "https://www.tmall.com/",
    ],
    required: ["SID", "cookie2"],
    pick: [
      "SID", "cookie2", "unb", "_tb_token_", "sgcookie", "t", "cna",
      "_m_h5_tk", "_m_h5_tk_enc", "cookie17", "_l_g_", "lgc", "tracknick", "dnk",
    ],
    idField: "unb",
    idFallbacks: ["SID"],
    // 同一个 cookie2 可能同时存在于淘宝域和饿了么域，优先用饿了么域。
    prefer: ["ele.me", "eleme.hk"],
  },
};

const STORAGE_KEY = "checkinhub";
const DEFAULTS = {
  settings: { bilibili: true, netease: true, tieba: true, taobao: true, playlistId: "" },
  accounts: { bilibili: [], netease: [], tieba: [], taobao: [] },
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

function matchesDomain(domain, bases) {
  const clean = String(domain || "").replace(/^\./, "").toLowerCase();
  return bases.some((base) => clean === base || clean.endsWith("." + base));
}

function matchesSite(domain, site) {
  return matchesDomain(domain, site.domains);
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

  // 四路合并：按名字、按 URL、按域名、全量扫描，避免漏掉父域/host-only Cookie
  const seen = new Set();
  const collected = [];
  const addAll = (list) => {
    for (const cookie of list || []) {
      const key = cookie.name + "|" + cookie.domain + "|" + cookie.path;
      if (!seen.has(key)) {
        seen.add(key);
        collected.push(cookie);
      }
    }
  };
  const names = new Set([...site.required, ...(site.pick || [])]);
  for (const name of names) {
    try {
      addAll(await chrome.cookies.getAll({ name }));
    } catch (error) {
      // 没有对应域权限时忽略
    }
  }
  for (const url of site.urls || []) {
    try {
      addAll(await chrome.cookies.getAll({ url }));
    } catch (error) {
      // 忽略单个 URL 失败
    }
  }
  for (const domain of site.domains) {
    try {
      addAll(await chrome.cookies.getAll({ domain }));
    } catch (error) {
      // 忽略单个域名失败
    }
  }
  try {
    const all = await chrome.cookies.getAll({});
    addAll(all.filter((cookie) => matchesSite(cookie.domain, site)));
  } catch (error) {
    // 忽略全量扫描失败
  }
  const cookies = collected;
  const relevant = cookies.filter((cookie) => matchesSite(cookie.domain, site));
  const map = {};
  for (const cookie of relevant) {
    // 同名 Cookie 可能有多个域/路径，优先保留根路径
    if (!(cookie.name in map) || cookie.path === "/") {
      map[cookie.name] = cookie.value;
    }
  }
  if (site.prefer) {
    for (const cookie of relevant) {
      if (!matchesDomain(cookie.domain, site.prefer)) continue;
      if (cookie.path === "/" || !(cookie.name in map)) {
        map[cookie.name] = cookie.value;
      }
    }
  }
  if (!site.required.every((name) => map[name])) {
    return {
      missing: site.required.filter((name) => !map[name]),
      found: Object.keys(map).slice(0, 15),
      foundDomains: relevant.slice(0, 12).map((cookie) => cookie.name + "@" + cookie.domain),
    };
  }

  let data;
  let idValue;
  if (site.pick === null) {
    // 同一个 Cookie 名可能落在多个域名/路径下，按名字去重，避免拼出几十个重复项
    data = {
      cookie: Object.entries(map)
        .map(([name, value]) => `${name}=${value}`)
        .join("; "),
    };
    idValue = map[site.idField] || "";
  } else {
    data = {};
    for (const name of site.pick) {
      if (map[name]) data[name] = map[name];
    }
    idValue = map[site.idField] || "";
  }
  if (!idValue) {
    idValue = (site.idFallbacks || []).map((name) => map[name]).find(Boolean) || "";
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
