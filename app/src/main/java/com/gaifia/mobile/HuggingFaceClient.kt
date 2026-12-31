package com.gaifia.mobile

import android.net.Uri
import android.system.Os
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * Hugging Face metadata discovery only.
 * This client never requests resolve URLs, dataset file contents, or model weights.
 * Dataset cards and file manifests are cached locally for offline inspection.
 */
object HuggingFaceClient {
    private const val CACHE_TTL_MS = 24L * 60L * 60L * 1000L
    private const val SEARCH_LIMIT = 12
    private const val MAX_RESPONSE_BYTES = 2 * 1024 * 1024
    private const val MAX_CACHE_BYTES = 64L * 1024L * 1024L
    private val domains = linkedMapOf(
        "mathematics" to "mathematics",
        "formal_sciences" to "formal sciences logic statistics",
        "physics" to "physics",
        "chemistry" to "chemistry",
        "biology" to "biology",
        "earth_sciences" to "earth science",
        "natural_sciences" to "natural sciences",
        "computer_science" to "computer science",
        "software_engineering" to "software engineering",
        "programming" to "programming code",
        "engineering" to "engineering",
        "languages" to "language learning",
        "linguistics" to "linguistics",
        "social_sciences" to "social sciences",
        "humanities" to "humanities",
        "history" to "history",
        "geography" to "geography",
        "economics" to "economics",
        "medicine" to "medical science",
        "health_knowledge" to "health knowledge public health",
        "psychology" to "psychology",
        "education" to "education",
        "creative_arts" to "arts literature music",
        "arts_literature" to "literature poetry visual arts",
        "creative_skills" to "creative skills design",
        "practical_skills" to "practical skills"
    )

    private fun request(url: String, token: String?): String {
        val connection=(URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod="GET"; connectTimeout=12000; readTimeout=20000
            instanceFollowRedirects=true
            setRequestProperty("Accept","application/json")
            setRequestProperty("User-Agent","Gaifia-OnDevice-Metadata-Discovery/1.0")
            if(!token.isNullOrBlank()) setRequestProperty("Authorization","Bearer "+token)
        }
        try {
            val code=connection.responseCode
            val input=if(code in 200..299) connection.inputStream else connection.errorStream
            val body=ByteArrayOutputStream()
            input?.use { stream ->
                val buffer=ByteArray(8192)
                var total=0
                while(true) {
                    val count=stream.read(buffer)
                    if(count<0) break
                    total+=count
                    if(total>MAX_RESPONSE_BYTES) throw IllegalStateException("Hugging Face metadata response exceeded the 2 MiB safety limit")
                    body.write(buffer,0,count)
                }
            }
            if(code !in 200..299) throw IllegalStateException("Hugging Face metadata API returned HTTP "+code)
            return body.toString(Charsets.UTF_8.name())
        } finally { connection.disconnect() }
    }

    private fun digest(value:String):String =
        MessageDigest.getInstance("SHA-256").digest(value.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }

    private fun cacheFile(cacheDir:File, key:String):File {
        cacheDir.mkdirs()
        return File(cacheDir,digest(key)+".json")
    }

    private fun cached(cacheDir:File,key:String,allowStale:Boolean):JSONObject? {
        val file=cacheFile(cacheDir,key)
        if(!file.isFile) return null
        return runCatching {
            val row=JSONObject(file.readText(Charsets.UTF_8))
            val age=System.currentTimeMillis()-row.optLong("fetched_at",0L)
            if(!allowStale && (age<0L || age>CACHE_TTL_MS)) null
            else { file.setLastModified(System.currentTimeMillis()); row }
        }.getOrNull()
    }

    private fun saveCache(cacheDir:File,key:String,body:String):JSONObject {
        val parsed=JSONTokener(body).nextValue()
        val row=JSONObject().put("cache_schema",1).put("cache_key",key)
            .put("fetched_at",System.currentTimeMillis()).put("payload",parsed)
        val target=cacheFile(cacheDir,key)
        val temp=File(cacheDir,target.name+".part")
        FileOutputStream(temp).use { stream ->
            stream.write(row.toString().toByteArray(Charsets.UTF_8))
            stream.flush()
            stream.fd.sync()
        }
        Os.rename(temp.absolutePath,target.absolutePath)
        pruneCache(cacheDir,target)
        return row
    }

    private fun pruneCache(cacheDir:File,keep:File) {
        val files=cacheDir.listFiles()?.filter { it.isFile && it.name.endsWith(".json") }
            ?.sortedBy { it.lastModified() } ?: return
        var total=files.sumOf { it.length() }
        for(file in files) {
            if(total<=MAX_CACHE_BYTES) break
            if(file.absolutePath==keep.absolutePath) continue
            val size=file.length()
            if(file.delete()) total-=size
        }
    }

    private fun searchPayload(query:String,token:String?,cacheDir:File,limit:Int):JSONObject {
        val key="dataset-search:"+query.lowercase().trim()+":"+limit
        cached(cacheDir,key,false)?.let { return it }
        return try {
            val body=request("https://huggingface.co/api/datasets?search="+Uri.encode(query)+
                "&limit="+limit+"&full=true&sort=downloads&direction=-1",token)
            saveCache(cacheDir,key,body)
        } catch(error:Exception) {
            cached(cacheDir,key,true) ?: throw error
        }
    }

    private fun renderRows(rows:JSONArray,domain:String):List<JSONObject> {
        val result=ArrayList<JSONObject>()
        for(i in 0 until rows.length()) {
            val row=rows.optJSONObject(i) ?: continue
            val card=row.optJSONObject("cardData")
            val files=JSONArray()
            val siblings=row.optJSONArray("siblings") ?: JSONArray()
            for(j in 0 until siblings.length()) {
                val sibling=siblings.optJSONObject(j) ?: continue
                files.put(JSONObject().put("name",sibling.optString("rfilename"))
                    .put("size",sibling.optLong("size",-1L)))
            }
            result.add(JSONObject().put("id",row.optString("id"))
                .put("sha",row.optString("sha")).put("last_modified",row.optString("lastModified"))
                .put("license",card?.optString("license","not declared") ?: "not declared")
                .put("downloads",row.optLong("downloads",0L)).put("likes",row.optLong("likes",0L))
                .put("tags",row.optJSONArray("tags") ?: JSONArray()).put("files",files)
                .put("domain",domain))
        }
        return result
    }

    fun search(query:String,token:String?,cacheDir:File):String {
        require(query.isNotBlank()) { "Enter a dataset topic." }
        val rows=renderRows(searchPayload(query,token,cacheDir,SEARCH_LIMIT)
            .optJSONArray("payload") ?: JSONArray(),query)
        return format(rows,"Hugging Face metadata search: "+query)
    }

    fun searchAllDomains(token:String?,cacheDir:File):String {
        val executor=Executors.newFixedThreadPool(4)
        try {
            val tasks=domains.entries.map { entry ->
                Callable {
                    val payload=searchPayload(entry.value,token,cacheDir,5)
                    renderRows(payload.optJSONArray("payload") ?: JSONArray(),entry.key)
                }
            }
            val results=executor.invokeAll(tasks,90L,TimeUnit.SECONDS)
            val combined=ArrayList<JSONObject>()
            var unavailable=0
            for(result in results) {
                if(result.isCancelled) { unavailable++; continue }
                try { combined.addAll(result.get()) } catch(_:Exception) { unavailable++ }
            }
            val unique=LinkedHashMap<String,JSONObject>()
            for(row in combined) if(row.optString("id").isNotBlank()) unique.putIfAbsent(row.optString("id"),row)
            val summary=format(ArrayList(unique.values),"Cross-domain Hugging Face metadata discovery")
            return summary+"\nDomains queried: "+domains.size+" | Unique dataset cards: "+unique.size+
                " | Unavailable domains: "+unavailable+
                "\nPayloads/model weights downloaded: 0. Metadata cache: "+cacheDir.absolutePath
        } finally { executor.shutdownNow() }
    }

    private fun format(rows:List<JSONObject>,heading:String):String {
        if(rows.isEmpty()) return heading+"\nNo matching dataset metadata was available."
        val out=StringBuilder(heading).append("\n")
        for(row in rows) {
            out.append("\n").append(row.optString("id")).append(" [").append(row.optString("domain")).append("]\n")
            out.append("Revision: ").append(row.optString("sha","unavailable"))
                .append(" | Licence: ").append(row.optString("license","not declared")).append("\n")
            out.append("Downloads: ").append(row.optLong("downloads")).append(" | Likes: ")
                .append(row.optLong("likes")).append("\nFiles: ")
            val files=row.optJSONArray("files") ?: JSONArray()
            for(i in 0 until minOf(files.length(),12)) {
                val file=files.optJSONObject(i) ?: continue
                out.append(file.optString("name")).append(" (").append(file.optLong("size",-1L)).append(" bytes); ")
            }
            out.append("\n")
        }
        out.append("\nMetadata only. File contents and model weights were not downloaded.")
        return out.toString()
    }

    fun inspect(datasetId:String,token:String?,cacheDir:File):String {
        require(Regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$").matches(datasetId)) {
            "Dataset ID must be owner/name."
        }
        val key="dataset-card:"+datasetId.lowercase()
        val fresh=cached(cacheDir,key,false)
        val info=if(fresh!=null) fresh.optJSONObject("payload")!! else {
            try {
                val url="https://huggingface.co/api/datasets/"+datasetId.split("/")
                    .joinToString("/") { Uri.encode(it) }
                val body=request(url,token)
                saveCache(cacheDir,key,body).getJSONObject("payload")
            } catch(error:Exception) {
                cached(cacheDir,key,true)?.optJSONObject("payload") ?: throw error
            }
        }
        val siblings=info.optJSONArray("siblings") ?: JSONArray()
        val out=StringBuilder("Dataset: ").append(info.optString("id",datasetId))
            .append("\nRevision: ").append(info.optString("sha","unavailable"))
            .append("\nLicence: ").append(info.optJSONObject("cardData")?.optString("license","not declared") ?: "not declared")
            .append("\nFiles (metadata only):\n")
        for(i in 0 until siblings.length()) {
            val row=siblings.optJSONObject(i) ?: continue
            out.append("- ").append(row.optString("rfilename")).append(" (")
                .append(row.optLong("size",-1L)).append(" bytes)\n")
        }
        out.append("No dataset file or model weights were downloaded.")
        return out.toString()
    }
}
