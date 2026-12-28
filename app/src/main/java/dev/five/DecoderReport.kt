package dev.five

import android.media.MediaFormat
import android.media.MediaCodecList
import android.util.Log
import java.util.concurrent.Executors

/** Opt-in local diagnostic. Queries metadata only and never opens a decoder. */
internal object DecoderReport {
    private const val TAG = "SpliceDecoders"
    private val formats = listOf(
        MediaFormat.MIMETYPE_VIDEO_AVC, MediaFormat.MIMETYPE_VIDEO_HEVC, MediaFormat.MIMETYPE_VIDEO_AV1
    )

    fun logAsync() {
        val executor = Executors.newSingleThreadExecutor()
        executor.execute {
            try {
                val decoders = MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos
                    .filterNot { it.isEncoder || it.isAlias }
                Log.i(TAG, "Reported upper bounds only. No streams benchmarked.")
                for (mime in formats) {
                    val matches = decoders.filter { mime in it.supportedTypes }
                    if (matches.isEmpty()) Log.i(TAG, "$mime no regular decoder")
                    for (codec in matches) {
                        try {
                            val caps = codec.getCapabilitiesForType(mime)
                            val points = caps.videoCapabilities?.supportedPerformancePoints
                            val report = when {
                                points == null -> "unreported"
                                points.isEmpty() -> "none guaranteed"
                                else -> points.joinToString()
                            }
                            Log.i(TAG, "$mime ${codec.name} hardware=${codec.isHardwareAccelerated} " +
                                "maxInstances=${caps.maxSupportedInstances} points=$report")
                        } catch (failure: RuntimeException) {
                            Log.w(TAG, "$mime ${codec.name} unavailable: ${failure.javaClass.simpleName}")
                        }
                    }
                }
            } catch (failure: RuntimeException) {
                Log.w(TAG, "Decoder list unavailable: ${failure.javaClass.simpleName}")
            } finally {
                Log.i(TAG, "Report complete")
                executor.shutdown()
            }
        }
    }
}
