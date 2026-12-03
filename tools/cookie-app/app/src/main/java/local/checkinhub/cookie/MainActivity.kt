package local.checkinhub.cookie

import android.os.Bundle
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.WebStorage
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.edit
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import local.checkinhub.cookie.cookie.CaptureResult
import local.checkinhub.cookie.cookie.CookieCapture
import local.checkinhub.cookie.cookie.CookieFormatter
import local.checkinhub.cookie.cookie.CookieSites
import local.checkinhub.cookie.cookie.WebViewCookieSource
import local.checkinhub.cookie.ui.CookieTheme
import local.checkinhub.cookie.ui.HomeScreen

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 本 App 允许系统截屏/录屏：显式清除 FLAG_SECURE，避免后续改动误设。
        window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)

        setContent {
            val dark = isSystemInDarkTheme()
            SideEffect {
                val transparent = android.graphics.Color.TRANSPARENT
                val style = if (dark) SystemBarStyle.dark(transparent)
                else SystemBarStyle.light(transparent, transparent)
                enableEdgeToEdge(statusBarStyle = style, navigationBarStyle = style)
            }
            CookieTheme(dark) {
                val context = LocalContext.current
                val prefs = remember { context.getSharedPreferences(SETTINGS, MODE_PRIVATE) }
                val cookieSource = remember { WebViewCookieSource(CookieManager.getInstance()) }
                var captures by remember { mutableStateOf<Map<String, CaptureResult>>(emptyMap()) }
                var playlistId by remember {
                    mutableStateOf(prefs.getString(KEY_PLAYLIST, "").orEmpty())
                }
                var refreshTick by remember { mutableIntStateOf(0) }

                LaunchedEffect(refreshTick) {
                    captures = CookieSites.all.associate { site ->
                        site.key to CookieCapture.capture(cookieSource, site)
                    }
                    // 登录页写入的 Cookie 可能还在内存里，顺手落盘。
                    CookieManager.getInstance().flush()
                }

                val lifecycleOwner = LocalLifecycleOwner.current
                DisposableEffect(lifecycleOwner) {
                    val observer = LifecycleEventObserver { _, event ->
                        if (event == Lifecycle.Event.ON_RESUME) refreshTick++
                    }
                    lifecycleOwner.lifecycle.addObserver(observer)
                    onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
                }

                HomeScreen(
                    captures = captures,
                    playlistId = playlistId,
                    onOpenSite = { site ->
                        context.startActivity(LoginActivity.intent(context, site.key))
                    },
                    onRefresh = { refreshTick++ },
                    onPlaylistChange = { value ->
                        val normalized = CookieFormatter.normalizePlaylist(value)
                        playlistId = normalized
                        prefs.edit { putString(KEY_PLAYLIST, normalized) }
                    },
                    onClearAll = {
                        CookieManager.getInstance().removeAllCookies { _ ->
                            runOnUiThread {
                                CookieManager.getInstance().flush()
                                WebStorage.getInstance().deleteAllData()
                                refreshTick++
                            }
                        }
                    },
                )
            }
        }
    }

    private companion object {
        const val SETTINGS = "settings"
        const val KEY_PLAYLIST = "netease_playlist"
    }
}
