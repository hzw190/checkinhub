package local.checkinhub.cookie.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/** 登录页顶栏的深色，与参考图保持一致。 */
val Navy = Color(0xFF161A2E)
val OkGreen = Color(0xFF16A34A)
val WarnAmber = Color(0xFFF59E0B)

private val LightColors = lightColorScheme(
    primary = Color(0xFF2563EB),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFDBEAFE),
    onPrimaryContainer = Color(0xFF0B2A5B),
    background = Color(0xFFF6F7FB),
    onBackground = Color(0xFF111827),
    surface = Color.White,
    onSurface = Color(0xFF111827),
    surfaceVariant = Color(0xFFF1F3F9),
    onSurfaceVariant = Color(0xFF5B6475),
    outline = Color(0xFFE3E8EF),
    outlineVariant = Color(0xFFEDF0F5),
    error = Color(0xFFDC2626),
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFF7CB0FF),
    onPrimary = Color(0xFF06224F),
    primaryContainer = Color(0xFF1E3A5F),
    onPrimaryContainer = Color(0xFFDBEAFE),
    background = Color(0xFF0D1117),
    onBackground = Color(0xFFE6EDF3),
    surface = Color(0xFF161B22),
    onSurface = Color(0xFFE6EDF3),
    surfaceVariant = Color(0xFF1F2630),
    onSurfaceVariant = Color(0xFF9AA4B2),
    outline = Color(0xFF30363D),
    outlineVariant = Color(0xFF262D36),
    error = Color(0xFFF85149),
)

@Composable
fun CookieTheme(dark: Boolean, content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (dark) DarkColors else LightColors,
        content = content,
    )
}

fun brandColor(siteKey: String): Color = when (siteKey) {
    "bilibili" -> Color(0xFFFB7299)
    "netease" -> Color(0xFFE60026)
    "tieba" -> Color(0xFF2D78F4)
    else -> Color(0xFFFF5A1F)
}
