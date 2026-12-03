package local.checkinhub.cookie.cookie

/**
 * 一个平台的登录与 Cookie 规则，对应浏览器扩展 background.js 里的 SITES。
 *
 * urls 按顺序读取 Cookie，后读到的同名项覆盖先读到的项。淘宝闪购把 ele.me
 * 放在最后，保证 cookie2 等同名 Cookie 优先使用饿了么域的值。
 */
data class CookieSite(
    val key: String,
    val label: String,
    val loginUrl: String,
    val urls: List<String>,
    val required: List<String>,
    /** 复制时输出的 Cookie 名；null 表示输出全部（网易云）。 */
    val copyNames: List<String>?,
    val idField: String,
    val idFallbacks: List<String>,
    val copyLabel: String,
    val iconText: String,
)

object CookieSites {
    val bilibili = CookieSite(
        key = "bilibili",
        label = "B站",
        loginUrl = "https://passport.bilibili.com/login",
        urls = listOf(
            "https://www.bilibili.com/",
            "https://api.bilibili.com/x/web-interface/nav",
            "https://passport.bilibili.com/login",
        ),
        required = listOf("SESSDATA", "bili_jct"),
        copyNames = listOf("SESSDATA", "bili_jct"),
        idField = "DedeUserID",
        idFallbacks = listOf("SESSDATA"),
        copyLabel = "BILIBILI_ACCOUNTS",
        iconText = "哔",
    )

    val netease = CookieSite(
        key = "netease",
        label = "网易云",
        loginUrl = "https://music.163.com/",
        urls = listOf(
            "https://music.163.com/",
            "https://music.163.com/m/",
        ),
        required = listOf("MUSIC_U"),
        copyNames = null,
        idField = "MUSIC_U",
        idFallbacks = emptyList(),
        copyLabel = "NETEASE_ACCOUNTS",
        iconText = "云",
    )

    val tieba = CookieSite(
        key = "tieba",
        label = "贴吧",
        loginUrl = "https://passport.baidu.com/v2/?login&tpl=tb&u=https%3A%2F%2Ftieba.baidu.com%2F",
        urls = listOf(
            "https://tieba.baidu.com/",
            "https://passport.baidu.com/",
        ),
        required = listOf("BDUSS"),
        copyNames = listOf("BDUSS"),
        idField = "BDUSS",
        idFallbacks = emptyList(),
        copyLabel = "TIEBA_BDUSS",
        iconText = "贴",
    )

    val taobao = CookieSite(
        key = "taobao",
        label = "淘宝闪购",
        loginUrl = "https://h5.ele.me/",
        urls = listOf(
            "https://www.taobao.com/",
            "https://login.taobao.com/",
            "https://i.taobao.com/",
            "https://www.tmall.com/",
            "https://www.ele.me/",
            "https://tb.ele.me/",
            "https://h5.ele.me/",
        ),
        required = listOf("SID", "cookie2"),
        copyNames = listOf(
            "SID", "cookie2", "unb", "_tb_token_", "sgcookie", "t", "cna",
            "_m_h5_tk", "_m_h5_tk_enc", "cookie17", "_l_g_", "lgc", "tracknick", "dnk",
        ),
        idField = "unb",
        idFallbacks = listOf("SID"),
        copyLabel = "ELEME_COOKIES",
        iconText = "淘",
    )

    val all: List<CookieSite> = listOf(bilibili, netease, tieba, taobao)

    fun byKey(key: String?): CookieSite? = all.firstOrNull { it.key == key }
}

/** 展示用账号标识：只保留末 6 位，避免在首页露出完整凭据。 */
fun maskId(value: String): String {
    if (value.length <= 6) return value
    return "…" + value.takeLast(6)
}
