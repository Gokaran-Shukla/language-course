import java.util.*;
class words { public static void main(String[] a) { HashMap<String, Long> c = new HashMap<>(); long s = 42; for (int i = 0; i < 2000000; i++) { s = (s * 1103515245 + 12345) % 2147483648L; c.merge("w" + s / 65536 % 5000, 1L, Long::sum); } System.out.println(c.size() + " " + Collections.max(c.values())); } }
