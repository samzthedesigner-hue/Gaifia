package com.gaifia.mobile

import android.Manifest
import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.ViewGroup
import android.widget.*

class MainActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var tokenStore: SecureTokenStore
    private lateinit var tokenInput: EditText
    private lateinit var searchInput: EditText
    private lateinit var datasetIdInput: EditText
    private lateinit var datasetFileInput: EditText
    private lateinit var datasetDomainInput: EditText
    private lateinit var datasetCreatorInput: EditText
    private lateinit var datasetLicenseUrlInput: EditText
    private lateinit var datasetQualityInput: EditText
    private lateinit var datasetProvenanceInput: EditText
    private lateinit var datasetReviewCheck: CheckBox
    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            status.text = intent?.getStringExtra("message") ?: status.text
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tokenStore = SecureTokenStore(this)
        buildUi()
        PythonBridge.start(this)
        Thread {
            val result = runCatching { PythonBridge.inspect(this) }
                .getOrElse { "Runtime inspection failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 7302)
        }
    }

    override fun onStart() {
        super.onStart()
        val filter = IntentFilter(TrainingService.ACTION_STATUS)
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED)
        } else {
            @Suppress("DEPRECATION")
            registerReceiver(receiver, filter)
        }
    }
    override fun onStop() { super.onStop(); runCatching { unregisterReceiver(receiver) } }

    private fun buildUi() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(22, 24, 22, 24)
            setBackgroundColor(Color.rgb(7, 20, 38))
        }
        val scroll = ScrollView(this)
        val content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        content.addView(TextView(this).apply {
            text = "GAIFIA"; textSize = 30f; setTextColor(Color.WHITE)
            typeface = android.graphics.Typeface.DEFAULT_BOLD
        })
        content.addView(TextView(this).apply {
            text = "LOCAL DEVELOPMENTAL TRAINING SYSTEM"; textSize = 11f
            setTextColor(Color.rgb(115,167,255))
        })
        content.addView(TextView(this).apply {
            text = "One cognitive state • One learning system • Demand-activated workers\n350M nominal design target — intelligence is not parameter-count dependent"
            textSize = 13f; setTextColor(Color.LTGRAY); setPadding(0,12,0,18)
        })
        status = TextView(this).apply {
            text = "Preparing the local Python cognitive runtime…"; textSize = 13f
            setTextColor(Color.WHITE); setPadding(14,14,14,14)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(status, matchWrap())
        content.addView(button("VIEW COMPLETE TRAINING PHASES") { showTrainingPlan() })
        content.addView(button("START / RESUME LOCAL CURRICULUM") { startTraining() })
        content.addView(button("PAUSE AFTER CURRENT CHECKPOINT") {
            startService(Intent(this, TrainingService::class.java).setAction(TrainingService.ACTION_PAUSE))
        })
        content.addView(button("RUN MEMORY CONSOLIDATION") {
            Thread {
                val result = runCatching {
                    PythonBridge.consolidate(this, java.io.File(filesDir,"gaifia-state").absolutePath)
                }.getOrElse { "Consolidation error: ${it.message}" }
                runOnUiThread { status.text = result }
            }.start()
        })
        content.addView(button("QUALIFY G0-G6 DEVELOPMENTAL GATES") {
            status.text = "Running stage-specific acceptance suites on this phone. G4-G6 remain blocked until their full-scope criteria are implemented."
            Thread {
                val runtimeSource = java.io.File(filesDir,"gaifia-runtime-source")
                val result = runCatching {
                    copyRuntimeAssets(runtimeSource)
                    PythonBridge.qualifyGates(this, java.io.File(filesDir,"gaifia-state").absolutePath, runtimeSource.absolutePath)
                }.getOrElse { "Gate qualification failed: ${it.message}" }
                runOnUiThread { status.text = result }
            }.start()
        })
        content.addView(button("RUN FULL COGNITIVE ENGINE REGRESSION") {
            status.text = "Running the bundled Gaifia engine tests locally. This may take several minutes…"
            Thread {
                val runtimeSource = java.io.File(filesDir,"gaifia-runtime-source")
                val result = runCatching {
                    copyRuntimeAssets(runtimeSource)
                    PythonBridge.runRegression(this, java.io.File(filesDir,"gaifia-state").absolutePath, runtimeSource.absolutePath)
                }
                    .getOrElse { "Regression failed to start: ${it.message}" }
                runOnUiThread { status.text = result }
            }.start()
        })
        content.addView(button("CHECK DACS RESOURCE RESIDENCY") {
            Thread {
                val result = runCatching {
                    PythonBridge.dacsStatus(this, java.io.File(filesDir,"gaifia-state").absolutePath)
                }.getOrElse { "DACS inspection failed: ${it.message}" }
                runOnUiThread { status.text = result }
            }.start()
        })
        content.addView(button("EXPORT PORTABLE COGNITIVE CHECKPOINT") { exportPackage() })

        content.addView(section("HUMAN TEACHING"))
        val teaching = EditText(this).apply {
            hint = "Supported construction example: water contains hydrogen"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(teaching, matchWrap())
        content.addView(button("ACQUIRE TEACHING EXAMPLE") {
            val text = teaching.text.toString()
            Thread {
                val result = runCatching {
                    PythonBridge.teach(this, text, java.io.File(filesDir,"gaifia-state").absolutePath)
                }.getOrElse { "Teaching failed: ${it.message}" }
                runOnUiThread { status.text = result }
            }.start()
        })

        content.addView(section("HUGGING FACE — METADATA DISCOVERY"))
        searchInput = EditText(this).apply {
            hint = "Search datasets: mathematics, Python, physics…"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(searchInput, matchWrap())
        tokenInput = EditText(this).apply {
            hint = "Optional Hugging Face token (encrypted on device)"
            inputType = 129; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(tokenInput, matchWrap())
        content.addView(button("SAVE TOKEN SECURELY") {
            tokenStore.save(tokenInput.text.toString()); tokenInput.text.clear()
            status.text = "Token encrypted with Android Keystore. It is not logged or committed."
        })
        content.addView(button("DISCOVER DATASETS") { searchDatasets() })
        datasetIdInput = EditText(this).apply {
            hint = "Dataset ID from results (owner/name)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(datasetIdInput, matchWrap())
        content.addView(button("INSPECT DATASET CARD AND FILES") { inspectDataset() })
        datasetFileInput = EditText(this).apply {
            hint = "Exact JSONL filename shown in dataset card"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(datasetFileInput, matchWrap())
        content.addView(button("DOWNLOAD REVIEWED JSONL — MAX 50 MiB") { downloadDataset() })
        datasetDomainInput = metadataField("Domain (e.g. mathematics, programming, natural_sciences)")
        content.addView(datasetDomainInput, matchWrap())
        datasetCreatorInput = metadataField("Dataset creator / owner")
        content.addView(datasetCreatorInput, matchWrap())
        datasetLicenseUrlInput = metadataField("Explicit HTTPS licence URL")
        content.addView(datasetLicenseUrlInput, matchWrap())
        datasetQualityInput = metadataField("Quality assessment score (0.0–1.0)")
        datasetQualityInput.setText("0.80")
        content.addView(datasetQualityInput, matchWrap())
        datasetProvenanceInput = metadataField("Provenance and review notes")
        content.addView(datasetProvenanceInput, matchWrap())
        datasetReviewCheck = CheckBox(this).apply {
            text = "I reviewed the file and confirm it contains no personal data, benchmark leakage, unsafe records or executable payloads."
            setTextColor(Color.LTGRAY)
        }
        content.addView(datasetReviewCheck, matchWrap())
        content.addView(button("VALIDATE WITH G25/G33 AND STAGE — DO NOT TRAIN") { reviewAndStageDataset() })
        content.addView(button("INTERPRET STAGED DATASET INTO COGNITIVE OBSERVATIONS") { consumeStagedDataset() })
        content.addView(button("START / RESUME TRAINING FROM STAGED DATASET") { startExternalTraining() })
        content.addView(button("TRAIN STAGED DATASET ON THIS PHONE") { startStagedDatasetTraining() })
        content.addView(section("TRAINING RULES"))
        content.addView(TextView(this).apply {
            text = "Gaifia executes its Python cognitive engines locally. Dataset discovery is not ingestion. Every source requires licence, provenance, schema, quality, privacy and leakage review. Only registered learning adapters can train. Unsupported domains remain incomplete. No pretrained weights, external LLM core, cloud trainer or generated-code execution."
            textSize = 12f; setTextColor(Color.LTGRAY); setPadding(0,8,0,20)
        })
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(-1,0,1f))
        setContentView(root)
    }

    private fun section(title: String) = TextView(this).apply {
        text = title; textSize = 14f; setTextColor(Color.rgb(115,167,255))
        setPadding(0,22,0,8); typeface = android.graphics.Typeface.DEFAULT_BOLD
    }
    private fun button(label: String, action: () -> Unit) = Button(this).apply {
        text = label; textSize = 12f; isAllCaps = false
        setTextColor(Color.WHITE); setBackgroundColor(Color.rgb(27,65,111))
        setOnClickListener { action() }
        layoutParams = LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = 8 }
    }
    private fun matchWrap() = LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = 6 }

    private fun showTrainingPlan() {
        val plan = java.io.File(filesDir,"phone_full_training.json").apply {
            if (!exists()) assets.open("phone_full_training.json").use { input ->
                outputStream().use { output -> input.copyTo(output) }
            }
        }.absolutePath
        Thread {
            val result = runCatching { PythonBridge.inspectPlan(this,plan) }
                .getOrElse { "Plan inspection failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }

    private fun startTraining() {
        val intent = Intent(this, TrainingService::class.java).setAction(TrainingService.ACTION_START)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        status.text = "Starting on-device training service…"
    }
    private fun metadataField(hintText: String) = EditText(this).apply {
        hint = hintText; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        setBackgroundColor(Color.rgb(17,38,65))
    }

    private fun reviewAndStageDataset() {
        val id=datasetIdInput.text.toString().trim()
        val filename=datasetFileInput.text.toString().trim().substringAfterLast("/")
        val local=java.io.File(filesDir,"gaifia-state/datasets/downloaded/" + id.substringAfter("/") + "_" + filename)
        val domain=datasetDomainInput.text.toString().trim()
        val creator=datasetCreatorInput.text.toString().trim()
        val licenseUrl=datasetLicenseUrlInput.text.toString().trim()
        val quality=datasetQualityInput.text.toString().toDoubleOrNull() ?: 0.0
        val provenance=datasetProvenanceInput.text.toString().trim()
        val reviewed=datasetReviewCheck.isChecked
        status.text="Applying metadata, licence, schema, quality, privacy and bounded-stream checks…"
        Thread {
            val result=runCatching {
                PythonBridge.reviewDataset(this,local.absolutePath,
                    java.io.File(filesDir,"gaifia-state").absolutePath,id,domain,creator,
                    licenseUrl,quality,provenance,reviewed)
            }.getOrElse { "Dataset staging rejected: ${it.message}" }
            runOnUiThread { status.text=result }
        }.start()
    }

    private fun startStagedDatasetTraining() {
        val id = datasetIdInput.text.toString().trim()
        val filename = datasetFileInput.text.toString().trim().substringAfterLast("/")
        if (id.isBlank() || filename.isBlank()) {
            status.text = "Enter the dataset ID and exact JSONL filename first."
            return
        }
        val localFilename = id.substringAfter("/") + "_" + filename
        val intent = Intent(this,TrainingService::class.java)
            .setAction(TrainingService.ACTION_START_EXTERNAL)
            .putExtra("dataset_id",id)
            .putExtra("local_filename",localFilename)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        status.text = "Starting registered-adapter training from staged data. All computation remains on this phone."
    }

    private fun startExternalTraining() {
        val id=datasetIdInput.text.toString().trim()
        val filename=datasetFileInput.text.toString().trim().substringAfterLast("/")
        val localFilename=id.substringAfter("/")+"_"+filename
        val intent=Intent(this,TrainingService::class.java)
            .setAction(TrainingService.ACTION_START_EXTERNAL)
            .putExtra("dataset_id",id)
            .putExtra("local_filename",localFilename)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        status.text="Starting local learning from the staged dataset. Only registered typed adapters will be used."
    }

    private fun consumeStagedDataset() {
        val id=datasetIdInput.text.toString().trim()
        val filename=datasetFileInput.text.toString().trim().substringAfterLast("/")
        val localFilename=id.substringAfter("/")+"_"+filename
        status.text="Streaming staged dataset through DACS and interpreting supported records…"
        Thread {
            val result=runCatching {
                PythonBridge.consumeStaged(this,java.io.File(filesDir,"gaifia-state").absolutePath,id,localFilename)
            }.getOrElse { "Dataset interpretation stopped: ${it.message}" }
            runOnUiThread { status.text=result }
        }.start()
    }

    private fun inspectDataset() {
        val id = datasetIdInput.text.toString().trim()
        val token = tokenStore.read()
        status.text = "Inspecting dataset metadata and immutable revision…"
        Thread {
            val result = runCatching { HuggingFaceClient.inspect(id,token) }
                .getOrElse { "Dataset inspection failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }
    private fun downloadDataset() {
        val id = datasetIdInput.text.toString().trim()
        val filename = datasetFileInput.text.toString().trim()
        val token = tokenStore.read()
        status.text = "Checking licence, revision, file listing and size before download…"
        Thread {
            val result = runCatching {
                HuggingFaceClient.downloadReviewedJsonl(id,filename,token,java.io.File(filesDir,"gaifia-state/datasets/downloaded"))
            }.getOrElse { "Dataset download blocked/failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }
    private fun searchDatasets() {
        val query = searchInput.text.toString()
        val token = tokenStore.read()
        status.text = "Searching Hugging Face metadata…"
        Thread {
            val result = runCatching { HuggingFaceClient.search(query, token) }
                .getOrElse { "Dataset discovery failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }
    private fun exportPackage() {
        val state = java.io.File(filesDir,"gaifia-state").absolutePath
        val plan = java.io.File(filesDir,"phone_full_training.json").apply {
            if (!exists()) assets.open("phone_full_training.json").use { input ->
                outputStream().use { output -> input.copyTo(output) }
            }
        }.absolutePath
        val out = java.io.File(cacheDir,"gaifia-cognitive-package.zip").absolutePath
        Thread {
            val runtimeSource = java.io.File(filesDir,"gaifia-runtime-source")
            val result = runCatching {
                copyRuntimeAssets(runtimeSource)
                PythonBridge.export(this,state,plan,out,runtimeSource.absolutePath)
            }
            runOnUiThread {
                if (result.isFailure) { status.text = "Export failed: ${result.exceptionOrNull()?.message}"; return@runOnUiThread }
                pendingExport = out
                val picker = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE); type = "application/zip"
                    putExtra(Intent.EXTRA_TITLE,"Gaifia-Cognitive-State.zip")
                }
                startActivityForResult(picker,7303)
            }
        }.start()
    }
    private fun copyRuntimeAssets(destination: java.io.File) {
        destination.mkdirs()
        assets.open("phone_training.py").use { input ->
            java.io.File(destination,"phone_training.py").outputStream().use { output -> input.copyTo(output) }
        }
        copyAssetDirectory("gaifia",java.io.File(destination,"gaifia"))
        copyAssetDirectory("tests",java.io.File(destination,"tests"))
    }

    private fun copyAssetDirectory(assetPath: String, destination: java.io.File) {
        destination.mkdirs()
        val children = assets.list(assetPath) ?: emptyArray()
        for (child in children) {
            val childAsset = "$assetPath/$child"
            val nested = assets.list(childAsset) ?: emptyArray()
            val target = java.io.File(destination,child)
            if (nested.isNotEmpty()) {
                copyAssetDirectory(childAsset,target)
            } else {
                target.parentFile?.mkdirs()
                assets.open(childAsset).use { input ->
                    target.outputStream().use { output -> input.copyTo(output) }
                }
            }
        }
    }

    private var pendingExport: String? = null
    @Deprecated("Document picker callback retained for API 24 compatibility")
    override fun onActivityResult(requestCode: Int,resultCode: Int,data: Intent?) {
        super.onActivityResult(requestCode,resultCode,data)
        if (requestCode==7303 && resultCode==RESULT_OK && data?.data!=null) {
            val source=pendingExport ?: return
            contentResolver.openOutputStream(data.data!!)?.use { output ->
                java.io.FileInputStream(source).use { input -> input.copyTo(output) }
            }
            status.text = "Portable cognitive-state package exported. Runtime source remains in the APK."
        }
    }
}
