package com.kira.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

/** Celular ligou (ou o app foi atualizado): o serviço da Kira volta a rodar sozinho, sem abrir o app. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            Intent n = new Intent(context, NotifyService.class);
            if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(n); else context.startService(n);
        } catch (Exception ignored) { }
    }
}
