package com.kira.app;

import android.app.Notification;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import org.json.JSONObject;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Notificações dos outros apps vão para a Kira (só título e texto; a Kira guarda na memória e só fala o importante).
 *  O usuário liga em Configurações > Acesso a notificações > Kira. 2026-11-10 */
public class KiraNotifListener extends NotificationListenerService {
    private final ExecutorService pool = Executors.newSingleThreadExecutor();

    // 2026-12-24: o sistema mantém este leitor sempre ligado; ele segura o NotifyService, que assim dispensa o aviso fixo.
    private boolean bound;
    private final android.content.ServiceConnection link = new android.content.ServiceConnection() {
        @Override public void onServiceConnected(android.content.ComponentName n, android.os.IBinder b) { }
        @Override public void onServiceDisconnected(android.content.ComponentName n) { }
    };

    @Override
    public void onListenerConnected() {
        if (!bound) bound = bindService(new android.content.Intent(this, NotifyService.class), link, BIND_AUTO_CREATE);
    }

    private void release() {
        if (!bound) return;
        bound = false;
        NotifyService.held = false;
        try { unbindService(link); } catch (Exception ignored) { }
    }

    @Override
    public void onListenerDisconnected() {
        release();
        NotifyService.ensure(this);
    }

    @Override
    public void onDestroy() {
        release();
        super.onDestroy();
    }

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        try {
            String pkg = sbn.getPackageName();
            Notification n = sbn.getNotification();
            if (pkg == null || pkg.equals(getPackageName()) || pkg.equals("com.whatsapp") || pkg.equals("android")
                    || sbn.isOngoing() || (n.flags & Notification.FLAG_GROUP_SUMMARY) != 0) return;
            Bundle x = n.extras;
            CharSequence title = x.getCharSequence(Notification.EXTRA_TITLE);
            CharSequence text = x.getCharSequence(Notification.EXTRA_BIG_TEXT);
            if (text == null) text = x.getCharSequence(Notification.EXTRA_TEXT);
            if (title == null && text == null) return;
            String app = pkg;
            try {
                PackageManager pm = getPackageManager();
                ApplicationInfo ai = pm.getApplicationInfo(pkg, 0);
                app = String.valueOf(pm.getApplicationLabel(ai));
            } catch (Exception ignored) { }
            final String body = new JSONObject().put("pacote", pkg).put("app", app)
                    .put("titulo", title == null ? "" : title.toString()).put("texto", text == null ? "" : text.toString()).toString();
            pool.execute(() -> KiraHttp.postJson(getApplicationContext(), "/api/phone/notification", body));
        } catch (Exception ignored) { }
    }
}
