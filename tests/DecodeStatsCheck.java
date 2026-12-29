package dev.splice.moon;

public class DecodeStatsCheck {
    public static void main(String[] args) {
        DecodeStats s = new DecodeStats(0);
        for (int i = 0; i < 30; i++) {
            s.picture(Integer.MAX_VALUE - 5 + i);
            s.decoded(i * 33000L, i * 33000L + 7000);
        }
        s.picture(Integer.MAX_VALUE - 5 + 32);
        s.reject();
        if (s.sample(999999) != null) throw new AssertionError();
        String live = s.sample(1000000);
        String idle = s.sample(2000000);
        System.out.println(live + "\n" + idle);
        if (!live.contains("30 decoded fps · avg 7 ms") ||
            !live.contains("2 missing · 1 rejected") ||
            !idle.contains(" 0 decoded fps · avg —") ||
            !idle.contains("2 missing · 1 rejected")) throw new AssertionError();
    }
}
