package com.gaifia.mobile

import android.content.Context
import com.chaquo.python.Python
import com.chaquo.python.PyObject
import com.chaquo.python.android.AndroidPlatform

object PythonBridge {
    private fun module(name: String): PyObject {
        return Python.getInstance().getModule(name)
    }

    @Synchronized fun start(context: Context) {
        if (!Python.isStarted()) Python.start(AndroidPlatform(context.applicationContext))
    }
    fun initializeIdentity(context: Context, statePath: String, seedPath: String): String {
        start(context)
        return module("phone_training").callAttr(
            "initialize_identity_self_model", statePath, seedPath,
        ).toString()
    }
    fun inspect(context: Context): String {
        start(context)
        return module("phone_training").callAttr("inspect_runtime").toString()
    }
    fun inspectPlan(context: Context, planPath: String): String {
        start(context)
        return module("phone_training").callAttr("inspect_training_plan", planPath).toString()
    }
    fun advance(context: Context, planPath: String, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("advance_training", planPath, statePath, 1).toString()
    }
    fun acquireTrainingLock(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("acquire_training_process_lock", statePath).toString()
    }
    fun releaseTrainingLock(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("release_training_process_lock", statePath).toString()
    }
    fun teach(context: Context, text: String, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("teach_controlled_text", text, statePath).toString()
    }
    fun consolidate(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("consolidate", statePath).toString()
    }
    fun runRegression(context: Context, statePath: String, runtimeSourcePath: String): String {
        start(context)
        return module("phone_training").callAttr("run_engine_regression", statePath, runtimeSourcePath).toString()
    }
    fun qualifyGates(context: Context, statePath: String, runtimeSourcePath: String): String {
        start(context)
        return module("phone_training").callAttr("qualify_blueprint_gates", statePath, runtimeSourcePath).toString()
    }
    fun dacsCatalogue(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("inspect_dacs_catalogue", statePath).toString()
    }
    fun dacsStatus(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("dacs_status", statePath).toString()
    }
    fun memoryInventory(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("inspect_memory_inventory", statePath).toString()
    }
    fun teachLanguageConstruction(context: Context, statePath: String, languageCode: String,
                                   reviewerId: String, utterance: String, subject: String,
                                   relation: String, objectPhrase: String, actionForm: String,
                                   actionFamily: String): String {
        start(context)
        return module("phone_training").callAttr(
            "teach_language_construction", statePath, languageCode, reviewerId,
            utterance, subject, relation, objectPhrase, actionForm, actionFamily,
        ).toString()
    }
    fun runCognitiveText(context: Context, statePath: String, utterance: String, bindingsJson: String, taskId: String?, persistBindings: Boolean): String {
        start(context)
        return module("phone_training").callAttr("run_cognitive_text", statePath, utterance, bindingsJson, taskId, persistBindings).toString()
    }
    fun forgetRecord(context: Context, statePath: String, recordId: String): String {
        start(context)
        return module("phone_training").callAttr("forget_cognitive_record", statePath, recordId).toString()
    }
    fun memoryViews(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("inspect_memory_views", statePath).toString()
    }
    fun rememberMemory(context: Context, statePath: String, text: String, tagsJson: String = "[]"): String {
        start(context)
        return module("phone_training").callAttr("remember_native_memory", statePath, text, tagsJson).toString()
    }
    fun recallMemory(context: Context, statePath: String, query: String, limit: Int = 10): String {
        start(context)
        return module("phone_training").callAttr("recall_native_memory", statePath, query, limit).toString()
    }
    fun relearnMemory(context: Context, statePath: String, recordId: String, correctedText: String, tagsJson: String = "[]"): String {
        start(context)
        return module("phone_training").callAttr("relearn_native_memory", statePath, recordId, correctedText, tagsJson).toString()
    }
    fun reviewDataset(context: Context, filePath: String, statePath: String, datasetId: String,
                      domain: String, creator: String, licenseUrl: String, quality: Double,
                      provenance: String, reviewed: Boolean): String {
        start(context)
        return module("phone_training").callAttr("review_and_stage_dataset",
            filePath,statePath,datasetId,domain,creator,licenseUrl,quality,provenance,reviewed).toString()
    }
    fun addUserDataset(context: Context, filePath: String, statePath: String, datasetName: String,
                        domain: String, creator: String, licenseId: String, licenseUrl: String,
                        quality: Double, provenance: String, reviewed: Boolean, format: String): String {
        start(context)
        return module("phone_training").callAttr("add_user_dataset",
            filePath,statePath,datasetName,domain,creator,licenseId,licenseUrl,quality,
            provenance,reviewed,format).toString()
    }
    fun importCodeVaultSourcePage(context: Context, statePath: String, database: String, query: String): String {
        start(context)
        return module("phone_training").callAttr("import_codevault_source_page",
            statePath,database,query,10).toString()
    }
    fun trainRemoteDataset(context: Context, statePath: String, datasetId: String,
                           revision: String, config: String, split: String, domain: String,
                           creator: String, licenseId: String, licenseUrl: String,
                           quality: Double, provenance: String, reviewed: Boolean,
                           token: String?, sourceFormat: String): String {
        start(context)
        return module("phone_training").callAttr("train_remote_dataset",
            statePath,datasetId,revision,config,split,domain,creator,licenseId,licenseUrl,
            quality,provenance,reviewed,200,25,1,token,sourceFormat).toString()
    }
    fun trainStaged(context: Context, statePath: String, datasetId: String, localFilename: String): String {
        start(context)
        return module("phone_training").callAttr("train_staged_dataset",
            statePath,datasetId,localFilename,1).toString()
    }
    fun consumeStaged(context: Context, statePath: String, datasetId: String, localFilename: String): String {
        start(context)
        return module("phone_training").callAttr("consume_staged_dataset",
            statePath,datasetId,localFilename).toString()
    }
    fun submitResource(context: Context, statePath: String, url: String, kind: String, title: String, notes: String): String {
        start(context)
        return module("phone_training").callAttr("submit_external_resource_link",
            statePath,url,kind,title,notes).toString()
    }
    fun listResources(context: Context, statePath: String): String {
        start(context)
        return module("phone_training").callAttr("list_external_resource_links",statePath).toString()
    }
    fun importPackage(context: Context, packagePath: String, statePath: String): String {
        start(context)
        return module("phone_training").callAttr(
            "import_cognitive_package", packagePath, statePath, 268435456, 268435456, 5000, true,
        ).toString()
    }
    fun export(context: Context, statePath: String, planPath: String, outputPath: String, runtimeSourcePath: String): String {
        start(context)
        return module("phone_training").callAttr("export_cognitive_package", statePath, outputPath, planPath, runtimeSourcePath).toString()
    }
}
