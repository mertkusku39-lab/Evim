package evim.baslatici;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.PowerManager;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.AdapterView;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.GridView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextClock;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Koy telefonunun ana ekrani. Android ana ekrani her acilista kendisi baslatir; biz de oradan Tailscale ve Termux'u acariz. */
public class Ana extends Activity {
    private final Handler el = new Handler();
    private TextView durum, kayit;
    private LinearLayout izinler;
    private GridView izgara;
    private List<ResolveInfo> uyg = new ArrayList<ResolveInfo>();
    private boolean gorunur;
    private int adim;          // 0 bos, 1 Tailscale acilacak, 2 Termux acilacak, 3 eve donulecek
    private boolean termuxta;

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED | WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON);
        kur();
        Bekci.baslat(this);
        int no = Is.acilisNo(this);
        boolean ilk = Is.ayar(this).getInt("acilis", -1) != no;
        int onar = getIntent().getIntExtra("onar", 0);
        getIntent().removeExtra("onar");
        if (ilk) {
            Is.ayar(this).edit().putInt("acilis", no).apply();
            if (Settings.canDrawOverlays(this)) {       // izinler verilmeden (ilk kurulum) kendiliginden baslatma
                Is.yaz(this, "Telefon açıldı, programlar başlatılıyor");
                basla(8000, 3);
            }
        } else if (onar > 0) basla(500, onar);
    }

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        int onar = i.getIntExtra("onar", 0);
        if (onar > 0) basla(500, onar);
    }

    /** ne: 1 Tailscale, 2 Termux, 3 ikisi. Aradaki sureler yavas telefona gore. */
    private void basla(long bekle, int ne) {
        el.removeCallbacks(sira);
        adim = (ne & 1) != 0 ? 1 : 2;
        termuxta = (ne & 2) != 0;
        KeyguardManager km = (KeyguardManager) getSystemService(KEYGUARD_SERVICE);
        if (km.isKeyguardLocked()) km.requestDismissKeyguard(this, new KeyguardManager.KeyguardDismissCallback() { });
        el.postDelayed(sira, bekle);
    }

    private final Runnable sira = new Runnable() {
        @Override public void run() {
            if (adim == 1) {
                Is.ac(Ana.this, Is.TS);
                adim = termuxta ? 2 : 3;
                el.postDelayed(this, 8000);
            } else if (adim == 2) {
                Is.ac(Ana.this, Is.TX);
                adim = 3;
                el.postDelayed(this, 25000);      // Termux oturumu acilsin, kamera programi baslasin
            } else if (adim == 3) {
                adim = 0;
                if (!gorunur) Is.eve(Ana.this);
            }
        }
    };

    private final Runnable tazele = new Runnable() {
        @Override public void run() {
            el.postDelayed(this, 5000);
            new Thread(new Runnable() {
                @Override public void run() {
                    final boolean ts = Is.tailscale(), kam = Is.kamera();
                    el.post(new Runnable() { @Override public void run() { yaz(ts, kam); } });
                }
            }).start();
        }
    };

    private void yaz(boolean ts, boolean kam) {
        durum.setText((ts ? "✓ Tailscale açık" : "✗ Tailscale kapalı") + "\n" + (kam ? "✓ Kamera programı açık" : "✗ Kamera programı kapalı"));
        durum.setTextColor(ts && kam ? 0xFF5FF0A8 : 0xFFFFB86B);
        kayit.setText(Is.ayar(this).getString("kayit", ""));
    }

    @Override protected void onResume() {
        super.onResume();
        gorunur = true;
        izinCiz();
        uygulamalar();
        el.removeCallbacks(tazele);
        el.post(tazele);
    }

    @Override protected void onPause() { super.onPause(); gorunur = false; el.removeCallbacks(tazele); }

    @Override protected void onDestroy() { super.onDestroy(); el.removeCallbacksAndMessages(null); }

    @Override public void onBackPressed() { /* ana ekran kapanmaz */ }

    // --- ekran ---------------------------------------------------------------------------------------------------
    private TextView yazi(String s, int boy, int renk) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(boy);
        t.setTextColor(renk);
        return t;
    }

    private Button dugme(String s, View.OnClickListener o) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextColor(0xFF08121F);
        b.setTextSize(16);
        GradientDrawable g = new GradientDrawable();
        g.setColor(0xFF4FA0FF);
        g.setCornerRadius(dp(12));
        b.setBackground(g);
        b.setOnClickListener(o);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, dp(50));
        p.topMargin = dp(10);
        b.setLayoutParams(p);
        return b;
    }

    private void kur() {
        LinearLayout k = new LinearLayout(this);
        k.setOrientation(LinearLayout.VERTICAL);
        k.setPadding(dp(18), dp(34), dp(18), 0);
        k.setBackgroundColor(0xFF111A2A);
        TextClock saat = new TextClock(this);
        saat.setFormat24Hour("HH:mm");
        saat.setFormat12Hour("HH:mm");
        saat.setTextSize(44);
        saat.setTextColor(Color.WHITE);
        k.addView(saat);
        durum = yazi("Bakılıyor…", 18, 0xFFB9C5D6);
        k.addView(durum);
        izinler = new LinearLayout(this);
        izinler.setOrientation(LinearLayout.VERTICAL);
        k.addView(izinler);
        k.addView(dugme("Programları şimdi başlat", new View.OnClickListener() {
            @Override public void onClick(View v) { Is.yaz(Ana.this, "Elle başlatıldı"); basla(200, 3); }
        }));
        kayit = yazi("", 13, 0xFF8E9BB0);
        kayit.setMaxLines(4);
        kayit.setPadding(0, dp(10), 0, dp(6));
        k.addView(kayit);
        izgara = new GridView(this);
        izgara.setNumColumns(4);
        izgara.setVerticalSpacing(dp(14));
        izgara.setAdapter(liste);
        izgara.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            @Override public void onItemClick(AdapterView<?> a, View v, int i, long n) { Is.ac(Ana.this, uyg.get(i).activityInfo.packageName); }
        });
        k.addView(izgara, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(k);
    }

    private void izinCiz() {
        izinler.removeAllViews();
        final Uri ben = Uri.parse("package:" + getPackageName());
        if (!Settings.canDrawOverlays(this)) izin("1. \"Üstte göster\" iznini aç", new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, ben));
        else if (!((PowerManager) getSystemService(POWER_SERVICE)).isIgnoringBatteryOptimizations(getPackageName())) izin("2. Pil kısıtlamasını kaldır", new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, ben));
        else {
            ResolveInfo r = getPackageManager().resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 65536);
            if (r == null || !getPackageName().equals(r.activityInfo.packageName)) izin("3. Ana ekran yap (Evim Başlatıcı'yı seç)", new Intent(Settings.ACTION_HOME_SETTINGS));
        }
    }

    private void izin(String s, final Intent i) {
        izinler.addView(dugme(s, new View.OnClickListener() {
            @Override public void onClick(View v) {
                try { startActivity(i); } catch (Exception e) { startActivity(new Intent(Settings.ACTION_SETTINGS)); }
            }
        }));
    }

    private void uygulamalar() {
        uyg = new ArrayList<ResolveInfo>();
        for (ResolveInfo r : getPackageManager().queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0))
            if (!r.activityInfo.packageName.equals(getPackageName())) uyg.add(r);
        Collections.sort(uyg, new ResolveInfo.DisplayNameComparator(getPackageManager()));
        liste.notifyDataSetChanged();
    }

    private final BaseAdapter liste = new BaseAdapter() {
        @Override public int getCount() { return uyg.size(); }
        @Override public Object getItem(int i) { return uyg.get(i); }
        @Override public long getItemId(int i) { return i; }
        @Override public View getView(int i, View v, ViewGroup a) {
            LinearLayout k = (LinearLayout) v;
            if (k == null) {
                k = new LinearLayout(Ana.this);
                k.setOrientation(LinearLayout.VERTICAL);
                k.setGravity(Gravity.CENTER_HORIZONTAL);
                k.addView(new ImageView(Ana.this), new LinearLayout.LayoutParams(dp(44), dp(44)));
                TextView t = yazi("", 12, 0xFFDFE7F2);
                t.setSingleLine(true);
                t.setGravity(Gravity.CENTER);
                k.addView(t, new LinearLayout.LayoutParams(-1, -2));
            }
            ((ImageView) k.getChildAt(0)).setImageDrawable(uyg.get(i).loadIcon(getPackageManager()));
            ((TextView) k.getChildAt(1)).setText(uyg.get(i).loadLabel(getPackageManager()));
            return k;
        }
    };
}
