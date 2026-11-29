package com.kira.app;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.util.ArrayList;

/** "Compartilhar > Kira" (2026-11-10): foto, vídeo, PDF ou texto do celular vai para o PC, em Downloads/Kira do celular. */
public class ShareActivity extends Activity {
    private static final String CH = "kira_arquivos";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Intent in = getIntent();
        ArrayList<Uri> uris = new ArrayList<>();
        String text = null;
        if (Intent.ACTION_SEND.equals(in.getAction())) {
            Uri u = in.getParcelableExtra(Intent.EXTRA_STREAM);
            if (u != null) uris.add(u); else text = in.getStringExtra(Intent.EXTRA_TEXT);
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(in.getAction())) {
            ArrayList<Uri> many = in.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (many != null) uris.addAll(many);
        }
        if (uris.isEmpty() && (text == null || text.trim().isEmpty())) { finish(); return; }
        Toast.makeText(this, "Mandando para o PC…", Toast.LENGTH_SHORT).show();
        final String note = text;
        final android.content.Context app = getApplicationContext();
        new Thread(() -> {
            int ok = 0, total = note != null ? 1 : uris.size();
            try {
                if (note != null) {
                    if (KiraHttp.upload(app, "texto do celular.txt", new ByteArrayInputStream(note.getBytes("UTF-8"))) == 200) ok++;
                }
                for (Uri u : uris) {
                    try (InputStream s = app.getContentResolver().openInputStream(u)) {
                        if (s != null && KiraHttp.upload(app, nameOf(app, u), s) == 200) ok++;
                    } catch (Exception ignored) { }
                }
            } catch (Exception ignored) { }
            done(app, ok, total);
        }).start();
        finish();
    }

    private static String nameOf(android.content.Context ctx, Uri u) {
        try (Cursor c = ctx.getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst() && c.getString(0) != null) return c.getString(0);
        } catch (Exception ignored) { }
        String last = u.getLastPathSegment();
        return last == null ? "arquivo" : last;
    }

    private static void done(android.content.Context ctx, int ok, int total) {
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CH) == null)
            nm.createNotificationChannel(new NotificationChannel(CH, "Arquivos com o PC", NotificationManager.IMPORTANCE_DEFAULT));
        String msg = ok == total ? (total == 1 ? "Chegou no PC (Downloads/Kira do celular)." : total + " arquivos chegaram no PC.")
                : ok == 0 ? "Não consegui mandar: o PC está ligado e a Kira aberta?" : ok + " de " + total + " chegaram no PC.";
        nm.notify(77, new Notification.Builder(ctx, CH).setContentTitle("Kira").setContentText(msg)
                .setSmallIcon(R.drawable.kira_notify).setColor(0xFFA855F7).setAutoCancel(true).build());
    }
}
