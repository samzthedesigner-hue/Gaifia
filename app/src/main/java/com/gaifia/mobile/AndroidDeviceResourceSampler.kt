package com.gaifia.mobile

import android.app.ActivityManager
import android.content.Context
import android.os.BatteryManager
import android.os.Build
import android.os.Debug
import android.os.PowerManager
import android.os.Process
import android.os.StatFs
import android.os.SystemClock
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/** Low-overhead Android sampler for a real phone training/endurance run. */
class AndroidDeviceResourceSampler(
    context: Context,
    private val stateDirectory: File,
    private val intervalMs: Long = 5_000L
) {
    private val appContext = context.applicationContext
    private val accumulator = DeviceQualificationAccumulator()
    private val running = AtomicBoolean(false)
    private val started = AtomicBoolean(false)
    private var samplerThread: Thread? = null

    init {
        require(intervalMs >= 1_000L)
    }

    fun start() {
        if (!started.compareAndSet(false, true)) return
        running.set(true)
        sampleSafely()
        samplerThread = thread(name = "GaifiaDeviceQualification", isDaemon = true) {
            while (running.get()) {
                try {
                    Thread.sleep(intervalMs)
                } catch (_: InterruptedException) {
                    break
                }
                if (running.get()) sampleSafely()
            }
        }
    }

    fun recordCheckpoint(report: JSONObject) {
        val memoryDigest = report.optString("memory_sha256", "")
        val sessionDigest = report.optString("session_sha256", "")
        val checkpointDigest = report.optString("checkpoint_sha256", "")
        val valid = Regex("[0-9a-f]{64}")
        val sessionId = report.optString("session_id", "")
        val sessionFile = if (report.has("dataset_id")) {
            if (sessionId.matches(Regex("[A-Za-z0-9._-]{1,128}"))) {
                File(File(stateDirectory, "external-sessions"), "$sessionId.json")
            } else {
                File(stateDirectory, "__invalid_external_session__.json")
            }
        } else {
            File(stateDirectory, "training-session.json")
        }
        val memoryFile = File(stateDirectory, "cognitive-state.json")
        val memoryOnDisk = runCatching { sha256(memoryFile.readBytes()) }.getOrNull()
        val sessionOnDisk = runCatching { sha256(sessionFile.readBytes()) }.getOrNull()
        val combined = if (memoryDigest.matches(valid) && sessionDigest.matches(valid)) {
            sha256("$memoryDigest|$sessionDigest".toByteArray(Charsets.UTF_8))
        } else {
            ""
        }
        val verified = memoryDigest.matches(valid) && sessionDigest.matches(valid) &&
            checkpointDigest.matches(valid) && memoryOnDisk == memoryDigest &&
            sessionOnDisk == sessionDigest && combined == checkpointDigest
        accumulator.recordCheckpointDigest(checkpointDigest.takeIf { verified })
    }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes)
            .joinToString("") { byte -> "%02x".format(byte) }

    fun recordThermalRecovery() {
        accumulator.recordThermalRecovery()
    }

    fun recordRestDuration(durationMs: Long) {
        accumulator.recordRestDuration(durationMs.coerceAtLeast(0L))
    }

    fun finish(trainingStatus: String): DeviceQualificationReport {
        running.set(false)
        samplerThread?.interrupt()
        try {
            samplerThread?.join(2_000L)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
        }
        if (started.get()) sampleSafely()
        val report = accumulator.finish(trainingStatus)
        writeReport(report)
        return report
    }

    private fun sampleSafely() {
        try {
            val debugInfo = Debug.MemoryInfo()
            Debug.getMemoryInfo(debugInfo)
            val activityManager =
                appContext.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
            val memoryInfo = ActivityManager.MemoryInfo()
            activityManager.getMemoryInfo(memoryInfo)
            val batteryManager =
                appContext.getSystemService(Context.BATTERY_SERVICE) as BatteryManager
            val batteryPercent = batteryManager.getIntProperty(
                BatteryManager.BATTERY_PROPERTY_CAPACITY
            ).takeIf { it in 0..100 } ?: -1
            val powerManager =
                appContext.getSystemService(Context.POWER_SERVICE) as PowerManager
            val thermalStatus = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                powerManager.currentThermalStatus
            } else {
                0
            }
            val sample = DeviceResourceSample(
                elapsedRealtimeMs = SystemClock.elapsedRealtime(),
                processCpuTimeMs = Process.getElapsedCpuTime(),
                processPssBytes = debugInfo.totalPss.toLong() * 1024L,
                processPrivateDirtyBytes = debugInfo.totalPrivateDirty.toLong() * 1024L,
                availableSystemMemoryBytes = memoryInfo.availMem,
                thermalStatus = thermalStatus,
                batteryPercent = batteryPercent
            )
            accumulator.recordSample(sample)
            runCatching {
                stateDirectory.mkdirs()
                val sampleJson = JSONObject(mapOf(
                    "recorded_at_ms" to System.currentTimeMillis(),
                    "elapsed_realtime_ms" to sample.elapsedRealtimeMs,
                    "process_cpu_time_ms" to sample.processCpuTimeMs,
                    "process_pss_bytes" to sample.processPssBytes,
                    "process_private_dirty_bytes" to sample.processPrivateDirtyBytes,
                    "available_system_memory_bytes" to sample.availableSystemMemoryBytes,
                    "thermal_status" to sample.thermalStatus,
                    "battery_percent" to sample.batteryPercent
                )).toString()
                File(stateDirectory, "device-resource-samples.jsonl")
                    .appendText(sampleJson + "\n", Charsets.UTF_8)
            }
        } catch (_: RuntimeException) {
            // A failed sample is omitted; a report with no samples cannot pass.
        }
    }

    private fun writeReport(report: DeviceQualificationReport) {
        stateDirectory.mkdirs()
        val destination = File(stateDirectory, "device-qualification.json")
        val history = File(stateDirectory, "device-qualification.jsonl")
        val temporary = File(stateDirectory, "device-qualification.json.tmp")
        val availableStorage = runCatching {
            StatFs(appContext.filesDir.absolutePath).availableBytes
        }.getOrDefault(0L)
        val trainingStateBytes = runCatching {
            stateDirectory.walkTopDown().filter { it.isFile }.sumOf { it.length() }
        }.getOrDefault(0L)
        val encoded = JSONObject(report.toMap())
            .put("recorded_at_ms", System.currentTimeMillis())
            .put("available_data_storage_bytes", availableStorage)
            .put("training_state_storage_bytes", trainingStateBytes)
            .toString()
        history.appendText(encoded + "\n", Charsets.UTF_8)
        temporary.writeText(encoded, Charsets.UTF_8)
        if (destination.exists() && !destination.delete()) {
            temporary.delete()
            throw IllegalStateException("Could not replace the previous device qualification report")
        }
        if (!temporary.renameTo(destination)) {
            temporary.delete()
            throw IllegalStateException("Could not atomically save the device qualification report")
        }
    }
}
