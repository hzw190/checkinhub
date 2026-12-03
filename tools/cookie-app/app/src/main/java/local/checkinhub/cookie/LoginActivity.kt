package local.checkinhub.cookie

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.SideEffect
import local.checkinhub.cookie.cookie.CookieSites
import local.checkinhub.cookie.ui.CookieTheme
import local.checkinhub.cookie.ui.LoginScreen

class LoginActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val site = CookieSites.byKey(intent.getStringExtra(EXTRA_SITE))
        if (site == null) {
            finish()
            return
        }
        window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)

        setContent {
            val dark = isSystemInDarkTheme()
            SideEffect {
                val transparent = android.graphics.Color.TRANSPARENT
                enableEdgeToEdge(
                    // 顶栏固定深色，状态栏始终用浅色图标。
                    statusBarStyle = SystemBarStyle.dark(transparent),
                    navigationBarStyle = if (dark) SystemBarStyle.dark(transparent)
                    else SystemBarStyle.light(transparent, transparent),
                )
            }
            CookieTheme(dark) {
                LoginScreen(site = site, onFinish = { finish() })
            }
        }
    }

    companion object {
        private const val EXTRA_SITE = "site"

        fun intent(context: Context, siteKey: String): Intent =
            Intent(context, LoginActivity::class.java).putExtra(EXTRA_SITE, siteKey)
    }
}
