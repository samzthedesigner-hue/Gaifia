package com.gaifia.mobile

import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

object HuggingFaceClient {
    fun search(query: String, token: String?): String {
        require(query.isNotBlank()) { "Enter a dataset topic." }
        val encoded = URLEncoder.encode(query, "UTF-8")
        val connection = (URL("https://huggingface.co/api/datasets?search=$encoded&limit=15&full=true")
            .openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 15000
            readTimeout = 20000
            setRequestProperty("Accept", "application/json")
            if (!token.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $token")
        }
        try {
            val code = connection.responseCode
            val body = (if (code in 200..299) connection.inputStream else connection.errorStream)
                ?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) throw IllegalStateException("Hugging Face returned HTTP $code")
            val rows = JSONArray(body)
            val out = StringBuilder()
            for (i in 0 until rows.length()) {
                val row = rows.optJSONObject(i) ?: continue
                val card = row.optJSONObject("cardData")
                out.append(row.optString("id")).append("\n")
                out.append("Licence: ").append(card?.optString("license", "not declared") ?: "not declared")
                    .append(" | Downloads: ").append(row.optLong("downloads", 0)).append("\n\n")
            }
            return if (out.isEmpty()) "No matching dataset repositories." else out.toString()
        } finally { connection.disconnect() }
    }
}
