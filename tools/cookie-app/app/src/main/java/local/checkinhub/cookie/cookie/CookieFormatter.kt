package local.checkinhub.cookie.cookie

/** 把抓取结果拼成 CheckinHub / 本地任务可以直接使用的文本。 */
object CookieFormatter {

    /** 与扩展 popup.js 的 format 保持一致。 */
    fun line(record: CookieRecord, playlistId: String = ""): String {
        val site = record.site
        return when (site.key) {
            "netease" -> buildString {
                append(record.values.entries.joinToString("; ") { (name, value) -> "$name=$value" })
                val playlist = normalizePlaylist(playlistId)
                if (playlist.isNotEmpty()) append("|").append(playlist)
            }
            "tieba" -> record.values["BDUSS"].orEmpty()
            else -> site.copyNames.orEmpty()
                .mapNotNull { name ->
                    record.values[name]?.takeIf { it.isNotEmpty() }?.let { "$name=$it" }
                }
                .joinToString("; ")
        }
    }

    fun block(record: CookieRecord, playlistId: String = ""): String =
        "=== ${record.site.copyLabel} ===\n${line(record, playlistId)}"

    /** 按 B站、网易云、贴吧、淘宝闪购 的固定顺序汇总，块之间空一行。 */
    fun copyAll(records: List<CookieRecord>, playlistId: String = ""): String {
        val order = CookieSites.all.withIndex().associate { (index, site) -> site.key to index }
        return records
            .sortedBy { order[it.site.key] ?: Int.MAX_VALUE }
            .joinToString("\n\n") { block(it, playlistId) }
    }

    /** 歌单 ID 只保留数字，避免把任意文本拼进 Cookie 串。 */
    fun normalizePlaylist(raw: String): String =
        raw.filter { it.isDigit() }.take(24)
}
