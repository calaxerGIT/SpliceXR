import dev.five.*
fun main() {
    for(id in 0..4) {
        val a=Placement.restore(id,null)
        val b=a.copy(x=87.5f,z=-220.5f,w=908f,h=514f)
        check(Placement.restore(id,b.encoded())==b)
        check(Placement.restore(id,"corrupt")==a)
        check(Placement.restore(id,b.copy(x=Float.NaN).encoded())==a)
    }
    for(remote in listOf(true,false)) {
        val s=StreamPolicy()
        check(s.plan(true,remote).quality=="mobile")
        repeat(4){s.record(80)}
        check(s.plan(true,remote).quality=="full")
        check(s.plan(false,remote).quality=="preview")
        check(s.plan(true,remote).interval<s.plan(false,remote).interval)
        s.record(680)
        check(s.plan(true,remote).quality=="economy")
        repeat(3){s.record(30)}
        check(s.plan(true,remote).quality=="economy")
        s.record(100)
        check(s.plan(true,remote).quality=="mobile")
    }
    println("Placement and policy checks passed")
}
