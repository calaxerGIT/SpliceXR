import dev.five.PanelScope

fun main() {
    val ids = 0..4
    val all = PanelScope()
    for (first in ids) {
        val one = all.toggle(first)
        check(ids.filter(one::includes) == listOf(first))
        check(one.toggle(first) == all)
        for (second in ids) {
            val next = one.toggle(second)
            for (paused in listOf(true, false)) {
                for (status in listOf(null, "Offline", "Wi-Fi sign-in")) {
                    val expected = when {
                        paused || status != null -> emptyList()
                        first == second -> ids.toList()
                        else -> listOf(second)
                    }
                    check(ids.filter { next.allows(it, paused, status) } == expected)
                }
            }
        }
    }
    check(runCatching { all.toggle(5) }.isFailure)
    println("All 150 Solo routing combinations passed")
}
