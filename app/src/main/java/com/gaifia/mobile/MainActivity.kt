package com.gaifia.mobile

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.app.AlarmManager
import android.app.PendingIntent
import android.net.Uri
import java.util.Calendar
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.*
import android.widget.FrameLayout

class MainActivity : Activity() {
    private lateinit var status: TextView
    private var trainingRunStatus: TextView? = null
    @Volatile private var pendingCognitiveTaskId: String? = null
    @Volatile private var pendingCognitiveUtterance: String? = null
    private lateinit var tokenStore: SecureTokenStore
    private lateinit var tokenInput: EditText
    private lateinit var githubTokenInput: EditText
    private lateinit var searchInput: EditText
    private lateinit var datasetIdInput: EditText
    private lateinit var datasetFileInput: EditText
    private lateinit var datasetRevisionInput: EditText
    private lateinit var datasetConfigInput: EditText
    private lateinit var datasetSplitInput: EditText
    private lateinit var datasetDomainInput: EditText
    private lateinit var datasetSourceFormatInput: Spinner
    private lateinit var datasetCreatorInput: EditText
    private lateinit var datasetLicenseIdInput: EditText
    private lateinit var datasetLicenseUrlInput: EditText
    private lateinit var datasetQualityInput: EditText
    private lateinit var datasetProvenanceInput: EditText
    private lateinit var datasetReviewCheck: CheckBox
    private lateinit var resourceUrlInput: EditText
    private lateinit var resourceTitleInput: EditText
    private lateinit var resourceNotesInput: EditText
    private lateinit var resourceKindInput: Spinner
    private lateinit var codeVaultQueryInput: EditText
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
            val message = intent?.getStringExtra("message") ?: return
            status.text = message
            trainingRunStatus?.text = "${intent.getStringExtra("state")?.uppercase() ?: "TRAINING"} — $message"
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tokenStore = SecureTokenStore(this)
        restoredPage = savedInstanceState?.getInt("gaifia_current_page", 0)?.coerceIn(0, pageNames.lastIndex) ?: 0
        buildUi()
        PythonBridge.start(this)
        val identitySeed = java.io.File(filesDir, "identity_bootstrap.json")
        if (!identitySeed.isFile) {
            assets.open("identity_bootstrap.json").use { input ->
                identitySeed.outputStream().use { output -> input.copyTo(output) }
            }
        }
        val identityStatus = runCatching {
            PythonBridge.initializeIdentity(
                this,
                java.io.File(filesDir, "gaifia-state").absolutePath,
                identitySeed.absolutePath,
            )
        }.getOrElse { "Identity self-model initialization failed: ${it.message}" }
        status.text = identityStatus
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
        runCatching {
            startService(Intent(this, TrainingService::class.java).setAction(TrainingService.ACTION_STATUS_REQUEST))
        }
    }
    override fun onStop() {
        saveFormState()
        super.onStop()
        runCatching { unregisterReceiver(receiver) }
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level >= android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW) {
            saveFormState()
            pageCache.retainOnly(currentPage)
        }
    }

    private lateinit var pageHost: FrameLayout
    private val pageCache = LazyPageStore<View> { page -> createPage(page) }
    private var restoredPage = 0
    private var currentPage = 0
    private val pageNames = listOf("Overview", "Cognitive", "Training", "Datasets", "Memory", "Resources", "Evaluation", "Settings")

    private fun buildUi() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(18, 18, 18, 12)
            setBackgroundColor(Color.rgb(7, 20, 38))
        }
        root.addView(TextView(this).apply {
            text = "GAIFIA"
            textSize = 28f
            typeface = android.graphics.Typeface.DEFAULT_BOLD
            setTextColor(Color.WHITE)
        }, matchWrap())
        root.addView(TextView(this).apply {
            text = "ONE COGNITIVE STATE • ONE LEARNING SYSTEM"
            textSize = 10f
            setTextColor(Color.rgb(115,167,255))
        }, matchWrap())
        status = TextView(this).apply {
            text = "Preparing the local cognitive runtime…"
            textSize = 12f
            setTextColor(Color.WHITE)
            setPadding(12, 10, 12, 10)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        root.addView(status, matchWrap())

        val navigation = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, 8, 0, 8)
        }
        pageNames.forEachIndexed { index, label ->
            navigation.addView(Button(this).apply {
                text = label
                textSize = 11f
                isAllCaps = false
                minWidth = 0
                setTextColor(Color.WHITE)
                setBackgroundColor(Color.rgb(27,65,111))
                setOnClickListener { showPage(index) }
            }, LinearLayout.LayoutParams(dp(112), ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                marginEnd = dp(5)
            })
        }
        root.addView(HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            addView(navigation)
        }, matchWrap())
        pageHost = FrameLayout(this)
        root.addView(pageHost, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(root)
        showPage(restoredPage)
    }

    private fun showPage(page: Int) {
        if (page !in pageNames.indices) return
        currentPage = page
        val view = pageCache.get(page)
        (view.parent as? ViewGroup)?.removeView(view)
        pageHost.removeAllViews()
        pageHost.addView(view, FrameLayout.LayoutParams(-1, -1))
    }

    private fun createPage(page: Int): View {
        val view = when (page) {
            0 -> overviewPage()
            1 -> cognitivePage()
            2 -> trainingPage()
            3 -> datasetAcquisitionPage()
            4 -> memoryPage()
            5 -> resourcePage()
            6 -> evaluationPage()
            else -> settingsPage()
        }
        restoreFormState()
        return view
    }

    private fun overviewPage(): View = pageScroll {
        addView(section("DEVELOPMENT STATUS"))
        addView(TextView(this@MainActivity).apply {
            text = "Gaifia is a CPU-first developmental cognitive system. The app creates each section only when first opened and retains its view while navigating during this activity."
            setTextColor(Color.LTGRAY); textSize = 13f; setPadding(0, 8, 0, 14)
        })
        addView(button("OPEN COGNITIVE SYSTEM") { showPage(1) })
        addView(button("OPEN TRAINING") { showPage(2) })
        addView(button("OPEN DATASETS & ACQUISITION") { showPage(3) })
        addView(button("OPEN MEMORY & KNOWLEDGE") { showPage(4) })
        addView(button("OPEN RESOURCE RESIDENCY") { showPage(5) })
        addView(button("OPEN EVALUATION") { showPage(6) })
        addView(button("OPEN SETTINGS") { showPage(7) })
        addView(button("INSPECT RUNTIME") {
            runStatus("Inspecting the local cognitive runtime…") { PythonBridge.inspect(this@MainActivity) }
        })
    }

    private fun cognitivePage(): View = pageScroll {
        addView(section("COGNITIVE RUNTIME & RESOURCE RESIDENCY"))
        addView(TextView(this@MainActivity).apply {
            text = "One shared cognitive state; demand-activated subsystems; sequential proposal-only specialist workers. Resource eviction must never erase durable learned state."
            setTextColor(Color.LTGRAY); textSize = 13f; setPadding(0, 8, 0, 14)
        })
        val cognitiveUtterance = EditText(this@MainActivity).apply {
            hint = "Ask Gaifia using a supported construction, e.g. Explain photosynthesis"
            setTextColor(Color.WHITE)
            setHintTextColor(Color.GRAY)
            minLines = 2
        }
        val persistCognitiveEvidence = CheckBox(this@MainActivity).apply {
            text = "Save knowledge_resource evidence to shared memory (causal models stay task-scoped)"
            setTextColor(Color.LTGRAY)
            isChecked = false
        }
        val cognitiveBindings = EditText(this@MainActivity).apply {
            hint = "Knowledge: {\"knowledge_resource\":{\"topic\":\"photosynthesis\",\"definition\":\"...\"}}. Why: {\"causal_model\":{\"edges\":[{\"cause\":\"rain\",\"effect\":\"runoff\",\"mechanism\":\"rain creates runoff\",\"evidence_id\":\"ev-1\"}]}}. What-if: {\"causal_model\":{\"variables\":[{\"name\":\"rain\",\"value\":true},{\"name\":\"runoff\",\"value\":true}],\"equations\":[{\"effect\":\"runoff\",\"parents\":[\"rain\"],\"operator\":\"all\",\"evidence_id\":\"eq-1\"}]}}"
            setTextColor(Color.WHITE)
            setHintTextColor(Color.GRAY)
            minLines = 3
        }
        addView(cognitiveUtterance)
        addView(cognitiveBindings)
        addView(persistCognitiveEvidence)
        addView(button("RUN THROUGH UNIFIED COGNITIVE CONTROLLER") {
            val utterance = cognitiveUtterance.text.toString().trim()
            if (utterance.isEmpty()) {
                status.text = "Enter a cognitive task first."
            } else {
                runStatus("Interpreting and executing through the shared cognitive runtime…") {
                    val continuationId = if (pendingCognitiveUtterance == utterance)
                        pendingCognitiveTaskId else null
                    val response = PythonBridge.runCognitiveText(
                        this@MainActivity,
                        java.io.File(filesDir,"gaifia-state").absolutePath,
                        utterance,
                        cognitiveBindings.text.toString(),
                        continuationId,
                        persistCognitiveEvidence.isChecked,
                    )
                    runCatching { org.json.JSONObject(response) }.onSuccess { payload ->
                        val returnedTaskId = payload.optString("continuation_id").takeIf { it.isNotBlank() }
                        if (payload.optString("status") == "needs_information" && returnedTaskId != null) {
                            pendingCognitiveTaskId = returnedTaskId
                            pendingCognitiveUtterance = utterance
                        } else if (pendingCognitiveUtterance == utterance) {
                            pendingCognitiveTaskId = null
                            pendingCognitiveUtterance = null
                        }
                    }
                    response
                }
            }
        })
        addView(section("TEACH A LANGUAGE CONSTRUCTION"))
        addView(TextView(this@MainActivity).apply {
            text = "Teach a source-language relation or action using your own labelled example. Gaifia tests the construction before storing it in shared memory; it does not translate or invent labels."
            setTextColor(Color.LTGRAY); textSize = 12f; setPadding(0, 6, 0, 10)
        })
        val languageCode = EditText(this@MainActivity).apply {
            hint = "Language code (e.g. ig, es, zh)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        val languageReviewer = EditText(this@MainActivity).apply {
            hint = "Human reviewer / teacher ID"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        val languageSentence = EditText(this@MainActivity).apply {
            hint = "Example sentence (e.g. Ụlọ nwere ụzọ)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        val languageSubject = EditText(this@MainActivity).apply {
            hint = "Subject phrase (e.g. Ụlọ)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        val languageRelation = EditText(this@MainActivity).apply {
            hint = "Canonical relation (e.g. has)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        val languageObject = EditText(this@MainActivity).apply {
            hint = "Object phrase (e.g. ụzọ)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        val languageAction = EditText(this@MainActivity).apply {
            hint = "Optional action word (e.g. kọwaa)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        val languageActionFamily = EditText(this@MainActivity).apply {
            hint = "Action family: explain / compute / investigate / create / transform / retrieve / learn / act"
            setText("explain")
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        }
        listOf(languageCode, languageReviewer, languageSentence, languageSubject,
            languageRelation, languageObject, languageAction, languageActionFamily).forEach { addView(it) }
        addView(button("TEACH LABELLED LANGUAGE CONSTRUCTION") {
            runStatus("Validating and learning the human-labelled construction…") {
                PythonBridge.teachLanguageConstruction(
                    this@MainActivity,
                    java.io.File(filesDir, "gaifia-state").absolutePath,
                    languageCode.text.toString().trim(),
                    languageReviewer.text.toString().trim(),
                    languageSentence.text.toString().trim(),
                    languageSubject.text.toString().trim(),
                    languageRelation.text.toString().trim(),
                    languageObject.text.toString().trim(),
                    languageAction.text.toString().trim(),
                    languageActionFamily.text.toString().trim(),
                )
            }
        })
        addView(button("INSPECT COGNITIVE RUNTIME") {
            runStatus("Inspecting runtime…") { PythonBridge.inspect(this@MainActivity) }
        })
        addView(button("OPEN MEMORY & KNOWLEDGE") { showPage(4) })
        addView(button("OPEN RESOURCE RESIDENCY") { showPage(5) })
    }

    private fun trainingPage(): View = pageScroll {
        addView(section("LOCAL DEVELOPMENTAL TRAINING"))
        addView(TextView(this@MainActivity).apply {
            text = "Training executes on this phone. Runs advance only at durable episode boundaries; Android may defer work under battery, memory and thermal safeguards. Resume reopens the same checkpointed session."
            setTextColor(Color.LTGRAY); textSize = 13f; setPadding(0, 8, 0, 14)
        })
        addView(TextView(this@MainActivity).apply {
            text = "Important: the built-in local curriculum is a bounded synthetic smoke-test pilot. It verifies the on-device learning/session machinery; it is not the full provider-backed D0-D5 developmental training campaign."
            setTextColor(Color.rgb(255, 205, 120)); textSize = 12f; setPadding(0, 4, 0, 14)
        })
        addView(section("PERSISTED RUN STATUS"))
        trainingRunStatus = TextView(this@MainActivity).apply {
            val prefs = getSharedPreferences("gaifia_training_runtime", MODE_PRIVATE)
            text = "${prefs.getString("state", "idle")?.uppercase()} — ${prefs.getString("message", "No training run recorded.")}"
            setTextColor(Color.WHITE); textSize = 12f; setPadding(12, 10, 12, 10)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        addView(trainingRunStatus)
        addView(button("REFRESH TRAINING STATUS") {
            startService(Intent(this@MainActivity, TrainingService::class.java).setAction(TrainingService.ACTION_STATUS_REQUEST))
            status.text = "Requesting persisted training status…"
        })
        addView(button("VIEW COMPLETE TRAINING PHASES") { showTrainingPlan() })
        addView(button("START / RESUME BOUNDED SYNTHETIC PILOT") { startTraining() })
        addView(button("PAUSE AFTER CURRENT CHECKPOINT") { requestTrainingBoundaryStop(false) })
        addView(button("STOP AFTER CURRENT CHECKPOINT") { requestTrainingBoundaryStop(true) })
        addView(button("OPEN TRAINING SETTINGS") { showPage(7) })
        addView(button("OPEN DATASET ACQUISITION") { showPage(3) })
    }

    private fun memoryPage(): View = pageScroll {
        addView(section("MEMORY & KNOWLEDGE"))
        addView(TextView(this@MainActivity).apply {
            text = "Gaifia maintains one provenance-aware cognitive state. Consolidation reorganises durable evidence; it must not turn unverified observations into learned competence."
            setTextColor(Color.LTGRAY); textSize = 13f; setPadding(0, 8, 0, 14)
        })
        addView(button("INSPECT SHARED MEMORY INVENTORY") {
            runStatus("Reading provenance-aware cognitive records…") {
                PythonBridge.memoryInventory(this@MainActivity, java.io.File(filesDir,"gaifia-state").absolutePath)
            }
        })
        addView(button("INSPECT SEVEN LOGICAL MEMORY VIEWS") {
            runStatus("Inspecting working, episodic, semantic, procedural, meta-procedural, lexical and evidence-history views…") {
                PythonBridge.memoryViews(this@MainActivity, java.io.File(filesDir,"gaifia-state").absolutePath)
            }
        })
        addView(button("SAVE TO GAIFIA'S NATIVE MEMORY") { rememberMemoryDialog() })
        addView(button("RECALL FROM NATIVE MEMORY") { recallMemoryDialog() })
        addView(button("CORRECT / RELEARN A MEMORY") { relearnMemoryDialog() })
        addView(button("SELECTIVELY FORGET / RETRACT A RECORD") { forgetRecordDialog() })
        addView(button("RUN MEMORY CONSOLIDATION") {
            runStatus("Consolidating durable cognitive state…") {
                PythonBridge.consolidate(this@MainActivity, java.io.File(filesDir,"gaifia-state").absolutePath)
            }
        })
        addView(button("EXPORT TRAINED GAIFIA MODEL (.GAF)") { exportPackage() })
    }


    private fun rememberMemoryDialog() {
        val input = EditText(this).apply {
            hint = "What should Gaifia remember?"
            minLines = 3
            gravity = android.view.Gravity.TOP
        }
        AlertDialog.Builder(this)
            .setTitle("Save to Gaifia's own memory")
            .setMessage("Stored locally in Gaifia's cognitive state. No external database or RAG is required.")
            .setView(input)
            .setNegativeButton("Cancel", null)
            .setPositiveButton("SAVE MEMORY") { _, _ ->
                val value = input.text.toString().trim()
                if (value.isEmpty()) status.text = "Enter something to remember."
                else runStatus("Saving directly to Gaifia's native memory…") {
                    PythonBridge.rememberMemory(this@MainActivity,
                        java.io.File(filesDir,"gaifia-state").absolutePath, value)
                }
            }.show()
    }

    private fun recallMemoryDialog() {
        val input = EditText(this).apply { hint = "Search what Gaifia should recall" }
        AlertDialog.Builder(this)
            .setTitle("Recall from native memory")
            .setView(input)
            .setNegativeButton("Cancel", null)
            .setPositiveButton("RECALL") { _, _ ->
                val query = input.text.toString().trim()
                if (query.isEmpty()) status.text = "Enter a recall query."
                else runStatus("Searching Gaifia's own local memory…") {
                    PythonBridge.recallMemory(this@MainActivity,
                        java.io.File(filesDir,"gaifia-state").absolutePath, query)
                }
            }.show()
    }

    private fun relearnMemoryDialog() {
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 8, 24, 8)
        }
        val recordId = EditText(this).apply { hint = "Exact memory record ID" }
        val corrected = EditText(this).apply {
            hint = "Corrected knowledge or experience"
            minLines = 3
            gravity = android.view.Gravity.TOP
        }
        container.addView(recordId)
        container.addView(corrected)
        AlertDialog.Builder(this)
            .setTitle("Unlearn and relearn")
            .setMessage("The old version is retained in the audit history; dependent memories are invalidated.")
            .setView(container)
            .setNegativeButton("Cancel", null)
            .setPositiveButton("RELEARN") { _, _ ->
                val id = recordId.text.toString().trim()
                val value = corrected.text.toString().trim()
                if (id.isEmpty() || value.isEmpty()) status.text = "Both the record ID and correction are required."
                else runStatus("Revising native memory and preserving its history…") {
                    PythonBridge.relearnMemory(this@MainActivity,
                        java.io.File(filesDir,"gaifia-state").absolutePath, id, value)
                }
            }.show()
    }

    private fun forgetRecordDialog() {
        val input = EditText(this).apply { hint = "Exact cognitive record ID" }
        AlertDialog.Builder(this)
            .setTitle("Selective memory retraction")
            .setMessage("The record stays in the audit trail. Active dependent records will be marked disputed.")
            .setView(input)
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Continue") { _, _ ->
                val recordId = input.text.toString().trim()
                if (recordId.isEmpty()) {
                    status.text = "A record ID is required."
                } else {
                    AlertDialog.Builder(this)
                        .setTitle("Confirm retraction")
                        .setMessage("Retract '$recordId' and invalidate its active dependents?")
                        .setNegativeButton("Cancel", null)
                        .setPositiveButton("RETRACT") { _, _ ->
                            runStatus("Retracting the selected record and disputing dependent memories…") {
                                PythonBridge.forgetRecord(
                                    this@MainActivity,
                                    java.io.File(filesDir,"gaifia-state").absolutePath,
                                    recordId,
                                )
                            }
                        }
                        .show()
                }
            }
            .show()
    }

    private fun resourcePage(): View = pageScroll {
        addView(section("DEMAND-ACTIVATED RESOURCE RESIDENCY"))
        addView(TextView(this@MainActivity).apply {
            text = "Metadata-first discovery, bounded activation, cold/warm/hot residency and task-scoped release. Eviction releases working residency, never durable knowledge."
            setTextColor(Color.LTGRAY); textSize = 13f; setPadding(0, 8, 0, 14)
        })
        addView(button("INSPECT DACS RESOURCE CATALOGUE") {
            runStatus("Reading DACS metadata without loading resource payloads…") {
                PythonBridge.dacsCatalogue(this@MainActivity, java.io.File(filesDir,"gaifia-state").absolutePath)
            }
        })
        addView(button("CHECK DACS RESOURCE RESIDENCY") {
            runStatus("Inspecting DACS residency…") {
                PythonBridge.dacsStatus(this@MainActivity, java.io.File(filesDir,"gaifia-state").absolutePath)
            }
        })
        addView(button("OPEN DATASET ACQUISITION") { showPage(3) })
    }

    private fun settingsPage(): View = pageScroll {
        addView(section("TRAINING WINDOW & APP SETTINGS"))
        addView(TextView(this@MainActivity).apply {
            text = "Choose a daily training window. Android scheduling is best-effort; the service checkpoints progress and observes system resource safeguards."
            setTextColor(Color.LTGRAY); textSize = 12f; setPadding(0, 8, 0, 10)
        })
        trainingScheduleEnabled = CheckBox(this@MainActivity).apply {
            text = "Enable automatic daily training window"
            setTextColor(Color.WHITE)
            isChecked = getSharedPreferences("gaifia_training",MODE_PRIVATE).getBoolean("schedule_enabled",false)
        }
        addView(trainingScheduleEnabled, matchWrap())
        addView(TextView(this@MainActivity).apply { text="Start time";setTextColor(Color.LTGRAY) })
        trainingStartPicker = TimePicker(this@MainActivity).apply {
            setIs24HourView(true)
            val prefs=getSharedPreferences("gaifia_training",MODE_PRIVATE)
            hour=prefs.getInt("start_hour",8); minute=prefs.getInt("start_minute",0)
        }
        addView(trainingStartPicker, matchWrap())
        addView(TextView(this@MainActivity).apply { text="Stop time";setTextColor(Color.LTGRAY) })
        trainingStopPicker = TimePicker(this@MainActivity).apply {
            setIs24HourView(true)
            val prefs=getSharedPreferences("gaifia_training",MODE_PRIVATE)
            hour=prefs.getInt("stop_hour",20); minute=prefs.getInt("stop_minute",0)
        }
        addView(trainingStopPicker, matchWrap())
        addView(button("SAVE TRAINING SCHEDULE") { saveTrainingSchedule() })
        addView(button("START SCHEDULED TRAINING NOW") { startScheduledTrainingNow() })
        addView(button("STOP ALL TRAINING AND SCHEDULING") { stopAllTraining() })
        addView(button("LOAD TRAINED GAIFIA MODEL (.GAF)") { chooseCognitivePackage() })
        addView(button("OPEN TRAINING") { showPage(2) })
    }

    private fun evaluationPage(): View = pageScroll {
        addView(section("EVALUATION & DEVELOPMENTAL GATES"))
        addView(TextView(this@MainActivity).apply {
            text = "A passing regression is evidence for tested behaviour, not proof of general intelligence or completion of every developmental gate."
            setTextColor(Color.LTGRAY); textSize = 13f; setPadding(0, 8, 0, 14)
        })
        addView(button("VIEW COMPLETE TRAINING PHASES") { showTrainingPlan() })
        addView(button("QUALIFY G0–G6 DEVELOPMENTAL GATES") {
            status.text = "Running stage-specific acceptance suites. Incomplete gates remain blocked."
            Thread {
                val runtimeSource = java.io.File(filesDir,"gaifia-runtime-source")
                val result = runCatching {
                    copyRuntimeAssets(runtimeSource)
                    PythonBridge.qualifyGates(this@MainActivity, java.io.File(filesDir,"gaifia-state").absolutePath, runtimeSource.absolutePath)
                }.getOrElse { "Gate qualification failed: ${it.message}" }
                runOnUiThread { status.text = result }
            }.start()
        })
        addView(button("RUN FULL COGNITIVE ENGINE REGRESSION") {
            status.text = "Running bundled cognitive engine tests…"
            Thread {
                val runtimeSource = java.io.File(filesDir,"gaifia-runtime-source")
                val result = runCatching {
                    copyRuntimeAssets(runtimeSource)
                    PythonBridge.runRegression(this@MainActivity, java.io.File(filesDir,"gaifia-state").absolutePath, runtimeSource.absolutePath)
                }.getOrElse { "Regression failed to start: ${it.message}" }
                runOnUiThread { status.text = result }
            }.start()
        })
    }

    private fun pageScroll(build: LinearLayout.() -> Unit): View {
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(4, 4, 4, 16)
            build()
        }
        return ScrollView(this).apply { addView(content) }
    }

    private fun runStatus(loading: String, operation: () -> String) {
        status.text = loading
        Thread {
            val result = runCatching(operation).getOrElse { "Operation failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putInt("gaifia_current_page", currentPage)
        super.onSaveInstanceState(outState)
    }


    @Deprecated("Use dispatcher-based back handling")
    override fun onBackPressed() {
        if (currentPage != 0) showPage(0) else super.onBackPressed()
    }

    private fun datasetAcquisitionPage(): View {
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
            text = "One cognitive state • One learning system • Demand-activated workers\n350M provisional CCU capacity target — not neural weights; intelligence is not parameter-count dependent"
            textSize = 13f; setTextColor(Color.LTGRAY); setPadding(0,12,0,18)
        })
        content.addView(button("VIEW COMPLETE TRAINING PHASES") { showTrainingPlan() })
        content.addView(button("START / RESUME BOUNDED SYNTHETIC PILOT") { startTraining() })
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
        content.addView(button("EXPORT TRAINED GAIFIA MODEL (.GAF)") { exportPackage() })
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
        val textChoice=RadioButton(this).apply { id=7401;text="Text";setTextColor(Color.WHITE);isChecked=true }
        val jsonlChoice=RadioButton(this).apply { id=7402;text="JSONL";setTextColor(Color.WHITE) }
        val fileChoice=RadioButton(this).apply { id=7403;text="File";setTextColor(Color.WHITE) }
        val jsonChoice=RadioButton(this).apply { id=7404;text="JSON";setTextColor(Color.WHITE) }
        val csvChoice=RadioButton(this).apply { id=7405;text="CSV";setTextColor(Color.WHITE) }
        val tsvChoice=RadioButton(this).apply { id=7406;text="TSV";setTextColor(Color.WHITE) }
        val markdownChoice=RadioButton(this).apply { id=7407;text="Markdown";setTextColor(Color.WHITE) }
        listOf(textChoice,jsonlChoice,fileChoice,jsonChoice,csvChoice,tsvChoice,markdownChoice)
            .forEach { customDatasetFormatGroup.addView(it) }
        content.addView(customDatasetFormatGroup,matchWrap())
        customDatasetTextInput=EditText(this).apply {
            hint="Paste any dataset: text, Markdown, JSON, JSONL, CSV or TSV. Structured and multimodal records retain fields and asset references."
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

        content.addView(section("CODEVAULT — PUBLIC SOURCE DATA IMPORT"))
        content.addView(TextView(this).apply {
            text = "Read indexed public source files from CodeVault's Neon database or Cloudflare D1 mirror. Imported files enter a review-only inbox because the public API does not supply verified upstream licences and commit revisions."
            textSize = 12f; setTextColor(Color.LTGRAY); setPadding(0,4,0,8)
        })
        codeVaultQueryInput = metadataField("Optional CodeVault filter: repository, path or filename")
        content.addView(codeVaultQueryInput,matchWrap())
        content.addView(button("IMPORT NEXT 10 FILES FROM CODEVAULT NEON") { importCodeVaultPage("neon") })
        content.addView(button("IMPORT NEXT 10 FILES FROM CODEVAULT D1 MIRROR") { importCodeVaultPage("d1") })

        content.addView(section("EXTERNAL KNOWLEDGE & DATASET LINK INBOX"))
        content.addView(TextView(this).apply {
            text = "Paste useful website, dataset, paper, documentation or code-repository links. Links are queued for review first; Gaifia will not fetch or learn from them automatically."
            textSize = 12f; setTextColor(Color.LTGRAY); setPadding(0,4,0,8)
        })
        resourceUrlInput = metadataField("Paste HTTPS website or dataset URL")
        content.addView(resourceUrlInput,matchWrap())
        resourceTitleInput = metadataField("Title (optional)")
        content.addView(resourceTitleInput,matchWrap())
        resourceKindInput = Spinner(this).apply {
            adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item,
                listOf("unknown","website","dataset","documentation","paper","repository"))
        }
        content.addView(resourceKindInput,matchWrap())
        resourceNotesInput = metadataField("Why this source may help Gaifia (optional)")
        content.addView(resourceNotesInput,matchWrap())
        content.addView(button("SUBMIT LINK FOR REVIEW") { submitExternalResourceLink() })
        content.addView(button("VIEW SUBMITTED RESOURCE LINKS") { listExternalResourceLinks() })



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
            runCatching { tokenStore.save(tokenInput.text.toString()) }
                .onSuccess {
                    tokenInput.text.clear()
                    status.text = "Hugging Face token encrypted with its dedicated Android Keystore key."
                }
                .onFailure { status.text = "Hugging Face token save failed: ${it.message}" }
        })
        githubTokenInput = EditText(this).apply {
            hint = "Optional GitHub token (encrypted separately on device)"
            inputType = 129
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(githubTokenInput, matchWrap())
        content.addView(button("SAVE GITHUB TOKEN SECURELY") {
            runCatching { tokenStore.saveGitHub(githubTokenInput.text.toString()) }
                .onSuccess {
                    githubTokenInput.text.clear()
                    status.text = "GitHub token encrypted with a separate Android Keystore key."
                }
                .onFailure { status.text = "GitHub token save failed: ${it.message}" }
        })
        content.addView(button("CLEAR HUGGING FACE TOKEN") {
            runCatching { tokenStore.clear() }
                .onSuccess { status.text = "Hugging Face token cleared from the device vault." }
                .onFailure { status.text = "Hugging Face token clear failed: ${it.message}" }
        })
        content.addView(button("CLEAR GITHUB TOKEN") {
            runCatching { tokenStore.clearGitHub() }
                .onSuccess { status.text = "GitHub token cleared from the device vault." }
                .onFailure { status.text = "GitHub token clear failed: ${it.message}" }
        })
        content.addView(TextView(this).apply {
            text = "Vault status — Hugging Face: ${if (tokenStore.hasHuggingFaceToken()) "stored" else "not stored"} • GitHub: ${if (tokenStore.hasGitHubToken()) "stored" else "not stored"}"
            setTextColor(Color.LTGRAY); textSize = 11f; setPadding(0, 6, 0, 8)
        })
        content.addView(button("DISCOVER DATASETS") { searchDatasets() })
        content.addView(button("DISCOVER ALL DOMAINS & CACHE METADATA — NO DOWNLOADS") { discoverAllDatasets() })
        datasetIdInput = EditText(this).apply {
            hint = "Dataset ID from results (owner/name)"
            setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
            setBackgroundColor(Color.rgb(17,38,65))
        }
        content.addView(datasetIdInput, matchWrap())
        content.addView(button("INSPECT DATASET CARD AND IMMUTABLE REVISION") { inspectDataset() })
        datasetRevisionInput = metadataField("Exact 40-character dataset revision SHA from inspection")
        content.addView(datasetRevisionInput, matchWrap())
        datasetConfigInput = metadataField("Dataset config (usually default)")
        datasetConfigInput.setText("default")
        content.addView(datasetConfigInput, matchWrap())
        datasetSplitInput = metadataField("Provider split (e.g. train)")
        datasetSplitInput.setText("train")
        content.addView(datasetSplitInput, matchWrap())
        datasetFileInput = metadataField("Local staged JSONL filename (only for local imports)")
        content.addView(datasetFileInput, matchWrap())
        datasetDomainInput = metadataField("Domain (e.g. mathematics, programming, natural_sciences)")
        content.addView(datasetDomainInput, matchWrap())
        content.addView(TextView(this).apply {
            text = "Source row adapter (must match the provider's actual row schema)"
            setTextColor(Color.LTGRAY); textSize = 12f
        })
        datasetSourceFormatInput = Spinner(this).apply {
            val formats = listOf(
                "gaifia_typed_v1", "gsm8k", "mbpp_programming_task",
                "human_eval_programming_task", "programming_task_v1",
                "hf_document_text", "hf_narrative_text", "hf_poetry_text",
                "hf_conversation_text", "hf_audio_aligned", "hf_video_aligned",
                "hf_translation_pair", "hf_lexical_entry", "hf_knowledge_relation",
                "hf_research_abstract", "hf_tabular_observation", "hf_instruction_example",
                "hf_code_review_task", "hf_software_debug_task", "hf_text_comprehension",
                "hf_fact_assertion", "hf_scientific_claim", "hf_temporal_event",
                "hf_mathematical_proof", "hf_algorithmic_task", "hf_chromium_workflow",
            )
            adapter = ArrayAdapter(this@MainActivity,
                android.R.layout.simple_spinner_dropdown_item, formats)
            setSelection(0)
        }
        content.addView(datasetSourceFormatInput, matchWrap())
        datasetCreatorInput = metadataField("Dataset creator / rights holder")
        content.addView(datasetCreatorInput, matchWrap())
        datasetLicenseIdInput = metadataField("Exact licence ID (e.g. CC0-1.0, CC-BY-4.0, MIT)")
        content.addView(datasetLicenseIdInput, matchWrap())
        datasetLicenseUrlInput = metadataField("Explicit HTTPS licence URL")
        content.addView(datasetLicenseUrlInput, matchWrap())
        datasetQualityInput = metadataField("Quality assessment score (0.0–1.0)")
        datasetQualityInput.setText("0.80")
        content.addView(datasetQualityInput, matchWrap())
        datasetProvenanceInput = metadataField("Provenance and review notes")
        content.addView(datasetProvenanceInput, matchWrap())
        datasetReviewCheck = CheckBox(this).apply {
            text = "I reviewed this pinned dataset/split and confirm no personal data, benchmark leakage, unsafe records or executable payloads."
            setTextColor(Color.LTGRAY)
        }
        content.addView(datasetReviewCheck, matchWrap())
        content.addView(button("STREAM & TRAIN BOUNDED PROVIDER SLICE — NO CORPUS DOWNLOAD") { streamRemoteDataset() })
        content.addView(button("VALIDATE LOCAL FILE WITH G25/G33 AND STAGE") { reviewAndStageDataset() })
        content.addView(button("INTERPRET STAGED DATASET INTO COGNITIVE OBSERVATIONS") { consumeStagedDataset() })
        content.addView(button("START / RESUME TRAINING FROM STAGED DATASET") { startExternalTraining() })
        content.addView(TextView(this).apply {
            text = "Choose the adapter matching the pinned dataset schema. MBPP-style Python tasks use mbpp_programming_task; already typed Gaifia records use gaifia_typed_v1. HumanEval-style check(candidate) scripts are not executed and may be rejected unless they use supported direct assertions. The selected adapter runs before G77 validation. Keep source-family group IDs meaningful to prevent train/validation leakage. Only registered learner types train; unsupported modalities remain observations."
            textSize = 11f; setTextColor(Color.LTGRAY); setPadding(0,8,0,16)
        })
        content.addView(section("TRAINING RULES"))
        content.addView(TextView(this).apply {
            text = "Gaifia executes its Python cognitive engines locally. Dataset discovery is not ingestion. Every source requires licence, provenance, schema, quality, privacy and leakage review. Only registered learning adapters can train. Unsupported domains remain incomplete. No pretrained weights, external LLM core, cloud trainer or generated-code execution."
            textSize = 12f; setTextColor(Color.LTGRAY); setPadding(0,8,0,20)
        })
        scroll.addView(content)
        return scroll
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
    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()
    private fun matchWrap() = LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = 6 }

    private fun saveFormState() {
        val edit = getSharedPreferences("gaifia_ui_state", MODE_PRIVATE).edit()
        if (::searchInput.isInitialized) edit.putString("search", searchInput.text.toString())
        if (::datasetIdInput.isInitialized) edit.putString("dataset_id", datasetIdInput.text.toString())
        if (::datasetFileInput.isInitialized) edit.putString("dataset_file", datasetFileInput.text.toString())
        if (::datasetRevisionInput.isInitialized) edit.putString("dataset_revision", datasetRevisionInput.text.toString())
        if (::datasetConfigInput.isInitialized) edit.putString("dataset_config", datasetConfigInput.text.toString())
        if (::datasetSplitInput.isInitialized) edit.putString("dataset_split", datasetSplitInput.text.toString())
        if (::datasetDomainInput.isInitialized) edit.putString("dataset_domain", datasetDomainInput.text.toString())
        if (::datasetSourceFormatInput.isInitialized) edit.putInt("dataset_source_format", datasetSourceFormatInput.selectedItemPosition)
        if (::datasetCreatorInput.isInitialized) edit.putString("dataset_creator", datasetCreatorInput.text.toString())
        if (::datasetLicenseIdInput.isInitialized) edit.putString("dataset_license_id", datasetLicenseIdInput.text.toString())
        if (::datasetLicenseUrlInput.isInitialized) edit.putString("dataset_license_url", datasetLicenseUrlInput.text.toString())
        if (::datasetQualityInput.isInitialized) edit.putString("dataset_quality", datasetQualityInput.text.toString())
        if (::datasetProvenanceInput.isInitialized) edit.putString("dataset_provenance", datasetProvenanceInput.text.toString())
        if (::resourceUrlInput.isInitialized) edit.putString("resource_url", resourceUrlInput.text.toString())
        if (::resourceTitleInput.isInitialized) edit.putString("resource_title", resourceTitleInput.text.toString())
        if (::resourceNotesInput.isInitialized) edit.putString("resource_notes", resourceNotesInput.text.toString())
        if (::customDatasetNameInput.isInitialized) edit.putString("custom_name", customDatasetNameInput.text.toString())
        if (::customDatasetTextInput.isInitialized) edit.putString("custom_text", customDatasetTextInput.text.toString())
        if (::customDatasetDomainInput.isInitialized) edit.putString("custom_domain", customDatasetDomainInput.text.toString())
        if (::customDatasetCreatorInput.isInitialized) edit.putString("custom_creator", customDatasetCreatorInput.text.toString())
        if (::customDatasetLicenseInput.isInitialized) edit.putString("custom_license", customDatasetLicenseInput.text.toString())
        if (::customDatasetLicenseUrlInput.isInitialized) edit.putString("custom_license_url", customDatasetLicenseUrlInput.text.toString())
        if (::customDatasetQualityInput.isInitialized) edit.putString("custom_quality", customDatasetQualityInput.text.toString())
        if (::customDatasetProvenanceInput.isInitialized) edit.putString("custom_provenance", customDatasetProvenanceInput.text.toString())
        if (::datasetReviewCheck.isInitialized) edit.putBoolean("dataset_review", datasetReviewCheck.isChecked)
        if (::customDatasetReviewCheck.isInitialized) edit.putBoolean("custom_review", customDatasetReviewCheck.isChecked)
        if (::customDatasetFormatGroup.isInitialized) edit.putInt("custom_format", customDatasetFormatGroup.checkedRadioButtonId)
        if (::resourceKindInput.isInitialized) edit.putInt("resource_kind", resourceKindInput.selectedItemPosition)
        if (::trainingScheduleEnabled.isInitialized) edit.putBoolean("schedule_enabled_ui", trainingScheduleEnabled.isChecked)
        if (::trainingStartPicker.isInitialized) {
            edit.putInt("start_hour_ui", trainingStartPicker.hour)
            edit.putInt("start_minute_ui", trainingStartPicker.minute)
        }
        if (::trainingStopPicker.isInitialized) {
            edit.putInt("stop_hour_ui", trainingStopPicker.hour)
            edit.putInt("stop_minute_ui", trainingStopPicker.minute)
        }
        edit.putString("custom_file_path", selectedCustomDatasetFile?.absolutePath)
        edit.apply()
    }

    private fun restoreFormState() {
        val prefs = getSharedPreferences("gaifia_ui_state", MODE_PRIVATE)
        fun restoreText(key: String, field: EditText) {
            val value = prefs.getString(key, null)
            if (value != null && field.text.toString() != value) field.setText(value)
        }
        if (::searchInput.isInitialized) restoreText("search", searchInput)
        if (::datasetIdInput.isInitialized) restoreText("dataset_id", datasetIdInput)
        if (::datasetFileInput.isInitialized) restoreText("dataset_file", datasetFileInput)
        if (::datasetRevisionInput.isInitialized) restoreText("dataset_revision", datasetRevisionInput)
        if (::datasetConfigInput.isInitialized) restoreText("dataset_config", datasetConfigInput)
        if (::datasetSplitInput.isInitialized) restoreText("dataset_split", datasetSplitInput)
        if (::datasetDomainInput.isInitialized) restoreText("dataset_domain", datasetDomainInput)
        if (::datasetSourceFormatInput.isInitialized) {
            val selected = prefs.getInt("dataset_source_format", 0)
            if (selected in 0 until datasetSourceFormatInput.count) datasetSourceFormatInput.setSelection(selected)
        }
        if (::datasetCreatorInput.isInitialized) restoreText("dataset_creator", datasetCreatorInput)
        if (::datasetLicenseIdInput.isInitialized) restoreText("dataset_license_id", datasetLicenseIdInput)
        if (::datasetLicenseUrlInput.isInitialized) restoreText("dataset_license_url", datasetLicenseUrlInput)
        if (::datasetQualityInput.isInitialized) restoreText("dataset_quality", datasetQualityInput)
        if (::datasetProvenanceInput.isInitialized) restoreText("dataset_provenance", datasetProvenanceInput)
        if (::resourceUrlInput.isInitialized) restoreText("resource_url", resourceUrlInput)
        if (::resourceTitleInput.isInitialized) restoreText("resource_title", resourceTitleInput)
        if (::resourceNotesInput.isInitialized) restoreText("resource_notes", resourceNotesInput)
        if (::customDatasetNameInput.isInitialized) restoreText("custom_name", customDatasetNameInput)
        if (::customDatasetTextInput.isInitialized) restoreText("custom_text", customDatasetTextInput)
        if (::customDatasetDomainInput.isInitialized) restoreText("custom_domain", customDatasetDomainInput)
        if (::customDatasetCreatorInput.isInitialized) restoreText("custom_creator", customDatasetCreatorInput)
        if (::customDatasetLicenseInput.isInitialized) restoreText("custom_license", customDatasetLicenseInput)
        if (::customDatasetLicenseUrlInput.isInitialized) restoreText("custom_license_url", customDatasetLicenseUrlInput)
        if (::customDatasetQualityInput.isInitialized) restoreText("custom_quality", customDatasetQualityInput)
        if (::customDatasetProvenanceInput.isInitialized) restoreText("custom_provenance", customDatasetProvenanceInput)
        if (::datasetReviewCheck.isInitialized) datasetReviewCheck.isChecked = prefs.getBoolean("dataset_review", datasetReviewCheck.isChecked)
        if (::customDatasetReviewCheck.isInitialized) customDatasetReviewCheck.isChecked = prefs.getBoolean("custom_review", customDatasetReviewCheck.isChecked)
        if (::customDatasetFormatGroup.isInitialized) {
            val selected = prefs.getInt("custom_format", -1)
            if (selected != -1 && customDatasetFormatGroup.findViewById<RadioButton>(selected) != null)
                customDatasetFormatGroup.check(selected)
        }
        if (::resourceKindInput.isInitialized) {
            val selected = prefs.getInt("resource_kind", resourceKindInput.selectedItemPosition)
            if (selected in 0 until resourceKindInput.count) resourceKindInput.setSelection(selected)
        }
        if (::trainingScheduleEnabled.isInitialized)
            trainingScheduleEnabled.isChecked = prefs.getBoolean("schedule_enabled_ui", trainingScheduleEnabled.isChecked)
        if (::trainingStartPicker.isInitialized) {
            trainingStartPicker.hour = prefs.getInt("start_hour_ui", trainingStartPicker.hour)
            trainingStartPicker.minute = prefs.getInt("start_minute_ui", trainingStartPicker.minute)
        }
        if (::trainingStopPicker.isInitialized) {
            trainingStopPicker.hour = prefs.getInt("stop_hour_ui", trainingStopPicker.hour)
            trainingStopPicker.minute = prefs.getInt("stop_minute_ui", trainingStopPicker.minute)
        }
        val path = prefs.getString("custom_file_path", null)
        if (!path.isNullOrBlank()) {
            val file = java.io.File(path)
            if (file.isFile) {
                selectedCustomDatasetFile = file
                if (::customDatasetFileLabel.isInitialized) customDatasetFileLabel.text = "Selected: ${file.name}"
            }
        }
    }

    private fun saveTrainingSchedule() {
        val startHour = trainingStartPicker.hour
        val startMinute = trainingStartPicker.minute
        val stopHour = trainingStopPicker.hour
        val stopMinute = trainingStopPicker.minute
        if (startHour == stopHour && startMinute == stopMinute) {
            status.text = "Choose different start and stop times for the daily training window."
            return
        }
        getSharedPreferences("gaifia_training", MODE_PRIVATE).edit()
            .putBoolean("schedule_enabled", trainingScheduleEnabled.isChecked)
            .putInt("start_hour", startHour).putInt("start_minute", startMinute)
            .putInt("stop_hour", stopHour).putInt("stop_minute", stopMinute).apply()
        if (trainingScheduleEnabled.isChecked) {
            TrainingScheduleReceiver.schedule(this, startHour, startMinute, stopHour, stopMinute)
            status.text = "Daily training window saved. Android will attempt to start and pause Gaifia at the selected times."
        } else {
            TrainingScheduleReceiver.cancel(this)
            status.text = "Automatic training schedule disabled. Manual training remains available."
        }
    }

    private fun startScheduledTrainingNow() {
        val prefs = getSharedPreferences("gaifia_training", MODE_PRIVATE)
        if (!prefs.getBoolean("schedule_enabled", false)) {
            status.text = "Enable and save the daily training window first."
            return
        }
        startTraining()
    }

    private fun stopAllTraining() {
        TrainingScheduleReceiver.cancel(this)
        requestTrainingBoundaryStop(true)
        getSharedPreferences("gaifia_training", MODE_PRIVATE).edit().clear().apply()
        trainingScheduleEnabled.isChecked = false
        status.text = "Training stopped and all scheduled start/stop alarms cancelled."
    }

    private fun chooseCustomDatasetFile() {
        val picker = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("text/plain", "application/json", "application/x-ndjson"))
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
        }
        startActivityForResult(picker, 7304)
    }

    private fun importCodeVaultPage(database: String) {
        val query = codeVaultQueryInput.text.toString().trim()
        runStatus("Importing the next CodeVault public source page from " + database.uppercase() + " into the review inbox…") {
            PythonBridge.importCodeVaultSourcePage(
                this, java.io.File(filesDir,"gaifia-state").absolutePath, database, query
            )
        }
    }

    private fun addCustomDataset() {
        val pasted = customDatasetTextInput.text.toString()
        val source = if (pasted.isNotBlank() && customDatasetFormatGroup.checkedRadioButtonId != 7403) {
            java.io.File(cacheDir, "gaifia-paste-" + System.currentTimeMillis() + ".txt").apply {
                writeText(pasted, Charsets.UTF_8)
            }
        } else selectedCustomDatasetFile
        val name = customDatasetNameInput.text.toString().trim()
        val domain = customDatasetDomainInput.text.toString().trim()
        val creator = customDatasetCreatorInput.text.toString().trim()
        val licenseId = customDatasetLicenseInput.text.toString().trim()
        val licenseUrl = customDatasetLicenseUrlInput.text.toString().trim()
        val quality = customDatasetQualityInput.text.toString().toDoubleOrNull() ?: 0.0
        val provenance = customDatasetProvenanceInput.text.toString().trim()
        val reviewed = customDatasetReviewCheck.isChecked
        val format = when (customDatasetFormatGroup.checkedRadioButtonId) {
            7402 -> "jsonl"
            7404 -> "json"
            7405 -> "csv"
            7406 -> "tsv"
            7407 -> "markdown"
            else -> "text"
        }
        if (source == null || !source.isFile) { status.text = "Paste dataset content or choose a file first."; return }
        if (name.isBlank() || domain.isBlank() || creator.isBlank() || licenseId.isBlank() ||
            licenseUrl.isBlank() || provenance.isBlank() || !reviewed || quality !in 0.70..1.0) {
            status.text = "Complete dataset provenance/licence fields, set quality to 0.70–1.00, and confirm your safety/rights review."
            return
        }
        status.text = "Importing the selected file through G25/G33 governance and DACS staging…"
        Thread {
            val result = runCatching {
                PythonBridge.addUserDataset(this, source.absolutePath,
                    java.io.File(filesDir,"gaifia-state").absolutePath, name, domain, creator,
                    licenseId, licenseUrl, quality, provenance, reviewed, format)
            }.getOrElse { "Dataset import rejected: ${it.message}" }
            runOnUiThread {
                status.text = result
                val safe = name.lowercase().map { if (it.isLetterOrDigit()) it else '-' }
                    .joinToString("").trim('-').take(48).trim('-')
                if (result.contains("eligible_staged_not_learned") && safe.isNotBlank()) {
                    datasetIdInput.setText("user/$safe")
                    datasetFileInput.setText("$safe.jsonl")
                    status.append("\nDataset is staged, not yet learned. Use START / RESUME TRAINING FROM STAGED DATASET to begin.")
                }
            }
        }.start()
    }

    private fun startExternalTraining() {
        val datasetId = datasetIdInput.text.toString().trim()
        val entered = datasetFileInput.text.toString().trim().substringAfterLast("/")
        val filename = if (datasetId.startsWith("user/")) entered
            else datasetId.substringAfter("/") + "_" + entered
        if (datasetId.isBlank() || entered.isBlank()) {
            status.text = "Enter the staged dataset ID and exact source filename first."
            return
        }
        val intent = Intent(this, TrainingService::class.java)
            .setAction(TrainingService.ACTION_START_EXTERNAL)
            .putExtra("dataset_id", datasetId)
            .putExtra("local_filename", filename)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        status.text = "Starting registered-adapter training from the staged dataset on this phone…"
    }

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

    private fun requestTrainingBoundaryStop(stop: Boolean) {
        val action = if (stop) TrainingService.ACTION_STOP_AFTER_CHECKPOINT else TrainingService.ACTION_PAUSE
        val intent = Intent(this, TrainingService::class.java).setAction(action)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        status.text = if (stop) "Stop requested; Gaifia will finish and persist the current episode before stopping."
            else "Pause requested; Gaifia will finish and persist the current episode before pausing."
    }

    private fun startTraining() {
        val intent = Intent(this, TrainingService::class.java).setAction(TrainingService.ACTION_START)
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        status.text = "Starting or resuming the checkpointed on-device training session…"
    }
    private fun metadataField(hintText: String) = EditText(this).apply {
        hint = hintText; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY)
        setBackgroundColor(Color.rgb(17,38,65))
    }


    private fun submitExternalResourceLink() {
        val url = resourceUrlInput.text.toString().trim()
        val title = resourceTitleInput.text.toString().trim()
        val kind = resourceKindInput.selectedItem?.toString() ?: "unknown"
        val notes = resourceNotesInput.text.toString().trim()
        if (url.isEmpty()) { status.text = "Paste a source URL first."; return }
        status.text = "Validating and queuing the link for review…"
        Thread {
            val result = runCatching {
                PythonBridge.submitResource(this,java.io.File(filesDir,"gaifia-state").absolutePath,
                    url,kind,title,notes)
            }.getOrElse { "Link rejected: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }

    private fun listExternalResourceLinks() {
        status.text = "Loading submitted source links…"
        Thread {
            val result = runCatching {
                PythonBridge.listResources(this,java.io.File(filesDir,"gaifia-state").absolutePath)
            }.getOrElse { "Could not load source links: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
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
            val result = runCatching { HuggingFaceClient.inspect(id,token) }
                .getOrElse { "Dataset inspection failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }
    private fun streamRemoteDataset() {
        val id = datasetIdInput.text.toString().trim()
        val revision = datasetRevisionInput.text.toString().trim()
        val config = datasetConfigInput.text.toString().trim()
        val split = datasetSplitInput.text.toString().trim()
        val domain = datasetDomainInput.text.toString().trim()
        val creator = datasetCreatorInput.text.toString().trim()
        val licenseId = datasetLicenseIdInput.text.toString().trim()
        val licenseUrl = datasetLicenseUrlInput.text.toString().trim()
        val quality = datasetQualityInput.text.toString().toDoubleOrNull()
        val provenance = datasetProvenanceInput.text.toString().trim()
        val reviewed = datasetReviewCheck.isChecked
        if (id.isBlank() || revision.isBlank() || config.isBlank() || split.isBlank() ||
            domain.isBlank() || creator.isBlank() || licenseId.isBlank() ||
            licenseUrl.isBlank() || quality == null || provenance.isBlank() || !reviewed) {
            status.text = "Complete the pinned dataset, licence, quality and safety/privacy review fields first."
            return
        }
        status.text = "Streaming up to 200 pinned provider rows in a 16 MiB memory budget. No corpus file is saved…"
        Thread {
            val result = runCatching {
                PythonBridge.trainRemoteDataset(this,
                    java.io.File(filesDir,"gaifia-state").absolutePath,
                    id,revision,config,split,domain,creator,licenseId,licenseUrl,
                    quality,provenance,reviewed,tokenStore.read(),
                    datasetSourceFormatInput.selectedItem.toString())
            }.getOrElse { "Remote stream/training rejected: ${it.message}" }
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
    private fun discoverAllDatasets() {
        val token = tokenStore.read()
        val cache = java.io.File(filesDir,"gaifia-state/huggingface/dataset-metadata-cache.json")
        status.text = "Querying all 26 curriculum domains. Metadata only; no datasets or model weights will be downloaded…"
        Thread {
            val result = runCatching {
                HuggingFaceClient.discoverAllDomains(token,cache)
            }.getOrElse { "All-domain dataset discovery failed: ${it.message}" }
            runOnUiThread { status.text = result }
        }.start()
    }
    private fun chooseCognitivePackage() {
        val picker = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/vnd.gaifia.model", "application/octet-stream", "application/zip"))
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        startActivityForResult(picker,7305)
    }

    private fun exportPackage() {
        val state = java.io.File(filesDir,"gaifia-state").absolutePath
        val plan = java.io.File(filesDir,"phone_full_training.json").apply {
            if (!exists()) assets.open("phone_full_training.json").use { input ->
                outputStream().use { output -> input.copyTo(output) }
            }
        }.absolutePath
        val out = java.io.File(cacheDir,"Gaifia.gaf").absolutePath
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
                    addCategory(Intent.CATEGORY_OPENABLE); type = "application/vnd.gaifia.model"
                    putExtra(Intent.EXTRA_TITLE,"Gaifia.gaf")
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
        assets.open("identity_bootstrap.json").use { input ->
            java.io.File(destination,"identity_bootstrap.json").outputStream().use { output -> input.copyTo(output) }
        }
        assets.open("identity_bootstrap.tokens.json").use { input ->
            java.io.File(destination,"identity_bootstrap.tokens.json").outputStream().use { output -> input.copyTo(output) }
        }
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
            status.text = "Gaifia .gaf model artifact exported: trained cognitive state plus its verified executable architecture."
        } else if (requestCode==7305 && resultCode==RESULT_OK && data?.data!=null) {
            val uri=data.data!!
            android.app.AlertDialog.Builder(this)
                .setTitle("Load Gaifia model (.gaf)?")
                .setMessage("This loads the trained cognitive state from a .gaf artifact after verifying its architecture, runtime and integrity. The current durable state will be replaced. Continue?")
                .setNegativeButton("Cancel",null)
                .setPositiveButton("Replace and restore") { _, _ ->
                    Thread {
                        val result=runCatching {
                            val target=java.io.File(cacheDir,"gaifia-import-candidate.zip")
                            contentResolver.openInputStream(uri)?.use { input ->
                                target.outputStream().use { output ->
                                    val buffer=ByteArray(64*1024)
                                    var total=0L
                                    while (true) {
                                        val count=input.read(buffer)
                                        if (count<0) break
                                        total+=count
                                        require(total<=268435456L) { "Checkpoint exceeds 256 MiB import limit" }
                                        output.write(buffer,0,count)
                                    }
                                }
                            } ?: error("Cannot open selected checkpoint")
                            PythonBridge.importPackage(
                                this,target.absolutePath,
                                java.io.File(filesDir,"gaifia-state").absolutePath
                            )
                        }
                        runOnUiThread {
                            status.text=if(result.isSuccess) {
                                "Checkpoint import: ${result.getOrNull()}"
                            } else {
                                "Checkpoint import failed: ${result.exceptionOrNull()?.message}"
                            }
                        }
                    }.start()
                }
                .show()
        } else if (requestCode==7304 && resultCode==RESULT_OK && data?.data!=null) {
            val uri = data.data!!
            runCatching { contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
            Thread {
                val copied = runCatching {
                    val targetDir = java.io.File(filesDir,"gaifia-imports").apply { mkdirs() }
                    val displayName = contentResolver.query(uri, null, null, null, null)?.use { cursor ->
                        val index = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME)
                        if (cursor.moveToFirst() && index >= 0) cursor.getString(index) else null
                    } ?: "dataset-${System.currentTimeMillis()}.txt"
                    val target = java.io.File(targetDir, displayName.replace(Regex("[^A-Za-z0-9._-]"), "_"))
                    contentResolver.openInputStream(uri)?.use { input ->
                        target.outputStream().use { output -> input.copyTo(output) }
                    } ?: error("Cannot open selected file")
                    target
                }
                runOnUiThread {
                    if (copied.isSuccess) {
                        selectedCustomDatasetFile = copied.getOrNull()
                        customDatasetFileLabel.text = "Selected: ${selectedCustomDatasetFile?.name}"
                    } else status.text = "File import failed: ${copied.exceptionOrNull()?.message}"
                }
            }.start()
        }
    }
}
