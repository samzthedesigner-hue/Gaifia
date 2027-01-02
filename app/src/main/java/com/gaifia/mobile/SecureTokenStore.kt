package com.gaifia.mobile

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Device-local credential vault. Hugging Face and GitHub credentials use
 * separate Android Keystore AES-256 keys and separate ciphertext records.
 * Tokens are never stored in plaintext preferences or exported checkpoints.
 */
class SecureTokenStore(context: Context) {
    private val prefs = context.getSharedPreferences("gaifia_secure", Context.MODE_PRIVATE)
    private val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    private data class Slot(
        val alias: String,
        val ivKey: String,
        val ciphertextKey: String,
    )

    private val huggingFace = Slot("gaifia_hf_token_key", "iv", "ciphertext")
    private val github = Slot(
        "gaifia_github_token_key", "github_iv", "github_ciphertext",
    )

    private fun key(alias: String): SecretKey {
        (store.getKey(alias, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore",
        )
        generator.init(
            KeyGenParameterSpec.Builder(
                alias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build(),
        )
        return generator.generateKey()
    }

    private fun save(slot: Slot, value: String) {
        if (value.isBlank()) {
            clear(slot)
            return
        }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key(slot.alias))
        val encrypted = cipher.doFinal(value.trim().toByteArray(Charsets.UTF_8))
        val saved = prefs.edit()
            .putString(slot.ivKey, Base64.encodeToString(cipher.iv, Base64.NO_WRAP))
            .putString(slot.ciphertextKey, Base64.encodeToString(encrypted, Base64.NO_WRAP))
            .commit()
        if (!saved) throw IllegalStateException("Credential vault write was not committed")
    }

    private fun read(slot: Slot): String? {
        return try {
            val iv = prefs.getString(slot.ivKey, null) ?: return null
            val data = prefs.getString(slot.ciphertextKey, null) ?: return null
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(
                Cipher.DECRYPT_MODE,
                key(slot.alias),
                GCMParameterSpec(128, Base64.decode(iv, Base64.NO_WRAP)),
            )
            String(
                cipher.doFinal(Base64.decode(data, Base64.NO_WRAP)),
                Charsets.UTF_8,
            ).takeIf { it.isNotBlank() }
        } catch (_: Exception) {
            null
        }
    }

    private fun clear(slot: Slot) {
        val saved = prefs.edit().remove(slot.ivKey).remove(slot.ciphertextKey).commit()
        if (!saved) throw IllegalStateException("Credential vault clear was not committed")
    }

    // Backwards-compatible Hugging Face methods used by the current dataset UI.
    fun save(value: String) = save(huggingFace, value)
    fun read(): String? = read(huggingFace)
    fun clear() = clear(huggingFace)
    fun hasHuggingFaceToken(): Boolean = read(huggingFace) != null

    // Separate GitHub credential slot and Keystore key.
    fun saveGitHub(value: String) = save(github, value)
    fun readGitHub(): String? = read(github)
    fun clearGitHub() = clear(github)
    fun hasGitHubToken(): Boolean = read(github) != null

    fun clearAll() {
        clear(huggingFace)
        clear(github)
    }
}
