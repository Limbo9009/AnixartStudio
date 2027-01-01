package com.anixart.studio

import android.content.Context
import androidx.work.Worker
import android.app.NotificationChannel
import android.app.NotificationManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import org.json.JSONObject
import androidx.work.WorkerParameters
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class AutoCollectWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val credentials = CredentialStore.load(applicationContext)
        if (listOf("gemini", "anixart_login", "anixart_password", "langsearch").any { credentials[it].isNullOrBlank() }) {
            return Result.success()
        }
        val latch = CountDownLatch(1)
        var response = ""
        PythonEngine.runScheduledCycle(applicationContext, credentials) {
            response = it
            latch.countDown()
        }
        if (!latch.await(8, TimeUnit.MINUTES)) return Result.retry()
        if (response.startsWith("Ошибка:")) return Result.retry()
        var continueScheduling = true
        try {
            val result = JSONObject(response)
            val added = result.optInt("added", 0)
            val config = result.optJSONObject("dashboard")?.optJSONObject("config")
            continueScheduling = result.optString("status") != "disabled"
            if (added > 0 && config?.optBoolean("notifications_enabled", true) != false) {
                try {
                    val manager = applicationContext.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        manager.createNotificationChannel(NotificationChannel("anixart_updates", "Anixart Studio", NotificationManager.IMPORTANCE_DEFAULT))
                    }
                    val notification = NotificationCompat.Builder(applicationContext, "anixart_updates")
                        .setSmallIcon(android.R.drawable.ic_dialog_info)
                        .setContentTitle("Anixart Studio")
                        .setContentText("Добавлено новых черновиков: $added")
                        .setAutoCancel(true)
                        .build()
                    NotificationManagerCompat.from(applicationContext).notify(1001, notification)
                } catch (_: SecurityException) {
                    // Notification permission is optional; it must not stop scheduled work.
                }
            }
        } catch (_: Exception) {
            // Keep the chain alive. The persisted Python slot state controls retries.
        } finally {
            if (continueScheduling) {
                AutoCollectScheduler.scheduleNext(applicationContext)
            }
        }
        return Result.success()
    }
}
