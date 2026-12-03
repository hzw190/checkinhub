package local.checkinhub.cookie.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import local.checkinhub.cookie.cookie.CaptureResult
import local.checkinhub.cookie.cookie.CookieFormatter
import local.checkinhub.cookie.cookie.CookieSite
import local.checkinhub.cookie.cookie.CookieSites

@Composable
fun HomeScreen(
    captures: Map<String, CaptureResult>,
    playlistId: String,
    onOpenSite: (CookieSite) -> Unit,
    onRefresh: () -> Unit,
    onPlaylistChange: (String) -> Unit,
    onClearAll: () -> Unit,
) {
    val context = LocalContext.current
    var showSettings by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(message) {
        if (message != null) {
            delay(2600)
            message = null
        }
    }

    val readyRecords = remember(captures) {
        CookieSites.all.mapNotNull { captures[it.key] }
            .filterIsInstance<CaptureResult.Ready>()
            .map { it.record }
    }

    fun copyAll() {
        if (readyRecords.isEmpty()) {
            message = "还没有获取到 Cookie，请先进入平台登录"
            return
        }
        copySensitive(context, "CheckinHub Cookie", CookieFormatter.copyAll(readyRecords, playlistId))
        message = "已复制全部 Cookie，可直接粘贴使用"
    }

    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Column(
            Modifier
                .weight(1f)
                .verticalScroll(rememberScrollState())
                .statusBarsPadding()
                .padding(horizontal = 20.dp)
        ) {
            HomeHeader(onSettings = { showSettings = true })
            Spacer(Modifier.height(18.dp))

            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                SiteCard(CookieSites.bilibili, captures[CookieSites.bilibili.key], Modifier.weight(1f)) {
                    onOpenSite(CookieSites.bilibili)
                }
                SiteCard(CookieSites.netease, captures[CookieSites.netease.key], Modifier.weight(1f)) {
                    onOpenSite(CookieSites.netease)
                }
            }
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                SiteCard(CookieSites.tieba, captures[CookieSites.tieba.key], Modifier.weight(1f)) {
                    onOpenSite(CookieSites.tieba)
                }
                SiteCard(CookieSites.taobao, captures[CookieSites.taobao.key], Modifier.weight(1f)) {
                    onOpenSite(CookieSites.taobao)
                }
            }

            PrivacyNote()
            Spacer(Modifier.height(20.dp))
        }

        HomeBottomBar(
            readyCount = readyRecords.size,
            message = message,
            onRefresh = onRefresh,
            onCopyAll = { copyAll() },
        )
    }

    if (showSettings) {
        SettingsDialog(
            playlistId = playlistId,
            onDismiss = { showSettings = false },
            onSave = { value ->
                onPlaylistChange(value)
                showSettings = false
                message = "已保存网易云歌单 ID"
            },
            onClearAll = {
                onClearAll()
                showSettings = false
                message = "已清除本机登录状态"
            },
        )
    }
}

@Composable
private fun HomeHeader(onSettings: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(top = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(
                "Cookie 助手",
                fontSize = 27.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onBackground,
            )
            Spacer(Modifier.height(3.dp))
            Text(
                "登录官方页面，自动获取并汇总 Cookie",
                fontSize = 12.5.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        IconButton(onClick = onSettings) {
            Icon(
                Icons.Filled.Settings,
                contentDescription = "设置",
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun SiteCard(
    site: CookieSite,
    result: CaptureResult?,
    modifier: Modifier,
    onClick: () -> Unit,
) {
    val record = (result as? CaptureResult.Ready)?.record
    val brand = brandColor(site.key)
    val dark = isSystemInDarkTheme()
    Card(
        onClick = onClick,
        modifier = modifier.height(150.dp),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
    ) {
        Column(Modifier.fillMaxSize().padding(15.dp)) {
            Box(
                Modifier
                    .size(42.dp)
                    .clip(RoundedCornerShape(13.dp))
                    .background(brand.copy(alpha = if (dark) 0.22f else 0.13f)),
                contentAlignment = Alignment.Center,
            ) {
                Text(site.iconText, color = brand, fontWeight = FontWeight.Bold, fontSize = 19.sp)
            }
            Spacer(Modifier.weight(1f))
            Text(
                site.label,
                fontSize = 16.sp,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Spacer(Modifier.height(5.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier
                        .size(7.dp)
                        .clip(CircleShape)
                        .background(if (record != null) OkGreen else MaterialTheme.colorScheme.outline)
                )
                Spacer(Modifier.width(6.dp))
                Text(
                    if (record != null) "已登录 · ${record.values.size} 项" else "未登录",
                    fontSize = 11.5.sp,
                    color = if (record != null) MaterialTheme.colorScheme.onSurface
                    else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.height(3.dp))
            Text(
                if (record != null) record.id.ifBlank { "已获取 Cookie" } else "点击进入官方登录",
                fontSize = 10.5.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun PrivacyNote() {
    Row(Modifier.fillMaxWidth().padding(top = 16.dp), verticalAlignment = Alignment.Top) {
        Icon(
            Icons.Filled.Info,
            contentDescription = null,
            modifier = Modifier.size(14.dp),
            tint = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.width(6.dp))
        Text(
            "Cookie 等同登录凭据，只保存在本机。请勿把复制内容发送给他人。",
            fontSize = 11.sp,
            lineHeight = 16.sp,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun HomeBottomBar(
    readyCount: Int,
    message: String?,
    onRefresh: () -> Unit,
    onCopyAll: () -> Unit,
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shadowElevation = 14.dp,
    ) {
        Column(Modifier.navigationBarsPadding().padding(horizontal = 20.dp, vertical = 10.dp)) {
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "已登录 $readyCount / ${CookieSites.all.size}",
                    fontSize = 12.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                TextButton(onClick = onRefresh, contentPadding = PaddingValues(horizontal = 8.dp)) {
                    Icon(Icons.Filled.Refresh, contentDescription = null, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(4.dp))
                    Text("刷新抓取", fontSize = 13.sp)
                }
            }
            Button(
                onClick = onCopyAll,
                modifier = Modifier.fillMaxWidth().height(52.dp),
                shape = RoundedCornerShape(16.dp),
            ) {
                Text("复制全部 Cookie", fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(7.dp))
            Text(
                message ?: "Cookie 只保存在本机，不会上传",
                modifier = Modifier.fillMaxWidth(),
                fontSize = 11.sp,
                textAlign = TextAlign.Center,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                color = if (message != null) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun SettingsDialog(
    playlistId: String,
    onDismiss: () -> Unit,
    onSave: (String) -> Unit,
    onClearAll: () -> Unit,
) {
    var playlist by remember { mutableStateOf(playlistId) }
    var confirmClear by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("设置") },
        text = {
            Column {
                Text("网易云歌单 ID（可选）", fontSize = 13.sp, fontWeight = FontWeight.Medium)
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(
                    value = playlist,
                    onValueChange = { playlist = it.filter(Char::isDigit).take(24) },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("例如 3011604420") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                )
                Spacer(Modifier.height(6.dp))
                Text(
                    "用于听歌打卡。复制网易云 Cookie 时会附带 |歌单ID，留空则不附加。",
                    fontSize = 11.sp,
                    lineHeight = 15.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(Modifier.height(18.dp))
                HorizontalDivider()
                Spacer(Modifier.height(6.dp))
                TextButton(
                    onClick = { confirmClear = true },
                    contentPadding = PaddingValues(0.dp),
                ) {
                    Text(
                        "清除本机全部登录状态",
                        color = MaterialTheme.colorScheme.error,
                        fontSize = 13.sp,
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onSave(playlist) }) { Text("保存") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        },
    )

    if (confirmClear) {
        AlertDialog(
            onDismissRequest = { confirmClear = false },
            title = { Text("清除登录状态？") },
            text = { Text("将清除 App 内四个平台的登录状态，下次使用需要重新登录。此操作不可撤销。") },
            confirmButton = {
                TextButton(onClick = {
                    confirmClear = false
                    onClearAll()
                }) {
                    Text("清除", color = MaterialTheme.colorScheme.error)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmClear = false }) { Text("取消") }
            },
        )
    }
}
