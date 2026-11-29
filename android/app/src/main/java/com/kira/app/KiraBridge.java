package com.kira.app;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.ConsumerIrManager;
import android.hardware.Sensor;
import android.hardware.SensorManager;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.util.DisplayMetrics;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.MulticastSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * window.KiraAndroid: o que a página da Kira pode pedir ao celular. Só responde para a própria Kira (o endereço
 * salvo no app) e para a tela de configuração local. Pedidos demorados devolvem pelo window.KiraAndroidResult(id, json).
 */
public class KiraBridge {
    private final MainActivity act;
    private final WebView web;
    private final ExecutorService pool = Executors.newFixedThreadPool(4);
    volatile String pageUrl = "";

    KiraBridge(MainActivity act, WebView web) { this.act = act; this.web = web; }

    void close() { pool.shutdownNow(); }

    /** A página atual é a Kira (mesmo endereço salvo) ou a configuração local? Outros sites não usam a ponte. */
    private boolean trusted() {
        String page = pageUrl == null ? "" : pageUrl;
        if (page.startsWith("file:///android_asset/")) return true;
        String saved = act.savedUrl();
        if (saved.isEmpty()) return false;
        Uri a = Uri.parse(page), b = Uri.parse(saved);
        return a.getHost() != null && a.getHost().equalsIgnoreCase(b.getHost()) && a.getPort() == b.getPort();
    }

    private void reply(String id, JSONObject data) {
        String js = "window.KiraAndroidResult&&window.KiraAndroidResult(" + JSONObject.quote(id) + "," + data + ")";
        act.runOnUiThread(() -> web.evaluateJavascript(js, null));
    }

    private static JSONObject err(String msg) {
        JSONObject o = new JSONObject();
        try { o.put("ok", false); o.put("error", msg); } catch (Exception ignored) { }
        return o;
    }

    // ---------------------------------------------------------------- app
    @JavascriptInterface public String version() { return BuildConfig.VERSION_NAME; }

    @JavascriptInterface public void setKiraUrl(String url) {
        if (!pageUrl.startsWith("file:///android_asset/") && !trusted()) return;
        if (url != null && (url.startsWith("https://") || url.startsWith("http://"))) act.openUrl(url.trim());
    }

    /** Mostrar a tela do celular para a Kira: o Android pergunta "começar a gravar/transmitir?" e o app manda as imagens. */
    @JavascriptInterface public void startScreenShare() { if (trusted()) act.requestScreen(); }

    @JavascriptInterface public void stopScreenShare() { if (trusted()) act.stopScreen(); }

    /** Ajustes > Barra de notificação: controles fixos (microfone, câmera, foto, tela) que não saem da barra. */
    @JavascriptInterface public void setControlsBar(boolean on) {
        if (!trusted()) return;
        act.getSharedPreferences(MainActivity.PREFS, android.content.Context.MODE_PRIVATE).edit().putBoolean(NotifyService.KEY_CTL, on).apply();
        NotifyService.refreshControls(act);
    }

    @JavascriptInterface public boolean controlsBar() {
        return act.getSharedPreferences(MainActivity.PREFS, android.content.Context.MODE_PRIVATE).getBoolean(NotifyService.KEY_CTL, false);
    }

    @JavascriptInterface public String kiraUrl() { return trusted() ? act.savedUrl() : ""; }

    @JavascriptInterface public void openSetup() { if (trusted()) act.showSetup(); }

    @JavascriptInterface public void vibrate(int ms) {
        if (!trusted()) return;
        Vibrator v = (Vibrator) act.getSystemService(Context.VIBRATOR_SERVICE);
        if (v == null) return;
        if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(Math.max(10, Math.min(ms, 2000)), VibrationEffect.DEFAULT_AMPLITUDE));
        else v.vibrate(Math.max(10, Math.min(ms, 2000)));
    }

    // ---------------------------------------------------------------- aparelho
    /** Retrato do celular: modelo, Android, bateria, tela, rede, sensores (giroscópio etc.) e infravermelho. */
    @JavascriptInterface public String deviceInfo() {
        if (!trusted()) return err("nao_autorizado").toString();
        JSONObject o = new JSONObject();
        try {
            o.put("ok", true);
            o.put("fabricante", Build.MANUFACTURER);
            o.put("marca", Build.BRAND);
            o.put("modelo", Build.MODEL);
            o.put("aparelho", Build.DEVICE);
            o.put("android", Build.VERSION.RELEASE);
            o.put("api", Build.VERSION.SDK_INT);
            DisplayMetrics dm = act.getResources().getDisplayMetrics();
            o.put("tela", dm.widthPixels + "x" + dm.heightPixels + " @" + dm.densityDpi + "dpi");

            Intent bat = act.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (bat != null) {
                int level = bat.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), scale = bat.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                int plugged = bat.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
                o.put("bateria", level >= 0 ? Math.round(level * 100f / scale) : -1);
                o.put("carregando", plugged != 0);
            }

            o.put("rede", network());
            o.put("sensores", sensors());
            o.put("infravermelho", irInfoJson());
        } catch (Exception e) { return err(e.toString()).toString(); }
        return o.toString();
    }

    private JSONObject network() throws Exception {
        JSONObject n = new JSONObject();
        ConnectivityManager cm = (ConnectivityManager) act.getSystemService(Context.CONNECTIVITY_SERVICE);
        NetworkCapabilities caps = cm == null ? null : cm.getNetworkCapabilities(cm.getActiveNetwork());
        n.put("wifi", caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI));
        n.put("dados_moveis", caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR));
        WifiManager wm = (WifiManager) act.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        if (wm != null) {
            WifiInfo info = wm.getConnectionInfo();
            int ip = info == null ? 0 : info.getIpAddress();
            if (ip != 0) n.put("ip", String.format(Locale.US, "%d.%d.%d.%d", ip & 0xff, ip >> 8 & 0xff, ip >> 16 & 0xff, ip >> 24 & 0xff));
        }
        return n;
    }

    private JSONArray sensors() throws Exception {
        SensorManager sm = (SensorManager) act.getSystemService(Context.SENSOR_SERVICE);
        JSONArray arr = new JSONArray();
        if (sm == null) return arr;
        Map<Integer, String> names = new LinkedHashMap<>();
        names.put(Sensor.TYPE_ACCELEROMETER, "acelerometro");
        names.put(Sensor.TYPE_GYROSCOPE, "giroscopio");
        names.put(Sensor.TYPE_MAGNETIC_FIELD, "bussola");
        names.put(Sensor.TYPE_LIGHT, "luz");
        names.put(Sensor.TYPE_PROXIMITY, "proximidade");
        names.put(Sensor.TYPE_PRESSURE, "barometro");
        names.put(Sensor.TYPE_STEP_COUNTER, "passos");
        names.put(Sensor.TYPE_HEART_RATE, "batimentos");
        names.put(Sensor.TYPE_AMBIENT_TEMPERATURE, "temperatura");
        names.put(Sensor.TYPE_ROTATION_VECTOR, "rotacao");
        for (Map.Entry<Integer, String> e : names.entrySet()) {
            Sensor s = sm.getDefaultSensor(e.getKey());
            if (s != null) { JSONObject j = new JSONObject(); j.put("tipo", e.getValue()); j.put("nome", s.getName()); arr.put(j); }
        }
        return arr;
    }

    // ---------------------------------------------------------------- infravermelho
    private JSONObject irInfoJson() throws Exception {
        JSONObject ir = new JSONObject();
        ConsumerIrManager m = (ConsumerIrManager) act.getSystemService(Context.CONSUMER_IR_SERVICE);
        boolean has = m != null && m.hasIrEmitter();
        ir.put("tem", has);
        if (has) {
            JSONArray f = new JSONArray();
            for (ConsumerIrManager.CarrierFrequencyRange r : m.getCarrierFrequencies()) f.put(r.getMinFrequency() + "-" + r.getMaxFrequency());
            ir.put("frequencias", f);
        }
        return ir;
    }

    /** Manda um código IR cru: frequência em Hz e os tempos (µs, ligado/desligado alternados) separados por vírgula. */
    @JavascriptInterface public String irTransmit(int frequency, String pattern) {
        if (!trusted()) return err("nao_autorizado").toString();
        try {
            ConsumerIrManager m = (ConsumerIrManager) act.getSystemService(Context.CONSUMER_IR_SERVICE);
            if (m == null || !m.hasIrEmitter()) return err("sem_infravermelho").toString();
            String[] parts = pattern.split("[,\\s]+");
            int[] times = new int[parts.length];
            for (int i = 0; i < parts.length; i++) times[i] = Integer.parseInt(parts[i].trim());
            m.transmit(frequency, times);
            return new JSONObject().put("ok", true).toString();
        } catch (Exception e) { return err(e.toString()).toString(); }
    }

    // ---------------------------------------------------------------- contatos (2026-11-10)
    /** Agenda do celular (chip, conta Google e aparelho): nome + número, sem repetir. Sem permissão, pede e responde
     *  {ok:false, error:"sem_permissao"}; a tela tenta de novo depois que o Alan aceitar. */
    @JavascriptInterface public void contacts(String id) {
        if (!trusted()) { reply(id, err("nao_autorizado")); return; }
        if (act.checkSelfPermission(android.Manifest.permission.READ_CONTACTS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            act.runOnUiThread(() -> act.requestPermissions(new String[]{android.Manifest.permission.READ_CONTACTS}, 9));
            reply(id, err("sem_permissao"));
            return;
        }
        pool.execute(() -> {
            JSONArray list = new JSONArray();
            java.util.HashSet<String> seen = new java.util.HashSet<>();
            String[] cols = {android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                    android.provider.ContactsContract.CommonDataKinds.Phone.NUMBER,
                    android.provider.ContactsContract.RawContacts.ACCOUNT_TYPE};
            try (android.database.Cursor c = act.getContentResolver().query(
                    android.provider.ContactsContract.CommonDataKinds.Phone.CONTENT_URI, cols, null, null,
                    android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " COLLATE LOCALIZED ASC")) {
                while (c != null && c.moveToNext()) {
                    String name = c.getString(0), number = c.getString(1), acct = c.getString(2);
                    if (name == null || number == null) continue;
                    String digits = number.replaceAll("\\D", "");
                    if (digits.length() < 8) continue;
                    String key = digits.substring(digits.length() - 8);
                    if (!seen.add(key)) continue;
                    String origem = acct == null ? "celular" : acct.toLowerCase(Locale.ROOT).contains("sim") ? "chip"
                            : acct.toLowerCase(Locale.ROOT).contains("google") ? "google" : "celular";
                    list.put(new JSONObject().put("nome", name).put("numero", number).put("origem", origem));
                }
                reply(id, new JSONObject().put("ok", true).put("contatos", list));
            } catch (Exception e) { reply(id, err(e.toString())); }
        });
    }

    // ---------------------------------------------------------------- TVs do Wi-Fi
    /** Procura TVs e aparelhos de mídia na rede do celular (SSDP + portas conhecidas). Resposta no KiraAndroidResult. */
    @JavascriptInterface public void scanTvs(String id) {
        if (!trusted()) { reply(id, err("nao_autorizado")); return; }
        pool.execute(() -> reply(id, doScan()));
    }

    private JSONObject doScan() {
        WifiManager wm = (WifiManager) act.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        WifiManager.MulticastLock lock = wm == null ? null : wm.createMulticastLock("kira-scan");
        Map<String, JSONObject> found = new LinkedHashMap<>();
        try {
            if (lock != null) { lock.setReferenceCounted(false); lock.acquire(); }
            String[] targets = {"ssdp:all", "urn:dial-multiscreen-org:service:dial:1", "urn:lge-com:service:webos-second-screen:1",
                    "urn:samsung.com:device:RemoteControlReceiver:1", "roku:ecp"};
            try (MulticastSocket sock = new MulticastSocket(null)) {
                sock.setReuseAddress(true);
                sock.bind(new InetSocketAddress(0));
                sock.setSoTimeout(700);
                InetAddress group = InetAddress.getByName("239.255.255.250");
                for (int round = 0; round < 2; round++) {
                    for (String st : targets) {
                        String msg = "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: " + st + "\r\n\r\n";
                        byte[] b = msg.getBytes(StandardCharsets.US_ASCII);
                        sock.send(new DatagramPacket(b, b.length, group, 1900));
                    }
                    long end = System.currentTimeMillis() + 2500;
                    byte[] buf = new byte[4096];
                    while (System.currentTimeMillis() < end) {
                        DatagramPacket p = new DatagramPacket(buf, buf.length);
                        try { sock.receive(p); } catch (SocketTimeoutException t) { continue; }
                        String ip = p.getAddress().getHostAddress();
                        String text = new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8);
                        JSONObject d = found.containsKey(ip) ? found.get(ip) : new JSONObject();
                        d.put("ip", ip);
                        String server = header(text, "SERVER"), loc = header(text, "LOCATION"), st = header(text, "ST");
                        if (!server.isEmpty()) d.put("servidor", server);
                        if (!loc.isEmpty() && !d.has("descricao")) d.put("descricao", loc);
                        if (!st.isEmpty()) d.put("st_" + Math.abs(st.hashCode() % 1000), st);
                        found.put(ip, d);
                    }
                }
            }
            JSONArray list = new JSONArray();
            for (JSONObject d : found.values()) {
                describe(d);
                if (d.optBoolean("tv")) list.put(d);
            }
            JSONObject out = new JSONObject();
            out.put("ok", true);
            out.put("tvs", list);
            out.put("aparelhos_vistos", found.size());
            return out;
        } catch (Exception e) {
            return err(e.toString());
        } finally {
            if (lock != null && lock.isHeld()) lock.release();
        }
    }

    /** Lê a descrição do aparelho e decide marca/tipo; confere as portas de controle de LG e Samsung. */
    private void describe(JSONObject d) {
        try {
            String all = d.toString().toLowerCase(Locale.ROOT);
            String loc = d.optString("descricao");
            if (!loc.isEmpty()) {
                String xml = httpGet(loc, 1500);
                String name = tag(xml, "friendlyName"), maker = tag(xml, "manufacturer"), model = tag(xml, "modelName");
                if (!name.isEmpty()) d.put("nome", name);
                if (!maker.isEmpty()) d.put("fabricante", maker);
                if (!model.isEmpty()) d.put("modelo", model);
                all += " " + xml.toLowerCase(Locale.ROOT);
            }
            String ip = d.getString("ip");
            String marca = all.contains("webos") || all.contains("lg electronics") ? "lg"
                    : all.contains("samsung") || all.contains("tizen") ? "samsung"
                    : all.contains("roku") ? "roku"
                    : all.contains("android") && all.contains("tv") ? "android_tv"
                    : all.contains("dial-multiscreen") ? "tv" : "";
            if (marca.isEmpty() && (portOpen(ip, 3000) || portOpen(ip, 3001))) marca = "lg";
            if (marca.isEmpty() && (portOpen(ip, 8001) || portOpen(ip, 8002))) marca = "samsung";
            if (!marca.isEmpty()) { d.put("tv", true); d.put("marca", marca); }
        } catch (Exception ignored) { }
    }

    private static String header(String text, String name) {
        Matcher m = Pattern.compile("(?im)^" + name + ":\\s*(.+)$").matcher(text);
        return m.find() ? m.group(1).trim() : "";
    }

    private static String tag(String xml, String name) {
        Matcher m = Pattern.compile("<" + name + ">([^<]*)</" + name + ">").matcher(xml);
        return m.find() ? m.group(1).trim() : "";
    }

    private static boolean portOpen(String ip, int port) {
        try (Socket s = new Socket()) { s.connect(new InetSocketAddress(ip, port), 400); return true; } catch (Exception e) { return false; }
    }

    private static String httpGet(String url, int timeout) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(timeout);
        c.setReadTimeout(timeout);
        try (InputStream in = c.getInputStream()) { return read(in, 200_000); } finally { c.disconnect(); }
    }

    private static String read(InputStream in, int max) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] b = new byte[4096];
        int n;
        while ((n = in.read(b)) > 0 && out.size() < max) out.write(b, 0, n);
        return out.toString("UTF-8");
    }

    /** HTTP para aparelhos da REDE LOCAL (TVs): a página da Kira é HTTPS e o navegador bloquearia. */
    @JavascriptInterface public void lanRequest(String id, String method, String url, String body, String headersJson) {
        if (!trusted()) { reply(id, err("nao_autorizado")); return; }
        pool.execute(() -> {
            try {
                Uri u = Uri.parse(url);
                String host = u.getHost() == null ? "" : u.getHost();
                if (!(host.startsWith("192.168.") || host.startsWith("10.") || host.matches("172\\.(1[6-9]|2\\d|3[01])\\..*"))) {
                    reply(id, err("so_rede_local")); return;
                }
                HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                c.setRequestMethod(method == null || method.isEmpty() ? "GET" : method);
                c.setConnectTimeout(3000);
                c.setReadTimeout(5000);
                if (headersJson != null && !headersJson.isEmpty()) {
                    JSONObject h = new JSONObject(headersJson);
                    for (java.util.Iterator<String> it = h.keys(); it.hasNext(); ) { String k = it.next(); c.setRequestProperty(k, h.getString(k)); }
                }
                if (body != null && !body.isEmpty()) {
                    c.setDoOutput(true);
                    try (OutputStream os = c.getOutputStream()) { os.write(body.getBytes(StandardCharsets.UTF_8)); }
                }
                int code = c.getResponseCode();
                InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
                String text = in == null ? "" : read(in, 500_000);
                c.disconnect();
                reply(id, new JSONObject().put("ok", code < 400).put("status", code).put("body", text));
            } catch (Exception e) { reply(id, err(e.toString())); }
        });
    }
}
