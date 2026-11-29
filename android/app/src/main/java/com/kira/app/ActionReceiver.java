package com.kira.app;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import org.json.JSONObject;

/** Botões das notificações da Kira ("Deixa a Kira responder", "Eu respondo", "Me lembra em 10 min"). 2026-11-10 */
public class ActionReceiver extends BroadcastReceiver {
    static final String EXTRA_ACAO = "acao", EXTRA_REF = "ref", EXTRA_NID = "nid";

    @Override
    public void onReceive(Context ctx, Intent intent) {
        final String acao = intent.getStringExtra(EXTRA_ACAO), ref = intent.getStringExtra(EXTRA_REF);
        ctx.getSystemService(NotificationManager.class).cancel(intent.getIntExtra(EXTRA_NID, 0));
        final PendingResult pending = goAsync();
        final Context app = ctx.getApplicationContext();
        new Thread(() -> {
            try {
                KiraHttp.postJson(app, "/api/phone/notify-action", new JSONObject().put("acao", acao).put("ref", ref == null ? "" : ref).toString());
            } catch (Exception ignored) {
            } finally {
                pending.finish();
            }
        }).start();
    }
}
