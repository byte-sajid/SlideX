package com.slidebeam.app.scan

import android.graphics.BitmapFactory
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import com.slidebeam.app.net.Protocol
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.TimeUnit

/**
 * Decodes a real QR bitmap with the bundled ML Kit model. This is the part of
 * the scanner that cannot be covered by JVM tests: the model must ship inside
 * the APK (no Play Services, no network) and our framing box must not matter.
 */
@RunWith(AndroidJUnit4::class)
class QrDecodeTest {

    @Test
    fun bundledModelDecodesPairingQr() {
        val context = InstrumentationRegistry.getInstrumentation().context
        val bitmap = context.assets.open("pairing_qr.png").use { stream ->
            requireNotNull(BitmapFactory.decodeStream(stream)) { "asset did not decode" }
        }
        val scanner = BarcodeScanning.getClient(
            BarcodeScannerOptions.Builder()
                .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
                .build(),
        )
        try {
            val image = InputImage.fromBitmap(bitmap, 0)
            val barcodes = Tasks.await(scanner.process(image), 30, TimeUnit.SECONDS)
            val raw = barcodes.firstNotNullOfOrNull { it.rawValue }
            assertEquals("slidebeam://10.0.2.2:8765:8766:K7M2QX", raw)

            val uri = Protocol.parseUri(raw!!)
            assertEquals("10.0.2.2", uri.host)
            assertEquals(8765, uri.tcpPort)
            assertEquals(8766, uri.udpPort)
            assertTrue(Protocol.isValidToken(uri.token))
        } finally {
            scanner.close()
        }
    }
}
