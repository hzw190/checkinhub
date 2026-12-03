package local.checkinhub.cookie.cookie

import android.webkit.CookieManager

/** 读取某个 URL 会带上的 Cookie 请求头。抽成接口便于单元测试。 */
fun interface CookieSource {
    fun cookieHeader(url: String): String?
}

/** 真机实现：WebView 的 Cookie 存储（含 HttpOnly Cookie）。 */
class WebViewCookieSource(private val manager: CookieManager) : CookieSource {
    override fun cookieHeader(url: String): String? = try {
        manager.getCookie(url)
    } catch (_: Throwable) {
        null
    }
}

data class CookieRecord(
    val site: CookieSite,
    val id: String,
    val values: Map<String, String>,
)

sealed interface CaptureResult {
    data class Ready(val record: CookieRecord) : CaptureResult
    data class Missing(val missing: List<String>, val foundNames: List<String>) : CaptureResult
}

object CookieCapture {

    /**
     * 依次读取 site.urls 的 Cookie 并合并，后读到的同名项覆盖先读到的项。
     * 必需字段齐全才算登录成功，与扩展的判断一致。
     */
    fun capture(source: CookieSource, site: CookieSite): CaptureResult {
        val values = LinkedHashMap<String, String>()
        for (url in site.urls) {
            parseCookieHeader(source.cookieHeader(url)).forEach { (name, value) ->
                values[name] = value
            }
        }
        val missing = site.required.filter { values[it].isNullOrEmpty() }
        if (missing.isNotEmpty()) {
            return CaptureResult.Missing(missing = missing, foundNames = values.keys.toList())
        }
        val id = idValue(site, values)
        return CaptureResult.Ready(CookieRecord(site = site, id = maskId(id), values = values))
    }

    private fun idValue(site: CookieSite, values: Map<String, String>): String {
        values[site.idField]?.takeIf { it.isNotEmpty() }?.let { return it }
        for (name in site.idFallbacks) {
            values[name]?.takeIf { it.isNotEmpty() }?.let { return it }
        }
        return ""
    }
}

/** 解析 "a=1; b=2" 形式的 Cookie 请求头，保留出现顺序。 */
fun parseCookieHeader(header: String?): List<Pair<String, String>> {
    if (header.isNullOrBlank()) return emptyList()
    val result = ArrayList<Pair<String, String>>()
    for (part in header.split(';')) {
        val index = part.indexOf('=')
        if (index <= 0) continue
        val name = part.substring(0, index).trim()
        if (name.isEmpty()) continue
        result += name to part.substring(index + 1).trim()
    }
    return result
}
