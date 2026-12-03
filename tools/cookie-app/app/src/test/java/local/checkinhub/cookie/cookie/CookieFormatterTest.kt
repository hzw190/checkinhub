package local.checkinhub.cookie.cookie

import org.junit.Assert.assertEquals
import org.junit.Test

class CookieFormatterTest {

    private fun record(site: CookieSite, values: Map<String, String>): CookieRecord =
        CookieRecord(site = site, id = maskId(values[site.idField].orEmpty()), values = values)

    @Test
    fun `bilibili copies only the two accepted names in order`() {
        val line = CookieFormatter.line(
            record(
                CookieSites.bilibili,
                mapOf("DedeUserID" to "9", "bili_jct" to "csrf", "SESSDATA" to "sess", "buvid3" to "buv"),
            )
        )
        assertEquals("SESSDATA=sess; bili_jct=csrf", line)
    }

    @Test
    fun `netease appends playlist id`() {
        val line = CookieFormatter.line(
            record(CookieSites.netease, mapOf("MUSIC_U" to "token", "__csrf" to "csrf")),
            playlistId = "3011604420",
        )
        assertEquals("MUSIC_U=token; __csrf=csrf|3011604420", line)
    }

    @Test
    fun `netease ignores non numeric playlist ids`() {
        val line = CookieFormatter.line(
            record(CookieSites.netease, mapOf("MUSIC_U" to "token")),
            playlistId = " https://music.163.com/playlist?id=42 ",
        )
        // 只保留数字，得到 16342；不会把 URL 原样拼进 Cookie。
        assertEquals("MUSIC_U=token|16342", line)
    }

    @Test
    fun `tieba copies the bare BDUSS value`() {
        val line = CookieFormatter.line(record(CookieSites.tieba, mapOf("BDUSS" to "bduss-value", "BAIDUID" to "x")))
        assertEquals("bduss-value", line)
    }

    @Test
    fun `taobao keeps pick order and skips unknown names`() {
        val line = CookieFormatter.line(
            record(
                CookieSites.taobao,
                mapOf("unb" to "42", "cookie2" to "c2", "SID" to "sid", "unknown" to "x"),
            )
        )
        assertEquals("SID=sid; cookie2=c2; unb=42", line)
    }

    @Test
    fun `copy all uses fixed site order and blank line between blocks`() {
        val taobao = record(CookieSites.taobao, mapOf("SID" to "s", "cookie2" to "c"))
        val bilibili = record(CookieSites.bilibili, mapOf("SESSDATA" to "a", "bili_jct" to "b"))
        val text = CookieFormatter.copyAll(listOf(taobao, bilibili))
        assertEquals(
            "=== BILIBILI_ACCOUNTS ===\nSESSDATA=a; bili_jct=b\n\n=== ELEME_COOKIES ===\nSID=s; cookie2=c",
            text,
        )
    }
}
