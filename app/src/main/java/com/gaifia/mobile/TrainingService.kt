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
import org.json.JSONObject
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

class TrainingService : Service() {
    companion object {
        const val ACTION_START = "com.gaifia.mobile.START_TRAINING"
        const val ACTION_START_EXTERNAL = "com.gaifia.mobile.START_EXTERNAL_TRAINING"
        const val ACTION_PAUSE = "com.gaifia.mobile.PAUSE_TRAINING"
        const val ACTION_STOP = "com.gaifia.mobile.STOP_TRAINING"
        const val ACTION_STATUS = "com.gaifia.mobile.TRAINING_STATUS"
        private const val CHANNEL = "gaifia_training"
        private const val NOTIFICATION_ID = 7301
    }
    private val pauseRequested = AtomicBoolean(false)
    private val stopRequested = AtomicBoolean(false)
    @Volatile private var workerRunning = false
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onCreate() { super.onCreate(); createChannel() }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_PAUSE || intent?.action == ACTION_STOP) {
            if (!workerRunning) { stopSelf(startId); return START_NOT_STICKY }
            if (intent.action == ACTION_STOP) {
                stopRequested.set(true)
                getSharedPreferences("gaifia_training",MODE_PRIVATE).edit().putBoolean("schedule_enabled",false).apply()
                TrainingScheduler.cancel(this)
            }
            pauseRequested.set(true)
            broadcast("Stop/pause requested. Finishing the current bounded episode and preserving its checkpoint.")
            return START_NOT_STICKY
        }
        if (!workerRunning) {
            val externalId = if (intent?.action == ACTION_START_EXTERNAL) intent.getStringExtra("dataset_id") else null
            val externalFile = if (intent?.action == ACTION_START_EXTERNAL) intent.getStringExtra("local_filename") else null
            if (intent?.action == ACTION_START_EXTERNAL && (externalId.isNullOrBlank() || externalFile.isNullOrBlank())) {
                broadcast("External training was not started: dataset identity is incomplete.")
                stopSelf(startId)
                return START_NOT_STICKY
            }
            pauseRequested.set(false)
            stopRequested.set(false)
            startForeground(NOTIFICATION_ID, notification("Preparing local cognitive runtime…"))
            workerRunning = true
            thread(name = "Gaifia-Local-Training") { runTraining(startId, externalId, externalFile) }
        }
        return START_STICKY
    }

    private fun runTraining(startId: Int, externalDatasetId: String? = null, externalFilename: String? = null) {
        val power = getSystemService(POWER_SERVICE) as PowerManager
        wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Gaifia:Training")
        try {
            wakeLock?.acquire()
            val state = File(filesDir, "gaifia-state").apply { mkdirs() }
            val recovery=PythonBridge.recoverCheckpoint(this,state.absolutePath)
            persistStatus("Checkpoint recovery: $recovery")
            val plan = File(filesDir, "phone_full_training.json")
            val runtime = File(filesDir,"gaifia-runtime-source").apply { mkdirs() }
            assets.open("phone_training.py").use { input -> File(runtime,"phone_training.py").outputStream().use { input.copyTo(it) } }
            copyAssets("gaifia",File(runtime,"gaifia"))
            copyAssets("tests",File(runtime,"tests"))
            if (externalDatasetId == null && !plan.exists()) {
                assets.open("phone_full_training.json").use { input ->
                    plan.outputStream().use { output -> input.copyTo(output) }
                }
            }
            broadcast("Gaifia runtime initialised on this phone. Training compute is local.")
            val cycleDeadline = SystemClock.elapsedRealtime() + 40L * 60L * 1000L
            var safetyPaused = false
            var lifecycleFinished = false
            while (!pauseRequested.get() && SystemClock.elapsedRealtime() < cycleDeadline) {
                val scheduleEnabled=getSharedPreferences("gaifia_training",MODE_PRIVATE).getBoolean("schedule_enabled",false)
                if (scheduleEnabled && !TrainingScheduler.isWithinWindow(this)) {
                    broadcast("Configured daily training window has ended. Saving the current checkpoint.")
                    safetyPaused=true
                    break
                }
                val deviceHold = deviceSafetyHold()
                if (deviceHold != null) {
                    broadcast("Training paused safely: $deviceHold. The durable checkpoint is retained.")
                    safetyPaused = true
                    break
                }
                val raw = if (externalDatasetId != null && externalFilename != null)
                    PythonBridge.trainStaged(this,state.absolutePath,externalDatasetId,externalFilename)
                else PythonBridge.advanceFull(this,plan.absolutePath,state.absolutePath,runtime.absolutePath)
                val report = JSONObject(raw)
                val next = report.optInt("next_episode", 0)
                val total = report.optInt("total_episodes", 0)
                val lifecycleStatus = report.optString("lifecycle_status")
                val done = if (externalDatasetId != null) report.optString("status") == "complete"
                    else lifecycleStatus == "qualified_complete" || lifecycleStatus == "implementation_incomplete"
                val learned = report.optJSONArray("learned")?.length() ?: 0
                val notLearned = report.optJSONArray("not_learned")?.length() ?: 0
                val deferred = report.optJSONArray("deferred")?.length() ?: 0
                val invalid = report.optJSONArray("invalid")?.length() ?: 0
                val progressText = if (externalDatasetId != null)
                    "Dataset learning: $next/$total | promoted: $learned | rejected: $notLearned"
                else "Training episodes: $next/$total | promoted: $learned | rejected: $notLearned | deferred: $deferred | invalid: $invalid"
                persistStatus(progressText)
                broadcast(progressText)
                val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
                manager.notify(NOTIFICATION_ID, notification(if (externalDatasetId != null) "Dataset learning $next/$total" else "Local training $next/$total"))
                if (done) {
                    lifecycleFinished = true
                    val remaining = report.optJSONArray("remaining_gates")
                    val message = if (lifecycleStatus == "qualified_complete")
                        "Gaifia training and all blueprint qualification gates passed. Final package is being prepared."
                    else "Training data processing finished, but implementation/qualification is incomplete. Remaining gates: $remaining"
                    persistStatus(message); broadcast(message)
                    if (lifecycleStatus == "qualified_complete") createFinalPackage(state)
                    break
                }
                if (deferred > 0 || invalid > 0 ||
                    (externalDatasetId != null && report.optString("status") == "no_trainable_records") ||
                    false) {
                    broadcast("Training paused safely at the current checkpoint. Review the training report.")
                    break
                }
            }
            if (pauseRequested.get()) broadcast(if (stopRequested.get())
                "Training stopped by request. Checkpoints and dataset queue are preserved."
                else "Training paused at a durable episode boundary.")
            else if (!lifecycleFinished && !stopRequested.get()) {
                val message=if (safetyPaused) "Device recovery pause saved; scheduler will retry after a rest interval."
                    else "40-minute training block complete. Starting the 20-minute recovery interval."
                persistStatus(message); broadcast(message)
                TrainingScheduler.scheduleAfterRest(this)
            }
        } catch (e: Exception) {
            broadcast("Training stopped safely: ${e.javaClass.simpleName}: ${e.message}")
        } finally {
            runCatching {
                val checkpoint=PythonBridge.saveCheckpoint(this,File(filesDir,"gaifia-state").absolutePath)
                persistStatus("Recovery checkpoint: $checkpoint")
            }
            try { if (wakeLock?.isHeld == true) wakeLock?.release() } catch (_: Exception) {}
            wakeLock = null
            workerRunning = false
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf(startId)
        }
    }

    /**
     * Protects the 4 GB phone during long local learning runs.
     * Severe thermal state, Android low-memory pressure, or low battery while
     * unplugged pauses at the already-durable episode boundary.
     */
    private fun persistStatus(message: String) {
        getSharedPreferences("gaifia_training",MODE_PRIVATE).edit().putString("last_status",message)
            .putLong("last_status_time",System.currentTimeMillis()).apply()
        runCatching {
            File(filesDir,"gaifia-state").apply { mkdirs() }.resolve("training-notifications.jsonl").appendText(
                org.json.JSONObject().put("time_ms",System.currentTimeMillis()).put("message",message).toString()+"\n")
        }
    }

    private fun createFinalPackage(state: File) {
        runCatching {
            val runtime=File(filesDir,"gaifia-runtime-source").apply { mkdirs() }
            assets.open("phone_training.py").use { input -> File(runtime,"phone_training.py").outputStream().use { input.copyTo(it) } }
            copyAssets("gaifia",File(runtime,"gaifia")); copyAssets("tests",File(runtime,"tests"))
            val plan=File(filesDir,"phone_full_training.json")
            if(!plan.exists()) assets.open("phone_full_training.json").use { input -> plan.outputStream().use { input.copyTo(it) } }
            val output=File(filesDir,"Gaifia-Final.gaifia")
            val result=PythonBridge.export(this,state.absolutePath,plan.absolutePath,output.absolutePath,runtime.absolutePath)
            persistStatus("Final Gaifia package: $result")
        }.onFailure { persistStatus("Final package creation failed: ${it.message}") }
    }

    private fun copyAssets(path:String,target:File) {
        target.mkdirs()
        for(name in assets.list(path) ?: emptyArray()) {
            val child="$path/$name"
            val nested=assets.list(child) ?: emptyArray()
            val out=File(target,name)
            if(nested.isNotEmpty()) copyAssets(child,out)
            else assets.open(child).use { input -> out.outputStream().use { input.copyTo(it) } }
        }
    }
    private fun deviceSafetyHold(): String? {
        val power = getSystemService(POWER_SERVICE) as PowerManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q &&
            power.currentThermalStatus >= PowerManager.THERMAL_STATUS_SEVERE) {
            return "thermal state is severe"
        }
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

    private fun broadcast(message: String) {
        sendBroadcast(Intent(ACTION_STATUS).setPackage(packageName).putExtra("message", message))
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
        val flags=PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), flags)
        val pause = PendingIntent.getService(this, 1, Intent(this,TrainingService::class.java).setAction(ACTION_PAUSE), flags)
        val stop = PendingIntent.getService(this, 2, Intent(this,TrainingService::class.java).setAction(ACTION_STOP), flags)
        val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CHANNEL) else Notification.Builder(this)
        return builder.setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("GAIFIA — On-device training").setContentText(text).setContentIntent(open)
            .addAction(android.R.drawable.ic_media_pause,"Pause",pause)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel,"Stop",stop)
            .setOnlyAlertOnce(true).setOngoing(true).build()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
