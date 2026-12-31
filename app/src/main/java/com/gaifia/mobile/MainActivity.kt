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
    private lateinit var customDatasetNameInput: EditText
    private lateinit var customDatasetTextInput: EditText
    private lateinit var customDatasetDomainInput: EditText
    private lateinit var customDatasetCreatorInput: EditText
    private lateinit var customDatasetLicenseInput: EditText
    private lateinit var customDatasetLicenseUrlInput: EditText
    private lateinit var customDatasetQualityInput: EditText
    private lateinit var customDatasetProvenanceInput: EditText
    private lateinit var customDatasetReviewCheck: CheckBox
    private lateinit var customDatasetFormatGroup: RadioGroup
    private lateinit var customDatasetFileLabel: TextView
    private var selectedCustomDatasetFile: java.io.File? = null
    private lateinit var trainingScheduleEnabled: CheckBox
    private lateinit var trainingStartPicker: TimePicker
    private lateinit var trainingStopPicker: TimePicker
    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            status.text = intent?.getStringExtra("message") ?: status.text
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tokenStore = SecureTokenStore(this)
        buildUi()
        val savedStatus=getSharedPreferences("gaifia_training",MODE_PRIVATE).getString("last_status",null)
        if(savedStatus!=null) status.text=savedStatus
        PythonBridge.start(this)
        Thread {
            val result = runCatching { PythonBridge.inspect(this) }
                .getOrElse { "Runtime inspection failed: ${it.message}" }
            runOnUiThread { if(savedStatus==null) status.text=result }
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
            text = "DUSCA"; textSize = 30f; setTextColor(Color.WHITE)
            typeface = android.graphics.Typeface.DEFAULT_BOLD
        })
        content.addView(TextView(this).apply {
            text = "DEVELOPMENTAL UNIFIED SYMBOLIC COGNITIVE ARCHITECTURE"; textSize = 11f
            setTextColor(Color.rgb(115,167,255))
        })
        content.addView(TextView(this).apply {
            text = "Created by the LuminaLabs founder • One cognitive state • One learning system • Demand-activated workers\n350M nominal design target — intelligence is not parameter-count dependent"
            textSize = 13f; setTextColor(Color.LTGRAY); setPadding(0,12,0,18)
        })
        status = TextView(this).apply {
            text = "Preparing the local Python cognitive runtime…"; textSize = 13f
            setTextColor(Color.WHITE); setPadding(14,14,14,14)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(status, matchWrap())
        content.addView(button("VIEW COMPLETE TRAINING PHASES") { showTrainingPlan() })
        content.addView(button("START / RESUME FULL GAIFIA TRAINING") { startTraining() })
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
        content.addView(button("EXPORT GAIFIA COGNITIVE PACKAGE") { exportPackage() })
        content.addView(section("SETTINGS — COMPLETE TRAINING CYCLE"))
        trainingScheduleEnabled = CheckBox(this).apply {
            text = "Enable automatic daily training window"
            setTextColor(Color.WHITE)
            isChecked = getSharedPreferences("gaifia_training",MODE_PRIVATE).getBoolean("schedule_enabled",false)
        }
        content.addView(trainingScheduleEnabled,matchWrap())
        content.addView(TextView(this).apply { text="Start time (AM)";setTextColor(Color.LTGRAY) })
        trainingStartPicker = TimePicker(this).apply {
            setIs24HourView(false)
            val prefs=getSharedPreferences("gaifia_training",MODE_PRIVATE)
            hour=prefs.getInt("start_hour",8); minute=prefs.getInt("start_minute",0)
        }
        content.addView(trainingStartPicker,matchWrap())
        content.addView(TextView(this).apply { text="Stop time (PM)";setTextColor(Color.LTGRAY) })
        trainingStopPicker = TimePicker(this).apply {
            setIs24HourView(false)
            val prefs=getSharedPreferences("gaifia_training",MODE_PRIVATE)
            hour=prefs.getInt("stop_hour",20); minute=prefs.getInt("stop_minute",0)
        }
        content.addView(trainingStopPicker,matchWrap())
        content.addView(TextView(this).apply {
            text="Automatic cycle: 40 minutes training → 20 minutes rest, repeating inside your daily time window. Set start and stop to the same time for a full 24-hour window. Checkpoints are committed at every training boundary."
            textSize=12f;setTextColor(Color.LTGRAY);setPadding(0,8,0,8)
        })
        content.addView(button("SAVE TRAINING SCHEDULE") { saveTrainingSchedule() })
        content.addView(button("START NOW (WITHIN THE SAVED TIME WINDOW)") { startScheduledTrainingNow() })
        content.addView(button("STOP ALL TRAINING AND SCHEDULING") { stopAllTraining() })
        content.addView(button("SAVE RECOVERY CHECKPOINT NOW") { saveRecoveryCheckpointNow() })
        content.addView(button("VERIFY / RESTORE LAST CHECKPOINT") { recoverLastCheckpoint() })
        content.addView(button("VIEW TRAINING NOTIFICATION HISTORY") { showTrainingHistory() })

        content.addView(section("SETTINGS — ADD YOUR OWN DATASETS"))
        customDatasetNameInput = metadataField("Dataset name")
        content.addView(customDatasetNameInput,matchWrap())
        customDatasetDomainInput = metadataField("Domain: programming, mathematics, natural_sciences, languages, humanities, social_sciences, practical_skills, creative_skills")
        customDatasetDomainInput.setText("mathematics")
        content.addView(customDatasetDomainInput,matchWrap())
        customDatasetCreatorInput = metadataField("Creator / rights holder")
        customDatasetCreatorInput.setText("User supplied")
        content.addView(customDatasetCreatorInput,matchWrap())
        customDatasetLicenseInput = metadataField("Licence ID (e.g. CC0-1.0, CC-BY-4.0, MIT)")
        customDatasetLicenseInput.setText("CC0-1.0")
        content.addView(customDatasetLicenseInput,matchWrap())
        customDatasetLicenseUrlInput = metadataField("Licence URL (HTTPS)")
        customDatasetLicenseUrlInput.setText("https://creativecommons.org/publicdomain/zero/1.0/")
        content.addView(customDatasetLicenseUrlInput,matchWrap())
        customDatasetQualityInput = metadataField("Quality assessment (0.70–1.00)")
        customDatasetQualityInput.setText("0.80")
        content.addView(customDatasetQualityInput,matchWrap())
        customDatasetProvenanceInput = metadataField("Provenance, rights and safety review notes")
        content.addView(customDatasetProvenanceInput,matchWrap())
        customDatasetFormatGroup = RadioGroup(this).apply { orientation=RadioGroup.HORIZONTAL }
        val textChoice=RadioButton(this).apply { id=7401;text="Paste text";setTextColor(Color.WHITE);isChecked=true }
        val jsonChoice=RadioButton(this).apply { id=7402;text="Paste JSONL";setTextColor(Color.WHITE) }
        val fileChoice=RadioButton(this).apply { id=7403;text="Import file";setTextColor(Color.WHITE) }
        customDatasetFormatGroup.addView(textChoice);customDatasetFormatGroup.addView(jsonChoice);customDatasetFormatGroup.addView(fileChoice)
        content.addView(customDatasetFormatGroup,matchWrap())
        customDatasetTextInput=EditText(this).apply {
            hint="Paste your dataset here. One example per line; choose Paste JSONL for structured records."
            minLines=5;gravity=android.view.Gravity.TOP
            setTextColor(Color.WHITE);setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(customDatasetTextInput,matchWrap())
        customDatasetFileLabel=TextView(this).apply { text="No dataset file selected";setTextColor(Color.LTGRAY) }
        content.addView(customDatasetFileLabel,matchWrap())
        content.addView(button("CHOOSE DATASET FILE") { chooseCustomDatasetFile() })
        customDatasetReviewCheck=CheckBox(this).apply {
            text="I have rights to use this dataset and reviewed it for personal data, unsafe content, benchmark leakage and executable payloads."
            setTextColor(Color.LTGRAY)
        }
        content.addView(customDatasetReviewCheck,matchWrap())
        content.addView(button("ADD DATASET TO GAIFIA TRAINING LIBRARY") { addCustomDataset() })
        content.addView(button("VIEW LOCAL DATASET TRAINING QUEUE") { showLocalDatasetQueue() })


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
        content.addView(button("DISCOVER DATASETS ACROSS ALL DOMAINS") { searchAllDatasets() })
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
        content.addView(TextView(this).apply {
            text = "Hugging Face access is metadata-only: dataset cards, licences, revisions, tags and file manifests are cached locally. Dataset contents and model weights are never downloaded."
            textSize = 12f; setTextColor(Color.LTGRAY); setPadding(0,8,0,12)
        })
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
        content.addView(button("START / RESUME FULL TRAINING QUEUE") { startTraining() })
        content.addView(TextView(this).apply {
            text = "Registered dataset training schemas (JSONL): arithmetic = task_type, task_id, x, y, output; nary_integer_expression = task_type, task_id, inputs[], output; relational_chain / relational_branching = task_type, task_id, target_predicate plus disjoint training/validation facts and labels; language_construction = task_type, task_id, text, spans {subject:[start,end], relation:[start,end], object:[start,end]}, speech_act, polarity; procedure_trace = task_type, task_id, input, steps[{operation_id,inputs,observed_output}], expected_output, negative; representation_examples = task_type, task_id, entity_id, boolean label, features object. Representation examples require disjoint train/validation/final-test groups. Trace procedures use only the trusted built-in operation registry and require positive plus negative held-out replay. Language construction tasks need at least four examples and group-disjoint held-out transfer. Keep outer group_id meaningful. Plain pasted prose trains lexical frequency and co-occurrence with group-disjoint held-out coverage; it is not counted as semantic mastery. Unsupported rows are never silently counted as learning."
            textSize = 11f; setTextColor(Color.LTGRAY); setPadding(0,8,0,16)
        })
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
            val result = runCatching { HuggingFaceClient.inspect(id,token,java.io.File(filesDir,"hf-metadata-cache")) }
                .getOrElse { "Dataset inspection failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }
    private fun searchDatasets() {
        val query = searchInput.text.toString()
        val token = tokenStore.read()
        status.text = "Searching Hugging Face metadata…"
        Thread {
            val result = runCatching { HuggingFaceClient.search(query, token, java.io.File(filesDir,"hf-metadata-cache")) }
                .getOrElse { "Dataset discovery failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }
    private fun searchAllDatasets() {
        val token=tokenStore.read()
        status.text="Querying Hugging Face dataset metadata across all configured domains. No payloads are downloaded…"
        Thread {
            val result=runCatching {
                HuggingFaceClient.searchAllDomains(token,java.io.File(filesDir,"hf-metadata-cache"))
            }.getOrElse { "Cross-domain metadata discovery failed: "+it.message }
            runOnUiThread { status.text=result }
        }.start()
    }

    private fun saveRecoveryCheckpointNow() {
        status.text="Creating a hash-verified recovery archive…"
        Thread {
            val result=runCatching { PythonBridge.saveCheckpoint(this,java.io.File(filesDir,"gaifia-state").absolutePath) }
                .getOrElse { "Checkpoint save failed: ${it.message}" }
            runOnUiThread { status.text=result }
        }.start()
    }

    private fun recoverLastCheckpoint() {
        status.text="Verifying latest recovery archive and primary state…"
        Thread {
            val result=runCatching { PythonBridge.recoverCheckpoint(this,java.io.File(filesDir,"gaifia-state").absolutePath) }
                .getOrElse { "Checkpoint recovery failed: ${it.message}" }
            runOnUiThread { status.text=result }
        }.start()
    }

    private fun showTrainingHistory() {
        val history=java.io.File(filesDir,"gaifia-state/training-notifications.jsonl")
        status.text=if(history.isFile) history.readLines().takeLast(100).joinToString("\\n") else "No training notifications have been recorded yet."
    }

    private fun showLocalDatasetQueue() {
        status.text="Reading local dataset queue and provenance records…"
        Thread {
            val result=runCatching { PythonBridge.listStagedDatasets(this,java.io.File(filesDir,"gaifia-state").absolutePath) }
                .getOrElse { "Dataset queue unavailable: ${it.message}" }
            runOnUiThread { status.text=result }
        }.start()
    }
    private fun chooseCustomDatasetFile() {
        val intent=Intent(Intent.ACTION_OPEN_DOCUMENT).apply { addCategory(Intent.CATEGORY_OPENABLE); type="*/*"; putExtra(Intent.EXTRA_MIME_TYPES,arrayOf("text/plain","application/json","application/x-ndjson","text/csv","text/tab-separated-values")) }
        startActivityForResult(intent,7404)
    }

    private fun addCustomDataset() {
        val name=customDatasetNameInput.text.toString().trim()
        val domain=customDatasetDomainInput.text.toString().trim()
        val creator=customDatasetCreatorInput.text.toString().trim()
        val license=customDatasetLicenseInput.text.toString().trim()
        val licenseUrl=customDatasetLicenseUrlInput.text.toString().trim()
        val quality=customDatasetQualityInput.text.toString().toDoubleOrNull() ?: 0.0
        val provenance=customDatasetProvenanceInput.text.toString().trim()
        val reviewed=customDatasetReviewCheck.isChecked
        val choice=customDatasetFormatGroup.checkedRadioButtonId
        if(name.isBlank() || domain.isBlank() || creator.isBlank() || license.isBlank() || licenseUrl.isBlank() || provenance.isBlank() || !reviewed) { status.text="Complete dataset identity, rights, licence, provenance and safety review first."; return }
        val safe=name.lowercase().replace(Regex("[^a-z0-9]+"),"-").trim('-').take(48)
        if(safe.isBlank()){status.text="Dataset name must contain letters or numbers.";return}
        val sourceFormat=if(choice==7402) "jsonl" else "text"
        val sourceFile=if(choice==7403) selectedCustomDatasetFile else null
        if(choice==7403 && sourceFile==null){status.text="Choose a dataset file first.";return}
        if(sourceFile!=null && sourceFile.extension.lowercase() !in setOf("txt","text","jsonl","ndjson","csv","tsv")) {
            status.text="Choose a UTF-8 text, JSONL, NDJSON, CSV or TSV dataset file."
            return
        }
        if(sourceFile!=null && sourceFile.length()>50L*1024L*1024L){status.text="Dataset files are limited to 50 MiB.";return}
        if(choice!=7403 && customDatasetTextInput.text.isNullOrBlank()){status.text="Paste dataset content first.";return}
        if(choice!=7403 && customDatasetTextInput.text.toString().toByteArray(Charsets.UTF_8).size>50*1024*1024){status.text="Pasted datasets are limited to 50 MiB.";return}
        val importFile=java.io.File(filesDir,"user_dataset_imports/$safe.input")
        status.text="Adding dataset to the local training library. Nothing is uploaded."
        Thread {
            val result=runCatching {
                importFile.parentFile?.mkdirs()
                if(sourceFile!=null) sourceFile.inputStream().use { input -> importFile.outputStream().use { output -> input.copyTo(output) } }
                else importFile.writeText(customDatasetTextInput.text.toString(),Charsets.UTF_8)
                val format=if(sourceFile!=null && sourceFile.extension.lowercase() in setOf("jsonl","ndjson")) "jsonl" else sourceFormat
                val raw=PythonBridge.addUserDataset(this,importFile.absolutePath,java.io.File(filesDir,"gaifia-state").absolutePath,name,domain,creator,license,licenseUrl,quality,provenance,reviewed,format)
                org.json.JSONObject(raw)
            }
            runOnUiThread {
                if(result.isFailure){status.text="Dataset add failed: ${result.exceptionOrNull()?.message}";return@runOnUiThread}
                val report=result.getOrThrow(); status.text=report.toString(2)
                if(report.optString("status")=="eligible_staged_not_learned"){
                    customDatasetTextInput.text.clear(); selectedCustomDatasetFile=null
                    customDatasetFileLabel.text="No dataset file selected"
                }
            }
        }.start()
    }

    private fun saveTrainingSchedule() {
        val prefs=getSharedPreferences("gaifia_training",MODE_PRIVATE)
        prefs.edit().putBoolean("schedule_enabled",trainingScheduleEnabled.isChecked)
            .putInt("start_hour",trainingStartPicker.hour).putInt("start_minute",trainingStartPicker.minute)
            .putInt("stop_hour",trainingStopPicker.hour).putInt("stop_minute",trainingStopPicker.minute).apply()
        TrainingScheduler.configure(this)
        status.text=if(trainingScheduleEnabled.isChecked) "Training schedule saved: 40 minutes training, 20 minutes rest, repeating inside your daily window." else "Automatic schedule disabled. Manual training remains available."
    }
    private fun startScheduledTrainingNow() { trainingScheduleEnabled.isChecked=true; saveTrainingSchedule(); TrainingScheduler.startNow(this) }
    private fun stopAllTraining() { trainingScheduleEnabled.isChecked=false; getSharedPreferences("gaifia_training",MODE_PRIVATE).edit().putBoolean("schedule_enabled",false).apply(); TrainingScheduler.cancel(this); startService(Intent(this,TrainingService::class.java).setAction(TrainingService.ACTION_STOP)); status.text="Training stop requested. Checkpoint recovery is retained; automatic scheduling is disabled." }

    private fun exportPackage() {
        val state = java.io.File(filesDir,"gaifia-state").absolutePath
        val plan = java.io.File(filesDir,"phone_full_training.json").apply {
            if (!exists()) assets.open("phone_full_training.json").use { input ->
                outputStream().use { output -> input.copyTo(output) }
            }
        }.absolutePath
        val out = java.io.File(cacheDir,"DUSCA-350M-PENDING-TRIAL.gaifia").absolutePath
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
                    addCategory(Intent.CATEGORY_OPENABLE); type = "application/vnd.gaifia.cognitive-package+zip"
                    putExtra(Intent.EXTRA_TITLE,"DUSCA-350M-PENDING-TRIAL.gaifia")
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
            status.text = "Gaifia cognitive package exported. It contains the validated learned cognitive state and exact runtime source."
        }
        if (requestCode==7404 && resultCode==RESULT_OK && data?.data!=null) {
            val uri=data.data!!
            val displayName=runCatching {
                contentResolver.query(uri,arrayOf(android.provider.OpenableColumns.DISPLAY_NAME),null,null,null)?.use { cursor ->
                    if(cursor.moveToFirst()) cursor.getString(0) else "dataset.txt"
                } ?: "dataset.txt"
            }.getOrDefault("dataset.txt")
            val extension=displayName.substringAfterLast(".", "txt").take(10).ifBlank { "txt" }
            val target=java.io.File(filesDir,"user_dataset_imports/selected-"+System.currentTimeMillis()+"."+extension)
            runCatching {
                target.parentFile?.mkdirs()
                contentResolver.openInputStream(uri)?.use { input -> target.outputStream().use { output -> input.copyTo(output) } } ?: error("Cannot open selected dataset file")
                selectedCustomDatasetFile=target
                customDatasetFileLabel.text="Selected: ${target.name} (${target.length()} bytes)"
                customDatasetFormatGroup.check(7403)
            }.onFailure { status.text="File import failed: ${it.message}" }
        }
    }
}
