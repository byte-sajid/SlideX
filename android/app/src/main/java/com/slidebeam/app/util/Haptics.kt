package com.slidebeam.app.util

import android.content.Context
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager

/** Small, failure-tolerant haptic helper (VIBRATE permission is declared). */
class Haptics(context: Context) {
    private val vibrator: Vibrator? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        context.getSystemService(VibratorManager::class.java)?.defaultVibrator
    } else {
        @Suppress("DEPRECATION")
        context.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
    }

    fun tick(millis: Long = 10L) {
        val device = vibrator ?: return
        if (!device.hasVibrator()) return
        try {
            device.vibrate(
                VibrationEffect.createOneShot(
                    millis.coerceIn(5L, 60L),
                    VibrationEffect.DEFAULT_AMPLITUDE,
                ),
            )
        } catch (_: Exception) {
            // Haptics are cosmetic: never let them crash a button.
        }
    }
}
