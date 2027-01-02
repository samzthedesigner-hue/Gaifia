package com.gaifia.mobile

import org.junit.Assert.*
import org.junit.Test

class DeviceQualificationAccumulatorTest {
    @Test
    fun recordsCpuMemoryThermalAndCheckpointQualification() {
        val accumulator = DeviceQualificationAccumulator(
            minimumWallTimeMs = 1L, minimumSampleCount = 2,
        )
        accumulator.recordSample(
            DeviceResourceSample(
                elapsedRealtimeMs = 1_000L,
                processCpuTimeMs = 100L,
                processPssBytes = 100L * 1024L * 1024L,
                processPrivateDirtyBytes = 60L * 1024L * 1024L,
                availableSystemMemoryBytes = 2L * 1024L * 1024L * 1024L,
                thermalStatus = 0,
                batteryPercent = 91
            )
        )
        accumulator.recordCheckpointDigest("a".repeat(64))
        accumulator.recordThermalRecovery()
        accumulator.recordRestDuration(25L * 60L * 1000L)
        accumulator.recordSample(
            DeviceResourceSample(
                elapsedRealtimeMs = 6_000L,
                processCpuTimeMs = 150L,
                processPssBytes = 200L * 1024L * 1024L,
                processPrivateDirtyBytes = 120L * 1024L * 1024L,
                availableSystemMemoryBytes = 1_800L * 1024L * 1024L,
                thermalStatus = 2,
                batteryPercent = 90
            )
        )

        val report = accumulator.finish("completed")

        assertEquals(2, report.sampleCount)
        assertEquals(150L * 1024L * 1024L, report.averagePssBytes)
        assertEquals(200L * 1024L * 1024L, report.peakPssBytes)
        assertEquals(50L, report.processCpuTimeMs)
        assertEquals(5_000L, report.wallTimeMs)
        assertEquals(2, report.maxThermalStatus)
        assertEquals(1, report.thermalRecoveryCount)
        assertEquals(25L * 60L * 1000L, report.totalRestTimeMs)
        assertEquals(91, report.initialBatteryPercent)
        assertEquals(90, report.finalBatteryPercent)
        assertTrue(report.checkpointIntegrityPassed)
        assertTrue(report.minimumDurationPassed)
        assertTrue(report.samplingCoveragePassed)
        assertTrue(report.thermalSafetyPassed)
        assertEquals(listOf("a".repeat(64)), report.checkpointDigests)
        assertTrue(report.passed)
    }

    @Test
    fun failsWhenPeakMemoryOrAvailableSystemMemoryExceedsLimits() {
        val accumulator = DeviceQualificationAccumulator()
        accumulator.recordSample(
            DeviceResourceSample(
                1L, 10L, 1_100L * 1024L * 1024L, 700L * 1024L * 1024L,
                200L * 1024L * 1024L, 4, 50
            )
        )
        accumulator.recordCheckpointDigest("b".repeat(64))
        val report = accumulator.finish("completed")

        assertFalse(report.ordinaryMemoryPassed)
        assertFalse(report.peakMemoryPassed)
        assertFalse(report.systemMemoryPassed)
        assertFalse(report.passed)
    }

    @Test
    fun missingOrMalformedCheckpointDigestCannotPassQualification() {
        val accumulator = DeviceQualificationAccumulator()
        accumulator.recordSample(
            DeviceResourceSample(1L, 1L, 10L, 10L, 1_000_000_000L, 0, -1)
        )
        accumulator.recordCheckpointDigest("not-a-sha256")
        val report = accumulator.finish("completed")

        assertEquals(1, report.checkpointCount)
        assertFalse(report.checkpointDigestsValid)
        assertFalse(report.checkpointIntegrityPassed)
        assertEquals(listOf(""), report.checkpointDigests)
        assertFalse(report.passed)
    }

    @Test
    fun pausedTrainingIsNotReportedAsCompletedQualification() {
        val accumulator = DeviceQualificationAccumulator(
            minimumWallTimeMs = 1L, minimumSampleCount = 1,
        )
        accumulator.recordSample(
            DeviceResourceSample(1L, 1L, 10L, 10L, 1_000_000_000L, 3, 80)
        )
        accumulator.recordCheckpointDigest("c".repeat(64))
        val report = accumulator.finish("paused")

        assertTrue(report.checkpointIntegrityPassed)
        assertFalse(report.trainingCompleted)
        assertFalse(report.thermalSafetyPassed)
        assertFalse(report.passed)
    }
}
    @Test
    fun enduranceQualificationRejectsLongSamplingGaps() {
        val accumulator = DeviceQualificationAccumulator(
            minimumWallTimeMs = 1L,
            minimumSampleCount = 2,
            maximumSampleGapMs = 5_000L
        )
        accumulator.recordSample(
            DeviceResourceSample(1_000L, 10L, 10L, 10L, 1_000_000_000L, 0, 80)
        )
        accumulator.recordCheckpointDigest("d".repeat(64))
        accumulator.recordSample(
            DeviceResourceSample(7_000L, 20L, 10L, 10L, 1_000_000_000L, 0, 80)
        )
        val report = accumulator.finish("completed")

        assertEquals(6_000L, report.largestSampleGapMs)
        assertEquals(5_000L, report.maximumAllowedSampleGapMs)
        assertFalse(report.samplingCoveragePassed)
        assertFalse(report.passed)
    }


