package dev.five

data class Plan(val quality: String, val interval: Long)

class StreamPolicy {
    private var level = 1
    private var fast = 0
    fun record(ms: Long) {
        if (ms > 450) {
            level = 0
            fast = 0
        } else if (ms > 240) {
            level = minOf(1,level)
            fast = 0
        } else if (ms < 155) {
            if (++fast >= 4) {
                level = minOf(2,level+1)
                fast = 0
            }
        } else fast = 0
    }
    fun plan(priority: Boolean, remote: Boolean, saver: Boolean = false): Plan = when {
        saver && priority -> Plan("economy", 400)
        saver -> Plan("preview", 1500)
        !priority -> Plan("preview", if (remote) 650 else 250)
        level == 0 -> Plan("economy", 320)
        level == 1 -> Plan("mobile", if (remote) 170 else 90)
        else -> Plan("full", if (remote) 110 else 55)
    }
}

data class Placement(val x:Float,val y:Float,val z:Float,val w:Float,val h:Float,
                     val qx:Float=0f,val qy:Float=0f,val qz:Float=0f,val qw:Float=1f) {
    fun encoded() = listOf(x,y,z,w,h,qx,qy,qz,qw).joinToString(",")
    companion object {
        fun restore(id:Int, raw:String?, fallback: Placement? = null):Placement {
            val v = raw?.split(",")?.mapNotNull { it.toFloatOrNull() }
            if(v != null && v.size==9 && v.all{it.isFinite()} && v[3]>0 && v[4]>0 &&
                v.drop(5).sumOf{(it*it).toDouble()} in 0.98..1.02)
                return Placement(v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8])
            if (fallback != null) return fallback
            return if(id==4) Placement(642f,0f,0f,320f,664f)
            else Placement(if(id%2==0) -472f else 152f,if(id<2) 206f else -206f,0f,600f,386f)
        }
    }
}

// JPEG body bytes only. A monotonic clock avoids jumps during network changes.
class FrameTraffic {
    private val observations = java.util.ArrayDeque<Pair<Long,Int>>()
    var totalBytes = 0L
        private set

    fun record(now: Long, bytes: Int) {
        require(bytes >= 0)
        totalBytes += bytes
        observations.addLast(now to bytes)
        trim(now)
    }

    private fun trim(now: Long) {
        while (observations.isNotEmpty() && observations.first.first <= now - 5000L) {
            observations.removeFirst()
        }
    }

    fun kbps(now: Long): Long {
        trim(now)
        return observations.sumOf { it.second.toLong() } * 8 / 5000
    }
}

// Local to one viewer. Solo never overrides a pause or a connectivity gate.
data class PanelScope(val solo: Int? = null) {
    init { require(solo == null || solo in 0..4) }

    fun toggle(id: Int) = PanelScope(if (solo == id) null else id)
    fun includes(id: Int) = solo == null || solo == id
    fun allows(id: Int, paused: Boolean, unavailable: String?) =
        !paused && unavailable == null && includes(id)
}
