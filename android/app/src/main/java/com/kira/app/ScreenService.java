package com.kira.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.util.Base64;
import android.util.DisplayMetrics;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

/**
 * Tela do celular para a Kira ver (o navegador do app não tem compartilhar tela): captura nativa (MediaProjection),
 * uma imagem a cada ~0,7 s, entregue à página que vira vídeo de "compartilhar tela" na sala de voz.
 */
public class ScreenService extends Service {
    static final String CHANNEL = "kira_tela";
    static volatile MainActivity sink;

    private MediaProjection projection;
    private VirtualDisplay display;
    private ImageReader reader;
    private HandlerThread thread;
    private long lastFrame;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) { stopSelf(); return START_NOT_STICKY; }
        startAsForeground();
        int code = intent.getIntExtra("code", 0);
        Intent data = intent.getParcelableExtra("data");
        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        projection = mpm.getMediaProjection(code, data);
        if (projection == null) { stopSelf(); return START_NOT_STICKY; }
        projection.registerCallback(new MediaProjection.Callback() {
            @Override public void onStop() { stopSelf(); }
        }, null);

        DisplayMetrics dm = getResources().getDisplayMetrics();
        float scale = Math.min(1f, 720f / Math.min(dm.widthPixels, dm.heightPixels));
        int w = Math.round(dm.widthPixels * scale) / 2 * 2, h = Math.round(dm.heightPixels * scale) / 2 * 2;
        thread = new HandlerThread("kira-tela");
        thread.start();
        Handler handler = new Handler(thread.getLooper());
        reader = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 2);
        reader.setOnImageAvailableListener(r -> {
            Image img = r.acquireLatestImage();
            if (img == null) return;
            try {
                long now = System.currentTimeMillis();
                if (now - lastFrame < 700) return;
                lastFrame = now;
                Image.Plane p = img.getPlanes()[0];
                ByteBuffer buf = p.getBuffer();
                int rowPad = p.getRowStride() - p.getPixelStride() * w;
                Bitmap bmp = Bitmap.createBitmap(w + rowPad / p.getPixelStride(), h, Bitmap.Config.ARGB_8888);
                bmp.copyPixelsFromBuffer(buf);
                Bitmap crop = Bitmap.createBitmap(bmp, 0, 0, w, h);
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                crop.compress(Bitmap.CompressFormat.JPEG, 60, out);
                bmp.recycle(); crop.recycle();
                MainActivity a = sink;
                if (a != null) a.pushScreenFrame(Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP));
            } catch (Exception ignored) {
            } finally { img.close(); }
        }, handler);
        display = projection.createVirtualDisplay("kira-tela", w, h, dm.densityDpi,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.getSurface(), null, handler);
        return START_NOT_STICKY;
    }

    private void startAsForeground() {
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CHANNEL) == null)
            nm.createNotificationChannel(new NotificationChannel(CHANNEL, "Kira vendo a tela", NotificationManager.IMPORTANCE_LOW));
        Notification n = new Notification.Builder(this, CHANNEL)
                .setContentTitle("Kira está vendo a sua tela")
                .setContentText("Toque em parar no app quando quiser.")
                .setSmallIcon(R.drawable.kira_notify).setColor(0xFFA855F7)
                .setLargeIcon(android.graphics.BitmapFactory.decodeResource(getResources(), R.drawable.kira_icon))
                .setOngoing(true).build();
        if (Build.VERSION.SDK_INT >= 29) startForeground(42, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
        else startForeground(42, n);
    }

    @Override
    public void onDestroy() {
        try { if (display != null) display.release(); } catch (Exception ignored) { }
        try { if (reader != null) reader.close(); } catch (Exception ignored) { }
        try { if (projection != null) projection.stop(); } catch (Exception ignored) { }
        if (thread != null) thread.quitSafely();
        MainActivity a = sink;
        if (a != null) a.screenStopped();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
