package com.anixart.studio

import android.content.Context
import android.os.Handler
import android.os.Looper
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.util.concurrent.Executors

object PythonEngine {
    // Separate lightweight reads so slow network work cannot block screen refreshes.
    private val executor = Executors.newSingleThreadExecutor()
    private val readExecutor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())

    fun check(context: Context, onResult: (String) -> Unit) {
        readExecutor.execute {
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
    fun loadData(context: Context, kind: String, onResult: (String) -> Unit) {
        readExecutor.execute {
            val result = try {
                if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
                val module = Python.getInstance().getModule("studio_runtime")
                val function = if (kind == "history") "get_history_json" else "get_drafts_json"
                module.callAttr(function).toString()
            } catch (error: Exception) {
                "{\"error\":\"${error.javaClass.simpleName}: ${error.message ?: "unknown"}\"}"
            }
            mainHandler.post { onResult(result) }
        }
    }
    fun connect(context: Context, credentials: Map<String, String>, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module ->
            module.callAttr(
                "test_connections",
                credentials["gemini"] ?: "",
                credentials["anixart_login"] ?: "",
                credentials["anixart_password"] ?: "",
                credentials["langsearch"] ?: ""
            ).toString()
        }
    }

    fun collectOnce(context: Context, credentials: Map<String, String>, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module ->
            module.callAttr(
                "collect_once",
                credentials["gemini"] ?: "",
                credentials["anixart_login"] ?: "",
                credentials["anixart_password"] ?: "",
                credentials["langsearch"] ?: "",
                1
            ).toString()
        }
    }

    fun generateTestComment(context: Context, credentials: Map<String, String>, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module ->
            module.callAttr("generate_test_comment",
                credentials["gemini"] ?: "", credentials["anixart_login"] ?: "",
                credentials["anixart_password"] ?: "", credentials["langsearch"] ?: "").toString()
        }
    }

    fun publishTestComment(context: Context, credentials: Map<String, String>, testId: String, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module ->
            module.callAttr("publish_test_comment", credentials["gemini"] ?: "",
                credentials["anixart_login"] ?: "", credentials["anixart_password"] ?: "",
                credentials["langsearch"] ?: "", testId).toString()
        }
    }

    private fun executeRuntime(context: Context, onResult: (String) -> Unit, action: (com.chaquo.python.PyObject) -> String) {
        executor.execute {
            val result = try {
                if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
                action(Python.getInstance().getModule("studio_runtime"))
            } catch (error: Exception) {
                "Ошибка: ${error.javaClass.simpleName}: ${error.message ?: "без подробностей"}"
            }
            mainHandler.post { onResult(result) }
        }
    }
    fun publishDraft(context: Context, credentials: Map<String, String>, index: Int, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module ->
            module.callAttr(
                "publish_draft",
                credentials["gemini"] ?: "",
                credentials["anixart_login"] ?: "",
                credentials["anixart_password"] ?: "",
                credentials["langsearch"] ?: "",
                index
            ).toString()
        }
    }
    fun runScheduledCycle(context: Context, credentials: Map<String, String>, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module ->
            module.callAttr("scheduled_cycle", credentials["gemini"] ?: "", credentials["anixart_login"] ?: "", credentials["anixart_password"] ?: "", credentials["langsearch"] ?: "").toString()
        }
    }

    private fun executeRead(context: Context, onResult: (String) -> Unit, action: (com.chaquo.python.PyObject) -> String) {
        readExecutor.execute {
            val result = try {
                if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
                action(Python.getInstance().getModule("studio_runtime"))
            } catch (error: Exception) {
                "Ошибка чтения: ${error.javaClass.simpleName}: ${error.message ?: "без подробностей"}"
            }
            mainHandler.post { onResult(result) }
        }
    }

    fun getTestAttempt(context: Context, onResult: (String) -> Unit) {
        executeRead(context, onResult) { module -> module.callAttr("get_test_attempt_json").toString() }
    }

    fun getDashboard(context: Context, onResult: (String) -> Unit) {
        executeRead(context, onResult) { module -> module.callAttr("dashboard_json").toString() }
    }

    fun getSchedulePlan(context: Context, onResult: (String) -> Unit) {
        executeRead(context, onResult) { module -> module.callAttr("get_schedule_plan_json").toString() }
    }

    fun getConfig(context: Context, onResult: (String) -> Unit) {
        executeRead(context, onResult) { module -> module.callAttr("get_config_json").toString() }
    }

    fun updateConfig(context: Context, json: String, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module -> module.callAttr("update_config_json", json).toString() }
    }
    fun exportBackup(context: Context, onResult: (String) -> Unit) {
        executeRuntime(context, onResult) { module -> module.callAttr("export_backup_json").toString() }
    }
}





