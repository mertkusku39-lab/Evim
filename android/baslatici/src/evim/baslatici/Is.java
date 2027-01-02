package evim.baslatici;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.provider.Settings;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.text.SimpleDateFormat;
import java.util.Collections;
import java.util.Date;
import java.util.Locale;

/** Ortak isler: Tailscale ve Termux acik mi, acmak, kisa kayit. */
final class Is {
    static final String TS = "com.tailscale.ipn", TX = "com.termux";

    private Is() { }

    static SharedPreferences ayar(Context c) { return c.getSharedPreferences("evim", Context.MODE_PRIVATE); }

    static int acilisNo(Context c) { return Settings.Global.getInt(c.getContentResolver(), Settings.Global.BOOT_COUNT, 0); }

    /** Tailscale'in adresi (100.64.0.0/10) bir ag kartinda duruyor mu. */
    static boolean tailscale() {
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces()))
                for (InetAddress a : Collections.list(n.getInetAddresses()))
                    if (a instanceof Inet4Address) {
                        byte[] b = a.getAddress();
                        if (b[0] == 100 && (b[1] & 0xC0) == 64) return true;
                    }
        } catch (Exception e) { /* ag yok */ }
        return false;
    }

    /** Kamera programi (go2rtc) bu telefonda 1984 kapisini dinler. Ana is parcaciginda cagrilmaz. */
    static boolean kamera() {
        Socket s = new Socket();
        try {
            s.connect(new InetSocketAddress("127.0.0.1", 1984), 3000);
            return true;
        } catch (Exception e) {
            return false;
        } finally {
            try { s.close(); } catch (Exception e) { /* */ }
        }
    }

    static boolean ac(Context c, String paket) {
        Intent i = c.getPackageManager().getLaunchIntentForPackage(paket);
        if (i == null) return false;
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try { c.startActivity(i); return true; } catch (Exception e) { return false; }
    }

    static void eve(Context c) {
        c.startActivity(new Intent(c, Ana.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    static synchronized void yaz(Context c, String s) {
        String k = new SimpleDateFormat("dd.MM HH:mm", new Locale("tr")).format(new Date()) + "  " + s + "\n" + ayar(c).getString("kayit", "");
        String[] L = k.split("\n");
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < L.length && i < 12; i++) b.append(L[i]).append("\n");
        ayar(c).edit().putString("kayit", b.toString()).apply();
    }
}
