package evim.baslatici;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.IBinder;
import android.os.SystemClock;
import android.provider.Settings;

/** Dakikada bir bakar: Tailscale ya da kamera programi 3 bakista da yoksa yeniden acar (en cok 10 dakikada bir). */
public class Bekci extends Service {
    private final Handler el = new Handler();
    private volatile boolean bakiyor;
    private int yokTs, yokKam;
    private long son;
    private boolean acikti;

    static void baslat(Context c) {
        try { c.startForegroundService(new Intent(c, Bekci.class)); } catch (Exception e) { /* */ }
    }

    private final Runnable tur = new Runnable() {
        @Override public void run() {
            el.postDelayed(this, 60000);
            if (bakiyor) return;
            bakiyor = true;
            new Thread(new Runnable() {
                @Override public void run() {
                    final boolean ts = Is.tailscale(), kam = Is.kamera();
                    el.post(new Runnable() { @Override public void run() { bakiyor = false; karar(ts, kam); } });
                }
            }).start();
        }
    };

    private void karar(boolean ts, boolean kam) {
        yokTs = ts ? 0 : yokTs + 1;
        yokKam = kam ? 0 : yokKam + 1;
        bildir(ts, kam);
        long t = SystemClock.elapsedRealtime();
        if (yokTs < 3 && yokKam < 3 || son != 0 && t - son < 600000) return;
        if (!Settings.canDrawOverlays(this)) return;      // izin yoksa arkadan uygulama acilamaz
        son = t;
        Is.yaz(this, (yokTs >= 3 ? "Tailscale " : "") + (yokKam >= 3 ? "Kamera programı " : "") + "kapalıydı, açıldı");
        startActivity(new Intent(this, Ana.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("onar", (yokTs >= 3 ? 1 : 0) + (yokKam >= 3 ? 2 : 0)));
        yokTs = yokKam = 0;
    }

    private void bildir(boolean ts, boolean kam) {
        if (ts && kam && acikti) return;
        acikti = ts && kam;
        ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).notify(1, bildirim(acikti ? "Kameralar çalışıyor" : !ts ? "Tailscale kapalı" : "Kamera programı kapalı"));
    }

    private Notification bildirim(String s) {
        return new Notification.Builder(this, "bekci").setSmallIcon(R.drawable.simge).setContentTitle("Evim Başlatıcı").setContentText(s).setOngoing(true).setShowWhen(false)
            .setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, Ana.class), 0)).build();
    }

    @Override public int onStartCommand(Intent i, int f, int n) { return START_STICKY; }

    @Override public void onCreate() {
        NotificationChannel k = new NotificationChannel("bekci", "Bekçi", NotificationManager.IMPORTANCE_MIN);
        ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(k);
        startForeground(1, bildirim("Bakılıyor"));
        el.postDelayed(tur, 120000);
    }

    @Override public void onDestroy() { el.removeCallbacksAndMessages(null); }

    @Override public IBinder onBind(Intent i) { return null; }
}
