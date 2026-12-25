package com.kira.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Celular ligou (ou o app foi atualizado): o serviço da Kira volta a rodar sozinho, sem abrir o app. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        NotifyService.ensure(context);
    }
}
