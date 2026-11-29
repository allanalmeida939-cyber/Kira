package com.kira.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.webkit.CookieManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * 2026-11-10: a Kira fica sempre rodando no celular. O aviso fixo que o Android exige para isso vai para um canal
 * SILENCIADO (sem "Ligada para te avisar" na tela) e o serviço também manda a localização do celular para a Kira
 * (/api/phone/location) a cada 30 min ou quando a Kira pede (leitura única, sem GPS contínuo), para ela saber se o Alan está em casa ou no trabalho.
 *
 * Avisos da Kira no celular mesmo com o app fechado (o app não recebe o "web push" do site): a cada 30 s pergunta à
 * Kira (/api/phone/inbox, com o login do app) se chegou aviso novo e mostra a notificação com o nome e o ícone dela.
 */
public class NotifyService extends Service {
    static final String CH_ON = "kira_fundo";      // canal do aviso fixo: importância NENHUMA = não aparece
    static final String CH_OLD = "kira_ligada";    // canal antigo ("Ligada para te avisar"): apagado
    static final String CH_MSG = "kira_avisos";
    private static final long EVERY_MS = 30_000;
    private HandlerThread thread;
    private Handler handler;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (Build.VERSION.SDK_INT >= 26) {
            try { nm.deleteNotificationChannel(CH_OLD); } catch (Exception ignored) { }
            if (nm.getNotificationChannel(CH_ON) == null) {
                NotificationChannel quiet = new NotificationChannel(CH_ON, "Kira em segundo plano", NotificationManager.IMPORTANCE_NONE);
                quiet.setShowBadge(false);
                nm.createNotificationChannel(quiet);
            }
            if (nm.getNotificationChannel(CH_MSG) == null) {
                NotificationChannel c = new NotificationChannel(CH_MSG, "Avisos da Kira", NotificationManager.IMPORTANCE_HIGH);
                c.enableVibration(true);
                nm.createNotificationChannel(c);
            }
        }
        Notification on = new Notification.Builder(this, CH_ON)
                .setContentTitle("Kira")
                .setSmallIcon(R.drawable.kira_notify).setColor(0xFFA855F7)
                .setLargeIcon(android.graphics.BitmapFactory.decodeResource(getResources(), R.drawable.kira_icon)).setContentIntent(openApp()).setOngoing(true).build();
        boolean loc = hasLocation();
        try {
            if (Build.VERSION.SDK_INT >= 34) startForeground(41, on, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
                    | (loc ? ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION : 0));
            else if (Build.VERSION.SDK_INT >= 29 && loc) startForeground(41, on, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
            else startForeground(41, on);
        } catch (Exception e) { // ligado pelo boot sem poder usar localização ainda: segue só com os avisos
            loc = false;
            if (Build.VERSION.SDK_INT >= 34) startForeground(41, on, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            else startForeground(41, on);
        }
        if (thread == null) {
            thread = new HandlerThread("kira-avisos");
            thread.start();
            handler = new Handler(thread.getLooper());
            handler.post(this::poll);
        }
        if (loc) startLocation();
        refreshControls(this);
        return START_STICKY;
    }

    // ---- localização (GPS + rede), sem Google Play Services ----
    private android.location.LocationManager lm;
    private android.location.LocationListener listener;
    private long lastSent;

    private boolean hasLocation() {
        return checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    // 2026-11-10 (Alan): nada de GPS ligado o tempo todo (a luz verde ficava acesa). Agora é UMA leitura rápida
    // a cada 30 min, ou quando a Kira pede (campo "want_location" do /api/phone/inbox). Rede primeiro (Wi-Fi/antena,
    // poupa bateria); GPS só se a rede não estiver disponível. Cada leitura dura no máximo 25 s.
    private static final long LOC_EVERY_MS = 30 * 60_000L;
    private long lastFixAt;
    private boolean fixing;

    private void startLocation() {
        if (handler == null) return;
        if (System.currentTimeMillis() - lastFixAt > LOC_EVERY_MS) handler.post(this::fixOnce);
        if (!locScheduled) {
            locScheduled = true;
            handler.postDelayed(this::locTick, LOC_EVERY_MS);
        }
    }

    private boolean locScheduled;

    private void locTick() {
        fixOnce();
        if (handler != null) handler.postDelayed(this::locTick, LOC_EVERY_MS);
    }

    @android.annotation.SuppressLint("MissingPermission")
    private void fixOnce() {
        if (fixing || handler == null || !hasLocation()) return;
        lm = getSystemService(android.location.LocationManager.class);
        if (lm == null) return;
        String provider = null;
        try {
            if (lm.isProviderEnabled(android.location.LocationManager.NETWORK_PROVIDER)) provider = android.location.LocationManager.NETWORK_PROVIDER;
            else if (lm.isProviderEnabled(android.location.LocationManager.GPS_PROVIDER)) provider = android.location.LocationManager.GPS_PROVIDER;
        } catch (Exception ignored) { }
        if (provider == null) return;
        fixing = true;
        final android.location.LocationListener once = new android.location.LocationListener() {
            @Override public void onLocationChanged(android.location.Location l) {
                stopFix(this);
                handler.post(() -> sendLocation(l));
            }
            @Override public void onProviderDisabled(String p) { stopFix(this); }
            @Override public void onProviderEnabled(String p) { }
            @Override public void onStatusChanged(String p, int s, android.os.Bundle b) { }
        };
        listener = once;
        try {
            lm.requestLocationUpdates(provider, 0L, 0f, once, handler.getLooper());
            handler.postDelayed(() -> stopFix(once), 25_000);
        } catch (Exception e) {
            fixing = false;
        }
    }

    private void stopFix(android.location.LocationListener l) {
        try { if (lm != null) lm.removeUpdates(l); } catch (Exception ignored) { }
        if (listener == l) listener = null;
        fixing = false;
    }

    private void sendLocation(android.location.Location l) {
        if (l == null) return;
        long now = System.currentTimeMillis();
        lastFixAt = now;
        try {
            SharedPreferences prefs = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);
            String base = prefs.getString(MainActivity.KEY_URL, "");
            if (base.isEmpty()) base = BuildConfig.KIRA_URL;
            if (base.isEmpty()) return;
            String root = base.endsWith("/") ? base.substring(0, base.length() - 1) : base;
            HttpURLConnection c = (HttpURLConnection) new URL(root + "/api/phone/location").openConnection();
            c.setConnectTimeout(8000);
            c.setReadTimeout(8000);
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            String cookie = CookieManager.getInstance().getCookie(root);
            if (cookie != null) c.setRequestProperty("Cookie", cookie);
            JSONObject body = new JSONObject().put("lat", l.getLatitude()).put("lon", l.getLongitude()).put("accuracy", l.getAccuracy());
            c.getOutputStream().write(body.toString().getBytes("UTF-8"));
            if (c.getResponseCode() == 200) lastSent = now;
            c.disconnect();
        } catch (Exception ignored) { }
    }

    // Controles fixos na barra de notificação (2026-11-15, Ajustes > "Barra de notificação"): microfone, câmera, foto, tela.
    static final String CH_CTL = "kira_controles";
    static final String KEY_CTL = "controls_bar";
    static final int NID_CTL = 43;

    static void refreshControls(android.content.Context ctx) {
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        boolean on = ctx.getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE).getBoolean(KEY_CTL, false);
        if (!on) { nm.cancel(NID_CTL); return; }
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CH_CTL) == null) {
            NotificationChannel c = new NotificationChannel(CH_CTL, "Controles da Kira", NotificationManager.IMPORTANCE_LOW);
            c.setShowBadge(false);
            c.setSound(null, null);
            nm.createNotificationChannel(c);
        }
        Intent open = new Intent(ctx, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        Notification.Builder b = (Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(ctx, CH_CTL) : new Notification.Builder(ctx))
                .setContentTitle("Kira").setContentText("Toque para abrir · controles rápidos")
                .setSmallIcon(R.drawable.kira_notify).setColor(0xFFA855F7).setOngoing(true).setShowWhen(false)
                .setContentIntent(PendingIntent.getActivity(ctx, 50, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        String[][] acts = {{"mic", "Microfone"}, {"camera", "Câmera"}, {"foto", "Foto"}, {"tela", "Tela"}};
        for (int i = 0; i < acts.length; i++) {
            Intent a = new Intent(ctx, MainActivity.class).setAction(MainActivity.ACTION_CTL).putExtra("ctl", acts[i][0])
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            PendingIntent pi = PendingIntent.getActivity(ctx, 51 + i, a, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
            b.addAction(new Notification.Action.Builder(null, acts[i][1], pi).build());
        }
        nm.notify(NID_CTL, b.build());
    }

    private PendingIntent openApp() {
        Intent i = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(this, 0, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private void poll() {
        try {
            SharedPreferences prefs = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);
            String base = prefs.getString(MainActivity.KEY_URL, "");
            if (base.isEmpty()) base = BuildConfig.KIRA_URL;
            if (!base.isEmpty()) {
                long since = prefs.getLong("inbox_since", 0);
                if (since == 0) since = System.currentTimeMillis(); // primeira vez: só o que chegar daqui pra frente
                String root = base.endsWith("/") ? base.substring(0, base.length() - 1) : base;
                HttpURLConnection c = (HttpURLConnection) new URL(root + "/api/phone/inbox?since=" + since).openConnection();
                c.setConnectTimeout(8000);
                c.setReadTimeout(8000);
                String cookie = CookieManager.getInstance().getCookie(root);
                if (cookie != null) c.setRequestProperty("Cookie", cookie);
                if (c.getResponseCode() == 200) {
                    JSONObject r = new JSONObject(read(c.getInputStream()));
                    JSONArray items = r.optJSONArray("items");
                    NotificationManager nm = getSystemService(NotificationManager.class);
                    for (int i = 0; items != null && i < items.length(); i++) {
                        JSONObject it = items.getJSONObject(i);
                        JSONObject file = it.optJSONObject("arquivo");
                        if (file != null) { download(root, file); continue; } // arquivo do PC: o próprio Android avisa o download
                        int nid = (int) (it.optLong("id") % 100000);
                        Notification.Builder nb = new Notification.Builder(this, CH_MSG)
                                .setContentTitle(it.optString("title", "Kira"))
                                .setContentText(it.optString("body"))
                                .setStyle(new Notification.BigTextStyle().bigText(it.optString("body")))
                                .setSmallIcon(R.drawable.kira_notify).setColor(0xFFA855F7)
                .setLargeIcon(android.graphics.BitmapFactory.decodeResource(getResources(), R.drawable.kira_icon))
                                .setContentIntent(openApp()).setAutoCancel(true);
                        JSONArray acts = it.optJSONArray("acoes"); // botões: deixa a Kira responder / eu respondo / me lembra
                        for (int a = 0; acts != null && a < acts.length() && a < 3; a++) {
                            JSONObject act = acts.getJSONObject(a);
                            Intent bi = new Intent(this, ActionReceiver.class)
                                    .putExtra(ActionReceiver.EXTRA_ACAO, act.optString("id"))
                                    .putExtra(ActionReceiver.EXTRA_REF, it.optString("ref"))
                                    .putExtra(ActionReceiver.EXTRA_NID, nid);
                            PendingIntent pi = PendingIntent.getBroadcast(this, nid * 4 + a, bi, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
                            nb.addAction(new Notification.Action.Builder(null, act.optString("titulo"), pi).build());
                        }
                        nm.notify(nid, nb.build());
                    }
                    since = Math.max(since, r.optLong("now", since));
                    if (r.optBoolean("want_location", false)) fixOnce(); // a Kira precisa saber onde o Alan está agora
                }
                c.disconnect();
                prefs.edit().putLong("inbox_since", since).apply();
            }
        } catch (Exception ignored) {
        } finally {
            if (handler != null) handler.postDelayed(this::poll, EVERY_MS);
        }
    }

    /** Arquivo mandado pelo PC ("me manda aquele PDF"): baixa em Downloads/Kira com o login do app. */
    private void download(String root, JSONObject file) {
        try {
            android.app.DownloadManager dm = getSystemService(android.app.DownloadManager.class);
            String name = file.optString("nome", "arquivo");
            android.app.DownloadManager.Request r = new android.app.DownloadManager.Request(android.net.Uri.parse(root + file.optString("url")))
                    .setTitle(name).setDescription("Arquivo do PC (Kira)")
                    .setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS, "Kira/" + name);
            String cookie = CookieManager.getInstance().getCookie(root);
            if (cookie != null) r.addRequestHeader("Cookie", cookie);
            dm.enqueue(r);
        } catch (Exception ignored) { }
    }

    private static String read(InputStream in) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] b = new byte[4096];
        int n;
        while ((n = in.read(b)) > 0) out.write(b, 0, n);
        return out.toString("UTF-8");
    }

    @Override
    public void onDestroy() {
        try { if (lm != null && listener != null) lm.removeUpdates(listener); } catch (Exception ignored) { }
        if (thread != null) thread.quitSafely();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
