package dev.splice.moon;

/** One session. Input and drain callbacks run on different threads. */
final class DecodeStats {
    private long startUs, missing, rejected, delayUs, outputs;
    private int last;
    private boolean seen;

    DecodeStats(long nowUs) { startUs = nowUs; }

    synchronized void picture(int frame) {
        int step = frame - last; // signed modular difference handles rollover
        if (seen && step <= 0) return;
        if (seen) missing += step - 1L;
        last = frame;
        seen = true;
    }

    synchronized void reject() { rejected++; }

    synchronized void decoded(long ptsUs, long nowUs) {
        delayUs += nowUs - ptsUs;
        outputs++;
    }

    synchronized String sample(long nowUs) {
        long elapsed = nowUs - startUs;
        if (elapsed < 1_000_000) return null;
        String delay = outputs == 0 ? "—" : delayUs / outputs / 1000 + " ms";
        String line = "View only · " + Math.round(outputs * 1e6 / elapsed)
                + " decoded fps · avg " + delay + "\nDrops · " + missing
                + " missing · " + rejected + " rejected";
        startUs = nowUs;
        outputs = delayUs = 0;
        return line;
    }
}
