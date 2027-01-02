package com.gaifia.mobile

import android.app.Notification
import android.app.ActivityManager
import android.content.IntentFilter
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.os.SystemClock
import java.io.File
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

class TrainingService : Service() {
    companion object {
        const val ACTION_START = "com.gaifia.mobile.START_TRAINING"
        const val ACTION_START_EXTERNAL = "com.gaifia.mobile.START_EXTERNAL_TRAINING"
        const val ACTION_PAUSE = "com.gaifia.mobile.PAUSE_TRAINING"
        const val ACTION_STOP_AFTER_CHECKPOINT = "com.gaifia.mobile.STOP_AFTER_CHECKPOINT"
        const val ACTION_STATUS = "com.gaifia.mobile.TRAINING_STATUS"
        const val ACTION_STATUS_REQUEST = "com.gaifia.mobile.TRAINING_STATUS_REQUEST"
        private const val CHANNEL = "gaifia_training"
        private const val NOTIFICATION_ID = 7301
        private const val PREFS = "gaifia_training_runtime"
        private const val NORMAL_ACTIVE_MS = 40L * 60L * 1000L
        private const val RECOVERY_ACTIVE_MS = 45L * 60L * 1000L
        private const val NORMAL_REST_MS = 20L * 60L * 1000L
        private const val THERMAL_RECOVERY_MS = 25L * 60L * 1000L
    }

    private val pauseRequested = AtomicBoolean(false)
    private val stopAfterCheckpoint = AtomicBoolean(false)
    @Volatile private var workerRunning = false
    private var wakeLock: PowerManager.WakeLock? = null
    @Volatile private var deviceMonitor: AndroidDeviceResourceSampler? = null

    override fun onCreate() { super.onCreate(); createChannel() }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STATUS_REQUEST -> { publishPersistedStatus(); if (!workerRunning) stopSelf(startId); return START_NOT_STICKY }
            ACTION_PAUSE, ACTION_STOP_AFTER_CHECKPOINT -> {
                if (Build.VERSION.SDK_INT >= 26) {
                    startForeground(NOTIFICATION_ID, notification("Applying checkpoint-safe training control…"))
                }
                val stop = intent.action == ACTION_STOP_AFTER_CHECKPOINT
                if (stop) stopAfterCheckpoint.set(true) else pauseRequested.set(true)
                if (!workerRunning) {
                    publish(if (stop) "stopped" else "paused",
                        if (stop) "Training stopped. The last committed checkpoint is preserved."
                        else "Training is paused. Resume to continue from the last committed checkpoint.")
                    stopForeground(STOP_FOREGROUND_REMOVE)
                    stopSelf(startId)
                } else {
                    publish(if (stop) "stopping" else "pausing",
                        if (stop) "Stop requested. The current bounded episode will finish and checkpoint first."
                        else "Pause requested. The current bounded episode will finish and checkpoint first.")
                }
                return START_NOT_STICKY
            }
        }
        if (!workerRunning) {
            val saved = getSharedPreferences(PREFS, MODE_PRIVATE)
            val restoringAfterProcessDeath = intent == null
            val savedState = saved.getString("state", "idle")
            if (restoringAfterProcessDeath && savedState !in setOf("starting", "running", "resting", "thermal_recovery")) {
                stopSelf(startId)
                return START_NOT_STICKY
            }
            val savedExternal = restoringAfterProcessDeath && saved.getString("run_kind", "local") == "external"
            val externalId = when {
                intent?.action == ACTION_START_EXTERNAL -> intent.getStringExtra("dataset_id")
                savedExternal -> saved.getString("dataset_id", null)
                else -> null
            }
            val externalFile = when {
                intent?.action == ACTION_START_EXTERNAL -> intent.getStringExtra("local_filename")
                savedExternal -> saved.getString("local_filename", null)
                else -> null
            }
            if ((intent?.action == ACTION_START_EXTERNAL || savedExternal) && (externalId.isNullOrBlank() || externalFile.isNullOrBlank())) {
                publish("blocked", "External training was not resumed: saved dataset identity is incomplete.")
                stopSelf(startId)
                return START_NOT_STICKY
            }
            if (intent?.action == ACTION_START_EXTERNAL) {
                saved.edit().putString("run_kind", "external").putString("dataset_id", externalId)
                    .putString("local_filename", externalFile).commit()
            } else if (intent?.action == ACTION_START) {
                saved.edit().putString("run_kind", "local").remove("dataset_id").remove("local_filename").commit()
            }
            pauseRequested.set(false)
            stopAfterCheckpoint.set(false)
            startForeground(NOTIFICATION_ID, notification("Preparing local cognitive runtime…"))
            workerRunning = true
            publish("starting", "Preparing checkpointed local training…")
            thread(name = "Gaifia-Local-Training") { runTraining(startId, externalId, externalFile) }
        } else {
            publish("running", "Training is already running; duplicate start ignored.")
        }
        // Android may restart a killed service with a null intent. Durable Python
        // journals are authoritative, so a restart safely resumes from the last commit.
        return START_STICKY
    }

    private fun runTraining(startId: Int, externalDatasetId: String? = null, externalFilename: String? = null) {
        val power = getSystemService(POWER_SERVICE) as PowerManager
        wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Gaifia:Training")
        var trainingStatePath: String? = null
        var trainingLockHeld = false
        try {
            wakeLock?.acquire()
            val state = File(filesDir, "gaifia-state").apply { mkdirs() }
            trainingStatePath = state.absolutePath
            PythonBridge.acquireTrainingLock(this, state.absolutePath)
            trainingLockHeld = true
            deviceMonitor = AndroidDeviceResourceSampler(this, state).also { it.start() }
            val plan = File(filesDir, "phone_full_training.json")
            if (externalDatasetId == null && !plan.exists()) {
                assets.open("phone_full_training.json").use { input ->
                    plan.outputStream().use { output -> input.copyTo(output) }
                }
            }
            publish("running", if (externalDatasetId == null) "Synthetic smoke-test pilot running locally; full D0-D5 campaign is not configured." else "Reviewed staged dataset training running locally.")
            var previous = -1
            val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
            var thermalMode = prefs.getBoolean("thermal_mode", false)
            var activeMillis = prefs.getLong("active_millis", 0L)
            var cadencePhase = prefs.getString("cadence_phase", "active") ?: "active"
            var restUntilMs = prefs.getLong("rest_until_ms", 0L)

            fun persistCadence() {
                prefs.edit().putBoolean("thermal_mode", thermalMode)
                    .putLong("active_millis", activeMillis)
                    .putString("cadence_phase", cadencePhase)
                    .putLong("rest_until_ms", restUntilMs).commit()
            }
            fun beginThermalRecovery(reason: String) {
                deviceMonitor?.recordThermalRecovery()
                thermalMode = true
                activeMillis = 0L
                cadencePhase = "thermal_recovery"
                restUntilMs = System.currentTimeMillis() + THERMAL_RECOVERY_MS
                persistCadence()
                publish("thermal_recovery", "Thermal throttling detected ($reason). Training checkpoint saved; cooling for 25 minutes.")
            }
            fun awaitRest(): Boolean {
                val restStarted = SystemClock.elapsedRealtime()
                try {
                    try { if (wakeLock?.isHeld == true) wakeLock?.release() } catch (_: Exception) {}
                    while (System.currentTimeMillis() < restUntilMs &&
                        !pauseRequested.get() && !stopAfterCheckpoint.get()) {
                        val remaining = restUntilMs - System.currentTimeMillis()
                        Thread.sleep(minOf(remaining, 1000L).coerceAtLeast(100L))
                    }
                    if (pauseRequested.get() || stopAfterCheckpoint.get()) {
                        publish(if (stopAfterCheckpoint.get()) "stopped" else "paused",
                            if (stopAfterCheckpoint.get()) "Training stopped with its last checkpoint preserved."
                            else "Training paused during its mandatory rest; resume continues from the saved checkpoint.")
                        return false
                    }
                    cadencePhase = "active"
                    activeMillis = 0L
                    restUntilMs = 0L
                    persistCadence()
                    if (wakeLock?.isHeld != true) wakeLock?.acquire()
                    publish("running", if (thermalMode)
                        "Thermal recovery complete. Resuming 45-minute training periods with 20-minute rests."
                        else "Rest complete. Resuming 40-minute training periods with 20-minute rests.")
                    return true
                } finally {
                    deviceMonitor?.recordRestDuration(
                        (SystemClock.elapsedRealtime() - restStarted).coerceAtLeast(0L)
                    )
                }
            }

            if (cadencePhase == "rest" || cadencePhase == "thermal_recovery") {
                if (restUntilMs <= 0L) {
                    restUntilMs = System.currentTimeMillis() +
                        if (cadencePhase == "thermal_recovery") THERMAL_RECOVERY_MS else NORMAL_REST_MS
                    persistCadence()
                }
                publish(cadencePhase, if (cadencePhase == "thermal_recovery")
                    "Thermal recovery rest in progress (25 minutes)." else "Mandatory training rest in progress (20 minutes).")
                if (!awaitRest()) return
            }

            while (!pauseRequested.get() && !stopAfterCheckpoint.get()) {
                val thermalReason = thermalThrottleReason()
                if (thermalReason != null) {
                    beginThermalRecovery(thermalReason)
                    if (!awaitRest()) break
                    continue
                }
                val deviceHold = deviceSafetyHold()
                if (deviceHold != null) {
                    publish("paused_safety", "Training paused safely: $deviceHold. Resume when device conditions recover.")
                    break
                }
                val quantumStart = SystemClock.elapsedRealtime()
                val raw = if (externalDatasetId != null && externalFilename != null)
                    PythonBridge.trainStaged(this,state.absolutePath,externalDatasetId,externalFilename)
                else PythonBridge.advance(this,plan.absolutePath,state.absolutePath)
                activeMillis += (SystemClock.elapsedRealtime() - quantumStart).coerceAtLeast(1L)
                persistCadence()
                val report = JSONObject(raw)
                deviceMonitor?.recordCheckpoint(report)
                val next = report.optInt("next_episode", 0)
                val total = report.optInt("total_episodes", 0)
                val done = if (externalDatasetId != null) report.optString("status") == "complete"
                    else report.optBoolean("complete", false)
                val learned = report.optJSONArray("learned")?.length() ?: 0
                val notLearned = report.optJSONArray("not_learned")?.length() ?: 0
                val deferred = report.optJSONArray("deferred")?.length() ?: 0
                val invalid = report.optJSONArray("invalid")?.length() ?: 0
                val progressText = if (externalDatasetId != null)
                    "Dataset learning: $next/$total | promoted: $learned | rejected: $notLearned"
                else "Training episodes: $next/$total | promoted: $learned | rejected: $notLearned | deferred: $deferred | invalid: $invalid"
                publish("running", progressText)
                val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
                manager.notify(NOTIFICATION_ID, notification(if (externalDatasetId != null) "Dataset learning $next/$total" else "Synthetic pilot $next/$total"))
                val thermalAfterQuantum = thermalThrottleReason()
                if (thermalAfterQuantum != null) {
                    beginThermalRecovery(thermalAfterQuantum)
                    if (!awaitRest()) break
                    continue
                }
                if (done) {
                    publish("completed", if (externalDatasetId != null)
                        "Registered dataset-learning session completed. Review held-out results and gate qualification."
                        else "Synthetic smoke-test pilot completed. This is not the full D0-D5 developmental campaign.")
                    break
                }
                val cadenceLimit = if (thermalMode) RECOVERY_ACTIVE_MS else NORMAL_ACTIVE_MS
                if (activeMillis >= cadenceLimit) {
                    cadencePhase = "rest"
                    activeMillis = 0L
                    restUntilMs = System.currentTimeMillis() + NORMAL_REST_MS
                    persistCadence()
                    publish("resting", if (thermalMode)
                        "45-minute thermal-recovery training period complete. Resting for 20 minutes."
                        else "40-minute training period complete. Resting for 20 minutes.")
                    if (!awaitRest()) break
                }
                if (deferred > 0 || invalid > 0 ||
                    (externalDatasetId != null && report.optString("status") == "no_trainable_records") ||
                    next <= previous) {
                    publish("paused_review", "Training paused safely at the current checkpoint. Review the training report.")
                    break
                }
                previous = next
            }
            if (pauseRequested.get() || stopAfterCheckpoint.get()) {
                publish(if (stopAfterCheckpoint.get()) "stopped" else "paused",
                    if (stopAfterCheckpoint.get()) "Training stopped at a durable episode boundary. Resume is available."
                    else "Training paused at a durable episode boundary. Resume is available.")
            }
        } catch (e: Exception) {
            publish("error", "Training stopped safely: ${e.javaClass.simpleName}: ${e.message}")
        } finally {
            val monitor = deviceMonitor
            deviceMonitor = null
            if (monitor != null) {
                runCatching {
                    val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
                    val finalState = prefs.getString("state", "unknown") ?: "unknown"
                    val previousMessage = prefs.getString("message", "") ?: ""
                    val report = monitor.finish(finalState)
                    val summary = "Device telemetry: ${report.sampleCount} samples over ${report.wallTimeMs / 3_600_000L}h, " +
                        "CPU ${report.processCpuTimeMs / 60_000L}m, average/peak PSS " +
                        "${report.averagePssBytes / (1024L * 1024L)}/${report.peakPssBytes / (1024L * 1024L)} MiB, " +
                        "thermal max ${report.maxThermalStatus}, battery ${report.initialBatteryPercent}->${report.finalBatteryPercent}%, " +
                        "checkpoint ${if (report.checkpointIntegrityPassed) "verified" else "unverified"}, " +
                        "endurance ${if (report.passed) "qualified" else "not qualified"}. " +
                        "Report: gaifia-state/device-qualification.json"
                    publish(finalState, listOf(previousMessage, summary)
                        .filter { it.isNotBlank() }.joinToString(" | "))
                }
            }
            if (trainingLockHeld && trainingStatePath != null) {
                runCatching { PythonBridge.releaseTrainingLock(this, trainingStatePath!!) }
            }
            try { if (wakeLock?.isHeld == true) wakeLock?.release() } catch (_: Exception) {}
            wakeLock = null
            workerRunning = false
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf(startId)
        }
    }

    private fun publish(state: String, message: String) {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
            .putString("state", state).putString("message", message)
            .putLong("updated_at", System.currentTimeMillis()).commit()
        sendBroadcast(Intent(ACTION_STATUS).setPackage(packageName)
            .putExtra("state", state).putExtra("message", message)
            .putExtra("updated_at", System.currentTimeMillis()))
    }

    private fun publishPersistedStatus() {
        val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        sendBroadcast(Intent(ACTION_STATUS).setPackage(packageName)
            .putExtra("state", prefs.getString("state", "idle"))
            .putExtra("message", prefs.getString("message", "No training run recorded."))
            .putExtra("updated_at", prefs.getLong("updated_at", 0L)))
    }

    private fun thermalThrottleReason(): String? {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val power = getSystemService(POWER_SERVICE) as PowerManager
            if (power.currentThermalStatus >= PowerManager.THERMAL_STATUS_MODERATE) {
                return "Android thermal status ${power.currentThermalStatus}"
            }
        }
        return null
    }

    private fun deviceSafetyHold(): String? {
        val activityManager = getSystemService(ACTIVITY_SERVICE) as ActivityManager
        val memory = ActivityManager.MemoryInfo()
        activityManager.getMemoryInfo(memory)
        if (memory.lowMemory || memory.availMem < 300L * 1024L * 1024L) {
            return "available system memory is below 300 MiB"
        }
        val battery = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        if (battery != null) {
            val level = battery.getIntExtra("level", -1)
            val scale = battery.getIntExtra("scale", -1)
            val status = battery.getIntExtra("status", -1)
            val charging = status == android.os.BatteryManager.BATTERY_STATUS_CHARGING ||
                status == android.os.BatteryManager.BATTERY_STATUS_FULL
            if (level >= 0 && scale > 0 && level * 100 / scale <= 15 && !charging) {
                return "battery is at or below 15% and the phone is not charging"
            }
        }
        return null
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            val channel = NotificationChannel(CHANNEL, "Gaifia local training",
                NotificationManager.IMPORTANCE_LOW).apply {
                description = "Persistent status for on-device AI training"
                setShowBadge(false)
            }
            (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).createNotificationChannel(channel)
        }
    }

    private fun notification(text: String): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val pause = PendingIntent.getService(this, 1,
            Intent(this, TrainingService::class.java).setAction(ACTION_PAUSE),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CHANNEL)
                      else Notification.Builder(this)
        return builder.setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("GAIFIA — On-device training")
            .setContentText(text).setContentIntent(open)
            .addAction(Notification.Action.Builder(null, "Pause", pause).build())
            .setOngoing(true).build()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
