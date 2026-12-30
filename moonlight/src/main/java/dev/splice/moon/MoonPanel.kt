package dev.splice.moon

import android.graphics.SurfaceTexture
import android.os.Bundle
import android.view.Surface
import android.view.TextureView
import android.widget.Button
import android.widget.FrameLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.xr.compose.spatial.Subspace
import androidx.xr.compose.subspace.SpatialPanel
import androidx.xr.compose.subspace.layout.*
import com.limelight.BuildConfig
import com.limelight.binding.crypto.AndroidCryptoProvider
import com.limelight.nvstream.NvConnection
import com.limelight.nvstream.NvConnectionListener
import com.limelight.nvstream.StreamConfiguration
import com.limelight.nvstream.av.audio.AudioRenderer
import com.limelight.nvstream.http.ComputerDetails.AddressTuple
import com.limelight.nvstream.http.NvHTTP
import com.limelight.nvstream.http.PairingManager
import com.limelight.nvstream.jni.MoonBridge
import java.io.File
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit

/** Optional debug entry point. No intent data, relay, input forwarding or changes to the five-panel workspace. */
class MoonPanel : ComponentActivity(), TextureView.SurfaceTextureListener {
    private lateinit var status: TextView
    private lateinit var connect: Button
    private var output: Surface? = null
    private var detachedTexture: SurfaceTexture? = null
    private var released = false
    private var timedOut = false
    private val session = MoonSession({
        runOnUiThread {
            released = true
            output?.release()
            output = null
            detachedTexture?.release()
            detachedTexture = null
        }
    }, {
        runOnUiThread {
            timedOut = true
            if (!closed && !timedOut) status.text = "Pairing timed out. Reopen to retry."
        }
    })
    @Volatile private var closed = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            Subspace {
                SpatialPanel(SubspaceModifier.width(960.dp).height(540.dp).movable().resizable()) {
                    AndroidView(modifier = Modifier.fillMaxSize(), factory = { ctx ->
                        FrameLayout(ctx).apply {
                            setBackgroundColor(0xff091322.toInt())
                            addView(TextureView(ctx).apply { surfaceTextureListener = this@MoonPanel })
                            status = TextView(ctx).apply {
                                setTextColor(-1)
                                setBackgroundColor(0xbb112039.toInt())
                                setPadding(24, 12, 24, 12)
                                text = "Desktop · H.264 · input off"
                            }
                            addView(status, FrameLayout.LayoutParams(-2, -2))
                            connect = Button(ctx).apply {
                                text = "Connect to " + BuildConfig.HOST
                                isEnabled = false
                                setOnClickListener {
                                    val surface = output ?: return@setOnClickListener
                                    visibility = android.view.View.GONE
                                    session.execute { begin(surface) }
                                }
                            }
                            addView(connect, FrameLayout.LayoutParams(-2, -2, android.view.Gravity.CENTER))
                        }
                    })
                }
            }
        }
    }

    private fun report(message: String) = runOnUiThread { if (!closed && !timedOut) status.text = message }

    private fun begin(surface: Surface) {
        try {
            report("Checking host…")
            val host = AddressTuple(BuildConfig.HOST, 47989)
            val crypto = AndroidCryptoProvider(applicationContext)
            val pinFile = File(filesDir, "moon-" + BuildConfig.HOST + ".crt")
            val cert = if (pinFile.exists()) pinFile.inputStream().use {
                CertificateFactory.getInstance("X.509").generateCertificate(it) as X509Certificate
            } else {
                val bootstrap = NvHTTP(host, 0, "", null, crypto)
                trackPairingCalls(bootstrap, session)
                val info = bootstrap.getServerInfo(true)
                val pin = PairingManager.generatePinString()
                val pairing = bootstrap.pairingManager
                if (!session.beginPairing(TimeUnit.MINUTES.toMillis(2))) return
                report("Enter $pin on your streaming host")
                val result = try {
                    pairing.pair(info, pin)
                } catch (e: Exception) {
                    if (!session.endPairing()) return
                    session.close()
                    throw e
                }
                if (!session.endPairing()) return
                if (result != PairingManager.PairState.PAIRED) {
                    session.close()
                    report("Pairing failed. Check the host and reopen the test.")
                    return
                }
                checkNotNull(pairing.pairedCert).also { pinFile.writeBytes(it.encoded) }
            }
            if (closed) return
            report("Looking for Desktop…")
            val http = NvHTTP(host, 0, "", cert, crypto)
            val info = http.getServerInfo(true)
            val app = http.getAppByName("Desktop") ?: return report("Add Desktop to your host's app list.")
            if (http.getCurrentGame(info) != 0) return report("End the active host session before testing.")
            val config = StreamConfiguration.Builder().setApp(app)
                .setResolution(1280, 720).setRefreshRate(30).setLaunchRefreshRate(30)
                .setClientRefreshRateX100(3000).setBitrate(5000).setMaxPacketSize(1024)
                .setRemoteConfiguration(StreamConfiguration.STREAM_CFG_AUTO)
                .setSupportedVideoFormats(MoonBridge.VIDEO_FORMAT_H264)
                .setAudioConfiguration(MoonBridge.AUDIO_CONFIGURATION_STEREO)
                .enableLocalAudioPlayback(true).setAttachedGamepadMask(0).build()
            if (closed || !surface.isValid) return
            val connection = NvConnection(applicationContext, host, http.getHttpsPort(info), "", config, crypto, cert)
            if (!session.starting(connection::stop)) return
            connection.start(Silent, Avc(surface, ::report), Events(::report, session))
        } catch (_: Exception) {
            session.failed()
            report("Connection failed. Check the address, pairing and host, then reopen.")
        }
    }

    override fun onSurfaceTextureAvailable(texture: SurfaceTexture, w: Int, h: Int) {
        if (closed || released) return
        output = Surface(texture)
        connect.isEnabled = true
    }

    override fun onSurfaceTextureSizeChanged(texture: SurfaceTexture, w: Int, h: Int) {}
    override fun onSurfaceTextureUpdated(texture: SurfaceTexture) {}
    override fun onSurfaceTextureDestroyed(texture: SurfaceTexture): Boolean {
        shutdown()
        if (released) return true
        detachedTexture = texture
        return false
    }

    override fun onStop() {
        shutdown()
        super.onStop()
    }

    private fun shutdown() {
        if (closed) return
        closed = true
        session.close()
        finish()
    }
}

private object Silent : AudioRenderer {
    override fun setup(config: MoonBridge.AudioConfiguration, rate: Int, frames: Int) = 0
    override fun start() {}
    override fun playDecodedAudio(samples: ShortArray) {}
    override fun stop() {}
    override fun cleanup() {}
}

private class Events(val report: (String) -> Unit, val session: MoonSession) : NvConnectionListener {
    override fun stageStarting(stage: String) = report("Starting $stage…")
    override fun stageComplete(stage: String) {}
    override fun stageFailed(stage: String, ports: Int, error: Int) {
        session.failed()
        report("$stage failed ($error)")
    }
    override fun connectionStarted() {
        session.started()
        report("Connected · waiting for frames")
    }
    override fun connectionTerminated(error: Int) = report("Disconnected ($error). Reopen to retry.")
    override fun connectionStatusUpdate(status: Int) {}
    override fun displayMessage(message: String?) = report(message ?: "Host error")
    override fun displayTransientMessage(message: String?) {}
    override fun rumble(n: Short, low: Short, high: Short) {}
    override fun rumbleTriggers(n: Short, left: Short, right: Short) {}
    override fun setHdrMode(enabled: Boolean, metadata: ByteArray?) {}
    override fun setMotionEventState(n: Short, type: Byte, rate: Short) {}
    override fun setControllerLED(n: Short, r: Byte, g: Byte, b: Byte) {}
}
