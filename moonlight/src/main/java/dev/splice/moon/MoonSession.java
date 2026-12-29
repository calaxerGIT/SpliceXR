package dev.splice.moon;

import java.util.Timer;
import java.util.TimerTask;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** One panel attempt. Serialize cleanup behind setup, even for synchronous callbacks. */
final class MoonSession {
    private enum Phase { READY, PAIRING, STARTING, STARTED, FAILED }
    private Phase phase = Phase.READY;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Runnable release;
    private final Runnable timeout;
    private Timer timer;
    private Runnable cancelCall;
    private Runnable stop;
    private boolean closed;

    MoonSession(Runnable release, Runnable timeout) {
        this.release = release;
        this.timeout = timeout;
    }

    synchronized void execute(Runnable setup) {
        if (!closed) worker.execute(setup);
    }

    synchronized boolean beginPairing(long millis) {
        if (closed || phase != Phase.READY) return false;
        phase = Phase.PAIRING;
        timer = new Timer("Moon pairing", true);
        timer.schedule(new TimerTask() {
            @Override public void run() { expire(); }
        }, millis);
        return true;
    }

    // A call may start just after close, or still be reading its response body.
    synchronized void trackCall(Runnable cancel) {
        if (closed) cancel.run();
        else cancelCall = cancel;
    }

    private synchronized void expire() {
        if (!closed && phase == Phase.PAIRING) {
            close();
            timeout.run();
        }
    }

    synchronized boolean endPairing() {
        if (closed) return false;
        timer.cancel();
        cancelCall = null;
        phase = Phase.READY;
        return true;
    }

    synchronized boolean starting(Runnable stop) {
        if (closed || phase != Phase.READY) return false;
        this.stop = stop;
        phase = Phase.STARTING;
        return true;
    }

    synchronized void started() { resolve(Phase.STARTED); }
    synchronized void failed() { resolve(Phase.FAILED); }

    private void resolve(Phase result) {
        if (phase != Phase.STARTING) return;
        phase = result;
        if (closed) cleanup();
    }

    synchronized void close() {
        if (closed) return;
        closed = true;
        if (timer != null) timer.cancel();
        if (cancelCall != null) cancelCall.run();
        if (phase != Phase.STARTING) cleanup();
    }

    private void cleanup() {
        Runnable disconnect = phase == Phase.STARTED ? stop : null;
        worker.execute(() -> {
            try {
                if (disconnect != null) disconnect.run();
            } finally {
                release.run();
            }
        });
        worker.shutdown();
    }

    boolean awaitTermination(long millis) throws InterruptedException {
        return worker.awaitTermination(millis, TimeUnit.MILLISECONDS);
    }
}
