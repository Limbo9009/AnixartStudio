package com.anixart.studio

import android.content.Context
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class TestCommentWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val testId = inputData.getString("test_id") ?: return Result.failure()
        val credentials = CredentialStore.load(applicationContext)
        if (listOf("gemini", "anixart_login", "anixart_password", "langsearch").any { credentials[it].isNullOrBlank() }) {
            return Result.failure()
        }
        val latch = CountDownLatch(1)
        var response = ""
        PythonEngine.publishTestComment(applicationContext, credentials, testId) {
            response = it
            latch.countDown()
        }
        if (!latch.await(8, TimeUnit.MINUTES)) return Result.retry()
        return if (response.startsWith("Ошибка:")) Result.retry() else Result.success()
    }
}
