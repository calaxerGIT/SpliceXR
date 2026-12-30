package dev.five

import android.content.Context
import androidx.xr.runtime.math.Quaternion
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.graphics.*
import android.os.Bundle
import android.os.SystemClock
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.xr.compose.spatial.Subspace
import androidx.xr.compose.subspace.SpatialPanel
import androidx.xr.compose.subspace.layout.*
import java.io.File
import android.os.Build
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import org.json.JSONObject
import kotlin.math.min

private val names = listOf("PC 1", "PC 2", "PC 3", "Linux", "iPhone")

class MainActivity : ComponentActivity() {
    private lateinit var router: Router
    private var callback: ConnectivityManager.NetworkCallback? = null

    private fun watchNetwork() {
        val listener = object : ConnectivityManager.NetworkCallback() {
            private var active: Network? = null
            private var portal = false
            private fun update(status: String?) = runOnUiThread {
                if (!isDestroyed && callback === this) router.transition(status)
            }
            override fun onAvailable(network: Network) {
                active = network
                portal = false
                update(null)
            }
            override fun onLost(network: Network) {
                if (active == network) {
                    active = null
                    update("Offline")
                }
            }
            override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                if (active != network) return
                val blocked = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL)
                if (portal != blocked) {
                    portal = blocked
                    update(if (blocked) "Wi-Fi sign-in" else null)
                }
            }
        }
        callback = listener
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(listener)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (intent.getBooleanExtra("reportDecoders", false)) {
            intent.removeExtra("reportDecoders")
            DecoderReport.logAsync()
        }
        val profile = File(filesDir, "relay")
        val emulator = Build.HARDWARE in listOf("ranchu", "goldfish") ||
            Build.MODEL.contains("Emulator", ignoreCase = true) || Build.PRODUCT.startsWith("sdk_")
        val relay = runCatching {
            Relay(if (profile.exists()) profile.readText() else if (emulator) "EMU" else "USB")
        }.getOrNull()
        if (relay == null) {
            setContentView(android.widget.TextView(this).apply {
                text = "Pairing expired or invalid. Run headset.py on your computer."
                textSize = 24f
                gravity = android.view.Gravity.CENTER
            })
            return
        }
        val prefs = getSharedPreferences("layout", MODE_PRIVATE)
        if (intent.getBooleanExtra("resetLayout",false)) {
            prefs.edit().clear().apply()
            intent.removeExtra("resetLayout")
        }
        fun open(workspace: Workspace) = LayoutSession(workspace) { prefs.getString(it, null) }
        val layout = mutableStateOf(open(Workspace.restore(prefs.getString("workspace", null))))
        router = Router(relay, layout.value.workspace) { workspace ->
            layout.value = open(workspace)
            prefs.edit().putString("workspace", workspace.name).apply()
        }
        if (relay.remote) watchNetwork()
        fun persist(session: LayoutSession, id: Int, value: Placement) {
            session.persist(id, value, layout.value) { name, data ->
                prefs.edit().putString(name, data).apply()
            }
        }
        setContent {
            val density = LocalDensity.current.density
            val haloOpen = androidx.compose.runtime.remember {
                androidx.compose.runtime.mutableStateOf(false)
            }
            Subspace {
                SpatialPanel(
                    SubspaceModifier.offset(0.dp, (-465).dp, 48.dp)
                        .width(if (haloOpen.value) 632.dp else 112.dp).height(76.dp)
                ) {
                    HaloBar(
                        expanded = haloOpen.value,
                        screens = names,
                        onToggle = { haloOpen.value = !haloOpen.value },
                        onSelect = { id ->
                            router.promote(id)
                            haloOpen.value = false
                        }
                    )
                }
                val session = layout.value
                for (id in 0..4) key(session, id) {
                    val a = session.initial[id]
                    SpatialPanel(
                        SubspaceModifier.offset(a.x.dp,a.y.dp,a.z.dp)
                            .rotate(Quaternion(a.qx,a.qy,a.qz,a.qw))
                            .width(a.w.dp).height(a.h.dp)
                            .movable(movePolicy = MovePolicy.system(scaleWithDistance=false) { e ->
                                if (e.type == SpatialMoveEventType.End) {
                                    val t = e.pose.translation
                                    val q = e.pose.rotation
                                    persist(session,id,session[id].copy(x=t.x/density,y=t.y/density,z=t.z/density,
                                        qx=q.x,qy=q.y,qz=q.z,qw=q.w))
                                }
                            })
                            .resizable(resizePolicy = ResizePolicy.system { e ->
                                if (e.type == SpatialResizeEventType.End) {
                                    persist(session,id,session[id].copy(w=e.size.width/density,h=e.size.height/density))
                                }
                            })
                    ) {
                        AndroidView(
                            factory = { Feed(it, id, router) },
                            modifier = Modifier.fillMaxSize()
                        )
                    }
                }
            }
        }
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean =
        (::router.isInitialized && router.key(event)) || super.dispatchKeyEvent(event)

    override fun onStart() {
        super.onStart()
        if (::router.isInitialized) router.setForeground(true)
    }

    override fun onStop() {
        if (::router.isInitialized) router.setForeground(false)
        super.onStop()
    }

    override fun onPause() {
        if (::router.isInitialized) router.clear()
        super.onPause()
    }

    override fun onDestroy() {
        callback?.let { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(it) }
        callback = null
        if (::router.isInitialized) router.worker.shutdownNow()
        super.onDestroy()
    }
}

// Identity distinguishes two consecutive selections of the same panel.
private class Selection(val view: Feed, var token: String = "")

private class Router(val relay: Relay, initial: Workspace, val onSwitch: (Workspace) -> Unit) {
    var workspace = initial
        private set

    fun switchTo(next: Workspace) {
        if (workspace == next) return
        generation++
        clear()
        workspace = next
        onSwitch(next)
    }

    @Volatile var saver = false
    private var manualPause = false
    private var foreground = false
    val paused get() = manualPause || !foreground

    fun setForeground(visible: Boolean) {
        if (foreground == visible) return
        foreground = visible
        transition(unavailable)
    }

    fun togglePause() {
        manualPause = !manualPause
        transition(unavailable)
    }
    fun toggleSaver() {
        saver = !saver
        feeds.forEach { it.invalidate() }
    }
    @Volatile var priority = 0
    var scope = PanelScope()
        private set

    fun toggleSolo(id: Int) {
        val previous = scope
        scope = previous.toggle(id)
        priority = id
        generation++
        clear()
        // Keep the selected image and its decoder loop alive when possible.
        feeds.forEach {
            if (previous.includes(it.idNumber) != scope.includes(it.idNumber)) it.restart()
            else it.invalidate()
        }
    }

    fun promote(id:Int) {
        priority = id
        feeds.forEach { it.invalidate() }
    }
    val feeds = mutableSetOf<Feed>()
    @Volatile var generation = 0L
    var unavailable: String? = null

    fun transition(status: String?) {
        generation++
        unavailable = status
        clear()
        feeds.forEach { it.restart() }
    }

    val worker = Executors.newSingleThreadExecutor()
    @Volatile private var current: Selection? = null

    fun clear() {
        val old = current
        current = null
        old?.view?.invalidate()
    }

    fun active(view: Feed) = current?.view === view

    fun click(view: Feed, x: Float, y: Float) {
        clear()
        val session = Selection(view)
        current = session
        view.invalidate()
        send(session, "focus")
        send(session, "click", "$x,$y")
    }

    fun scroll(view: Feed, amount: Int) {
        current?.takeIf { it.view === view }?.let { send(it, "scroll", amount.toString()) }
    }

    fun drop(view: Feed) {
        if (active(view)) clear()
        send(Selection(view), "drop")
    }

    fun key(e: KeyEvent): Boolean {
        val session = current ?: return false
        if (e.isCtrlPressed || e.isMetaPressed || e.isAltPressed) return false
        val erase = e.keyCode == KeyEvent.KEYCODE_DEL
        if (!erase && e.unicodeChar !in 32..126) return false
        if (e.action == KeyEvent.ACTION_DOWN) {
            if (erase) send(session, "backspace")
            else send(session, "type", e.unicodeChar.toChar().toString())
        }
        return true
    }

    private fun send(session: Selection, kind: String, value: String = "") {
        if (worker.isShutdown) return
        val epoch = generation
        if (!scope.allows(session.view.idNumber, paused, unavailable)) return
        worker.execute {
            if (generation != epoch) return@execute
            if (kind != "drop" && current !== session) return@execute
            val c = relay.connection("/input")
            try {
                c.doOutput = true
                c.requestMethod = "POST"
                c.setRequestProperty("Content-Type", "application/json")
                val body = JSONObject().put("id", session.view.idNumber).put("kind", kind)
                    .put("token", session.token).put("value", value)
                c.outputStream.use { it.write(body.toString().toByteArray()) }
                val response = c.inputStream.bufferedReader().use { it.readText() }
                if (kind == "focus") session.token = JSONObject(response).getString("token")
            } catch (_: Exception) {
                session.view.post { if (current === session) clear() }
            } finally {
                c.disconnect()
            }
        }
    }
}

private class Feed(context: Context, val idNumber: Int, val router: Router) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val area = RectF()
    private val unit = resources.displayMetrics.density
    private var loop: java.util.concurrent.ScheduledExecutorService? = null
    private var frame: Bitmap? = null
    private var choosing = false
    private var viewOnly = false
    private val traffic = FrameTraffic()
    private var detail = ""
    private var stats = "Connecting"
    private var started = SystemClock.elapsedRealtime()
    private var count = 0
    private var fps = 0
    private var lastStamp = -1L

    init {
        isFocusableInTouchMode = true
        isFocusable = true
        isClickable = true
        setBackgroundColor(Color.rgb(16,25,37))
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        router.feeds.add(this)
        restart()
    }

    fun restart() {
        loop?.shutdownNow()
        loop = null
        frame = null
        count = 0
        fps = 0
        lastStamp = -1L
        started = SystemClock.elapsedRealtime()
        stats = if (router.paused) "Paused" else router.unavailable ?: "Connecting…"
        invalidate()
        if (!router.scope.allows(idNumber, router.paused, router.unavailable)) return
        val pool = Executors.newSingleThreadScheduledExecutor()
        loop = pool
        val policy = StreamPolicy()
        var failures = 0
        var tag: String? = null
        fun fetch() {
            val requested = SystemClock.elapsedRealtime()
            val c = router.relay.connection("/frame/$idNumber")
            val plan = policy.plan(router.priority == idNumber, router.relay.remote, router.saver)
            c.setRequestProperty("X-Five-Quality",plan.quality)
            tag?.let { c.setRequestProperty("If-None-Match",it) }
            var delay = plan.interval
            var status = 0
            try {
                status = c.responseCode
                if (status == 304 && tag != null) {
                    post {
                        if (loop !== pool) return@post
                        count = 0
                        started = SystemClock.elapsedRealtime()
                        stats = "VIEW • Static  ${started-requested} ms"
                        invalidate()
                        pool.schedule({ fetch() }, delay, TimeUnit.MILLISECONDS)
                    }
                    return
                }
                check(status == 200)
                val stamp = c.getHeaderField("Stamp").toLong()
                require(c.contentLength <= 2_000_000)
                val real = c.getHeaderField("Mode") == "VIEW"
                val stream = object : java.io.FilterInputStream(c.inputStream) {
                    var received = 0
                    override fun read(): Int = super.read().also { if (it >= 0) received++ }
                    override fun read(buffer: ByteArray, offset: Int, length: Int): Int =
                        super.read(buffer, offset, length).also { if (it > 0) received += it }
                }
                val image = stream.use { requireNotNull(BitmapFactory.decodeStream(it)) }
                tag = if (real) c.getHeaderField("ETag") else null
                failures = 0
                policy.record(SystemClock.elapsedRealtime()-requested)
                post {
                    if (loop !== pool) return@post
                    frame = image
                    viewOnly = real
                    if (real && router.active(this)) router.clear()
                    val now = SystemClock.elapsedRealtime()
                    if (stamp != lastStamp) count++
                    lastStamp = stamp
                    if (now - started >= 1000) {
                        fps = (count * 1000L / (now - started)).toInt()
                        started = now
                        count = 0
                    }
                    traffic.record(now, stream.received)
                    detail = "${router.relay.label}  •  ${image.width}×${image.height}"
                    stats = (if (real) "VIEW " else "") + "$fps fps   ${now-requested} ms"
                    invalidate()
                }
            } catch (_: Exception) {
                tag = null
                policy.record(1000)
                failures = minOf(failures+1,5)
                val blocked = status in listOf(301,302,401,403)
                delay = if (blocked) 15000L else minOf(5000L,250L shl failures)
                val reason = when {
                    blocked -> "Check access"
                    status == 503 -> "Source offline"
                    status == 0 -> "Unreachable"
                    else -> "HTTP $status"
                }
                post {
                    if (loop !== pool) return@post
                    if (router.active(this)) router.clear()
                    frame = null
                    count = 0
                    fps = 0
                    started = SystemClock.elapsedRealtime()
                    stats = "$reason • Retry"
                    invalidate()
                }
            } finally {
                c.disconnect()
            }
            post {
                if (loop === pool) pool.schedule({ fetch() }, delay, TimeUnit.MILLISECONDS)
            }
        }
        pool.execute { fetch() }
    }

    override fun onDetachedFromWindow() {
        router.feeds.remove(this)
        loop?.shutdownNow()
        loop = null
        if (router.active(this)) router.clear()
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val bar = 100f * unit
        val w = width.toFloat()
        val h = (height - bar).coerceAtLeast(1f)
        val included = router.scope.includes(idNumber)
        val buttonWidth = w / 4
        val choices = Workspace.values()
        for (i in 0..3) {
            val left = i * buttonWidth
            val label = if (choosing) {
                if (i == 3) "Back" else choices[i].label
            } else when (i) {
                0 -> if (router.saver) "Saver on" else "Saver off"
                1 -> if (router.paused) "Resume" else "Pause all"
                2 -> when {
                    !included -> "Switch"
                    router.scope.solo == idNumber -> "Show all"
                    else -> "Solo"
                }
                else -> router.workspace.label + " ▾"
            }
            val selected = if (choosing) choices.getOrNull(i) == router.workspace
                else (i == 0 && router.saver) || (i == 2 && router.scope.solo == idNumber)
            paint.color = if (selected) Color.rgb(28,97,90) else Color.rgb(33,48,71)
            canvas.drawRoundRect(left+4*unit,56*unit,left+buttonWidth-4*unit,94*unit,7*unit,7*unit,paint)
            paint.textSize = min(15*unit,w/30)
            paint.color = Color.WHITE
            canvas.drawText(label,left+(buttonWidth-paint.measureText(label))/2,80*unit,paint)
        }
        if (choosing) {
            paint.color = Color.rgb(153,181,203)
            paint.textSize = min(16f * unit, w / 25)
            canvas.drawText("Workspace · " + router.workspace.label, 10*unit, 32*unit, paint)
            canvas.drawText("Moves and sizes save automatically", 10*unit, bar + 30*unit, paint)
            if (included && !router.paused) {
                paint.color = Color.rgb(33,48,71)
                canvas.drawRoundRect(8*unit,bar+48*unit,w-8*unit,bar+96*unit,7*unit,7*unit,paint)
                paint.color = Color.WHITE
                canvas.drawText("Drop · test connection", 20*unit, bar + 78*unit, paint)
            }
            return
        }
        if (!included) {
            paint.color = Color.rgb(153,181,203)
            paint.textSize = min(16f * unit, w / 25)
            canvas.drawText(names[idNumber], 9*unit, 26*unit, paint)
            val active = names[requireNotNull(router.scope.solo)]
            val hint = if (router.paused) "All screens paused" else "Solo · $active"
            canvas.drawText(hint, 12*unit, bar + h/2, paint)
            return
        }
        if (frame == null) {
            paint.color = Color.rgb(153,181,203)
            paint.textSize = min(17f * unit, w / 27)
            val center = bar + h/2f - 9*unit
            if (router.paused) {
                canvas.drawText("All screens paused", 12*unit, center, paint)
                return
            }
            canvas.drawText("Waiting for the relay", 16*unit, center, paint)
            val hint = when (router.unavailable) {
                "Wi-Fi sign-in" -> "Sign in to guest Wi-Fi"
                "Offline" -> "Connect Wi-Fi or hotspot"
                else -> if (router.relay.remote) "Check internet and home PC" else "Check home relay or USB"
            }
            if (h >= 65*unit) canvas.drawText(hint, 16*unit, center+26*unit, paint)
        }
        frame?.let {
            val scale = min(w / it.width, h / it.height)
            val dx = (w - it.width * scale) / 2
            val dy = (h - it.height * scale) / 2
            area.set(dx, bar + dy, w - dx, height - dy)
            canvas.drawBitmap(it, null, area, paint)
        }
        paint.color = Color.rgb(153,181,203)
        paint.textSize = min(13f * unit,w/31)
        if (frame != null) {
            val rate = traffic.kbps(SystemClock.elapsedRealtime())
            canvas.drawText("$detail  •  $rate kbps",9*unit,46*unit,paint)
        }
        paint.color = if (router.priority == idNumber) Color.rgb(102,227,203) else Color.WHITE
        paint.textSize = min(16f * unit, w / 25)
        canvas.drawText("${names[idNumber]}   $stats", 9*unit, 26*unit, paint)

        if (router.active(this)) {
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = 5*unit
            canvas.drawRect(0f,0f,w,height.toFloat(),paint)
            paint.style = Paint.Style.FILL
        }
    }

    override fun onTouchEvent(e: MotionEvent): Boolean {
        if (e.actionMasked == MotionEvent.ACTION_UP) {
            if (choosing) {
                choosing = false
                invalidate()
                if (e.y in 54*unit..98*unit && width > 0 && e.x >= 0) {
                    Workspace.values().getOrNull((4 * e.x / width).toInt())?.let(router::switchTo)
                } else if (e.y in 148*unit..196*unit && e.x in 8*unit..(width-8*unit) &&
                    !router.paused && router.scope.includes(idNumber)) router.drop(this)
            } else if (e.y in 54*unit..98*unit) {
                when {
                    e.x < width / 4f -> router.toggleSaver()
                    e.x < width / 2f -> router.togglePause()
                    e.x < width * .75f -> router.toggleSolo(idNumber)
                    else -> { router.clear(); choosing = true; invalidate() }
                }
            }
            else if (e.y < 100*unit) router.clear()
            else if (frame == null) router.clear()
            else if (viewOnly) {
                router.clear()
                router.promote(idNumber)
            }
            else if (frame != null && area.contains(e.x,e.y)) {
                router.promote(idNumber)
                requestFocus()
                router.click(this,(e.x-area.left)/area.width(),(e.y-area.top)/area.height())
            }
            performClick()
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    override fun onKeyDown(code: Int, e: KeyEvent): Boolean =
        (router.active(this) && router.key(e)) || super.onKeyDown(code,e)

    override fun onGenericMotionEvent(e: MotionEvent): Boolean {
        if (e.actionMasked == MotionEvent.ACTION_SCROLL) {
            val delta = e.getAxisValue(MotionEvent.AXIS_VSCROLL)
            if (delta != 0f) router.scroll(this, if (delta > 0) -1 else 1)
            return true
        }
        return super.onGenericMotionEvent(e)
    }
}
