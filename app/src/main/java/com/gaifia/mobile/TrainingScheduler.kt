package com.gaifia.mobile

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.ServiceInfo
import android.content.Intent
import android.os.Build
import androidx.work.ExistingWorkPolicy
import androidx.work.ForegroundInfo
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.Worker
import androidx.work.WorkerParameters
import androidx.work.WorkManager
import java.util.Calendar
import java.util.concurrent.TimeUnit

/**
 * Durable scheduler for a local 40-minute work / 20-minute recovery cycle.
 * WorkManager persists the next wake-up across process death and reboot.
 */
object TrainingScheduler {
    private const val UNIQUE = "gaifia-training-cycle"
    private const val WATCHDOG = "gaifia-training-watchdog"
    private const val PREFS = "gaifia_training"
    private const val CHANNEL = "gaifia_training"

    fun configure(context: Context) {
        val prefs=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
        WorkManager.getInstance(context).cancelUniqueWork(UNIQUE)
        WorkManager.getInstance(context).cancelUniqueWork(WATCHDOG)
        if (!prefs.getBoolean("schedule_enabled",false)) return
        enqueue(context,millisUntilNextStart(context),ExistingWorkPolicy.REPLACE)
    }

    fun startNow(context: Context) {
        val prefs=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
        prefs.edit().putBoolean("schedule_enabled",true).apply()
        WorkManager.getInstance(context).cancelUniqueWork(UNIQUE)
        WorkManager.getInstance(context).cancelUniqueWork(WATCHDOG)
        enqueue(context,0L,ExistingWorkPolicy.REPLACE)
    }

    fun scheduleAfterRest(context: Context) {
        val prefs=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
        WorkManager.getInstance(context).cancelUniqueWork(WATCHDOG)
        if (!prefs.getBoolean("schedule_enabled",false)) return
        enqueue(context,20L*60L*1000L,ExistingWorkPolicy.REPLACE)
    }

    fun cancel(context: Context) {
        WorkManager.getInstance(context).cancelUniqueWork(UNIQUE)
        WorkManager.getInstance(context).cancelUniqueWork(WATCHDOG)
    }

    internal fun scheduleWatchdog(context: Context) {
        val request=OneTimeWorkRequestBuilder<TrainingWindowWorker>().setInitialDelay(45L,TimeUnit.MINUTES).addTag(WATCHDOG).build()
        WorkManager.getInstance(context).enqueueUniqueWork(WATCHDOG,ExistingWorkPolicy.REPLACE,request)
    }

    fun isWithinWindow(context: Context): Boolean {
        val p=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
        if (!p.getBoolean("schedule_enabled",false)) return false
        val start=p.getInt("start_hour",8)*60+p.getInt("start_minute",0)
        val stop=p.getInt("stop_hour",20)*60+p.getInt("stop_minute",0)
        val now=Calendar.getInstance()
        val minute=now.get(Calendar.HOUR_OF_DAY)*60+now.get(Calendar.MINUTE)
        if (start==stop) return true
        return if (start<stop) minute>=start && minute<stop else minute>=start || minute<stop
    }

    private fun millisUntilNextStart(context: Context): Long {
        val p=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
        val startHour=p.getInt("start_hour",8)
        val startMinute=p.getInt("start_minute",0)
        if (isWithinWindow(context)) return 0L
        val now=Calendar.getInstance()
        val next=Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY,startHour);set(Calendar.MINUTE,startMinute)
            set(Calendar.SECOND,0);set(Calendar.MILLISECOND,0)
            if (!after(now)) add(Calendar.DAY_OF_YEAR,1)
        }
        return (next.timeInMillis-now.timeInMillis).coerceAtLeast(0L)
    }

    private fun enqueue(context: Context,delayMs:Long,policy:ExistingWorkPolicy) {
        val request=OneTimeWorkRequestBuilder<TrainingWindowWorker>()
            .setInitialDelay(delayMs,TimeUnit.MILLISECONDS)
            .addTag(UNIQUE)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(UNIQUE,policy,request)
    }

    internal fun nextDailyStart(context: Context) {
        val prefs=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
        if (prefs.getBoolean("schedule_enabled",false))
            enqueue(context,millisUntilNextStart(context).coerceAtLeast(60_000L),ExistingWorkPolicy.REPLACE)
    }

    internal fun createWorkerForegroundInfo(context: Context): ForegroundInfo {
        val manager=context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT>=26) manager.createNotificationChannel(
            NotificationChannel(CHANNEL,"Gaifia local training",NotificationManager.IMPORTANCE_LOW))
        val builder=if(Build.VERSION.SDK_INT>=26) Notification.Builder(context,CHANNEL)
            else Notification.Builder(context)
        val notification=builder.setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("GAIFIA — Training scheduler")
            .setContentText("Resuming your scheduled on-device training cycle")
            .setOngoing(true).build()
        val serviceType=if(Build.VERSION.SDK_INT>=29) ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC else 0
        return ForegroundInfo(7302,notification,serviceType)
    }
}

class TrainingWindowWorker(context:Context,params:WorkerParameters):Worker(context,params) {
    override fun doWork():Result {
        return try {
            setForegroundAsync(TrainingScheduler.createWorkerForegroundInfo(applicationContext)).get()
            if (!TrainingScheduler.isWithinWindow(applicationContext)) {
                TrainingScheduler.nextDailyStart(applicationContext)
                return Result.success()
            }
            val intent=Intent(applicationContext,TrainingService::class.java)
                .setAction(TrainingService.ACTION_START)
            if(Build.VERSION.SDK_INT>=26) applicationContext.startForegroundService(intent)
            else applicationContext.startService(intent)
            TrainingScheduler.scheduleWatchdog(applicationContext)
            Result.success()
        } catch (_:Throwable) {
            Result.retry()
        }
    }
}
