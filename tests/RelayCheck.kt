import dev.five.Relay
fun main() {
    val remote=Relay("https://desk.example.org\nsample-id\nsample-secret\nsample-viewer")
    for(i in 0..4) {
        val c=remote.connection("/frame/$i")
        check(c.url.toString()=="https://desk.example.org/frame/$i")
        check(c.getRequestProperty("X-Five-Key")=="sample-viewer")
        check(c.getRequestProperty("CF-Access-Client-Secret")=="sample-secret")
        check(!c.instanceFollowRedirects)
    }
    check(runCatching { Relay("http://desk.example.org") }.isFailure)
    check(runCatching { remote.connection("/share/0") }.isFailure)
    check(Relay("EMU").connection("/input").url.host=="10.0.2.2")
    val local=Relay("USB")
    for(i in 0..4) {
        val c=local.connection("/frame/$i")
        check(c.getRequestProperty("X-Five-Key")==null)
        check(c.responseCode==200 && c.contentType=="image/jpeg")
        check(c.inputStream.use { it.readBytes().size }>1000)
        c.disconnect()
    }
    println("Relay checks passed")
}
