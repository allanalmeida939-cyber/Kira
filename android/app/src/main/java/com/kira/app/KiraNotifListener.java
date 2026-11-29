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
 *  O Alan liga em Configurações > Acesso a notificações > Kira. 2026-11-10 */
public class KiraNotifListener extends NotificationListenerService {
    private final ExecutorService pool = Executors.newSingleThreadExecutor();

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
