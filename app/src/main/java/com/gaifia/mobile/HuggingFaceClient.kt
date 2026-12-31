package com.gaifia.mobile

import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

object HuggingFaceClient {
    private val allowedLicences = setOf("cc0-1.0","cc-by-4.0","cc-by-3.0","cc-by-sa-4.0",
        "mit","apache-2.0","bsd-2-clause","bsd-3-clause","isc","0bsd","unlicense")
    private const val MAX_DOWNLOAD_BYTES = 50L * 1024L * 1024L

    private fun request(url: String, token: String?): String {
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"; connectTimeout = 15000; readTimeout = 30000
            instanceFollowRedirects = true
            setRequestProperty("Accept", "application/json")
            if (!token.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $token")
        }
        try {
            val code=connection.responseCode
            val body=(if(code in 200..299) connection.inputStream else connection.errorStream)
                ?.bufferedReader()?.use { it.readText() } ?: ""
            if(code !in 200..299) throw IllegalStateException("Hugging Face returned HTTP $code")
            return body
        } finally { connection.disconnect() }
    }

    fun search(query: String, token: String?): String {
        require(query.isNotBlank()) { "Enter a dataset topic." }
        val encoded=Uri.encode(query)
        val rows=JSONArray(request("https://huggingface.co/api/datasets?search=$encoded&limit=15&full=true",token))
        val out=StringBuilder()
        for(i in 0 until rows.length()){
            val row=rows.optJSONObject(i) ?: continue
            val card=row.optJSONObject("cardData")
            out.append(row.optString("id")).append("\n")
            out.append("Licence: ").append(card?.optString("license","not declared") ?: "not declared")
                .append(" | Downloads: ").append(row.optLong("downloads",0)).append("\n\n")
        }
        return if(out.isEmpty()) "No matching dataset repositories." else out.toString()
    }

    fun inspect(datasetId: String, token: String?): String {
        val info=datasetInfo(datasetId,token)
        val siblings=info.optJSONArray("siblings") ?: JSONArray()
        val out=StringBuilder()
        out.append("Dataset: ").append(info.optString("id",datasetId)).append("\n")
        out.append("Revision: ").append(info.optString("sha","unavailable")).append("\n")
        out.append("Licence: ").append(info.optJSONObject("cardData")?.optString("license","not declared") ?: "not declared").append("\n")
        out.append("Files:\n")
        for(i in 0 until siblings.length()){
            val row=siblings.optJSONObject(i) ?: continue
            out.append("- ").append(row.optString("rfilename"))
                .append(" (").append(row.optLong("size",-1)).append(" bytes)\n")
        }
        out.append("\nOnly an explicitly declared allowlisted licence and JSONL file can be downloaded.")
        return out.toString()
    }

    private fun datasetInfo(datasetId: String, token: String?): JSONObject {
        require(Regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$").matches(datasetId)) {
            "Dataset ID must be owner/name."
        }
        val encoded=datasetId.split("/").joinToString("/") { Uri.encode(it) }
        return JSONObject(request("https://huggingface.co/api/datasets/$encoded",token))
    }

    fun downloadReviewedJsonl(datasetId: String, filename: String, token: String?, directory: File): String {
        require(filename.endsWith(".jsonl",ignoreCase=true)) { "Only JSONL files are accepted by this acquisition path." }
        require(!filename.startsWith("/") && !filename.contains("..")) { "Invalid dataset file path." }
        val info=datasetInfo(datasetId,token)
        val license=info.optJSONObject("cardData")?.optString("license","")?.lowercase()?.trim().orEmpty()
        require(license in allowedLicences) { "Dataset licence is missing or outside the automatic allowlist; no download performed." }
        val revision=info.optString("sha","")
        require(revision.isNotBlank()) { "Immutable dataset revision is unavailable." }
        val siblings=info.optJSONArray("siblings") ?: JSONArray()
        var fileSize=-1L
        var found=false
        for(i in 0 until siblings.length()){
            val row=siblings.optJSONObject(i) ?: continue
            if(row.optString("rfilename")==filename){ found=true; fileSize=row.optLong("size",-1); break }
        }
        require(found) { "Requested file is not listed in this dataset revision." }
        require(fileSize<0 || fileSize<=MAX_DOWNLOAD_BYTES) { "File exceeds the 50 MiB phone download limit." }
        val encodedId=datasetId.split("/").joinToString("/") { Uri.encode(it) }
        val encodedFile=filename.split("/").joinToString("/") { Uri.encode(it) }
        val url="https://huggingface.co/datasets/$encodedId/resolve/$revision/$encodedFile"
        val connection=(URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod="GET"; connectTimeout=20000; readTimeout=60000; instanceFollowRedirects=true
            if(!token.isNullOrBlank()) setRequestProperty("Authorization","Bearer $token")
        }
        directory.mkdirs()
        val safeName=filename.substringAfterLast("/")
        val destination=File(directory,datasetId.substringAfter("/")+"_"+safeName)
        val temporary=File(directory,destination.name+".part")
        val digest=MessageDigest.getInstance("SHA-256")
        var total=0L
        try{
            val code=connection.responseCode
            require(code in 200..299) { "Dataset file request failed with HTTP $code" }
            val declared=connection.contentLengthLong
            require(declared<0 || declared<=MAX_DOWNLOAD_BYTES) { "Download exceeds 50 MiB limit." }
            connection.inputStream.use { input ->
                temporary.outputStream().use { output ->
                    val buffer=ByteArray(64*1024)
                    while(true){
                        val n=input.read(buffer); if(n<0) break
                        total+=n
                        require(total<=MAX_DOWNLOAD_BYTES) { "Download exceeded 50 MiB limit; partial file discarded." }
                        digest.update(buffer,0,n); output.write(buffer,0,n)
                    }
                }
            }
            require(total>0) { "Downloaded file is empty." }
            require(fileSize<0 || total==fileSize) { "Downloaded byte count does not match dataset metadata." }
            if(destination.exists()) destination.delete()
            require(temporary.renameTo(destination)) { "Could not finalize downloaded dataset file." }
            val hash=digest.digest().joinToString("") { "%02x".format(it) }
            val metadata=JSONObject().put("dataset_id",datasetId).put("revision",revision)
                .put("license",license).put("filename",filename).put("bytes",total)
                .put("sha256",hash).put("status","downloaded_not_ingested")
            File(directory,destination.name+".metadata.json").writeText(metadata.toString(2))
            return "Downloaded to app-private storage: " + destination.name + "\nRevision: " + revision +
                "\nLicence: " + license + "\nBytes: " + total + "\nSHA-256: " + hash +
                "\nStatus: downloaded only; not yet ingested or trained."
        } catch(e:Exception){
            temporary.delete()
            throw e
        } finally { connection.disconnect() }
    }
}
