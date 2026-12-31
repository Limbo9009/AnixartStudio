package com.anixart.studio

import android.animation.ValueAnimator
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.animation.AccelerateDecelerateInterpolator
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity

class MainActivity : AppCompatActivity() {
    private val bg = Color.rgb(16, 11, 29)
    private val panel = Color.rgb( thirty = 38, green = 28, blue = 55)
    private val purple = Color.rgb(167, 112, 255)
    private val muted = Color.rgb(174, 160, 197)
    private val handler = Handler(Looper.getMainLooper())
    private var running = false
    private var selected = 0
    private lateinit var root: LinearLayout
    private lateinit var status: TextView
    private lateinit var launchButton: TextView
    private lateinit var stopButton: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bg
        window.navigationBarColor = bg
        showWelcome()
    }

    private fun showWelcome() {
        val welcome = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(28, 28, 28, 28)
            background = GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                intArrayOf(Color.rgb(35, 18, 64), Color.rgb(16, 11, 29), Color.rgb(47, 20, 77))
            )
        }
        val glow = TextView(this).apply {
            text = "✦"
            textSize = 42f
            setTextColor(Color.rgb(207, 176, 255))
            gravity = Gravity.CENTER
        }
        val title = TextView(this).apply {
            text = "Добро пожаловать"
            textSize = 30f
            typeface = Typeface.create("sans-serif-medium", Typeface.BOLD)
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            letterSpacing = 0.015f
            alpha = 0f
            translationY = 18f
        }
        val subtitle = TextView(this).apply {
            text = "ANIXART STUDIO"
            textSize = 12f
            letterSpacing = 0.28f
            setTextColor(Color.rgb(197, 165, 255))
            gravity = Gravity.CENTER
            alpha = 0f
        }
        welcome.addView(glow)
        welcome.addView(title, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 18 })
        welcome.addView(subtitle, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 14 })
        setContentView(welcome)
        title.animate().alpha(1f).translationY(0f).setDuration(850).setStartDelay(250).start()
        subtitle.animate().alpha(1f).setDuration(900).setStartDelay(750).start()
        val pulse = ValueAnimator.ofFloat(0.82f, 1.12f, 0.96f).apply {
            duration = 1800
            repeatCount = ValueAnimator.INFINITE
            interpolator = AccelerateDecelerateInterpolator()
            addUpdateListener { glow.scaleX = it.animatedValue as Float; glow.scaleY = it.animatedValue as Float }
            start()
        }
        handler.postDelayed({
            pulse.cancel()
            showDashboard()
        }, 3000)
    }

    private fun showDashboard() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(bg)
        }
        val scroll = ScrollView(this).apply { fillViewport = true }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(20, 24, 20, 18)
        }
        val top = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val brand = TextView(this).apply {
            text = "ANIXART\nSTUDIO"
            textSize = 19f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.WHITE)
            letterSpacing = 0.08f
        }
        val topSpacer = View(this)
        val avatar = TextView(this).apply {
            text = "✦"
            textSize = 22f
            gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
            background = rounded(purple, 18f)
        }
        top.addView(brand)
        top.addView(topSpacer, LinearLayout.LayoutParams(0, 1, 1f))
        top.addView(avatar, LinearLayout.LayoutParams(48, 48))
        content.addView(top)

        val greeting = TextView(this).apply {
            text = "Твоя студия\nаниме-коллекции"
            textSize = 27f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.WHITE)
            setLineSpacing(2f, 1f)
        }
        content.addView(greeting, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 28 })
        val description = label("Управляй поиском, черновиками и историей в одном месте.", 14f, muted)
        content.addView(description, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 8 })

        val statusCard = card()
        val statusTitle = label("СОСТОЯНИЕ СИСТЕМЫ", 11f, muted)
        statusTitle.letterSpacing = 0.12f
        statusCard.addView(statusTitle)
        status = label("●  Остановлен", 18f, Color.WHITE)
        statusCard.addView(status, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 10 })
        val controls = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        launchButton = actionButton("▶  Запустить", purple)
        stopButton = actionButton("■  Стоп", Color.rgb(76, 57, 98))
        launchButton.setOnClickListener {
            running = true
            status.text = "●  Активен"
            status.setTextColor(Color.rgb(145, 239, 190))
        }
        stopButton.setOnClickListener {
            running = false
            status.text = "●  Остановлен"
            status.setTextColor(Color.WHITE)
        }
        controls.addView(launchButton, LinearLayout.LayoutParams(0, 52, 1f).apply { rightMargin = 7; topMargin = 18 })
        controls.addView(stopButton, LinearLayout.LayoutParams(0, 52, 1f).apply { leftMargin = 7; topMargin = 18 })
        statusCard.addView(controls)
        content.addView(statusCard, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 24 })

        val statsTitle = label("ОБЗОР", 12f, muted)
        statsTitle.letterSpacing = 0.14f
        content.addView(statsTitle, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 26; bottomMargin = 12 })
        val stats = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        stats.addView(statCard("📝", "0", "Черновики"), LinearLayout.LayoutParams(0, 112, 1f).apply { rightMargin = 6 })
        stats.addView(statCard("🎬", "0", "Найдено"), LinearLayout.LayoutParams(0, 112, 1f).apply { leftMargin = 3; rightMargin = 3 })
        stats.addView(statCard("⚠️", "0", "Ошибки"), LinearLayout.LayoutParams(0, 112, 1f).apply { leftMargin = 6 })
        content.addView(stats)
        val quickTitle = label("БЫСТРЫЙ ДОСТУП", 12f, muted)
        quickTitle.letterSpacing = 0.14f
        content.addView(quickTitle, LinearLayout.LayoutParams(-1, -2).apply { topMargin = 26; bottomMargin = 12 })
        content.addView(quickRow("📝", "Черновики", "Созданные комментарии", "›"))
        content.addView(quickRow("🕘", "История", "Последние действия", "›"))
        content.addView(quickRow("⚙️", "Настройки", "Расписание и параметры", "›"))
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(bottomBar())
        setContentView(root)
    }

    private fun bottomBar(): LinearLayout {
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setPadding(8, 8, 8, 12)
            setBackgroundColor(Color.rgb(24, 17, 39))
        }
        val items = listOf("🏠" to "Главная", "📝" to "Черновики", "🕘" to "История", "⚙️" to "Настройки")
        items.forEachIndexed { index, pair ->
            val item = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(4, 7, 4, 7)
                background = if (index == selected) rounded(Color.rgb(63, 39, 91), 18f) else rounded(Color.TRANSPARENT, 18f)
                isClickable = true
                isFocusable = true
                setOnClickListener {
                    selected = index
                    for (i in 0 until bar.childCount) {
                        val child = bar.getChildAt(i) as LinearLayout
                        child.background = if (i == selected) rounded(Color.rgb(63, 39, 91), 18f) else rounded(Color.TRANSPARENT, 18f)
                        child.animate().scaleX(if (i == selected) 1.08f else 1f).scaleY(if (i == selected) 1.08f else 1f).setDuration(160).start()
                    }
                }
            }
            item.addView(label(pair.first, 22f, Color.WHITE).apply { gravity = Gravity.CENTER })
            item.addView(label(pair.second, 10f, if (index == selected) Color.WHITE else muted).apply { gravity = Gravity.CENTER })
            bar.addView(item, LinearLayout.LayoutParams(0, 58, 1f).apply { leftMargin = 3; rightMargin = 3 })
        }
        return bar
    }

    private fun quickRow(emoji: String, title: String, sub: String, arrow: String): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(14, 14, 14, 14)
            background = rounded(panel, 20f)
        }
        row.addView(label(emoji, 23f, Color.WHITE), LinearLayout.LayoutParams(42, -2))
        val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        texts.addView(label(title, 15f, Color.WHITE))
        texts.addView(label(sub, 12f, muted).apply { setPadding(0, 4, 0, 0) })
        row.addView(texts, LinearLayout.LayoutParams(0, -2, 1f))
        row.addView(label(arrow, 24f, muted))
        row.setOnClickListener { }
        return row.apply { (layoutParams as? LinearLayout.LayoutParams)?.let { it.bottomMargin = 8 } }
    }

    private fun statCard(emoji: String, value: String, caption: String): View {
        val box = card()
        box.gravity = Gravity.CENTER_VERTICAL
        box.addView(label(emoji, 19f, Color.WHITE))
        box.addView(label(value, 23f, Color.WHITE).apply { typeface = Typeface.DEFAULT_BOLD })
        box.addView(label(caption, 11f, muted))
        return box
    }

    private fun card(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(16, 16, 16, 16)
        background = rounded(panel, 22f)
    }

    private fun actionButton(text: String, color: Int): TextView = TextView(this).apply {
        this.text = text
        textSize = 14f
        typeface = Typeface.DEFAULT_BOLD
        gravity = Gravity.CENTER
        setTextColor(Color.WHITE)
        background = rounded(color, 16f)
        isClickable = true
        isFocusable = true
    }

    private fun label(text: String, size: Float, color: Int): TextView = TextView(this).apply {
        this.text = text
        textSize = size
        setTextColor(color)
    }

    private fun rounded(color: Int, radiusDp: Float): GradientDrawable =
        GradientDrawable().apply {
            setColor(color)
            cornerRadius = radiusDp * resources.displayMetrics.density
        }

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }
}
