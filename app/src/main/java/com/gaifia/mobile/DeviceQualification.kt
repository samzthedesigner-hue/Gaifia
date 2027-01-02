package com.gaifia.mobile

data class DeviceResourceSample(
    val elapsedRealtimeMs: Long,
    val processCpuTimeMs: Long,
    val processPssBytes: Long,
    val processPrivateDirtyBytes: Long,
    val availableSystemMemoryBytes: Long,
    val thermalStatus: Int,
    val batteryPercent: Int
) {
    init {
        require(elapsedRealtimeMs >= 0L)
        require(processCpuTimeMs >= 0L)
        require(processPssBytes >= 0L)
        require(processPrivateDirtyBytes >= 0L)
        require(availableSystemMemoryBytes >= 0L)
        require(thermalStatus >= 0)
        require(batteryPercent in -1..100)
    }
}

data class DeviceQualificationReport(
    val trainingStatus: String,
    val sampleCount: Int,
    val averagePssBytes: Long,
    val peakPssBytes: Long,
    val peakPrivateDirtyBytes: Long,
    val minAvailableSystemMemoryBytes: Long,
    val wallTimeMs: Long,
    val largestSampleGapMs: Long,
    val maximumAllowedSampleGapMs: Long,
    val processCpuTimeMs: Long,
    val maxThermalStatus: Int,
    val thermalRecoveryCount: Int,
    val totalRestTimeMs: Long,
    val initialBatteryPercent: Int,
    val finalBatteryPercent: Int,
    val checkpointCount: Int,
    val checkpointDigests: List<String>,
    val checkpointDigestsValid: Boolean,
    val ordinaryMemoryPassed: Boolean,
    val peakMemoryPassed: Boolean,
    val systemMemoryPassed: Boolean,
    val checkpointIntegrityPassed: Boolean,
    val minimumDurationPassed: Boolean,
    val samplingCoveragePassed: Boolean,
    val thermalSafetyPassed: Boolean,
    val trainingCompleted: Boolean,
    val passed: Boolean
) {
    fun toMap(): Map<String, Any> = mapOf(
        "schema" to 1,
        "training_status" to trainingStatus,
        "sample_count" to sampleCount,
        "average_pss_bytes" to averagePssBytes,
        "peak_pss_bytes" to peakPssBytes,
        "peak_private_dirty_bytes" to peakPrivateDirtyBytes,
        "min_available_system_memory_bytes" to minAvailableSystemMemoryBytes,
        "wall_time_ms" to wallTimeMs,
        "largest_sample_gap_ms" to largestSampleGapMs,
        "maximum_allowed_sample_gap_ms" to maximumAllowedSampleGapMs,
        "process_cpu_time_ms" to processCpuTimeMs,
        "max_thermal_status" to maxThermalStatus,
        "thermal_recovery_count" to thermalRecoveryCount,
        "total_rest_time_ms" to totalRestTimeMs,
        "initial_battery_percent" to initialBatteryPercent,
        "final_battery_percent" to finalBatteryPercent,
        "checkpoint_count" to checkpointCount,
        "checkpoint_digests" to checkpointDigests,
        "checkpoint_digests_valid" to checkpointDigestsValid,
        "ordinary_memory_passed" to ordinaryMemoryPassed,
        "peak_memory_passed" to peakMemoryPassed,
        "system_memory_passed" to systemMemoryPassed,
        "checkpoint_integrity_passed" to checkpointIntegrityPassed,
        "minimum_duration_passed" to minimumDurationPassed,
        "sampling_coverage_passed" to samplingCoveragePassed,
        "thermal_safety_passed" to thermalSafetyPassed,
        "training_completed" to trainingCompleted,
        "passed" to passed
    )
}

/** Pure accumulator for physical-device endurance and resource qualification. */
class DeviceQualificationAccumulator(
    private val ordinaryMemoryLimitBytes: Long = 512L * 1024L * 1024L,
    private val peakMemoryLimitBytes: Long = 1024L * 1024L * 1024L,
    private val minimumAvailableMemoryBytes: Long = 300L * 1024L * 1024L,
    private val minimumWallTimeMs: Long = 6L * 60L * 60L * 1000L,
    private val minimumSampleCount: Int = 100,
    private val maximumSafeThermalStatus: Int = 2,
    private val maximumSampleGapMs: Long = 15_000L
) {
    private val samples = mutableListOf<DeviceResourceSample>()
    private var thermalRecoveryCount = 0
    private var totalRestTimeMs = 0L
    private var checkpointCount = 0
    private val checkpointDigests = mutableListOf<String>()
    private var checkpointDigestsValid = true

    init {
        require(ordinaryMemoryLimitBytes > 0L)
        require(peakMemoryLimitBytes >= ordinaryMemoryLimitBytes)
        require(minimumAvailableMemoryBytes > 0L)
        require(minimumWallTimeMs >= 0L)
        require(minimumSampleCount >= 1)
        require(maximumSafeThermalStatus >= 0)
        require(maximumSampleGapMs >= 1L)
    }

    @Synchronized
    fun recordSample(sample: DeviceResourceSample) {
        val previous = samples.lastOrNull()
        require(previous == null || sample.elapsedRealtimeMs >= previous.elapsedRealtimeMs) {
            "device resource samples must be monotonic"
        }
        samples.add(sample)
    }

    @Synchronized
    fun recordCheckpointDigest(digest: String?) {
        checkpointCount += 1
        if (digest == null || !digest.matches(Regex("[0-9a-f]{64}"))) {
            checkpointDigestsValid = false
            checkpointDigests.add("")
        } else {
            checkpointDigests.add(digest)
        }
    }

    @Synchronized
    fun recordThermalRecovery() {
        thermalRecoveryCount += 1
    }

    @Synchronized
    fun recordRestDuration(durationMs: Long) {
        require(durationMs >= 0L)
        totalRestTimeMs += durationMs
    }

    @Synchronized
    fun finish(trainingStatus: String): DeviceQualificationReport {
        require(trainingStatus.isNotBlank())
        val first = samples.firstOrNull()
        val last = samples.lastOrNull()
        val count = samples.size
        val averagePss = if (count == 0) 0L
            else samples.sumOf { it.processPssBytes } / count
        val peakPss = samples.maxOfOrNull { it.processPssBytes } ?: 0L
        val peakPrivateDirty = samples.maxOfOrNull { it.processPrivateDirtyBytes } ?: 0L
        val minAvailable = samples.minOfOrNull { it.availableSystemMemoryBytes } ?: 0L
        val validBattery = samples.map { it.batteryPercent }.filter { it in 0..100 }
        val initialBattery = validBattery.firstOrNull() ?: -1
        val finalBattery = validBattery.lastOrNull() ?: -1
        val wallTime = if (first != null && last != null)
            (last.elapsedRealtimeMs - first.elapsedRealtimeMs).coerceAtLeast(0L) else 0L
        val largestSampleGap = samples.zipWithNext().maxOfOrNull {
            (it.second.elapsedRealtimeMs - it.first.elapsedRealtimeMs).coerceAtLeast(0L)
        } ?: 0L
        val cpuTime = if (first != null && last != null)
            (last.processCpuTimeMs - first.processCpuTimeMs).coerceAtLeast(0L) else 0L
        val maxThermal = samples.maxOfOrNull { it.thermalStatus } ?: 0
        val ordinaryPassed = count > 0 && averagePss <= ordinaryMemoryLimitBytes
        val peakPassed = count > 0 && peakPss <= peakMemoryLimitBytes
        val systemPassed = count > 0 && minAvailable >= minimumAvailableMemoryBytes
        val checkpointPassed = checkpointCount > 0 && checkpointDigestsValid
        val durationPassed = count > 0 && wallTime >= minimumWallTimeMs
        val samplingPassed = count >= minimumSampleCount &&
            largestSampleGap <= maximumSampleGapMs
        val thermalPassed = count > 0 && maxThermal <= maximumSafeThermalStatus
        val completed = trainingStatus == "completed"
        val passed = ordinaryPassed && peakPassed && systemPassed &&
            checkpointPassed && durationPassed && samplingPassed &&
            thermalPassed && completed
        return DeviceQualificationReport(
            trainingStatus, count, averagePss, peakPss, peakPrivateDirty,
            minAvailable, wallTime, largestSampleGap, maximumSampleGapMs,
            cpuTime, maxThermal, thermalRecoveryCount,
            totalRestTimeMs, initialBattery, finalBattery, checkpointCount,
            checkpointDigests.toList(), checkpointDigestsValid,
            ordinaryPassed, peakPassed, systemPassed,
            checkpointPassed, durationPassed, samplingPassed, thermalPassed,
            completed, passed
        )
    }
}
