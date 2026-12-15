# Run by the GitHub workflow: writes the Android project into ./android and copies index.html into it.
# v3.2: when the dashboard regains focus it re-raises every app window that was opened with launchRect/launchWin,
# so floating Waze/Spotify/Phone windows no longer get buried when you tap the dashboard.
import os, shutil

FILES = {}

FILES['build.gradle'] = r'''plugins {
    id 'com.android.application' version '8.5.2' apply false
}
'''

FILES['gradle.properties'] = r'''org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.nonTransitiveRClass=true
'''

FILES['settings.gradle'] = r'''pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "CustomHeadUnit"
include ':app'
'''

FILES['app/build.gradle'] = r'''plugins {
    id 'com.android.application'
}
android {
    namespace 'com.customheadunit.app'
    compileSdk 34
    defaultConfig {
        applicationId 'com.customheadunit.app'
        minSdk 26
        targetSdk 34
        versionCode 5
        versionName '3.2-alpha'
    }
    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
    buildTypes {
        release {
            minifyEnabled false
        }
    }
}
'''

FILES['app/src/main/AndroidManifest.xml'] = r'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
    <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
    <uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_SPECIAL_USE" />
    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />

    <queries>
        <intent>
            <action android:name="android.intent.action.MAIN" />
            <category android:name="android.intent.category.LAUNCHER" />
        </intent>
    </queries>

    <application
        android:allowBackup="false"
        android:icon="@drawable/ic_launcher"
        android:label="Custom Head Unit"
        android:theme="@style/AppTheme"
        android:usesCleartextTraffic="true">

        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:launchMode="singleTask"
            android:resizeableActivity="true"
            android:configChanges="orientation|screenSize|smallestScreenSize|screenLayout|keyboardHidden|uiMode">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>

        <service
            android:name=".OverlayService"
            android:exported="false"
            android:foregroundServiceType="specialUse">
            <property
                android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
                android:value="Floating app dock shown over other apps" />
        </service>

        <service
            android:name=".MediaListener"
            android:exported="true"
            android:label="Custom Head Unit"
            android:permission="android.permission.BIND_NOTIFICATION_LISTENER_SERVICE">
            <intent-filter>
                <action android:name="android.service.notification.NotificationListenerService" />
            </intent-filter>
        </service>
    </application>
</manifest>
'''

FILES['app/src/main/java/com/customheadunit/app/MediaListener.java'] = r'''package com.customheadunit.app;

import android.service.notification.NotificationListenerService;

public class MediaListener extends NotificationListenerService {
}
'''

FILES['app/src/main/java/com/customheadunit/app/MainActivity.java'] = r'''package com.customheadunit.app;

import android.Manifest;
import android.app.Activity;
import android.app.ActivityOptions;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Color;
import android.graphics.Rect;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.media.AudioManager;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.view.View;
import android.view.WindowManager;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public class MainActivity extends Activity {
    private WebView wv;
    private SensorManager sm;
    private Sensor lightSensor;
    private volatile float lux = -1f;
    private ValueCallback<Uri[]> chooser;
    private static final int REQ_FILE = 11;
    private static final int REQ_PERM = 12;

    // Windows opened with launchRect/launchWin, remembered so they can be brought back to the front.
    private final Map<String, Rect> pinned = new ConcurrentHashMap<String, Rect>();
    private volatile boolean keepTop = true;
    private long lastRaise = 0;

    private final SensorEventListener lightListener = new SensorEventListener() {
        @Override
        public void onSensorChanged(SensorEvent e) {
            lux = e.values[0];
        }

        @Override
        public void onAccuracyChanged(Sensor s, int a) {
        }
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        wv = new WebView(this);
        wv.setBackgroundColor(Color.parseColor("#0D0F14"));
        setContentView(wv);

        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setAllowFileAccess(true);

        android.webkit.CookieManager cm = android.webkit.CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(wv, true);

        wv.addJavascriptInterface(new Bridge(), "Android");

        wv.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback cb) {
                cb.invoke(origin, true, false);
            }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (chooser != null) {
                    chooser.onReceiveValue(null);
                }
                chooser = cb;
                try {
                    startActivityForResult(p.createIntent(), REQ_FILE);
                } catch (Exception e) {
                    chooser = null;
                    return false;
                }
                return true;
            }
        });

        wv.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (!r.isForMainFrame()) {
                    return false;
                }
                String u = r.getUrl().toString();
                if (u.startsWith("file:")) {
                    return false;
                }
                openExternal(u);
                return true;
            }
        });

        sm = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        lightSensor = sm.getDefaultSensor(Sensor.TYPE_LIGHT);

        List<String> need = new ArrayList<String>();
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            need.add(Manifest.permission.ACCESS_FINE_LOCATION);
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            need.add("android.permission.POST_NOTIFICATIONS");
        }
        if (!need.isEmpty()) {
            requestPermissions(need.toArray(new String[0]), REQ_PERM);
        }

        wv.loadUrl("file:///android_asset/index.html");
    }

    @Override
    protected void onResume() {
        super.onResume();
        wv.onResume();
        if (lightSensor != null) {
            sm.registerListener(lightListener, lightSensor, SensorManager.SENSOR_DELAY_NORMAL);
        }
    }

    @Override
    protected void onPause() {
        if (lightSensor != null) {
            sm.unregisterListener(lightListener);
        }
        super.onPause();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
            raiseSoon();
        }
    }

    // When the dashboard is tapped it comes in front of the floating app windows.
    // Shortly after, bring every remembered window back to the front, in its own zone.
    private void raiseSoon() {
        if (!keepTop || pinned.isEmpty() || wv == null) {
            return;
        }
        wv.postDelayed(new Runnable() {
            @Override
            public void run() {
                raiseAll();
            }
        }, 250);
    }

    private void raiseAll() {
        if (!keepTop || !hasWindowFocus()) {
            return;
        }
        long now = SystemClock.uptimeMillis();
        if (now - lastRaise < 2000) {
            return;
        }
        lastRaise = now;
        for (Map.Entry<String, Rect> e : pinned.entrySet()) {
            startPkg(e.getKey(), true, e.getValue());
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == REQ_FILE && chooser != null) {
            chooser.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, data));
            chooser = null;
            return;
        }
        super.onActivityResult(req, res, data);
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true);
    }

    private static String nz(String s) {
        return s == null ? "" : s;
    }

    private void openExternal(String u) {
        Intent in = null;
        try {
            if (u.startsWith("intent:")) {
                in = Intent.parseUri(u, Intent.URI_INTENT_SCHEME);
            } else {
                in = new Intent(Intent.ACTION_VIEW, Uri.parse(u));
            }
            in.addCategory(Intent.CATEGORY_BROWSABLE);
            in.setComponent(null);
            in.setSelector(null);
            in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            String pk = in.getPackage();
            Uri d = in.getData();
            boolean noTarget = (d == null || d.getHost() == null || d.getHost().length() == 0);
            if (pk != null && noTarget && (in.getAction() == null || Intent.ACTION_VIEW.equals(in.getAction()) || Intent.ACTION_MAIN.equals(in.getAction()))) {
                Intent li = getPackageManager().getLaunchIntentForPackage(pk);
                if (li != null) {
                    li.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(li);
                    return;
                }
            }
            startActivity(in);
        } catch (Exception e) {
            try {
                String fb = (in == null) ? null : in.getStringExtra("browser_fallback_url");
                if (fb != null) {
                    Intent f = new Intent(Intent.ACTION_VIEW, Uri.parse(fb));
                    f.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(f);
                }
            } catch (Exception e2) {
            }
        }
    }

    private boolean startPkg(final String pkg, final boolean windowed, final Rect bounds) {
        try {
            final Intent li = getPackageManager().getLaunchIntentForPackage(pkg);
            if (li == null) {
                return false;
            }
            li.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            if (windowed && bounds != null) {
                pinned.put(pkg, new Rect(bounds));
            }
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        if (windowed) {
                            li.addFlags(Intent.FLAG_ACTIVITY_LAUNCH_ADJACENT);
                            if (bounds != null) {
                                ActivityOptions o = ActivityOptions.makeBasic();
                                o.setLaunchBounds(bounds);
                                startActivity(li, o.toBundle());
                            } else {
                                startActivity(li);
                            }
                        } else {
                            startActivity(li);
                        }
                    } catch (Exception e) {
                    }
                }
            });
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private MediaController pickSession() {
        MediaSessionManager m = (MediaSessionManager) getSystemService(Context.MEDIA_SESSION_SERVICE);
        List<MediaController> l = m.getActiveSessions(new ComponentName(this, MediaListener.class));
        MediaController best = null;
        for (MediaController c : l) {
            PlaybackState st = c.getPlaybackState();
            if (st != null && st.getState() == PlaybackState.STATE_PLAYING) {
                return c;
            }
            if (best == null) {
                best = c;
            }
        }
        return best;
    }

    public class Bridge {
        @JavascriptInterface
        public String apps() {
            try {
                PackageManager pm = getPackageManager();
                Intent i = new Intent(Intent.ACTION_MAIN);
                i.addCategory(Intent.CATEGORY_LAUNCHER);
                List<ResolveInfo> l = pm.queryIntentActivities(i, 0);
                List<String[]> out = new ArrayList<String[]>();
                Set<String> seen = new HashSet<String>();
                for (ResolveInfo r : l) {
                    String p = r.activityInfo.packageName;
                    if (p.equals(getPackageName()) || !seen.add(p)) {
                        continue;
                    }
                    out.add(new String[]{String.valueOf(r.loadLabel(pm)), p});
                }
                Collections.sort(out, new Comparator<String[]>() {
                    @Override
                    public int compare(String[] a, String[] b) {
                        return a[0].compareToIgnoreCase(b[0]);
                    }
                });
                JSONArray arr = new JSONArray();
                for (String[] o : out) {
                    JSONArray e = new JSONArray();
                    e.put(o[0]);
                    e.put(o[1]);
                    arr.put(e);
                }
                return arr.toString();
            } catch (Exception e) {
                return "[]";
            }
        }

        @JavascriptInterface
        public boolean launch(String pkg) {
            return startPkg(pkg, false, null);
        }

        @JavascriptInterface
        public boolean launchWin(String pkg, String mode) {
            DisplayMetrics d = getResources().getDisplayMetrics();
            int w = d.widthPixels;
            int h = d.heightPixels;
            Rect r;
            if ("L".equals(mode)) {
                r = new Rect(0, 0, (int) (w * 0.32f), h);
            } else if ("F".equals(mode)) {
                r = new Rect((int) (w * 0.15f), (int) (h * 0.12f), (int) (w * 0.85f), (int) (h * 0.88f));
            } else {
                r = new Rect((int) (w * 0.32f), 0, w, h);
            }
            return startPkg(pkg, true, r);
        }

        @JavascriptInterface
        public boolean inSplit() {
            return isInMultiWindowMode();
        }

        @JavascriptInterface
        public boolean launchAdjacent(String pkg) {
            return startPkg(pkg, true, null);
        }

        @JavascriptInterface
        public boolean launchRect(String pkg, int l, int t, int r, int b) {
            float d = getResources().getDisplayMetrics().density;
            Rect rc = new Rect(Math.round(l * d), Math.round(t * d), Math.round(r * d), Math.round(b * d));
            return startPkg(pkg, true, rc);
        }

        // Turn the "bring app windows back to the front when the dashboard is tapped" behaviour on or off.
        @JavascriptInterface
        public void keepOnTop(boolean on) {
            keepTop = on;
        }

        // Stop re-raising one app (call this if you close its window and don't want it to reopen).
        @JavascriptInterface
        public void forget(String pkg) {
            pinned.remove(pkg);
        }

        @JavascriptInterface
        public void forgetAll() {
            pinned.clear();
        }

        @JavascriptInterface
        public String assist() {
            try {
                Intent i = new Intent(Intent.ACTION_ASSIST);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
                return "assist";
            } catch (Exception e) {
            }
            try {
                Intent li = getPackageManager().getLaunchIntentForPackage("com.anthropic.claude");
                if (li != null) {
                    li.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(li);
                    return "app";
                }
            } catch (Exception e) {
            }
            return "none";
        }

        @JavascriptInterface
        public String overlay(boolean on, String json) {
            try {
                Intent s = new Intent(MainActivity.this, OverlayService.class);
                if (!on) {
                    stopService(s);
                    return "off";
                }
                if (!Settings.canDrawOverlays(MainActivity.this)) {
                    return "perm";
                }
                s.putExtra("json", json);
                startForegroundService(s);
                return "on";
            } catch (Exception e) {
                return "err";
            }
        }

        @JavascriptInterface
        public void overlayPerm() {
            try {
                Intent p = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName()));
                p.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(p);
            } catch (Exception e) {
            }
        }

        @JavascriptInterface
        public String media() {
            JSONObject o = new JSONObject();
            try {
                MediaController c = pickSession();
                o.put("ok", true);
                if (c != null) {
                    MediaMetadata md = c.getMetadata();
                    PlaybackState st = c.getPlaybackState();
                    o.put("title", md == null ? "" : nz(md.getString(MediaMetadata.METADATA_KEY_TITLE)));
                    o.put("artist", md == null ? "" : nz(md.getString(MediaMetadata.METADATA_KEY_ARTIST)));
                    o.put("app", c.getPackageName());
                    o.put("playing", st != null && st.getState() == PlaybackState.STATE_PLAYING);
                }
            } catch (SecurityException e) {
                try {
                    o.put("ok", false);
                } catch (Exception e2) {
                }
            } catch (Exception e) {
            }
            return o.toString();
        }

        @JavascriptInterface
        public void mediaCmd(String cmd) {
            try {
                MediaController c = pickSession();
                if (c == null) {
                    return;
                }
                MediaController.TransportControls t = c.getTransportControls();
                if ("next".equals(cmd)) {
                    t.skipToNext();
                } else if ("prev".equals(cmd)) {
                    t.skipToPrevious();
                } else if ("toggle".equals(cmd)) {
                    PlaybackState st = c.getPlaybackState();
                    if (st != null && st.getState() == PlaybackState.STATE_PLAYING) {
                        t.pause();
                    } else {
                        t.play();
                    }
                }
            } catch (Exception e) {
            }
        }

        @JavascriptInterface
        public void grantMedia() {
            try {
                Intent i = new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception e) {
            }
        }

        @JavascriptInterface
        public int getVol(int stream) {
            try {
                AudioManager a = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
                int mx = a.getStreamMaxVolume(stream);
                return mx == 0 ? 0 : Math.round(100f * a.getStreamVolume(stream) / mx);
            } catch (Exception e) {
                return 0;
            }
        }

        @JavascriptInterface
        public void setVol(int stream, int pct) {
            try {
                AudioManager a = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
                int mx = a.getStreamMaxVolume(stream);
                a.setStreamVolume(stream, Math.round(mx * pct / 100f), 0);
            } catch (Exception e) {
            }
        }

        @JavascriptInterface
        public void setBrightness(final int pct) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    WindowManager.LayoutParams lp = getWindow().getAttributes();
                    lp.screenBrightness = Math.max(0.05f, Math.min(1f, pct / 100f));
                    getWindow().setAttributes(lp);
                }
            });
        }

        @JavascriptInterface
        public float lux() {
            return lux;
        }
    }
}
'''

FILES['app/src/main/java/com/customheadunit/app/OverlayService.java'] = r'''package com.customheadunit.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.graphics.PixelFormat;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.IBinder;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;

public class OverlayService extends Service {
    private WindowManager wm;
    private LinearLayout box;

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }

    @Override
    public int onStartCommand(Intent i, int flags, int id) {
        startFg();
        String json = (i == null) ? null : i.getStringExtra("json");
        build(json == null ? "[]" : json);
        return START_NOT_STICKY;
    }

    private void startFg() {
        String ch = "dock";
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.createNotificationChannel(new NotificationChannel(ch, "Dock", NotificationManager.IMPORTANCE_MIN));
        Notification.Builder b = new Notification.Builder(this, ch);
        b.setContentTitle("Custom Head Unit dock").setSmallIcon(R.drawable.ic_launcher).setOngoing(true);
        Notification n = b.build();
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(7, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(7, n);
        }
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    private TextView btn(String label, Drawable icon, int color) {
        TextView t = new TextView(this);
        t.setText(label);
        t.setTextColor(color);
        t.setTextSize(11f);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(8), dp(8), dp(8), dp(8));
        if (icon != null) {
            icon.setBounds(0, 0, dp(40), dp(40));
            t.setCompoundDrawables(null, icon, null, null);
            t.setCompoundDrawablePadding(dp(2));
        }
        return t;
    }

    private void build(String json) {
        if (wm == null) {
            wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        }
        if (box != null) {
            try {
                wm.removeView(box);
            } catch (Exception e) {
            }
        }
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(6), dp(6), dp(6), dp(6));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0xE6171A22);
        bg.setCornerRadius(dp(18));
        box.setBackground(bg);
        final PackageManager pm = getPackageManager();

        TextView home = btn("Dash", getDrawable(R.drawable.ic_launcher), 0xFFFFB347);
        home.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Intent in = new Intent(OverlayService.this, MainActivity.class);
                in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
                startActivity(in);
            }
        });
        box.addView(home);

        try {
            JSONArray a = new JSONArray(json);
            for (int k = 0; k < a.length(); k++) {
                JSONObject o = a.getJSONObject(k);
                final String p = o.optString("p");
                Drawable ic = null;
                try {
                    ic = pm.getApplicationIcon(p);
                } catch (Exception e) {
                }
                TextView t = btn(o.optString("n"), ic, 0xFFF1E9DC);
                t.setOnClickListener(new View.OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        try {
                            Intent li = pm.getLaunchIntentForPackage(p);
                            if (li != null) {
                                li.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                                startActivity(li);
                            }
                        } catch (Exception e) {
                        }
                    }
                });
                box.addView(t);
            }
        } catch (Exception e) {
        }

        TextView x = btn("Close", null, 0xFF8D8A84);
        x.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                stopSelf();
            }
        });
        box.addView(x);

        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.END | Gravity.CENTER_VERTICAL;
        wm.addView(box, lp);
    }

    @Override
    public void onDestroy() {
        if (wm != null && box != null) {
            try {
                wm.removeView(box);
            } catch (Exception e) {
            }
        }
        box = null;
        super.onDestroy();
    }
}
'''

FILES['app/src/main/res/values/styles.xml'] = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="AppTheme" parent="android:Theme.DeviceDefault.NoActionBar">
        <item name="android:windowBackground">#0D0F14</item>
        <item name="android:statusBarColor">#0D0F14</item>
        <item name="android:navigationBarColor">#0D0F14</item>
    </style>
</resources>
'''

FILES['app/src/main/res/drawable/ic_launcher.xml'] = r'''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="#0D0F14"
        android:pathData="M0,0h108v108h-108z" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="#FFB347"
        android:strokeWidth="8"
        android:pathData="M54,54m-28,0a28,28 0 1,1 56,0a28,28 0 1,1 -56,0" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="#FFB347"
        android:strokeWidth="8"
        android:strokeLineCap="round"
        android:pathData="M54,54L54,34M54,54L68,62" />
</vector>
'''

for path, text in FILES.items():
    full = os.path.join("android", path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)
assets = os.path.join("android", "app", "src", "main", "assets")
os.makedirs(assets, exist_ok=True)
shutil.copy("index.html", os.path.join(assets, "index.html"))
print("Android project written to ./android")
