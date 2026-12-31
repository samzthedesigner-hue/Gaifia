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
import androidx.core.app.NotificationManagerCompat
import org.json.JSONObject
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

class TrainingService : Service() {
    companion object {
        const val ACTION_START = "com.gaifia.mobile.START_TRAINING"
        const val ACTION_PAUSE = "com.gaifia.mobile.PAUSE_TRAINING"
        const val ACTION_STOP = "com.gaifia.mobile.STOP_TRAINING"
        const val ACTION_STATUS = "com.gaifia.mobile.TRAINING_STATUS"
        private const val CHANNEL = "gaifia_training"
        private const val NOTIFICATION_ID = 7301
        private const val REST_NOTIFICATION_ID = 7303
    }
    private val pauseRequested = AtomicBoolean(false)
    private val stopRequested = AtomicBoolean(false)
    @Volatile private var workerRunning = false
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onCreate() { super.onCreate(); createChannel() }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        NotificationManagerCompat.from(this).cancel(REST_NOTIFICATION_ID)
        if (intent?.action == ACTION_PAUSE || intent?.action == ACTION_STOP) {
            if (intent.action == ACTION_STOP) {
                stopRequested.set(true)
                getSharedPreferences("gaifia_training",MODE_PRIVATE).edit()
                    .remove("cycle_started_wall_ms").remove("cycle_deadline_wall_ms").apply()
            }
            getSharedPreferences("gaifia_training",MODE_PRIVATE).edit().putBoolean("schedule_enabled",false).apply()
            TrainingScheduler.cancel(this)
            if (!workerRunning) { stopSelf(startId); return START_NOT_STICKY }
            pauseRequested.set(true)
            broadcast("Stop/pause requested. Finishing the current bounded episode and preserving its checkpoint.")
            return START_NOT_STICKY
        }
        if (!workerRunning) {
            pauseRequested.set(false)
            stopRequested.set(false)
            startForeground(NOTIFICATION_ID, notification("Preparing full local training lifecycle…"))
            workerRunning = true
            thread(name = "Gaifia-Local-Training") { runTraining(startId) }
        }
        return START_STICKY
    }

    private fun runTraining(startId: Int) {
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
            ensurePlan(plan)
            broadcast("Gaifia runtime initialised on this phone. Training compute is local.")
            val cyclePrefs=getSharedPreferences("gaifia_training",MODE_PRIVATE)
            val nowWall=System.currentTimeMillis()
            var deadlineWall=cyclePrefs.getLong("cycle_deadline_wall_ms",0L)
            if(deadlineWall<=nowWall) {
                deadlineWall=nowWall+40L*60L*1000L
                cyclePrefs.edit().putLong("cycle_started_wall_ms",nowWall)
                    .putLong("cycle_deadline_wall_ms",deadlineWall).apply()
            }
            val remainingCycleMs=(deadlineWall-nowWall).coerceAtLeast(0L)
            val cycleDeadline=SystemClock.elapsedRealtime()+remainingCycleMs
            var safetyPaused = false
            var lifecycleFinished = false
            var recoveryScheduled = false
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
                val raw = PythonBridge.advanceFull(this,plan.absolutePath,state.absolutePath,runtime.absolutePath)
                val report = JSONObject(raw)
                val next = report.optInt("next_episode", 0)
                val total = report.optInt("total_episodes", 0)
                val lifecycleStatus = report.optString("lifecycle_status")
                val done = lifecycleStatus == "qualified_complete" || lifecycleStatus == "implementation_incomplete"
                val learned = report.optJSONArray("learned")?.length() ?: 0
                val notLearned = report.optJSONArray("not_learned")?.length() ?: 0
                val deferred = report.optJSONArray("deferred")?.length() ?: 0
                val invalid = report.optJSONArray("invalid")?.length() ?: 0
                val progressText = "Phase: ${report.optString("phase","learning")} | episodes: $next/$total | promoted: $learned | rejected: $notLearned | deferred: $deferred | invalid: $invalid"
                persistStatus(progressText)
                broadcast(progressText)
                val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
                manager.notify(NOTIFICATION_ID, notification("DUSCA training $next/$total"))
                if (done) {
                    lifecycleFinished = true
                    val remaining = report.optJSONArray("remaining_gates")
                    val message = if (lifecycleStatus == "qualified_complete")
                        "DUSCA training and all blueprint qualification gates passed. Final package is being prepared."
                    else "Training data processing finished, but implementation/qualification is incomplete. Remaining gates: $remaining"
                    persistStatus(message); broadcast(message)
                    if (lifecycleStatus == "qualified_complete") createFinalPackage(state)
                    break
                }
                if (deferred > 0 || invalid > 0) {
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
                if(getSharedPreferences("gaifia_training",MODE_PRIVATE).getBoolean("schedule_enabled",false)) {
                    TrainingScheduler.scheduleAfterRest(this)
                    recoveryScheduled=true
                }
            }
        } catch (e: Exception) {
            broadcast("Training stopped safely: ${e.javaClass.simpleName}: ${e.message}")
        } finally {
            runCatching {
                val checkpoint=PythonBridge.saveCheckpoint(this,File(filesDir,"gaifia-state").absolutePath)
                persistStatus("Recovery checkpoint: $checkpoint")
            }
            if(recoveryScheduled && !pauseRequested.get() && !stopRequested.get() && !lifecycleFinished) {
                val message=if(TrainingScheduler.isWithinWindow(this)) "Resting for 20 minutes. The next 40-minute training block is queued."
                    else "Outside the configured training window. The next daily start is queued."
                NotificationManagerCompat.from(this).notify(REST_NOTIFICATION_ID,notification(message))
            } else NotificationManagerCompat.from(this).cancel(REST_NOTIFICATION_ID)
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
            ensurePlan(plan)
            val output=File(filesDir,"DUSCA-PENDING-TRIAL-350M.gaifia")
            val result=PythonBridge.export(this,state.absolutePath,plan.absolutePath,output.absolutePath,runtime.absolutePath)
            persistStatus("Final DUSCA package: $result")
        }.onFailure { persistStatus("Final package creation failed: ${it.message}") }
    }

    private fun ensurePlan(plan:File) {
        val bundled=assets.open("phone_full_training.json").bufferedReader().use { it.readText() }
        val bundledSchema=runCatching { JSONObject(bundled).optInt("schema",0) }.getOrDefault(0)
        val localSchema=if(plan.isFile) runCatching {
            JSONObject(plan.readText()).optInt("schema",0)
        }.getOrDefault(0) else 0
        if(!plan.isFile || localSchema<bundledSchema) {
            val temporary=File(plan.parentFile,plan.name+".tmp")
            temporary.writeText(bundled)
            check(temporary.renameTo(plan) || run {
                temporary.copyTo(plan,overwrite=true); temporary.delete(); plan.isFile
            }) { "Could not atomically update the bundled training plan" }
        }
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
            val channel = NotificationChannel(CHANNEL, "DUSCA local training",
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
            .setContentTitle("DUSCA — On-device training").setContentText(text).setContentIntent(open)
            .addAction(android.R.drawable.ic_media_pause,"Pause",pause)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel,"Stop",stop)
            .setOnlyAlertOnce(true).setOngoing(true).build()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
