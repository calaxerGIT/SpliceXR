package dev.five

enum class Workspace(val label: String, private val prefix: String) {
    // Keep the original keys so existing headset layouts open as Work.
    WORK("Work", ""), MUSIC("Music", "music."), FOCUS("Focus", "focus.");

    fun panelKey(id: Int): String {
        require(id in 0..4)
        return "${prefix}panel$id"
    }

    fun startingPanel(id: Int): Placement = when (this) {
        WORK -> Placement.restore(id, null)
        MUSIC -> when (id) {
            0 -> Placement(-160f, 140f, 0f, 1220f, 600f)
            4 -> Placement(630f, 0f, 0f, 320f, 700f)
            else -> Placement(-570f + (id - 1) * 410f, -320f, 0f, 400f, 290f)
        }
        FOCUS -> when (id) {
            0 -> Placement(0f, 0f, 0f, 900f, 620f)
            4 -> Placement(635f, 0f, 0f, 330f, 680f)
            else -> Placement(-655f, (2 - id) * 275f, 0f, 370f, 260f)
        }
    }

    companion object {
        fun restore(name: String?) = values().firstOrNull { it.name == name } ?: WORK
    }
}

// Each switch gets a fresh session, including a quick Work -> Music -> Work.
class LayoutSession(val workspace: Workspace, read: (String) -> String?) {
    private val saved = Array(5) { id ->
        val raw = read(workspace.panelKey(id))
        Placement.restore(id, raw, workspace.startingPanel(id))
    }
    val initial = saved.toList()

    operator fun get(id: Int) = saved[id]

    fun persist(id: Int, value: Placement, active: LayoutSession, write: (String, String) -> Unit) {
        if (active !== this) return
        saved[id] = value
        write(workspace.panelKey(id), value.encoded())
    }
}
