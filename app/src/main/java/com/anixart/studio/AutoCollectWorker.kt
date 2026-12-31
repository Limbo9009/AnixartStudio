package com.anixart.studio

import android.content.Context
import androidx.work.Worker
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
        return Result.success()
    }
}
