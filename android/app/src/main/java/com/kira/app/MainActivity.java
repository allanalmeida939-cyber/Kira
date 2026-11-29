package com.kira.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.util.ArrayList;
import java.util.List;

/**
 * Kira no celular: a interface da Kira (a mesma do site, servida pelo PC via Tailscale) em tela cheia, mais a ponte
 * nativa {@link KiraBridge} (window.KiraAndroid) para o que o navegador não alcança: dados do aparelho, sensores,
 * infravermelho e as TVs da rede Wi-Fi onde o celular está.
 */
public class MainActivity extends Activity {
    static final String PREFS = "kira";
    static final String ACTION_CTL = "com.kira.app.CTL"; // botões da notificação fixa (mic, câmera, foto, tela)
    static final String ACTION_TALK = "com.kira.app.TALK"; // atalho / botão da barra: abre já com o microfone ligado
    private boolean pendingTalk;
    static final String KEY_URL = "url";
    private static final int REQ_PERMS = 7;
    private static final int REQ_BG_LOC = 8;

    private WebView web;
    int cutoutTopCss = 0;
    private KiraBridge bridge;
    private PermissionRequest pendingWebPermission;
    private ValueCallback<Uri[]> pendingFiles;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#05030A"));
        // a Kira começa ABAIXO do recorte da câmera (furo no meio do topo, entalhe): mede em cada aparelho
        android.widget.FrameLayout root = new android.widget.FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#05030A"));
        root.addView(web, new android.widget.FrameLayout.LayoutParams(-1, -1));
        setContentView(root);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            int top = 0, bottom = 0, left = 0, right = 0;
            if (Build.VERSION.SDK_INT >= 28 && insets.getDisplayCutout() != null) {
                android.view.DisplayCutout c = insets.getDisplayCutout();
                top = c.getSafeInsetTop(); bottom = c.getSafeInsetBottom(); left = c.getSafeInsetLeft(); right = c.getSafeInsetRight();
            }
            // a Kira ocupa a tela INTEIRA (atrás da câmera também); só o que fica no topo desce: a página recebe
            // a altura do recorte em --kira-cutout-top (px CSS) e o CSS do app afasta relógio/cabeçalhos dela
            float density = getResources().getDisplayMetrics().density;
            cutoutTopCss = Math.round(top / density);
            pushCutout();
            return insets;
        });
        immersive();

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false); // voz da Kira toca sem precisar tocar na tela
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setAllowFileAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " KiraApp/1.0");
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);
        WebView.setWebContentsDebuggingEnabled(true);

        bridge = new KiraBridge(this, web);
        web.addJavascriptInterface(bridge, "KiraAndroid");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                String scheme = u.getScheme() == null ? "" : u.getScheme();
                if (scheme.equals("http") || scheme.equals("https") || scheme.equals("file")) return false;
                try { startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
                return true; // whatsapp://, intent:// etc. abrem no app certo
            }

            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                bridge.pageUrl = url == null ? "" : url; // a ponte só atende a própria Kira
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                bridge.pageUrl = url == null ? "" : url;
                // marca a página como "dentro do app": o CSS/JS do site liga o visual e os recursos do app
                pushCutout();
                view.evaluateJavascript("document.documentElement.classList.add('kira-app');"
                        + "window.dispatchEvent(new Event('kira-app-ready'));", null);
                if (pendingTalk) talkSoon(1500);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                runOnUiThread(() -> {
                    if (hasMediaPermissions()) request.grant(request.getResources());
                    else { pendingWebPermission = request; askMediaPermissions(); }
                });
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                pendingFiles = callback;
                try { startActivityForResult(params.createIntent(), 9); } catch (Exception e) { pendingFiles = null; return false; }
                return true;
            }
        });

        pendingTalk = ACTION_TALK.equals(getIntent().getAction());
        if (ACTION_CTL.equals(getIntent().getAction())) controlSoon(getIntent().getStringExtra("ctl"), 1500);
        String url = savedUrl();
        if (url.isEmpty()) web.loadUrl("file:///android_asset/setup.html");
        else web.loadUrl(url);
        askMediaPermissions();
        ScreenService.sink = this;
        startKiraService();
        askIgnoreBattery();
        askNotificationAccess();
    }

    /** Serviço que mantém a Kira viva (avisos + localização). Chamado de novo quando chega a permissão de local. */
    void startKiraService() {
        try {
            android.content.Intent n = new android.content.Intent(this, NotifyService.class);
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(n); else startService(n);
        } catch (Exception ignored) { }
    }

    /** 2026-11-10: fora da economia de bateria, senão o Android fecha a Kira em segundo plano. Pergunta uma vez por abertura até liberar. */
    private void askIgnoreBattery() {
        if (Build.VERSION.SDK_INT < 23) return;
        try {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
            if (pm != null && !pm.isIgnoringBatteryOptimizations(getPackageName())) {
                startActivity(new android.content.Intent(android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                        Uri.parse("package:" + getPackageName())));
            }
        } catch (Exception ignored) { }
    }

    private boolean has(String perm) { return checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED; }

    /** Localização "o tempo todo": no Android 11+ só dá pela tela de ajustes (o sistema não pergunta junto). */
    private void askBackgroundLocation() {
        if (Build.VERSION.SDK_INT < 29 || !has(Manifest.permission.ACCESS_FINE_LOCATION)
                || has(Manifest.permission.ACCESS_BACKGROUND_LOCATION)) return;
        SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (p.getBoolean("asked_bg_location", false)) return;
        p.edit().putBoolean("asked_bg_location", true).apply();
        requestPermissions(new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, REQ_BG_LOC);
    }

    // ---- tela do celular para a Kira ver (ScreenService) ----
    void requestScreen() {
        runOnUiThread(() -> {
            android.media.projection.MediaProjectionManager mpm =
                    (android.media.projection.MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
            startActivityForResult(mpm.createScreenCaptureIntent(), 11);
        });
    }

    void stopScreen() { stopService(new android.content.Intent(this, ScreenService.class)); }

    void pushScreenFrame(String b64) {
        runOnUiThread(() -> web.evaluateJavascript("window.KiraScreenFrame&&window.KiraScreenFrame('" + b64 + "')", null));
    }

    void screenStopped() {
        runOnUiThread(() -> web.evaluateJavascript("window.KiraScreenStopped&&window.KiraScreenStopped()", null));
    }

    void pushCutout() {
        if (web == null) return;
        int px = Math.max(cutoutTopCss, 24); // sem recorte, ainda deixa o espaço da barra de status escondida
        web.evaluateJavascript("document.documentElement.style.setProperty('--kira-cutout-top','" + px + "px')", null);
    }

    String savedUrl() {
        SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        String url = p.getString(KEY_URL, "");
        return url.isEmpty() ? BuildConfig.KIRA_URL : url;
    }

    void openUrl(String url) {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_URL, url).apply();
        runOnUiThread(() -> web.loadUrl(url));
    }

    void showSetup() { runOnUiThread(() -> web.loadUrl("file:///android_asset/setup.html")); }

    private boolean hasMediaPermissions() {
        return checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    private void askMediaPermissions() {
        List<String> want = new ArrayList<>();
        want.add(Manifest.permission.RECORD_AUDIO);
        want.add(Manifest.permission.CAMERA);
        if (Build.VERSION.SDK_INT >= 33) want.add(Manifest.permission.POST_NOTIFICATIONS);
        want.add(Manifest.permission.ACCESS_FINE_LOCATION); // localização exata (casa / trabalho)
        want.add(Manifest.permission.ACCESS_COARSE_LOCATION);
        List<String> missing = new ArrayList<>();
        for (String p : want) if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) missing.add(p);
        if (!missing.isEmpty()) requestPermissions(missing.toArray(new String[0]), REQ_PERMS);
        else askBackgroundLocation();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (has(Manifest.permission.ACCESS_FINE_LOCATION) || has(Manifest.permission.ACCESS_COARSE_LOCATION)) startKiraService();
        if (code == REQ_PERMS) askBackgroundLocation();
        if (pendingWebPermission != null) {
            if (hasMediaPermissions()) pendingWebPermission.grant(pendingWebPermission.getResources());
            else pendingWebPermission.deny();
            pendingWebPermission = null;
        }
    }

    @Override
    protected void onActivityResult(int req, int res, android.content.Intent data) {
        super.onActivityResult(req, res, data);
        if (req == 11) {
            if (res == RESULT_OK && data != null) {
                android.content.Intent s = new android.content.Intent(this, ScreenService.class).putExtra("code", res).putExtra("data", data);
                if (Build.VERSION.SDK_INT >= 26) startForegroundService(s); else startService(s);
            } else screenStopped();
            return;
        }
        if (req == 9 && pendingFiles != null) {
            pendingFiles.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, data));
            pendingFiles = null;
        }
    }

    private void immersive() {
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    @Override
    public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) immersive();
    }

    @Override
    public void onBackPressed() {
        // a Kira decide primeiro (fechar painel, menu...); se ela não usar, volta a página ou sai
        web.evaluateJavascript("(function(){try{return window.kiraAppBack?window.kiraAppBack():false}catch(e){return false}})()", v -> {
            if ("true".equals(v)) return;
            // 2026-11-10: na tela principal, "voltar" só esconde a Kira (ela continua viva; abrir de novo não recarrega)
            if (web.canGoBack()) web.goBack(); else moveTaskToBack(true);
        });
    }

    @Override
    protected void onNewIntent(android.content.Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (ACTION_TALK.equals(intent.getAction())) { pendingTalk = true; talkSoon(300); }
        if (ACTION_CTL.equals(intent.getAction())) controlSoon(intent.getStringExtra("ctl"), 300);
    }

    /** Botão da notificação fixa: a página faz (mesmo caminho dos botões do app). Tenta de novo se a página ainda carrega. */
    private void controlSoon(String what, long delayMs) {
        if (what == null || !what.matches("[a-z]{2,10}")) return;
        web.postDelayed(() -> web.evaluateJavascript("(function(){return window.KiraNativeControl?(window.KiraNativeControl('" + what + "'),1):0})()",
                v -> { if ("0".equals(v) && delayMs < 6000) controlSoon(what, delayMs * 2); }), delayMs);
    }

    /** Liga o microfone da Kira (a página já sabe entrar na sala de voz sozinha). */
    private void talkSoon(long delayMs) {
        web.postDelayed(() -> {
            pendingTalk = false;
            web.evaluateJavascript("(function(){var v=window.KiraRemoteVoice;if(v&&!v.micOn){v.setMic(true);return 1}return 0})()", null);
        }, delayMs);
    }

    /** Uma vez só: leva às configurações para a Kira ler as notificações dos outros apps (banco, entrega, e-mail). */
    private void askNotificationAccess() {
        SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        String enabled = android.provider.Settings.Secure.getString(getContentResolver(), "enabled_notification_listeners");
        if (p.getBoolean("asked_notif_access", false) || (enabled != null && enabled.contains(getPackageName()))) return;
        p.edit().putBoolean("asked_notif_access", true).apply();
        android.widget.Toast.makeText(this, "Para a Kira ver as notificações dos outros apps, ative a Kira nesta lista.", android.widget.Toast.LENGTH_LONG).show();
        try { startActivity(new android.content.Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS")); } catch (Exception ignored) { }
    }

    @Override
    protected void onPause() { super.onPause(); CookieManager.getInstance().flush(); }

    @Override
    protected void onDestroy() {
        if (bridge != null) bridge.close();
        web.destroy();
        super.onDestroy();
    }
}
