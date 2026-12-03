package local.checkinhub.cookie.cookie

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CookieCaptureTest {

    private class FakeSource(private val headers: Map<String, String>) : CookieSource {
        override fun cookieHeader(url: String): String? = headers[url]
    }

    @Test
    fun `bilibili needs SESSDATA and bili_jct`() {
        val site = CookieSites.bilibili
        val source = FakeSource(
            mapOf(
                "https://www.bilibili.com/" to "SESSDATA=sess; buvid3=buv",
                "https://passport.bilibili.com/login" to "SESSDATA=sess; bili_jct=csrf; DedeUserID=123456789",
            )
        )
        val result = CookieCapture.capture(source, site)
        assertTrue(result is CaptureResult.Ready)
        val record = (result as CaptureResult.Ready).record
        assertEquals("…456789", record.id)
        assertEquals("sess", record.values["SESSDATA"])
        assertEquals("csrf", record.values["bili_jct"])
    }

    @Test
    fun `missing required cookie is reported with its name`() {
        val source = FakeSource(mapOf("https://www.bilibili.com/" to "SESSDATA=sess; buvid3=buv"))
        val result = CookieCapture.capture(source, CookieSites.bilibili)
        assertTrue(result is CaptureResult.Missing)
        assertEquals(listOf("bili_jct"), (result as CaptureResult.Missing).missing)
    }

    @Test
    fun `later url wins so eleme cookie2 overrides taobao cookie2`() {
        val source = FakeSource(
            mapOf(
                "https://www.taobao.com/" to "cookie2=taobao; SID=taobao-sid; unb=42",
                "https://h5.ele.me/" to "cookie2=eleme; SID=eleme-sid",
            )
        )
        val record = (CookieCapture.capture(source, CookieSites.taobao) as CaptureResult.Ready).record
        assertEquals("eleme", record.values["cookie2"])
        assertEquals("eleme-sid", record.values["SID"])
        assertEquals("42", record.values["unb"])
        assertEquals("42", record.id)
    }

    @Test
    fun `netease keeps the whole cookie header`() {
        val source = FakeSource(
            mapOf("https://music.163.com/" to "MUSIC_U=token-abcdef; __csrf=csrf; NMTID=id")
        )
        val record = (CookieCapture.capture(source, CookieSites.netease) as CaptureResult.Ready).record
        assertEquals(setOf("MUSIC_U", "__csrf", "NMTID"), record.values.keys)
        assertEquals("…abcdef", record.id)
    }

    @Test
    fun `cookie header parser skips malformed parts and keeps equals in values`() {
        val parsed = parseCookieHeader("a=1; broken; b=x=y; =nope; c=3")
        assertEquals(listOf("a" to "1", "b" to "x=y", "c" to "3"), parsed)
    }

    @Test
    fun `mask keeps short values untouched`() {
        assertEquals("abc", maskId("abc"))
        assertEquals("…abcdef", maskId("123456abcdef"))
    }
}
