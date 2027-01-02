package evim.baslatici;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Telefon acilinca (sistem izin verirse) bekci de baslar. Asil baslatma Ana ekrandan olur. */
public class Acilis extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) { Bekci.baslat(c); }
}
