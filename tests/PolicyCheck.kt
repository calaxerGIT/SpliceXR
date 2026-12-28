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
    val policy=StreamPolicy()
    repeat(4){policy.record(25)}
    for(remote in listOf(false,true)) {
        check(policy.plan(true,remote,true)==Plan("economy",400))
        check(policy.plan(false,remote,true)==Plan("preview",1500))
        check(policy.plan(true,remote,false).quality=="full")
    }
    val meter=FrameTraffic()
    meter.record(0,100_000)
    meter.record(3000,50_000)
    check(meter.kbps(4999)==240L)
    check(meter.kbps(5000)==80L)
    check(meter.kbps(8000)==0L)
    check(meter.totalBytes==150_000L)
    println("Placement and policy checks passed")
}
