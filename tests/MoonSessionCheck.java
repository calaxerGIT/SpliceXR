package dev.splice.moon;

import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public final class MoonSessionCheck {
    private final List<String> events = new CopyOnWriteArrayList<>();
    private final CountDownLatch expired = new CountDownLatch(1);
    private final MoonSession session = new MoonSession(() -> events.add("release"), expired::countDown);

    private static void check(boolean condition) {
        if (!condition) throw new AssertionError();
    }

    private void expect(String... expected) throws InterruptedException {
        check(session.awaitTermination(3000));
        if (!events.equals(List.of(expected))) throw new AssertionError(events);
    }

    private void connection(boolean early, boolean success, boolean twice) throws InterruptedException {
        check(session.starting(() -> events.add("stop")));
        if (early) {
            session.close();
            check(!session.awaitTermination(30));
            check(events.isEmpty());
        }
        if (success) session.started();
        else session.failed();
        if (!early || twice) session.close();
        if (twice && !early) session.close();
        if (success) expect("stop", "release");
        else expect("release");
    }

    private void pairing(boolean timeout) throws InterruptedException {
        CountDownLatch waiting = new CountDownLatch(1);
        CountDownLatch cancelled = new CountDownLatch(1);
        session.execute(() -> {
            check(session.beginPairing(timeout ? 50 : 120000));
            session.trackCall(() -> {
                events.add("cancel");
                cancelled.countDown();
            });
            waiting.countDown();
            try {
                check(cancelled.await(3, TimeUnit.SECONDS));
                check(!session.endPairing());
                events.add("returned");
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
        });
        check(waiting.await(3, TimeUnit.SECONDS));
        if (timeout) check(expired.await(3, TimeUnit.SECONDS));
        else session.close();
        expect("cancel", "returned", "release");
        check((expired.getCount() == 0) == timeout);
        check(!session.starting(() -> {}));
    }

    public static void main(String[] args) throws InterruptedException {
        new MoonSessionCheck().connection(true, true, false);
        new MoonSessionCheck().connection(true, false, false);
        new MoonSessionCheck().connection(false, false, false);
        new MoonSessionCheck().connection(false, true, false);
        new MoonSessionCheck().connection(false, true, true);
        new MoonSessionCheck().pairing(true);
        new MoonSessionCheck().pairing(false);
        System.out.println("7 MoonSession checks passed");
    }
}
