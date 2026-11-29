package com.kira.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.CookieManager;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Chamadas do app para a Kira fora da página (serviço, compartilhar, botões da notificação), com o login do app. */
final class KiraHttp {
    private KiraHttp() { }

    static String root(Context ctx) {
        SharedPreferences prefs = ctx.getSharedPreferences(MainActivity.PREFS, Context.MODE_PRIVATE);
        String base = prefs.getString(MainActivity.KEY_URL, "");
        if (base.isEmpty()) base = BuildConfig.KIRA_URL;
        return base.endsWith("/") ? base.substring(0, base.length() - 1) : base;
    }

    static HttpURLConnection open(Context ctx, String path, String method, int timeoutMs) throws Exception {
        String root = root(ctx);
        if (root.isEmpty()) throw new IllegalStateException("sem_endereco");
        HttpURLConnection c = (HttpURLConnection) new URL(root + path).openConnection();
        c.setConnectTimeout(10_000);
        c.setReadTimeout(timeoutMs);
        c.setRequestMethod(method);
        String cookie = CookieManager.getInstance().getCookie(root);
        if (cookie != null) c.setRequestProperty("Cookie", cookie);
        return c;
    }

    static int postJson(Context ctx, String path, String json) {
        try {
            HttpURLConnection c = open(ctx, path, "POST", 10_000);
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            c.getOutputStream().write(json.getBytes("UTF-8"));
            int code = c.getResponseCode();
            c.disconnect();
            return code;
        } catch (Exception e) {
            return -1;
        }
    }

    /** Sobe um arquivo inteiro (stream) para /api/phone/upload?nome=... */
    static int upload(Context ctx, String name, InputStream in) throws Exception {
        HttpURLConnection c = open(ctx, "/api/phone/upload?nome=" + java.net.URLEncoder.encode(name, "UTF-8"), "POST", 120_000);
        c.setDoOutput(true);
        c.setChunkedStreamingMode(256 * 1024);
        c.setRequestProperty("Content-Type", "application/octet-stream");
        try (OutputStream out = c.getOutputStream()) {
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        int code = c.getResponseCode();
        c.disconnect();
        return code;
    }
}
