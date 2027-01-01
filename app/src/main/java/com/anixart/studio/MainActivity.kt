package com.anixart.studio

import android.animation.ValueAnimator
import android.graphics.Color
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.app.AlertDialog
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Build
import android.content.pm.PackageManager
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.animation.AccelerateDecelerateInterpolator
import android.widget.LinearLayout
import android.widget.EditText
import android.text.InputType
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

class MainActivity : AppCompatActivity() {
    private val bg = Color.rgb(16, 11, 29)
    private val panel = Color.rgb(38, 28, 55)
    private val purple = Color.rgb(167, 112, 255)
    private val muted = Color.rgb(174, 160, 197)
    private val backupLauncher = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri != null) {
            PythonEngine.exportBackup(this) { raw ->
                try {
                    contentResolver.openOutputStream(uri)?.use { it.write(raw.toByteArray(Charsets.UTF_8)) }
                    Toast.makeText(this, "Резервная копия сохранена", Toast.LENGTH_SHORT).show()
                } catch (error: Exception) {
                    Toast.makeText(this, "Ошибка сохранения: ${error.message}", Toast.LENGTH_LONG).show()
                }
            }
        }
    }
    private val handler = Handler(Looper.getMainLooper())
    private var scheduleLoopActive = false
    private var scheduleTickRunning = false
    private val schedulePoll = object : Runnable {
        override fun run() {
            if (!scheduleLoopActive || isFinishing || isDestroyed) return
            if (!scheduleTickRunning) {
                scheduleTickRunning = true
                val credentials = CredentialStore.load(this@MainActivity)
                if (listOf("gemini", "anixart_login", "anixart_password", "langsearch").any { credentials[it].isNullOrBlank() }) {
                    scheduleTickRunning = false
                } else {
                    PythonEngine.getConfig(this@MainActivity) { raw ->
                        val enabled = try {
                            org.json.JSONObject(raw).optBoolean("auto_collect_enabled", false)
                        } catch (_: Exception) { false }
                        if (!scheduleLoopActive || !enabled) {
                            scheduleTickRunning = false
                        } else {
                            PythonEngine.runScheduledCycle(this@MainActivity, credentials) {
                                scheduleTickRunning = false
                            }
                        }
                    }
                }
            }
            handler.postDelayed(this, 15_000)
        }
    }
    private var selected = 0
    private var pulseAnimator: ValueAnimator? = null
    private lateinit var root: LinearLayout
    private lateinit var pageHost: LinearLayout
    private lateinit var navBar: LinearLayout

    override fun onResume() {
        super.onResume()
        scheduleLoopActive = true
        handler.removeCallbacks(schedulePoll)
        handler.post(schedulePoll)
        if (::pageHost.isInitialized && !isFinishing && !isDestroyed) {
            pageHost.post { if (!isFinishing && !isDestroyed) renderPage(selected) }
        }
    }

    override fun onPause() {
        scheduleLoopActive = false
        handler.removeCallbacks(schedulePoll)
        super.onPause()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bg
        window.navigationBarColor = bg
        PythonEngine.getConfig(this) { raw ->
            val enabled = try { org.json.JSONObject(raw).optBoolean("auto_collect_enabled", false) } catch (_: Exception) { false }
            if (enabled) AutoCollectScheduler.ensureScheduled(this) else AutoCollectScheduler.stop(this)
        }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 7001)
        }
        showWelcome()
    }

    private fun applySafeInsets(view: View) {
        ViewCompat.setOnApplyWindowInsetsListener(view) { target, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            target.setPadding(
                bars.left + dp(16),
                bars.top + dp(12),
                bars.right + dp(16),
                bars.bottom + dp(8)
            )
            insets
        }
        ViewCompat.requestApplyInsets(view)
    }

    private fun showWelcome() {
        val welcome = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            background = GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                intArrayOf(Color.rgb(35, 18, 64), bg, Color.rgb(47, 20, 77))
            )
        }
        val glow = TextView(this).apply {
            text = "✦"
            textSize = 46f
            setTextColor(Color.rgb(207, 176, 255))
            gravity = Gravity.CENTER
        }
        val title = TextView(this).apply {
            text = "Добро пожаловать"
            textSize = 28f
            typeface = Typeface.create("sans-serif-medium", Typeface.BOLD)
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            alpha = 0f
            translationY = dp(14).toFloat()
            setPadding(dp(8), 0, dp(8), 0)
        }
        val subtitle = label("ANIXART STUDIO", 12f, Color.rgb(197, 165, 255)).apply {
            letterSpacing = 0.25f
            gravity = Gravity.CENTER
            alpha = 0f
        }
        welcome.addView(glow)
        welcome.addView(title, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(18) })
        welcome.addView(subtitle, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(12) })
        applySafeInsets(welcome)
        setContentView(welcome)

        title.animate().alpha(1f).translationY(0f).setDuration(850).setStartDelay(200).start()
        subtitle.animate().alpha(1f).setDuration(900).setStartDelay(650).start()
        pulseAnimator = ValueAnimator.ofFloat(0.82f, 1.12f, 0.96f).apply {
            duration = 1800
            repeatCount = ValueAnimator.INFINITE
            interpolator = AccelerateDecelerateInterpolator()
            addUpdateListener {
                val scale = it.animatedValue as Float
                glow.scaleX = scale
                glow.scaleY = scale
            }
            start()
        }
        handler.postDelayed({
            pulseAnimator?.cancel()
            pulseAnimator = null
            showDashboard()
        }, 3000)
    }

    private fun showDashboard() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(bg)
            clipChildren = false
            clipToPadding = false
        }
        pageHost = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(-1, 0, 1f)
        }
        navBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setPadding(dp(4), dp(8), dp(4), dp(4))
            setBackgroundColor(Color.rgb(24, 17, 39))
        }
        root.addView(pageHost)
        root.addView(navBar, LinearLayout.LayoutParams(-1, dp(68)))
        applySafeInsets(root)
        setContentView(root)
        renderPage(0)
    }

    private fun renderPage(index: Int) {
        selected = index
        pageHost.removeAllViews()
        val scroll = ScrollView(this).apply {
            setFillViewport(true)
            clipToPadding = false
            overScrollMode = View.OVER_SCROLL_NEVER
        }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, dp(12), 0, dp(20))
        }
        when (index) {
            0 -> buildHome(content)
            1 -> buildDataPage(content, "Черновики", "drafts")
            2 -> buildDataPage(content, "История", "history")
            3 -> buildSettings(content)
        }
        scroll.addView(content)
        pageHost.addView(scroll, LinearLayout.LayoutParams(-1, -1))
        renderNavigation()
    }


    private fun showDiagnostics(raw: String) {
        val pretty = try { org.json.JSONObject(raw).toString(2) } catch (_: Exception) { raw }
        val textView = TextView(this).apply {
            text = pretty
            textSize = 13f
            setTextColor(Color.WHITE)
            setTextIsSelectable(true)
            typeface = Typeface.MONOSPACE
            setPadding(dp(18), dp(14), dp(18), dp(14))
        }
        val scroll = ScrollView(this).apply {
            addView(textView)
            setBackgroundColor(Color.rgb(25, 18, 38))
        }
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(scroll, LinearLayout.LayoutParams(-1, dp(360)))
            addView(actionButton("Копировать результат", purple) {
                val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                clipboard.setPrimaryClip(ClipData.newPlainText("Anixart Studio diagnostics", pretty))
                Toast.makeText(this@MainActivity, "Диагностика скопирована", Toast.LENGTH_SHORT).show()
            }, LinearLayout.LayoutParams(-1, dp(48)).apply {
                setMargins(dp(14), dp(10), dp(14), dp(14))
            })
        }
        AlertDialog.Builder(this).setTitle("Диагностика Python").setView(container)
            .setPositiveButton("Закрыть", null).show()
    }

    private fun showCredentialsDialog() {
        val saved = CredentialStore.load(this)
        fun field(hint: String, key: String, secret: Boolean): EditText = EditText(this).apply {
            this.hint = hint
            setSingleLine(true)
            inputType = if (secret) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT
            setText(saved[key] ?: "")
            setTextColor(Color.WHITE)
            setHintTextColor(muted)
        }
        val gemini = field("Ключ Gemini", "gemini", true)
        val login = field("Логин Anixart", "anixart_login", false)
        val password = field("Пароль Anixart", "anixart_password", true)
        val langsearch = field("Ключ LangSearch", "langsearch", true)
        val form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(8), dp(18), dp(8))
            listOf(gemini, login, password, langsearch).forEach { addView(it, LinearLayout.LayoutParams(-1, dp(54))) }
        }
        val scroll = ScrollView(this).apply { addView(form) }
        val dialog = AlertDialog.Builder(this).setTitle("Подключения API")
            .setMessage("Данные шифруются Android Keystore и не попадают в резервные копии.")
            .setView(scroll).setPositiveButton("Сохранить", null)
            .setNeutralButton("Проверить подключение", null)
            .setNegativeButton("Очистить ключи", null).create()
        dialog.setOnShowListener {
            fun values() = mapOf("gemini" to gemini.text.toString().trim(), "anixart_login" to login.text.toString().trim(), "anixart_password" to password.text.toString(), "langsearch" to langsearch.text.toString().trim())
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val credentials = values()
                dialog.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled = false
                Thread {
                    try {
                        CredentialStore.save(this, credentials)
                        runOnUiThread {
                            if (!isFinishing && !isDestroyed) {
                                Toast.makeText(this, "Ключи сохранены в защищённом хранилище", Toast.LENGTH_SHORT).show()
                                dialog.dismiss()
                            }
                        }
                    } catch (error: Exception) {
                        runOnUiThread {
                            dialog.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled = true
                            Toast.makeText(this, "Не удалось сохранить данные: ${error.message}", Toast.LENGTH_LONG).show()
                        }
                    }
                }.start()
            }
            dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener {
                val credentials = values()
                dialog.getButton(AlertDialog.BUTTON_NEUTRAL).isEnabled = false
                Toast.makeText(this, "Сохраняю данные. Проверка продолжится в фоне — приложение останется доступным.", Toast.LENGTH_LONG).show()
                Thread {
                    try {
                        CredentialStore.save(this, credentials)
                        runOnUiThread {
                            if (!isFinishing && !isDestroyed) dialog.dismiss()
                        }
                        PythonEngine.connect(this, credentials) { result ->
                            if (!isFinishing && !isDestroyed) showDiagnostics(result)
                        }
                    } catch (error: Exception) {
                        runOnUiThread {
                            if (!isFinishing && !isDestroyed) {
                                dialog.getButton(AlertDialog.BUTTON_NEUTRAL).isEnabled = true
                                Toast.makeText(this, "Ошибка: ${error.message}", Toast.LENGTH_LONG).show()
                            }
                        }
                    }
                }.start()
            }
            dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setOnClickListener {
                CredentialStore.clear(this)
                Toast.makeText(this, "Сохранённые ключи очищены", Toast.LENGTH_SHORT).show()
                dialog.dismiss()
            }
        }
        dialog.show()
    }

    private fun buildHome(content: LinearLayout) {
        val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val brand = label("ANIXART\nSTUDIO", 18f, Color.WHITE).apply {
            typeface = Typeface.create("sans-serif", Typeface.BOLD)
            letterSpacing = 0.08f
        }
        val spacer = View(this)
        val avatar = label("✦", 22f, Color.WHITE).apply {
            gravity = Gravity.CENTER
            background = rounded(purple, 16f)
        }
        top.addView(brand)
        top.addView(spacer, LinearLayout.LayoutParams(0, 1, 1f))
        top.addView(avatar, LinearLayout.LayoutParams(dp(44), dp(44)))
        content.addView(top)

        content.addView(label("Твоя студия\nаниме-коллекции", 27f, Color.WHITE).apply {
            typeface = Typeface.create("sans-serif", Typeface.BOLD)
            setLineSpacing(dp(2).toFloat(), 1f)
        }, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(26) })
        content.addView(label("Управляй поиском, черновиками и историей в одном месте.", 14f, muted),
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })

        val statusCard = card()
        val statusTitle = label("СОСТОЯНИЕ СИСТЕМЫ", 11f, muted).apply { letterSpacing = 0.12f }
        statusCard.addView(statusTitle)
        statusCard.addView(label("●  Остановлен", 18f, Color.WHITE),
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
        val controls = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        controls.addView(actionButton("▶  Собрать черновик", purple) {
            val credentials = CredentialStore.load(this)
            if (listOf("gemini", "anixart_login", "anixart_password", "langsearch").any { credentials[it].isNullOrBlank() }) {
                showCredentialsDialog()
            } else {
                Toast.makeText(this, "Запускаю сбор в черновики…", Toast.LENGTH_SHORT).show()
                PythonEngine.collectOnce(this, credentials) { result ->
                    if (!isFinishing && !isDestroyed) {
                        renderPage(selected)
                        showDiagnostics(result)
                    }
                }
            }
        }, LinearLayout.LayoutParams(0, dp(48), 1f).apply { rightMargin = dp(6) })
        controls.addView(actionButton("■  Стоп", Color.rgb(76, 57, 98)) {
            PythonEngine.updateConfig(this, org.json.JSONObject().put("auto_collect_enabled", false).toString()) { result ->
                AutoCollectScheduler.stop(this)
                showDiagnostics(result)
            }
        }, LinearLayout.LayoutParams(0, dp(48), 1f).apply { leftMargin = dp(6) })
        statusCard.addView(controls, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(16) })
        content.addView(statusCard, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(22) })

        sectionTitle(content, "ОБЗОР")
        val stats = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val draftsStat = statCard("📝", "0", "Черновики")
        val foundStat = statCard("🎬", "0", "Обработано")
        val publishedStat = statCard("🚀", "0", "Опубликовано")
        stats.addView(draftsStat, LinearLayout.LayoutParams(0, dp(112), 1f).apply { rightMargin = dp(5) })
        stats.addView(foundStat, LinearLayout.LayoutParams(0, dp(112), 1f).apply { leftMargin = dp(2); rightMargin = dp(2) })
        stats.addView(publishedStat, LinearLayout.LayoutParams(0, dp(112), 1f).apply { leftMargin = dp(5) })
        content.addView(stats)
        PythonEngine.getDashboard(this) { raw ->
            try {
                val data = org.json.JSONObject(raw)
                updateStatCard(draftsStat, data.optInt("draft_count", 0).toString())
                updateStatCard(foundStat, data.optInt("history_count", 0).toString())
                updateStatCard(publishedStat, data.optInt("published_count", 0).toString())
            } catch (_: Exception) { }
        }

        sectionTitle(content, "БЫСТРЫЙ ДОСТУП")
        content.addView(quickRow("📝", "Черновики", "Созданные комментарии") { renderPage(1) },
            LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        content.addView(quickRow("🕘", "История", "Последние действия") { renderPage(2) },
            LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        content.addView(quickRow("⚙️", "Настройки", "Расписание и параметры") { renderPage(3) })
    }

    private fun buildDataPage(content: LinearLayout, title: String, kind: String) {
        pageHeader(content, title)
        val loading = label("Загружаю данные…", 14f, muted)
        content.addView(loading, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(20) })
        PythonEngine.loadData(this, kind) { raw ->
            if (isFinishing || isDestroyed) return@loadData
            content.removeView(loading)
            try {
                val array = org.json.JSONArray(raw)
                if (array.length() == 0) {
                    val emptyText = if (kind == "drafts") "Черновиков пока нет" else "История пока пуста"
                    content.addView(label(emptyText, 15f, muted), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(20) })
                } else {
                    for (index in 0 until array.length()) {
                        val item = array.opt(index)
                        val isTestEntry = item is org.json.JSONObject && item.optString("storage_scope") == "test"
                        val pretty = (if (isTestEntry) "ТЕСТОВАЯ ЗАПИСЬ\n" else "") +
                            (if (item is org.json.JSONObject) item.toString(2) else item.toString())
                        val body = label(pretty, 12f, Color.WHITE).apply { typeface = Typeface.MONOSPACE; setTextIsSelectable(true) }
                        val entry = card()
                        entry.addView(body)
                        if (kind == "drafts" && item is org.json.JSONObject &&
                            item.optString("storage_scope") != "test" &&
                            item.optString("status") == "личный каталог" && item.optString("published_at").isBlank()) {
                            entry.addView(actionButton("Опубликовать этот комментарий", Color.rgb(115, 63, 160)) {
                                AlertDialog.Builder(this@MainActivity)
                                    .setTitle("Подтвердить публикацию")
                                    .setMessage("Комментарий будет отправлен в Anixart. Продолжить?")
                                    .setNegativeButton("Отмена", null)
                                    .setPositiveButton("Опубликовать") { _, _ ->
                                        val credentials = CredentialStore.load(this@MainActivity)
                                        PythonEngine.publishDraft(this@MainActivity, credentials, item.optInt("normal_index", index)) { result ->
                                            showDiagnostics(result)
                                            renderPage(1)
                                        }
                                        Toast.makeText(this@MainActivity, "Отправляю комментарий…", Toast.LENGTH_SHORT).show()
                                    }.show()
                            }, LinearLayout.LayoutParams(-1, dp(46)).apply { topMargin = dp(12) })
                        }
                        content.addView(entry, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
                    }
                }
            } catch (error: Exception) {
                val message = "Не удалось прочитать данные: " + (error.message ?: "ошибка") + "\n\n" + raw
                val body = label(message, 12f, Color.WHITE).apply { typeface = Typeface.MONOSPACE; setTextIsSelectable(true) }
                content.addView(card().apply { addView(body) }, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(12) })
            }
        }
    }
    private fun buildEmptyPage(content: LinearLayout, title: String, emoji: String, description: String, empty: String) {
        pageHeader(content, title)
        val box = card().apply {
            gravity = Gravity.CENTER
            setPadding(dp(22), dp(34), dp(22), dp(34))
        }
        box.addView(label(emoji, 38f, Color.WHITE).apply { gravity = Gravity.CENTER })
        box.addView(label(empty, 17f, Color.WHITE).apply {
            gravity = Gravity.CENTER
            typeface = Typeface.DEFAULT_BOLD
        }, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(16) })
        box.addView(label(description, 13f, muted).apply { gravity = Gravity.CENTER; textAlignment = View.TEXT_ALIGNMENT_CENTER },
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })
        content.addView(box, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(24) })
    }

    private fun buildSettings(content: LinearLayout) {
        pageHeader(content, "Настройки")
        content.addView(label("Параметры приложения", 14f, muted),
            LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(16) })
        settingsRow(content, "🕒", "Расписание", "Время и интервалы сбора")
        settingsRow(content, "🗓️", "План на сегодня", "Точное время плановых запусков и число комментариев")
        content.addView(quickRow("🎯", "Количество на день", "Настроить минимум и максимум комментариев") { showDailyLimitDialog() },
            LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        content.addView(quickRow("🧪", "Тестовый комментарий", "Сгенерировать пример или запланировать публикацию") { showTestCommentDialog() },
            LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        settingsRow(content, "🔔", "Уведомления", "Состояние и сообщения приложения")
        settingsRow(content, "💾", "Резервные копии", "Сохранение черновиков и истории")
        settingsRow(content, "🔌", "Подключения", "Ключи API и проверка входа")
        settingsRow(content, "🧪", "Диагностика Python", "Полный отчёт о модулях движка")
        settingsRow(content, "⏱️", "Автоматический сбор", "Проверка раз в 15 минут; Android может задерживать запуск")
        settingsRow(content, "🚀", "Автопубликация", "Публикация новых комментариев по расписанию")
        content.addView(label("Автопубликация выключена по умолчанию. Все ключи хранятся локально в зашифрованном виде.", 12f, muted),
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(14) })
    }

    private fun toggleRuntimeSetting(title: String) {
        PythonEngine.getConfig(this) { raw ->
            try {
                val config = org.json.JSONObject(raw)
                val key = when (title) { "Автопубликация" -> "auto_publish_enabled"; "Уведомления" -> "notifications_enabled"; else -> "auto_collect_enabled" }
                val current = config.optBoolean(key, false)
                if (title == "Автопубликация" && !current && !config.optBoolean("auto_collect_enabled", false)) {
                    Toast.makeText(this, "Сначала включите автоматический сбор", Toast.LENGTH_LONG).show()
                    return@getConfig
                }
                if (!current && title != "Уведомления") {
                    val credentials = CredentialStore.load(this)
                    if (listOf("gemini", "anixart_login", "anixart_password", "langsearch").any { credentials[it].isNullOrBlank() }) {
                        showCredentialsDialog()
                        return@getConfig
                    }
                }
                val action = if (current) "Отключить" else "Включить"
                val warning = when (title) { "Автопубликация" -> "Новые комментарии будут автоматически отправляться в Anixart. Включайте только если уверены."; "Уведомления" -> "Показывать уведомления о новых черновиках."; else -> "Приложение будет периодически собирать новые черновики в заданное время." }
                AlertDialog.Builder(this).setTitle("$action: $title").setMessage(warning)
                    .setNegativeButton("Отмена", null)
                    .setPositiveButton(action) { _, _ ->
                        val changes = org.json.JSONObject().put(key, !current).toString()
                        PythonEngine.updateConfig(this, changes) { result ->
                            if (key == "auto_collect_enabled") {
                                if (!current) AutoCollectScheduler.ensureScheduled(this) else AutoCollectScheduler.stop(this)
                            }
                            showDiagnostics(result)
                        }
                    }.show()
            } catch (error: Exception) { showDiagnostics(raw) }
        }
    }

    private fun showScheduleDialog() {
        PythonEngine.getConfig(this) { raw ->
            try {
                val config = org.json.JSONObject(raw)
                val start = EditText(this).apply { hint = "Начало, например 07:00"; setSingleLine(true); setText(config.optString("schedule_start", "07:00")) }
                val end = EditText(this).apply { hint = "Окончание, например 23:00"; setSingleLine(true); setText(config.optString("schedule_end", "23:00")) }
                val form = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(8), dp(20), dp(8)); addView(start); addView(end) }
                AlertDialog.Builder(this).setTitle("Окно автоматического сбора").setView(form)
                    .setNegativeButton("Отмена", null)
                    .setPositiveButton("Сохранить") { _, _ ->
                        val changes = org.json.JSONObject().put("schedule_start", start.text.toString().trim()).put("schedule_end", end.text.toString().trim()).toString()
                        PythonEngine.updateConfig(this, changes) { showDiagnostics(it) }
                    }.show()
            } catch (_: Exception) { showDiagnostics(raw) }
        }
    }

    private fun showCopyableTestError(title: String, message: String) {
        // Redact the session token before showing or copying diagnostics.
        val safeMessage = message.replace(
            Regex("(?i)(token=)[^&\\s'\\\"\\)]+"),
            "\\$1[скрыт]"
        )
        AlertDialog.Builder(this).setTitle(title)
            .setMessage(safeMessage)
            .setNeutralButton("Скопировать диагностику") { _, _ ->
                val clipboard = getSystemService(CLIPBOARD_SERVICE) as android.content.ClipboardManager
                clipboard.setPrimaryClip(android.content.ClipData.newPlainText("Диагностика Anixart Studio", safeMessage))
                Toast.makeText(this, "Диагностика скопирована (токен скрыт)", Toast.LENGTH_SHORT).show()
            }
            .setPositiveButton("Закрыть", null)
            .show()
    }

    private fun showTestCommentDialog() {
        val credentials = CredentialStore.load(this)
        if (listOf("gemini", "anixart_login", "anixart_password", "langsearch").any { credentials[it].isNullOrBlank() }) {
            showCredentialsDialog()
            return
        }
        AlertDialog.Builder(this).setTitle("Тестовый комментарий")
            .setMessage("Бот выберет случайный релиз Anixart и сгенерирует комментарий. Тестовые записи хранятся отдельно от обычных черновиков и дневного счётчика.")
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Сгенерировать") { _, _ ->
                val progressDialog = AlertDialog.Builder(this)
                    .setTitle("Генерация тестового комментария")
                    .setMessage("Запускаю Python и подключаюсь к Anixart…")
                    .setCancelable(false)
                    .create()
                progressDialog.show()
                val progressHandler = Handler(Looper.getMainLooper())
                val progressPoll = object : Runnable {
                    override fun run() {
                        if (!progressDialog.isShowing || isFinishing || isDestroyed) return
                        PythonEngine.getTestAttempt(this@MainActivity) { statusRaw ->
                            if (!progressDialog.isShowing || isFinishing || isDestroyed) return@getTestAttempt
                            try {
                                val status = org.json.JSONObject(statusRaw)
                                if (status.optString("status") == "running") {
                                    progressDialog.setMessage(status.optString("stage", "Выполняется…") + "\nПожалуйста, подождите.")
                                    progressHandler.postDelayed(this, 1000)
                                } else {
                                    if (status.optString("stage").isNotBlank()) {
                                        progressDialog.setMessage(status.optString("stage"))
                                    }
                                    // Keep checking until the generation callback returns; the file can still
                                    // contain the previous attempt during the first moments of a new run.
                                    progressHandler.postDelayed(this, 1000)
                                }
                            } catch (_: Exception) {
                                progressHandler.postDelayed(this, 1000)
                            }
                        }
                    }
                }
                progressHandler.post(progressPoll)
                PythonEngine.generateTestComment(this, credentials) { raw ->
                    progressHandler.removeCallbacks(progressPoll)
                    if (progressDialog.isShowing) progressDialog.dismiss()
                    if (!raw.trimStart().startsWith("{")) {
                        val networkError = raw.contains("ConnectionError", true) ||
                            raw.contains("NameResolutionError", true) ||
                            raw.contains("Failed to resolve", true) ||
                            raw.contains("UnknownHostException", true)
                        showCopyableTestError(
                            if (networkError) "Нет соединения с Anixart" else "Ошибка генерации",
                            (if (networkError) "Не удалось получить релиз через API Anixart. Проверь интернет или DNS и повтори попытку. Тайтлы не считаются обработанными.\\n\\n" else "") + raw
                        )
                        return@generateTestComment
                    }
                    try {
                        val result = org.json.JSONObject(raw)
                        if (result.optString("status") != "ok") {
                            showCopyableTestError("Не удалось создать тест", result.optString("message", raw))
                            return@generateTestComment
                        }
                        val id = result.optString("test_id")
                        val title = result.optString("title")
                        val comment = result.optString("comment")
                        val preview = LinearLayout(this).apply {
                            orientation = LinearLayout.VERTICAL
                            setPadding(dp(18), dp(12), dp(18), dp(8))
                            addView(label("Релиз: $title", 16f, Color.WHITE).apply { typeface = Typeface.DEFAULT_BOLD })
                            addView(label(comment, 14f, Color.WHITE), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(12) })
                        }
                        AlertDialog.Builder(this).setTitle("Предпросмотр комментария")
                            .setView(ScrollView(this).apply { addView(preview) })
                            .setNegativeButton("Закрыть", null)
                            .setNeutralButton("Только сгенерировать", null)
                            .setPositiveButton("Запланировать публикацию") { _, _ ->
                                val now = java.util.Calendar.getInstance()
                                android.app.TimePickerDialog(this, { _, hour, minute ->
                                    val runAt = java.util.Calendar.getInstance().apply {
                                        set(java.util.Calendar.HOUR_OF_DAY, hour)
                                        set(java.util.Calendar.MINUTE, minute)
                                        set(java.util.Calendar.SECOND, 0)
                                        set(java.util.Calendar.MILLISECOND, 0)
                                        if (timeInMillis <= System.currentTimeMillis()) add(java.util.Calendar.DAY_OF_YEAR, 1)
                                    }
                                    val delay = (runAt.timeInMillis - System.currentTimeMillis()).coerceAtLeast(0L)
                                    val request = androidx.work.OneTimeWorkRequestBuilder<TestCommentWorker>()
                                        .setInputData(androidx.work.workDataOf("test_id" to id))
                                        .setInitialDelay(delay, java.util.concurrent.TimeUnit.MILLISECONDS)
                                        .setConstraints(androidx.work.Constraints.Builder()
                                            .setRequiredNetworkType(androidx.work.NetworkType.CONNECTED).build())
                                        .build()
                                    androidx.work.WorkManager.getInstance(this).enqueueUniqueWork(
                                        "anixart_test_comment_$id", androidx.work.ExistingWorkPolicy.REPLACE, request)
                                    Toast.makeText(this, "Тестовая публикация запланирована на ${String.format("%02d:%02d", hour, minute)}", Toast.LENGTH_LONG).show()
                                }, now.get(java.util.Calendar.HOUR_OF_DAY), now.get(java.util.Calendar.MINUTE), true).show()
                            }.show()
                    } catch (error: Exception) {
                        showDiagnostics(raw + "\n" + (error.message ?: ""))
                    }
                }
            }.show()
    }

    private fun showDailyLimitDialog() {
        PythonEngine.getConfig(this) { raw ->
            try {
                val config = org.json.JSONObject(raw)
                val target = EditText(this).apply {
                    hint = "Желаемое число, 1–999"
                    inputType = InputType.TYPE_CLASS_NUMBER
                    setText(config.optInt("daily_target", 25).toString())
                }
                val limit = EditText(this).apply {
                    hint = "Максимальный предел, 1–999"
                    inputType = InputType.TYPE_CLASS_NUMBER
                    setText(config.optInt("daily_limit", 30).toString())
                }
                val form = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(dp(20), dp(8), dp(20), dp(8))
                    addView(label("Минимум комментариев за день", 13f, muted))
                    addView(target, LinearLayout.LayoutParams(-1, dp(54)))
                    addView(label("Максимум комментариев за день", 13f, muted))
                    addView(limit, LinearLayout.LayoutParams(-1, dp(54)))
                }
                AlertDialog.Builder(this).setTitle("Количество на день")
                    .setMessage("Приложение каждый день выберет случайное количество от минимума до максимума включительно.")
                    .setView(form).setNegativeButton("Отмена", null)
                    .setPositiveButton("Сохранить") { _, _ ->
                        val targetValue = target.text.toString().toIntOrNull() ?: 0
                        val limitValue = limit.text.toString().toIntOrNull() ?: 0
                        if (targetValue !in 1..999 || limitValue !in 1..999 || targetValue > limitValue) {
                            Toast.makeText(this, "Минимум должен быть от 1 до 999 и не превышать максимум", Toast.LENGTH_LONG).show()
                        } else {
                            val changes = org.json.JSONObject().put("daily_target", targetValue).put("daily_limit", limitValue).toString()
                            PythonEngine.updateConfig(this, changes) { showDiagnostics(it) }
                        }
                    }.show()
            } catch (_: Exception) { showDiagnostics(raw) }
        }
    }

    private fun showSchedulePlanDialog() {
        PythonEngine.getSchedulePlan(this) { raw ->
            try {
                val plan = org.json.JSONObject(raw)
                val slots = plan.optJSONArray("slots") ?: org.json.JSONArray()
                val body = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(dp(18), dp(10), dp(18), dp(10))
                }
                body.addView(label("На сегодня: ${plan.optString("date")}", 14f, Color.WHITE))
                body.addView(label("На сегодня выбрано: ${plan.optInt("target")} комментариев (диапазон ${plan.optInt("minimum_target")}–${plan.optInt("maximum_target")})", 16f, Color.WHITE).apply {
                    typeface = Typeface.DEFAULT_BOLD
                }, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })
                body.addView(label("Опубликовано сегодня: ${plan.optInt("published_today")}. Выполнено плановых запусков: ${plan.optInt("attempted_count")}.", 12f, muted),
                    LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(6) })
                val enabledText = if (plan.optBoolean("auto_publish_enabled")) "Автопубликация включена" else "Автопубликация выключена — время показывает плановые запуски сбора"
                body.addView(label(enabledText, 12f, if (plan.optBoolean("auto_publish_enabled")) Color.rgb(150, 220, 170) else muted),
                    LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })
                if (slots.length() == 0) {
                    body.addView(label("В расписании нет доступных запусков.", 13f, muted))
                } else {
                    for (i in 0 until slots.length()) {
                        val item = slots.optJSONObject(i) ?: continue
                        val state = item.optString("status")
                        val status = when (state) {
                            "completed", "processed" -> if (plan.optBoolean("auto_publish_enabled")) "  • опубликовано" else "  • собрано"
                            "no_new" -> "  • нет новых комментариев"
                            "running" -> "  • выполняется"
                            "error" -> "  • ошибка"
                            "missed" -> "  • упущено"
                            "due" -> "  • время запуска"
                            "queued" -> "  • в очереди"
                            else -> "  • ожидается"
                        }
                        val detail = item.optString("reason")
                        body.addView(label("${i + 1}.  ${item.optString("time")}$status", 14f,
                            if (state == "error" || state == "missed") Color.rgb(255, 170, 140) else Color.WHITE),
                            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(5) })
                        if (detail.isNotBlank()) {
                            body.addView(label(detail, 11f, muted),
                                LinearLayout.LayoutParams(-1, -2).apply { leftMargin = dp(22) })
                        }
                    }
                }
                val scroll = ScrollView(this).apply { addView(body) }
                AlertDialog.Builder(this).setTitle("План публикаций на сегодня")
                    .setView(scroll).setPositiveButton("Закрыть", null)
                    .setNeutralButton("Обновить") { _, _ -> showSchedulePlanDialog() }.show()
            } catch (_: Exception) { showDiagnostics(raw) }
        }
    }

    private fun settingsRow(parent: LinearLayout, emoji: String, title: String, subtitle: String) {
        parent.addView(quickRow(emoji, title, subtitle) {
            when (title) {
                "Подключения" -> showCredentialsDialog()
                "Диагностика Python" -> PythonEngine.check(this) { showDiagnostics(it) }
                "Автоматический сбор", "Автопубликация", "Уведомления" -> toggleRuntimeSetting(title)
                "Расписание" -> showScheduleDialog()
                "Резервные копии" -> backupLauncher.launch("AnixartStudio-backup.json")
                "Количество на день", "Количество комментариев на день", "Лимит на день", "Цель и лимит на день" -> showDailyLimitDialog()
                "Тестовый комментарий" -> showTestCommentDialog()
                "План на сегодня" -> showSchedulePlanDialog()
                else -> Toast.makeText(this, "Раздел пока не активирован", Toast.LENGTH_SHORT).show()
            }
        }, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
    }

    private fun pageHeader(parent: LinearLayout, title: String) {
        parent.addView(label("ANIXART STUDIO", 12f, purple).apply { letterSpacing = 0.18f })
        parent.addView(label(title, 28f, Color.WHITE).apply { typeface = Typeface.DEFAULT_BOLD },
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(14) })
    }

    private fun sectionTitle(parent: LinearLayout, title: String) {
        parent.addView(label(title, 12f, muted).apply { letterSpacing = 0.14f },
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(24); bottomMargin = dp(12) })
    }

    private fun renderNavigation() {
        navBar.removeAllViews()
        val items = listOf("🏠" to "Главная", "📝" to "Черновики", "🕘" to "История", "⚙️" to "Настройки")
        items.forEachIndexed { index, pair ->
            val item = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(dp(3), dp(5), dp(3), dp(5))
                background = rounded(if (index == selected) Color.rgb(63, 39, 91) else Color.TRANSPARENT, 16f)
                isClickable = true
                isFocusable = true
                contentDescription = pair.second
                setOnClickListener {
                    if (selected != index) renderPage(index)
                    animate().scaleX(1.02f).scaleY(1.02f).setDuration(120).withEndAction {
                        animate().scaleX(1f).scaleY(1f).setDuration(120).start()
                    }.start()
                }
            }
            item.addView(label(pair.first, 21f, Color.WHITE).apply { gravity = Gravity.CENTER })
            item.addView(label(pair.second, 10f, if (index == selected) Color.WHITE else muted).apply { gravity = Gravity.CENTER })
            navBar.addView(item, LinearLayout.LayoutParams(0, dp(54), 1f).apply {
                leftMargin = dp(3)
                rightMargin = dp(3)
            })
        }
    }

    private fun quickRow(emoji: String, title: String, subtitle: String, onClick: () -> Unit): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(14), dp(13), dp(14), dp(13))
            background = rounded(panel, 19f)
            isClickable = true
            isFocusable = true
            setOnClickListener { onClick() }
        }
        row.addView(label(emoji, 22f, Color.WHITE), LinearLayout.LayoutParams(dp(42), -2))
        val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        texts.addView(label(title, 15f, Color.WHITE))
        texts.addView(label(subtitle, 12f, muted).apply { setPadding(0, dp(4), 0, 0) })
        row.addView(texts, LinearLayout.LayoutParams(0, -2, 1f))
        row.addView(label("›", 24f, muted))
        return row
    }

    private fun updateStatCard(view: View, value: String) {
        val container = view as? LinearLayout ?: return
        (container.getChildAt(1) as? TextView)?.text = value
    }

    private fun statCard(emoji: String, value: String, caption: String): View {
        val box = card().apply { gravity = Gravity.CENTER_VERTICAL }
        box.addView(label(emoji, 19f, Color.WHITE))
        box.addView(label(value, 22f, Color.WHITE).apply { typeface = Typeface.DEFAULT_BOLD },
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(3) })
        box.addView(label(caption, 10f, muted), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(2) })
        return box
    }

    private fun card(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(15), dp(15), dp(15), dp(15))
        background = rounded(panel, 21f)
        clipChildren = false
    }

    private fun actionButton(text: String, color: Int, onClick: () -> Unit): TextView =
        TextView(this).apply {
            this.text = text
            textSize = 14f
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
            background = rounded(color, 15f)
            isClickable = true
            isFocusable = true
            minHeight = dp(48)
            setOnClickListener { onClick() }
        }

    private fun label(text: String, size: Float, color: Int): TextView = TextView(this).apply {
        this.text = text
        textSize = size
        setTextColor(color)
        includeFontPadding = true
    }

    private fun rounded(color: Int, radiusDp: Float): GradientDrawable =
        GradientDrawable().apply {
            setColor(color)
            cornerRadius = radiusDp * resources.displayMetrics.density
        }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density + 0.5f).toInt()

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        pulseAnimator?.cancel()
        pulseAnimator = null
        super.onDestroy()
    }
}
