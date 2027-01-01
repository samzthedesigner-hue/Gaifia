package com.gaifia.mobile

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import java.util.Calendar

class TrainingScheduleReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val prefs = context.getSharedPreferences("gaifia_training", Context.MODE_PRIVATE)
        if (!prefs.getBoolean("schedule_enabled", false)) return
        if (intent?.action == Intent.ACTION_BOOT_COMPLETED) {
            schedule(context, prefs.getInt("start_hour", 8), prefs.getInt("start_minute", 0),
                prefs.getInt("stop_hour", 20), prefs.getInt("stop_minute", 0))
            return
        }
        when (intent?.action) {
            ACTION_START -> {
                val service = Intent(context, TrainingService::class.java).setAction(TrainingService.ACTION_START)
                runCatching {
                    if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(service)
                    else context.startService(service)
                }
                scheduleNext(context, ACTION_START, prefs.getInt("start_hour", 8), prefs.getInt("start_minute", 0))
            }
            ACTION_STOP -> {
                val service = Intent(context, TrainingService::class.java).setAction(TrainingService.ACTION_STOP_AFTER_CHECKPOINT)
                runCatching {
                    if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(service)
                    else context.startService(service)
                }
                scheduleNext(context, ACTION_STOP, prefs.getInt("stop_hour", 20), prefs.getInt("stop_minute", 0))
            }
        }
    }

    companion object {
        const val ACTION_START = "com.gaifia.mobile.SCHEDULED_TRAINING_START"
        const val ACTION_STOP = "com.gaifia.mobile.SCHEDULED_TRAINING_STOP"
        private const val START_ID = 7305
        private const val STOP_ID = 7306

        fun schedule(context: Context, startHour: Int, startMinute: Int, stopHour: Int, stopMinute: Int) {
            cancel(context)
            val now = System.currentTimeMillis()
            val start = Calendar.getInstance().apply {
                set(Calendar.HOUR_OF_DAY, startHour)
                set(Calendar.MINUTE, startMinute)
                set(Calendar.SECOND, 0)
                set(Calendar.MILLISECOND, 0)
                if (timeInMillis <= now) add(Calendar.DAY_OF_YEAR, 1)
            }
            val stop = (start.clone() as Calendar).apply {
                set(Calendar.HOUR_OF_DAY, stopHour)
                set(Calendar.MINUTE, stopMinute)
                if (stopHour * 60 + stopMinute <= startHour * 60 + startMinute)
                    add(Calendar.DAY_OF_YEAR, 1)
            }
            scheduleAt(context, ACTION_START, start.timeInMillis)
            scheduleAt(context, ACTION_STOP, stop.timeInMillis)
        }

        fun cancel(context: Context) {
            cancelOne(context, ACTION_START, START_ID)
            cancelOne(context, ACTION_STOP, STOP_ID)
        }

        private fun scheduleNext(context: Context, action: String, hour: Int, minute: Int) {
            val id = if (action == ACTION_START) START_ID else STOP_ID
            val now = System.currentTimeMillis()
            val calendar = Calendar.getInstance().apply {
                set(Calendar.HOUR_OF_DAY, hour)
                set(Calendar.MINUTE, minute)
                set(Calendar.SECOND, 0)
                set(Calendar.MILLISECOND, 0)
                if (timeInMillis <= now) add(Calendar.DAY_OF_YEAR, 1)
            }
            scheduleAt(context, action, calendar.timeInMillis)
        }

        private fun scheduleAt(context: Context, action: String, triggerAtMillis: Long) {
            val id = if (action == ACTION_START) START_ID else STOP_ID
            val pending = pendingIntent(context, action, id)
            val alarm = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
            alarm.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAtMillis, pending)
        }

        private fun cancelOne(context: Context, action: String, id: Int) {
            val alarm = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
            alarm.cancel(pendingIntent(context, action, id))
        }

        private fun pendingIntent(context: Context, action: String, id: Int): PendingIntent {
            val intent = Intent(context, TrainingScheduleReceiver::class.java).setAction(action)
            return PendingIntent.getBroadcast(context, id, intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }
    }
}
