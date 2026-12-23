// Headless batch autorouting with Freerouting 1.9.0's own engine (board stages 1-4).
//
// Freerouting 1.9.0's command line always builds its GUI (MainApplication.main asks AWT for the screen size
// before it looks at -de/-do), so with -Djava.awt.headless=true it stops with a HeadlessException, and without
// it it opens windows. This file drives the same classes the GUI's batch autorouter uses, with no window:
// DsnFile.read into a BoardHandlingHeadless, then BatchAutorouter passes on a BoardHandling whose GUI parts are
// stubs, then SpecctraSesFileWriter.write. Run it as a single-file program (Java 17, no javac needed):
//
//   java -Djava.awt.headless=true -cp freerouting-1.9.0.jar FrRoute.java in.dsn out.ses <passes>
//        [via_costs=N] [nopref] [cost=LAYER:FACTOR] [fanout=REF,REF] [ignored net class ...]
//
// It runs one pass at a time (the pass number still sets the rip-up cost, as in the GUI), prints the number of
// unrouted connections after each pass, writes out.ses after every pass that is no worse than the best so far and stops early when
// nothing is left. nopref: no preferred direction per layer (BatchAutorouter's own switch). fanout=REF,...:
// before the passes, Freerouting's own fan-out (RoutingBoard.fanout, what the GUI's fanout pass does for every
// SMD part) for the SMD pins of these parts only. cost=LAYER:FACTOR: multiply that layer's trace costs (layer
// index in the DSN, 0 = F.Cu) by FACTOR. Power layers (the DSN's planes) are never routed on. It changes nothing
// but out.ses. Progress lines go to stdout.
import app.freerouting.autoroute.BatchAutorouter;
import app.freerouting.board.BoardObserverAdaptor;
import app.freerouting.board.Item;
import app.freerouting.board.Pin;
import app.freerouting.board.ItemIdNoGenerator;
import app.freerouting.board.RoutingBoard;
import app.freerouting.board.TestLevel;
import app.freerouting.designforms.specctra.DsnFile;
import app.freerouting.designforms.specctra.SpecctraSesFileWriter;
import app.freerouting.interactive.BoardHandling;
import app.freerouting.interactive.BoardHandlingHeadless;
import app.freerouting.interactive.InteractiveActionThread;
import app.freerouting.interactive.RatsNest;
import app.freerouting.interactive.ScreenMessages;
import app.freerouting.rules.NetClass;

import javax.swing.JLabel;
import java.io.FileInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.util.Locale;

// (single-file source mode runs the first class in the file: FrRoute)

public class FrRoute {
    static void set(Object o, Class<?> c, String name, Object v) throws Exception {
        Field f = c.getDeclaredField(name);
        f.setAccessible(true);
        f.set(o, v);
    }

    public static void main(String[] a) throws Exception {
        String dsn = a[0], ses = a[1];
        int passes = Integer.parseInt(a[2]);
        BoardHandlingHeadless hh = new BoardHandlingHeadless(Locale.ENGLISH, false, 0.0f);
        DsnFile.ReadResult r = DsnFile.read(new FileInputStream(dsn), hh, new BoardObserverAdaptor(),
                new ItemIdNoGenerator(), TestLevel.RELEASE_VERSION);
        System.out.println("read " + dsn + ": " + r);
        RoutingBoard board = hh.get_routing_board();
        int viaCosts = -1;
        boolean pref = true;
        java.util.Set<String> fan = new java.util.HashSet<>();
        java.util.Map<Integer, Double> cost = new java.util.HashMap<>();
        for (int i = 3; i < a.length; i++) {
            if (a[i].startsWith("via_costs=")) {
                viaCosts = Integer.parseInt(a[i].substring(10));
                continue;
            }
            if (a[i].startsWith("fanout=")) {
                fan.addAll(java.util.Arrays.asList(a[i].substring(7).split(",")));
                continue;
            }
            if (a[i].startsWith("cost=")) {
                String[] kv = a[i].substring(5).split(":");
                cost.put(Integer.parseInt(kv[0]), Double.parseDouble(kv[1]));
                continue;
            }
            if (a[i].equals("nopref")) {
                pref = false;
                continue;
            }
            for (int k = 0; k < board.rules.net_classes.count(); k++) {
                NetClass nc = board.rules.net_classes.get(k);
                if (nc.get_name().equals(a[i])) {
                    nc.is_ignored_by_autorouter = true;
                    System.out.println("ignoring net class " + a[i]);
                }
            }
        }
        Field uf = sun.misc.Unsafe.class.getDeclaredField("theUnsafe");
        uf.setAccessible(true);
        sun.misc.Unsafe u = (sun.misc.Unsafe) uf.get(null);
        Quiet q = (Quiet) u.allocateInstance(Quiet.class);
        set(q, BoardHandlingHeadless.class, "board", board);
        set(q, BoardHandlingHeadless.class, "settings", hh.settings);
        set(q, BoardHandlingHeadless.class, "locale", Locale.ENGLISH);
        set(q, BoardHandlingHeadless.class, "activityReplayFile", hh.activityReplayFile);
        set(q, BoardHandling.class, "screen_messages",
                new ScreenMessages(new Printer(), new JLabel(), new JLabel(), new JLabel(), Locale.ENGLISH));
        System.out.println("via costs " + q.settings.autoroute_settings.get_via_costs()
                + (viaCosts >= 0 ? " -> " + viaCosts : " (default)") + "; preferred directions " + pref);
        if (viaCosts >= 0) q.settings.autoroute_settings.set_via_costs(viaCosts);
        var as = q.settings.autoroute_settings;
        for (var e : cost.entrySet()) {
            int l = e.getKey();
            as.set_preferred_direction_trace_costs(l, as.get_preferred_direction_trace_costs(l) * e.getValue());
            as.set_against_preferred_direction_trace_costs(l,
                    as.get_against_preferred_direction_trace_costs(l) * e.getValue());
        }
        StringBuilder ls = new StringBuilder("layers routed on:");
        for (int l = 0; l < board.get_layer_count(); l++)
            ls.append(" ").append(board.layer_structure.arr[l].name).append(as.get_layer_active(l) ? "" : "(off)")
              .append(String.format(Locale.ROOT, " %.1f/%.1f", as.get_preferred_direction_trace_costs(l),
                      as.get_against_preferred_direction_trace_costs(l)));
        System.out.println(ls);
        System.out.println("unrouted before: " + new RatsNest(board, Locale.ENGLISH).incomplete_count());
        long t0 = System.currentTimeMillis();
        if (!fan.isEmpty()) {
            Job fj = new Job(q, pref);
            int n = 0, ok = 0;
            for (Item it : new java.util.ArrayList<Item>(board.get_items())) {
                if (!(it instanceof Pin) || it.first_layer() != it.last_layer() || it.net_count() == 0) continue;
                if (it.get_component_no() <= 0 || !fan.contains(board.components.get(it.get_component_no()).name)) continue;
                n++;
                Object res = board.fanout((Pin) it, q.settings, 100, fj, null);
                if (String.valueOf(res).equals("ROUTED")) ok++;
            }
            System.out.println("fanout " + fan + ": " + ok + " of " + n + " pins; unrouted "
                    + new RatsNest(board, Locale.ENGLISH).incomplete_count() + ", " + (System.currentTimeMillis() - t0) / 1000 + " s");
        }
        int best = Integer.MAX_VALUE;
        for (int pass = 1; pass <= passes; pass++) {
            q.settings.autoroute_settings.set_start_pass_no(pass);
            q.settings.autoroute_settings.set_stop_pass_no(pass);
            Job job = new Job(q, pref);
            job.go();
            int left = new RatsNest(board, Locale.ENGLISH).incomplete_count();
            System.out.println("pass " + pass + ": unrouted " + left + ", " + (System.currentTimeMillis() - t0) / 1000
                    + " s");
            System.out.flush();
            if (left <= best) {                     // keep the best pass, not the last one
                best = left;
                File tmp = new File(ses + ".tmp");
                boolean ok = SpecctraSesFileWriter.write(board, new FileOutputStream(tmp), "route");
                if (ok) tmp.renameTo(new File(ses));
                System.out.println("  kept pass " + pass);
            }
            if (left == 0) break;
        }
        System.out.println("autorouter finished after " + (System.currentTimeMillis() - t0) / 1000 + " s -> " + ses);
    }
}

class Quiet extends BoardHandling {
    Quiet() { super(null, Locale.ENGLISH, false, 0.0f); }   // never run: the instance comes from Unsafe
    @Override public void repaint() { }
    @Override public void repaint(java.awt.Rectangle r) { }
}

class Printer extends JLabel {
    private long last = 0;
    @Override public void setText(String s) {
        long now = System.currentTimeMillis();
        if (s != null && !s.isEmpty() && now - last > 5000) {
            System.out.println("  " + s);
            System.out.flush();
            last = now;
        }
    }
}

class Job extends InteractiveActionThread {
    boolean done;
    final boolean pref;
    Job(BoardHandling h, boolean pref) { super(h); this.pref = pref; }
    @Override protected void thread_action() {
        BatchAutorouter ba = new BatchAutorouter(this, true, pref, 100, hdlg.get_routing_board());
        done = ba.autoroute_passes(false);
        hdlg.get_routing_board().finish_autoroute();
    }
    void go() { thread_action(); }
}
