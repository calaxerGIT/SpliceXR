import dev.five.*
import kotlin.math.abs

fun main() {
    val store = mutableMapOf<String, String>()
    fun open(w: Workspace) = LayoutSession(w, store::get)
    check(Workspace.restore(null) == Workspace.WORK)
    check(Workspace.restore("unknown") == Workspace.WORK)
    val legacy = Placement.restore(2, null).copy(x = 17f)
    store["panel2"] = legacy.encoded()
    check(open(Workspace.WORK)[2] == legacy)
    store.clear()
    val old = open(Workspace.WORK)
    for (w in Workspace.values()) {
        check(Workspace.restore(w.name) == w)
        val session = open(w)
        for (i in 0..4) {
            val a = session.initial[i]
            for (j in 0 until i) {
                val b = session.initial[j]
                check(abs(a.x-b.x) >= (a.w+b.w)/2 || abs(a.y-b.y) >= (a.h+b.h)/2)
            }
            val moved = a.copy(z = 20f + w.ordinal * 10 + i, qz = .6f, qw = .8f)
            session.persist(i, moved, session) { k,v -> store[k] = v }
            val resized = session[i].copy(w = a.w + 50)
            session.persist(i, resized, session) { k,v -> store[k] = v }
            check(session.initial[i] == a && open(w)[i] == moved.copy(w = a.w + 50))
        }
    }
    check(store.size == 15)
    for (w in Workspace.values()) for (i in 0..4) check(open(w)[i].z == 20f + w.ordinal * 10 + i)
    old.persist(0, old[0], open(Workspace.WORK)) { _,_ -> error("late event") }
    store["music.panel0"] = "bad"
    check(open(Workspace.MUSIC)[0] == Workspace.MUSIC.startingPanel(0))
    println("Workspace migration, spacing, isolation, restore and stale events passed")
}
