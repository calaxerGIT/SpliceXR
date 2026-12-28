package dev.five

import java.net.HttpURLConnection
import java.net.URL
import java.net.Proxy

/** Remote profiles are installed over ADB in app-private storage. */
class Relay(config: String) {
    private val lines = config.trim().lines()
    val remote = lines.first().startsWith("https://")
    val label = when (lines.first()) {
        "USB" -> "USB"
        "EMU" -> "Emulator"
        else -> "Remote"
    }
    private val base = when (lines.first()) {
        "USB" -> "http://127.0.0.1:8765"
        "EMU" -> "http://10.0.2.2:8765"
        else -> {
            require(remote && lines.size == 4)
            require(lines[0].matches(Regex("https://[a-z0-9.-]+[.][a-z]{2,}")))
            require(lines.drop(1).all { it.isNotBlank() && it.all { c -> c.code in 33..126 } })
            lines.first()
        }
    }
    fun connection(path: String): HttpURLConnection {
        require(path == "/input" || path.matches(Regex("/frame/[0-4]")))
        return (URL(base + path).openConnection(Proxy.NO_PROXY) as HttpURLConnection).apply {
            connectTimeout = if (remote) 5500 else 1800
            readTimeout = if (remote) 5500 else 2000
            useCaches = false
            instanceFollowRedirects = false
            if (remote) {
                setRequestProperty("CF-Access-Client-Id", lines[1])
                setRequestProperty("CF-Access-Client-Secret", lines[2])
                setRequestProperty("X-Five-Key", lines[3])
                setRequestProperty("X-Five-Quality", "mobile")
            }
        }
    }
}
