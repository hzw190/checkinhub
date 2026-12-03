package local.checkinhub.cookie.ui

import android.annotation.SuppressLint
import android.app.AlertDialog
import android.content.Context
import android.graphics.Color as AndroidColor
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.JsResult
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.delay
import local.checkinhub.cookie.cookie.CaptureResult
import local.checkinhub.cookie.cookie.CookieCapture
import local.checkinhub.cookie.cookie.CookieSite
import local.checkinhub.cookie.cookie.WebViewCookieSource

private sealed interface LoginStatus {
    data object Waiting : LoginStatus
    data object Ready : LoginStatus
    data object Captured : LoginStatus
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
fun LoginScreen(site: CookieSite, onFinish: () -> Unit) {
    val context = LocalContext.current
    val cookieSource = remember { WebViewCookieSource(CookieManager.getInstance()) }

    var status by remember { mutableStateOf<LoginStatus>(LoginStatus.Waiting) }
    var sawMissing by remember { mutableStateOf(false) }
    var webViewRef by remember { mutableStateOf<WebView?>(null) }
    var progress by remember { mutableIntStateOf(0) }

    fun evaluate(manual: Boolean) {
        val result = CookieCapture.capture(cookieSource, site)
        if (result is CaptureResult.Ready) {
            CookieManager.getInstance().flush()
            when {
                status is LoginStatus.Captured -> Unit
                manual || sawMissing -> {
                    status = LoginStatus.Captured
                    if (manual) toast(context, "已获取到 Cookie")
                }
                else -> status = LoginStatus.Ready
            }
        } else {
            sawMissing = true
            if (status !is LoginStatus.Captured) status = LoginStatus.Waiting
            if (manual) toast(context, "还未检测到登录 Cookie，请先在页面完成登录")
        }
    }

    // 进入页面时先判断一次；之后每秒轮询，登录成功会自动返回。
    LaunchedEffect(Unit) {
        evaluate(false)
        while (true) {
            delay(1000)
            evaluate(false)
        }
    }

    LaunchedEffect(status) {
        if (status is LoginStatus.Captured) {
            delay(1400)
            onFinish()
        }
    }

    val evaluateRef = rememberUpdatedState<(Boolean) -> Unit> { manual -> evaluate(manual) }
    BackHandler {
        val webView = webViewRef
        if (status !is LoginStatus.Captured && webView?.canGoBack() == true) {
            webView.goBack()
        } else {
            onFinish()
        }
    }

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).imePadding()) {
        LoginTopBar(
            title = "${site.label}登录",
            progress = progress,
            onBack = onFinish,
            onRefresh = { evaluate(true) },
        )

        AndroidView(
            modifier = Modifier.fillMaxWidth().weight(1f),
            factory = { ctx ->
                WebView(ctx).apply {
                    setBackgroundColor(AndroidColor.WHITE)
                    settings.javaScriptEnabled = true
                    settings.domStorageEnabled = true
                    settings.loadWithOverviewMode = true
                    settings.useWideViewPort = true
                    settings.allowFileAccess = false
                    settings.allowContentAccess = false
                    settings.setGeolocationEnabled(false)
                    settings.setSupportZoom(true)
                    settings.builtInZoomControls = true
                    settings.displayZoomControls = false
                    settings.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
                    settings.userAgentString = browserUserAgent(WebSettings.getDefaultUserAgent(ctx))

                    val cookies = CookieManager.getInstance()
                    cookies.setAcceptCookie(true)
                    cookies.setAcceptThirdPartyCookies(this, true)

                    webViewClient = object : WebViewClient() {
                        override fun shouldOverrideUrlLoading(
                            view: WebView,
                            request: WebResourceRequest,
                        ): Boolean {
                            // 只允许 http/https 留在 WebView，拦截唤起官方 App 的自定义 scheme。
                            val scheme = request.url.scheme?.lowercase()
                            return scheme != "http" && scheme != "https"
                        }

                        override fun onPageFinished(view: WebView, url: String) {
                            evaluateRef.value(false)
                        }
                    }

                    webChromeClient = object : WebChromeClient() {
                        override fun onProgressChanged(view: WebView, newProgress: Int) {
                            progress = newProgress
                        }

                        override fun onJsAlert(
                            view: WebView,
                            url: String,
                            message: String,
                            result: JsResult,
                        ): Boolean {
                            AlertDialog.Builder(view.context)
                                .setMessage(message)
                                .setPositiveButton("确定") { _, _ -> result.confirm() }
                                .setOnCancelListener { result.cancel() }
                                .show()
                            return true
                        }

                        override fun onJsConfirm(
                            view: WebView,
                            url: String,
                            message: String,
                            result: JsResult,
                        ): Boolean {
                            AlertDialog.Builder(view.context)
                                .setMessage(message)
                                .setPositiveButton("确定") { _, _ -> result.confirm() }
                                .setNegativeButton("取消") { _, _ -> result.cancel() }
                                .setOnCancelListener { result.cancel() }
                                .show()
                            return true
                        }
                    }

                    webViewRef = this
                    loadUrl(site.loginUrl)
                }
            },
        )

        LoginStatusBar(
            status = status,
            onFinish = onFinish,
        )
    }

    DisposableEffect(Unit) {
        onDispose {
            webViewRef?.let { webView ->
                (webView.parent as? ViewGroup)?.removeView(webView)
                webView.stopLoading()
                webView.destroy()
            }
        }
    }
}

@Composable
private fun LoginTopBar(
    title: String,
    progress: Int,
    onBack: () -> Unit,
    onRefresh: () -> Unit,
) {
    Surface(color = Navy, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.statusBarsPadding()) {
            Box(Modifier.fillMaxWidth().height(56.dp)) {
                IconButton(
                    onClick = onBack,
                    modifier = Modifier.align(Alignment.CenterStart).padding(start = 2.dp),
                ) {
                    Icon(
                        Icons.AutoMirrored.Filled.ArrowBack,
                        contentDescription = "返回首页",
                        tint = Color.White,
                    )
                }
                Text(
                    title,
                    modifier = Modifier.align(Alignment.Center),
                    color = Color.White,
                    fontSize = 19.sp,
                    fontWeight = FontWeight.SemiBold,
                )
                Row(
                    modifier = Modifier
                        .align(Alignment.CenterEnd)
                        .padding(end = 6.dp)
                        .clip(RoundedCornerShape(20.dp))
                        .clickable(role = Role.Button, onClick = onRefresh)
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        Icons.Filled.Refresh,
                        contentDescription = null,
                        modifier = Modifier.size(17.dp),
                        tint = Color.White,
                    )
                    Spacer(Modifier.width(5.dp))
                    Text("刷新抓取", color = Color.White, fontSize = 12.5.sp)
                }
            }
            if (progress in 1..99) {
                LinearProgressIndicator(
                    progress = { progress / 100f },
                    modifier = Modifier.fillMaxWidth().height(2.dp),
                    color = Color(0xFF6EA8FF),
                    trackColor = Color.White.copy(alpha = 0.16f),
                )
            }
        }
    }
}

@Composable
private fun LoginStatusBar(status: LoginStatus, onFinish: () -> Unit) {
    val active = status !is LoginStatus.Waiting
    val title = when (status) {
        LoginStatus.Waiting -> "等待登录…"
        LoginStatus.Ready, LoginStatus.Captured -> "已获取到 Cookie"
    }
    val subtitle = when (status) {
        LoginStatus.Waiting -> "在官方页面完成登录后会自动抓取"
        LoginStatus.Ready -> "可继续操作，或返回首页"
        LoginStatus.Captured -> "正在返回首页…"
    }

    Surface(color = MaterialTheme.colorScheme.surface, shadowElevation = 12.dp) {
        Column {
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .navigationBarsPadding()
                    .padding(horizontal = 20.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                StatusIndicator(active = active)
                Spacer(Modifier.width(11.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        title,
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Medium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Spacer(Modifier.height(2.dp))
                    Text(
                        subtitle,
                        fontSize = 11.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                if (active) {
                    TextButton(onClick = onFinish) { Text("返回首页", fontSize = 13.sp) }
                }
            }
        }
    }
}

@Composable
private fun StatusIndicator(active: Boolean) {
    Box(Modifier.size(18.dp), contentAlignment = Alignment.Center) {
        if (active) {
            Box(
                Modifier.size(18.dp).clip(CircleShape).background(OkGreen),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    Icons.Filled.Check,
                    contentDescription = null,
                    tint = Color.White,
                    modifier = Modifier.size(12.dp),
                )
            }
        } else {
            val transition = rememberInfiniteTransition(label = "waiting")
            val alpha by transition.animateFloat(
                initialValue = 0.35f,
                targetValue = 1f,
                animationSpec = infiniteRepeatable(tween(900), RepeatMode.Reverse),
                label = "dotAlpha",
            )
            Box(Modifier.size(9.dp).clip(CircleShape).background(WarnAmber.copy(alpha = alpha)))
        }
    }
}

private fun toast(context: Context, text: String) {
    Toast.makeText(context, text, Toast.LENGTH_SHORT).show()
}

/** 去掉 WebView 默认 UA 里的 wv 标记，避免部分登录页拒绝 WebView。 */
private fun browserUserAgent(defaultAgent: String): String =
    defaultAgent.replace("; wv", "").replace("Version/4.0 ", "")
