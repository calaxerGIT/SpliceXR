package dev.splice.moon

import android.media.MediaCodec
import android.media.MediaFormat
import android.os.SystemClock
import android.view.Surface
import com.limelight.nvstream.av.video.VideoDecoderRenderer
import com.limelight.nvstream.jni.MoonBridge

/** One H.264 decoder. Moonlight delivers SPS, PPS and picture data separately. */
internal class Avc(private val surface: Surface, private val report: (String) -> Unit) : VideoDecoderRenderer() {
    private var codec: MediaCodec? = null
    private var sps: ByteArray? = null
    private var pps: ByteArray? = null
    private var draining: Thread? = null
    @Volatile private var running = false

    override fun setup(format: Int, width: Int, height: Int, redrawRate: Int): Int {
        if (format != MoonBridge.VIDEO_FORMAT_H264 || !surface.isValid) return -1
        return try {
            val decoder = MediaCodec.createDecoderByType("video/avc")
            codec = decoder
            decoder.configure(MediaFormat.createVideoFormat("video/avc", width, height), surface, null, 0)
            decoder.start()
            0
        } catch (_: Exception) {
            cleanup()
            -1
        }
    }

    override fun start() {
        val decoder = codec ?: return
        running = true
        draining = kotlin.concurrent.thread(name = "Splice AVC output") {
            val info = MediaCodec.BufferInfo()
            var since = SystemClock.elapsedRealtime()
            var frames = 0
            try {
                while (running) {
                    val index = decoder.dequeueOutputBuffer(info, 10_000)
                    if (index < 0) continue
                    decoder.releaseOutputBuffer(index, true)
                    frames++
                    val now = SystemClock.elapsedRealtime()
                    if (now - since >= 1000) {
                        report("View only · ${frames * 1000 / (now - since)} decoded fps")
                        frames = 0
                        since = now
                    }
                }
            } catch (_: IllegalStateException) {
                if (running) report("Decoder stopped. Close and reopen the test.")
            }
        }
    }

    override fun submitDecodeUnit(data: ByteArray, length: Int, type: Int, frame: Int, frameType: Int,
                                  hostDelay: Char, receiveUs: Long, enqueueUs: Long): Int {
        when (type) {
            MoonBridge.BUFFER_TYPE_SPS -> sps = data.copyOf(length)
            MoonBridge.BUFFER_TYPE_PPS -> pps = data.copyOf(length)
            MoonBridge.BUFFER_TYPE_PICDATA -> {
                val decoder = codec ?: return MoonBridge.DR_NEED_IDR
                try {
                    val index = decoder.dequeueInputBuffer(10_000)
                    if (index < 0) return MoonBridge.DR_NEED_IDR
                    val input = checkNotNull(decoder.getInputBuffer(index))
                    input.clear()
                    if (length + (sps?.size ?: 0) + (pps?.size ?: 0) > input.remaining()) {
                        decoder.queueInputBuffer(index, 0, 0, 0, 0)
                        return MoonBridge.DR_NEED_IDR
                    }
                    sps?.let { input.put(it) }
                    pps?.let { input.put(it) }
                    input.put(data, 0, length)
                    decoder.queueInputBuffer(index, 0, input.position(), System.nanoTime() / 1000, 0)
                    sps = null
                    pps = null
                } catch (_: IllegalStateException) {
                    return MoonBridge.DR_NEED_IDR
                }
            }
        }
        return MoonBridge.DR_OK
    }

    override fun stop() {
        running = false
        draining?.join(500)
        draining = null
    }

    override fun cleanup() {
        stop()
        codec?.release()
        codec = null
    }

    override fun getCapabilities() = 0
    override fun setHdrMode(enabled: Boolean, metadata: ByteArray?) {}
}
