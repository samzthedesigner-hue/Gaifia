package com.gaifia.mobile

import android.content.Context
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

object PythonBridge {
    @Synchronized fun start(context: Context) {
        if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
    }
    fun recoverCheckpoint(context: Context, statePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("recover_latest_checkpoint",statePath).toString()
    }
    fun saveCheckpoint(context: Context, statePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("save_recovery_checkpoint",statePath).toString()
    }
    fun inspect(context: Context): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("inspect_runtime").toString()
    }
    fun inspectPlan(context: Context, planPath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("inspect_training_plan", planPath).toString()
    }
    fun advanceFull(context: Context, planPath: String, statePath: String, runtimeSourcePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("advance_full_training",planPath,statePath,1,runtimeSourcePath).toString()
    }
    fun advance(context: Context, planPath: String, statePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("advance_training", planPath, statePath, 1).toString()
    }
    fun teach(context: Context, text: String, statePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("teach_controlled_text", text, statePath).toString()
    }
    fun consolidate(context: Context, statePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("consolidate", statePath).toString()
    }
    fun runRegression(context: Context, statePath: String, runtimeSourcePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("run_engine_regression", statePath, runtimeSourcePath).toString()
    }
    fun qualifyGates(context: Context, statePath: String, runtimeSourcePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("qualify_blueprint_gates", statePath, runtimeSourcePath).toString()
    }
    fun listStagedDatasets(context: Context, statePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("list_staged_datasets",statePath).toString()
    }
    fun dacsStatus(context: Context, statePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("dacs_status", statePath).toString()
    }
    fun reviewDataset(context: Context, filePath: String, statePath: String, datasetId: String,
                      domain: String, creator: String, licenseUrl: String, quality: Double,
                      provenance: String, reviewed: Boolean): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("review_and_stage_dataset",
            filePath,statePath,datasetId,domain,creator,licenseUrl,quality,provenance,reviewed).toString()
    }
    fun addUserDataset(context: Context, filePath: String, statePath: String, datasetName: String,
                        domain: String, creator: String, licenseId: String, licenseUrl: String,
                        quality: Double, provenance: String, reviewed: Boolean, format: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("add_user_dataset",
            filePath,statePath,datasetName,domain,creator,licenseId,licenseUrl,quality,
            provenance,reviewed,format).toString()
    }
    fun trainStaged(context: Context, statePath: String, datasetId: String, localFilename: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("train_staged_dataset",
            statePath,datasetId,localFilename,1).toString()
    }
    fun consumeStaged(context: Context, statePath: String, datasetId: String, localFilename: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("consume_staged_dataset",
            statePath,datasetId,localFilename).toString()
    }
    fun export(context: Context, statePath: String, planPath: String, outputPath: String, runtimeSourcePath: String): String {
        start(context)
        return Python.getInstance().getModule("phone_training").callAttr("export_cognitive_package", statePath, outputPath, planPath, runtimeSourcePath).toString()
    }
}
