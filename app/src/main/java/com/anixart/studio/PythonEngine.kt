package com.anixart.studio

import android.content.Context
import android.os.Handler
import android.os.Looper
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.util.concurrent.Executors

object PythonEngine {
    private val executor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())

    fun check(context: Context, onResult: (String) -> Unit) {
        executor.execute {
            val result = try {
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(context.applicationContext))
                }
                Python.getInstance()
                    .getModule("engine_status")
                    .callAttr("health_check")
                    .toString()
            } catch (error: Exception) {
                "Ошибка Python: ${error.javaClass.simpleName}: ${error.message ?: "без подробностей"}"
            }
            mainHandler.post { onResult(result) }
        }
    }
}
