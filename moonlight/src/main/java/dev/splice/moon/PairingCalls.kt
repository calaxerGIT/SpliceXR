package dev.splice.moon

import com.limelight.nvstream.http.NvHTTP
import okhttp3.Call
import okhttp3.EventListener
import okhttp3.OkHttpClient

// Pinned NvHTTP has no cancellation API. Its TLS client copies these listeners.
// Track the actual synchronous Call through body reads. Interrupting the thread
// alone cannot wake a socket waiting indefinitely for PIN confirmation.
internal fun trackPairingCalls(http: NvHTTP, session: MoonSession) {
    val listener = object : EventListener() {
        override fun callStart(call: Call) = session.trackCall(call::cancel)
    }
    for (name in listOf("httpClientLongConnectTimeout", "httpClientLongConnectNoReadTimeout")) {
        val field = NvHTTP::class.java.getDeclaredField(name).apply { isAccessible = true }
        val client = field.get(http) as OkHttpClient
        field.set(http, client.newBuilder().eventListener(listener).build())
    }
}
