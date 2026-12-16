# Run by the GitHub workflow: writes the Android project into ./android and copies index.html into it.
# v3.2: when the dashboard regains focus it re-raises every app window that was opened with launchRect/launchWin,
# so floating Waze/Spotify/Phone windows no longer get buried when you tap the dashboard.
import os, shutil, base64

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
        versionCode 8
        versionName '3.4-alpha'
    }
    signingConfigs {
        debug {
            storeFile file('debug.keystore')
            storePassword 'android'
            keyAlias 'androiddebugkey'
            keyPassword 'android'
        }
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
    <uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED" />

    <queries>
        <intent>
            <action android:name="android.appwidget.action.APPWIDGET_UPDATE" />
        </intent>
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
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.HOME" />
                <category android:name="android.intent.category.DEFAULT" />
            </intent-filter>
        </activity>

        <receiver
            android:name=".BootReceiver"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
            </intent-filter>
        </receiver>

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
import android.appwidget.AppWidgetHost;
import android.appwidget.AppWidgetHostView;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProviderInfo;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.webkit.ConsoleMessage;
import android.widget.FrameLayout;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.util.HashMap;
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

    // Widgets are real Android views placed over the web page, one per dashboard zone.
    private FrameLayout root;
    private AppWidgetManager awm;
    private AppWidgetHost host;
    private final Map<String, AppWidgetHostView> wviews = new HashMap<String, AppWidgetHostView>();
    private final Map<String, String> lastRect = new HashMap<String, String>();
    private volatile String pendingZone = null;
    private volatile int pendingId = -1;
    private static final int REQ_BIND = 13;
    private static final int REQ_CFG = 14;
    private static final int HOST_ID = 1024;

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
        HLog.init(this);
        installCrashLogger();
        logDeviceInfo();
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        wv = new WebView(this);
        wv.setBackgroundColor(Color.parseColor("#0D0F14"));
        root = new FrameLayout(this);
        root.addView(wv, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(root);
        awm = AppWidgetManager.getInstance(this);
        host = new AppWidgetHost(this, HOST_ID);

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
            public boolean onConsoleMessage(ConsoleMessage cm) {
                ConsoleMessage.MessageLevel lv = cm.messageLevel();
                if (lv == ConsoleMessage.MessageLevel.ERROR || lv == ConsoleMessage.MessageLevel.WARNING) {
                    HLog.w("page", lv + ": " + cm.message() + " (" + cm.sourceId() + ":" + cm.lineNumber() + ")");
                }
                return true;
            }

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
        restoreWidgets();
    }

    @Override
    protected void onStart() {
        super.onStart();
        try {
            host.startListening();
        } catch (Exception e) {
            HLog.w("widget", "startListening failed: " + e);
        }
    }

    @Override
    protected void onStop() {
        try {
            host.stopListening();
        } catch (Exception e) {
        }
        super.onStop();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        for (int i = 0; i < perms.length && i < results.length; i++) {
            HLog.w("perm", perms[i] + " = " + (results[i] == PackageManager.PERMISSION_GRANTED ? "granted" : "denied"));
        }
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
        if (req == REQ_BIND || req == REQ_CFG) {
            handleWidgetResult(req, res);
            return;
        }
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

    private void installCrashLogger() {
        final Thread.UncaughtExceptionHandler prev = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler(new Thread.UncaughtExceptionHandler() {
            @Override
            public void uncaughtException(Thread t, Throwable e) {
                try {
                    StringWriter sw = new StringWriter();
                    e.printStackTrace(new PrintWriter(sw));
                    HLog.w("CRASH", "thread " + t.getName() + "\n" + sw.toString());
                } catch (Exception ignore) {
                }
                if (prev != null) {
                    prev.uncaughtException(t, e);
                }
            }
        });
    }

    private void logDeviceInfo() {
        try {
            PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            DisplayMetrics d = getResources().getDisplayMetrics();
            HLog.w("start", "Custom Head Unit " + pi.versionName + " on " + Build.MANUFACTURER + " " + Build.MODEL
                    + ", Android " + Build.VERSION.RELEASE + " (API " + Build.VERSION.SDK_INT + "), screen "
                    + d.widthPixels + "x" + d.heightPixels + " density " + d.density
                    + ", overlayPermission=" + Settings.canDrawOverlays(this)
                    + ", location=" + (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED));
        } catch (Exception e) {
            HLog.w("start", "device info failed: " + e);
        }
    }

    private void restoreWidgets() {
        try {
            SharedPreferences p = getSharedPreferences("chu_widgets", MODE_PRIVATE);
            for (Map.Entry<String, ?> en : p.getAll().entrySet()) {
                int id = ((Number) en.getValue()).intValue();
                AppWidgetProviderInfo info = awm.getAppWidgetInfo(id);
                if (info == null) {
                    p.edit().remove(en.getKey()).apply();
                    continue;
                }
                attachWidget(en.getKey(), id, info);
            }
        } catch (Exception e) {
            HLog.w("widget", "restore failed: " + e);
        }
    }

    private void attachWidget(String zone, int id, AppWidgetProviderInfo info) {
        AppWidgetHostView old = wviews.remove(zone);
        if (old != null) {
            root.removeView(old);
        }
        AppWidgetHostView hv = host.createView(this, id, info);
        hv.setVisibility(View.GONE);
        root.addView(hv, new FrameLayout.LayoutParams(1, 1));
        wviews.put(zone, hv);
        lastRect.remove(zone);
        HLog.w("widget", "attached " + info.provider.flattenToShortString() + " to zone " + zone);
    }

    private void afterBind(int id) {
        try {
            AppWidgetProviderInfo info = awm.getAppWidgetInfo(id);
            if (info == null) {
                host.deleteAppWidgetId(id);
                HLog.w("widget", "bind gave no provider info");
                return;
            }
            if (info.configure != null) {
                host.startAppWidgetConfigureActivityForResult(this, id, 0, REQ_CFG, null);
                return;
            }
            finishWidget(id);
        } catch (Exception e) {
            HLog.w("widget", "configure step failed: " + e);
            finishWidget(id);
        }
    }

    private void finishWidget(int id) {
        try {
            String zone = pendingZone;
            AppWidgetProviderInfo info = awm.getAppWidgetInfo(id);
            if (zone == null || info == null) {
                return;
            }
            SharedPreferences p = getSharedPreferences("chu_widgets", MODE_PRIVATE);
            int old = p.getInt(zone, -1);
            if (old >= 0 && old != id) {
                host.deleteAppWidgetId(old);
            }
            p.edit().putInt(zone, id).apply();
            attachWidget(zone, id, info);
            pendingZone = null;
            pendingId = -1;
            notifyWidgets();
        } catch (Exception e) {
            HLog.w("widget", "finish failed: " + e);
        }
    }

    private void handleWidgetResult(int req, int res) {
        if (res == RESULT_OK) {
            if (req == REQ_BIND) {
                afterBind(pendingId);
            } else {
                finishWidget(pendingId);
            }
        } else {
            if (pendingId >= 0) {
                try {
                    host.deleteAppWidgetId(pendingId);
                } catch (Exception e) {
                }
            }
            pendingZone = null;
            pendingId = -1;
            HLog.w("widget", "cancelled at step " + req);
        }
    }

    private void removeWidget(String zone) {
        AppWidgetHostView hv = wviews.remove(zone);
        if (hv != null) {
            root.removeView(hv);
        }
        lastRect.remove(zone);
        SharedPreferences p = getSharedPreferences("chu_widgets", MODE_PRIVATE);
        int id = p.getInt(zone, -1);
        if (id >= 0) {
            host.deleteAppWidgetId(id);
        }
        p.edit().remove(zone).apply();
        HLog.w("widget", "removed widget from zone " + zone);
        notifyWidgets();
    }

    private void notifyWidgets() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                wv.evaluateJavascript("window.chuWidgetsChanged&&window.chuWidgetsChanged()", null);
            }
        });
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
        if (windowed && bounds != null && "full".equals(winMode())) {
            return startPkg(pkg, false, null);
        }
        try {
            final Intent li = getPackageManager().getLaunchIntentForPackage(pkg);
            if (li == null) {
                HLog.w("launch", "no launch intent for " + pkg + " (not installed?)");
                return false;
            }
            HLog.w("launch", pkg + " windowed=" + windowed + " bounds=" + bounds);
            li.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            if (windowed && bounds != null) {
                pinned.put(pkg, new Rect(bounds));
            }
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        if (windowed) {
                            boolean split = "split".equals(winMode());
                            if (split) {
                                li.addFlags(Intent.FLAG_ACTIVITY_LAUNCH_ADJACENT);
                            }
                            if (bounds != null) {
                                ActivityOptions o = ActivityOptions.makeBasic();
                                o.setLaunchBounds(bounds);
                                if (!split) {
                                    try {
                                        ActivityOptions.class.getMethod("setLaunchWindowingMode", int.class).invoke(o, 5);
                                    } catch (Throwable t) {
                                        HLog.w("launch", "freeform request not available: " + t);
                                    }
                                }
                                startActivity(li, o.toBundle());
                            } else {
                                startActivity(li);
                            }
                        } else {
                            startActivity(li);
                        }
                    } catch (Exception e) {
                        HLog.w("launch", "failed for " + pkg + ": " + e);
                    }
                }
            });
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    // Saved window alignment: per-mille (0..1000) of the screen, stored as "l,t,r,b" under aln_<key>.
    private Rect savedAlign(String key) {
        try {
            String v = getSharedPreferences("chu", MODE_PRIVATE).getString("aln_" + key, "");
            if (v == null || v.length() < 7) {
                return null;
            }
            String[] a = v.split(",");
            DisplayMetrics d = getResources().getDisplayMetrics();
            int w = d.widthPixels;
            int h = d.heightPixels;
            return new Rect(Integer.parseInt(a[0]) * w / 1000, Integer.parseInt(a[1]) * h / 1000,
                    Integer.parseInt(a[2]) * w / 1000, Integer.parseInt(a[3]) * h / 1000);
        } catch (Exception e) {
            return null;
        }
    }

    private String winMode() {
        return getSharedPreferences("chu", MODE_PRIVATE).getString("winmode", "float");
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
            Rect sv = savedAlign(mode == null ? "M" : mode);
            if (sv != null) {
                r = sv;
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
            Rect sv = savedAlign("M");
            if (sv != null) {
                rc = sv;
            }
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
        public String getAlign(String key) {
            return getSharedPreferences("chu", MODE_PRIVATE).getString("aln_" + key, "");
        }

        @JavascriptInterface
        public void setAlign(String key, int l, int t, int r, int b) {
            getSharedPreferences("chu", MODE_PRIVATE).edit().putString("aln_" + key, l + "," + t + "," + r + "," + b).apply();
            HLog.w("align", key + " saved " + l + "," + t + "," + r + "," + b);
        }

        @JavascriptInterface
        public void clearAlign(String key) {
            getSharedPreferences("chu", MODE_PRIVATE).edit().remove("aln_" + key).apply();
        }

        // Open an app at the given per-mille rectangle (used by the alignment tool's Test button).
        @JavascriptInterface
        public boolean testWin(String pkg, int l, int t, int r, int b) {
            DisplayMetrics d = getResources().getDisplayMetrics();
            int w = d.widthPixels;
            int h = d.heightPixels;
            return startPkg(pkg, true, new Rect(l * w / 1000, t * h / 1000, r * w / 1000, b * h / 1000));
        }

        @JavascriptInterface
        public String winCaps() {
            int s1 = 0;
            int s2 = 0;
            boolean ff = false;
            try {
                ff = getPackageManager().hasSystemFeature("android.software.freeform_window_management");
            } catch (Exception e) {
            }
            try {
                s1 = Settings.Global.getInt(getContentResolver(), "enable_freeform_support", 0);
                s2 = Settings.Global.getInt(getContentResolver(), "force_resizable_activities", 0);
            } catch (Exception e) {
            }
            return "{\"ff\":" + ff + ",\"s1\":" + s1 + ",\"s2\":" + s2 + ",\"sdk\":" + Build.VERSION.SDK_INT + "}";
        }

        @JavascriptInterface
        public void devSettings() {
            try {
                Intent i = new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception e) {
                HLog.w("start", "developer settings failed: " + e);
            }
        }

        @JavascriptInterface
        public String getWinMode() {
            return winMode();
        }

        @JavascriptInterface
        public void setWinMode(String m) {
            MainActivity.this.getSharedPreferences("chu", MODE_PRIVATE).edit().putString("winmode", m).apply();
            HLog.w("start", "app window mode set to " + m);
        }

        @JavascriptInterface
        public void log(String m) {
            HLog.w("page", m);
        }

        @JavascriptInterface
        public String getLog() {
            return HLog.read(40000);
        }

        @JavascriptInterface
        public void clearLog() {
            HLog.clear();
            HLog.w("log", "cleared");
        }

        @JavascriptInterface
        public void shareLog() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent s = new Intent(Intent.ACTION_SEND);
                        s.setType("text/plain");
                        s.putExtra(Intent.EXTRA_SUBJECT, "Custom Head Unit log");
                        s.putExtra(Intent.EXTRA_TEXT, HLog.read(60000));
                        startActivity(Intent.createChooser(s, "Share log"));
                    } catch (Exception e) {
                        HLog.w("log", "share failed: " + e);
                    }
                }
            });
        }

        @JavascriptInterface
        public void copyText(final String t) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                        cm.setPrimaryClip(ClipData.newPlainText("log", t));
                    } catch (Exception e) {
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean getAutoStart() {
            return MainActivity.this.getSharedPreferences("chu", MODE_PRIVATE).getBoolean("autostart", true);
        }

        @JavascriptInterface
        public void setAutoStart(boolean on) {
            MainActivity.this.getSharedPreferences("chu", MODE_PRIVATE).edit().putBoolean("autostart", on).apply();
            HLog.w("start", "start at boot set to " + on);
        }

        @JavascriptInterface
        public boolean hasOverlay() {
            return Settings.canDrawOverlays(MainActivity.this);
        }

        @JavascriptInterface
        public void homeSettings() {
            try {
                Intent i = new Intent(Settings.ACTION_HOME_SETTINGS);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception e) {
                HLog.w("start", "home settings failed: " + e);
            }
        }

        @JavascriptInterface
        public String widgetProviders() {
            JSONArray arr = new JSONArray();
            try {
                PackageManager pm = getPackageManager();
                List<String[]> rows = new ArrayList<String[]>();
                for (AppWidgetProviderInfo info : awm.getInstalledProviders()) {
                    String app = info.provider.getPackageName();
                    try {
                        app = String.valueOf(pm.getApplicationLabel(pm.getApplicationInfo(info.provider.getPackageName(), 0)));
                    } catch (Exception e) {
                    }
                    rows.add(new String[]{app + ": " + info.loadLabel(pm), info.provider.flattenToString()});
                }
                Collections.sort(rows, new Comparator<String[]>() {
                    @Override
                    public int compare(String[] a, String[] b) {
                        return a[0].compareToIgnoreCase(b[0]);
                    }
                });
                for (String[] r : rows) {
                    JSONObject o = new JSONObject();
                    o.put("n", r[0]);
                    o.put("c", r[1]);
                    arr.put(o);
                }
            } catch (Exception e) {
                HLog.w("widget", "listing providers failed: " + e);
            }
            return arr.toString();
        }

        @JavascriptInterface
        public String widgetList() {
            JSONArray arr = new JSONArray();
            try {
                SharedPreferences p = MainActivity.this.getSharedPreferences("chu_widgets", MODE_PRIVATE);
                PackageManager pm = getPackageManager();
                for (Map.Entry<String, ?> en : p.getAll().entrySet()) {
                    AppWidgetProviderInfo info = awm.getAppWidgetInfo(((Number) en.getValue()).intValue());
                    JSONObject o = new JSONObject();
                    o.put("zone", en.getKey());
                    o.put("label", info == null ? "(missing)" : String.valueOf(info.loadLabel(pm)));
                    arr.put(o);
                }
            } catch (Exception e) {
                HLog.w("widget", "list failed: " + e);
            }
            return arr.toString();
        }

        @JavascriptInterface
        public String widgetAdd(final String zone, String comp) {
            try {
                ComponentName cn = ComponentName.unflattenFromString(comp);
                if (cn == null) {
                    return "err";
                }
                final int id = host.allocateAppWidgetId();
                pendingZone = zone;
                pendingId = id;
                HLog.w("widget", "adding " + comp + " to zone " + zone);
                if (awm.bindAppWidgetIdIfAllowed(id, cn)) {
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            afterBind(id);
                        }
                    });
                    return "ok";
                }
                final Intent i = new Intent(AppWidgetManager.ACTION_APPWIDGET_BIND);
                i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
                i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_PROVIDER, cn);
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        try {
                            startActivityForResult(i, REQ_BIND);
                        } catch (Exception e) {
                            HLog.w("widget", "permission screen failed: " + e);
                        }
                    }
                });
                return "bind";
            } catch (Exception e) {
                HLog.w("widget", "add failed: " + e);
                return "err";
            }
        }

        @JavascriptInterface
        public void widgetRemove(final String zone) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    removeWidget(zone);
                }
            });
        }

        @JavascriptInterface
        public void widgetRect(final String zone, int l, int t, int r, int b, final boolean vis) {
            final float d = getResources().getDisplayMetrics().density;
            final int left = Math.round(l * d);
            final int top = Math.round(t * d);
            final int w = Math.max(1, Math.round((r - l) * d));
            final int h = Math.max(1, Math.round((b - t) * d));
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    AppWidgetHostView hv = wviews.get(zone);
                    if (hv == null) {
                        return;
                    }
                    if (!vis) {
                        if (hv.getVisibility() != View.GONE) {
                            hv.setVisibility(View.GONE);
                        }
                        return;
                    }
                    String key = left + "," + top + "," + w + "," + h;
                    if (!key.equals(lastRect.get(zone))) {
                        lastRect.put(zone, key);
                        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(w, h);
                        lp.leftMargin = left;
                        lp.topMargin = top;
                        hv.setLayoutParams(lp);
                        int wd = Math.round(w / d);
                        int hd = Math.round(h / d);
                        hv.updateAppWidgetSize(null, wd, hd, wd, hd);
                    }
                    if (hv.getVisibility() != View.VISIBLE) {
                        hv.setVisibility(View.VISIBLE);
                    }
                }
            });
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

FILES['app/src/main/java/com/customheadunit/app/HLog.java'] = r'''package com.customheadunit.app;

import android.content.Context;
import java.io.File;
import java.io.FileWriter;
import java.io.RandomAccessFile;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

// Small file logger. Everything that matters (launches, permissions, widgets, page errors, crashes) lands here.
public final class HLog {
    private static File file;
    private static final long MAX_BYTES = 400000L;

    private HLog() {
    }

    public static synchronized void init(Context c) {
        if (file == null) {
            file = new File(c.getApplicationContext().getFilesDir(), "headunit.log");
        }
    }

    public static synchronized void w(String tag, String msg) {
        if (file == null) {
            return;
        }
        try {
            if (file.length() > MAX_BYTES) {
                String keep = read(150000);
                FileWriter t = new FileWriter(file, false);
                t.write(keep);
                t.close();
            }
            FileWriter fw = new FileWriter(file, true);
            fw.write(new SimpleDateFormat("MM-dd HH:mm:ss.SSS", Locale.US).format(new Date()) + " [" + tag + "] " + msg + "\n");
            fw.close();
        } catch (Exception e) {
        }
    }

    public static synchronized String read(int maxBytes) {
        if (file == null || !file.exists()) {
            return "";
        }
        try {
            RandomAccessFile r = new RandomAccessFile(file, "r");
            long len = r.length();
            byte[] buf = new byte[(int) Math.min((long) maxBytes, len)];
            r.seek(len - buf.length);
            r.readFully(buf);
            r.close();
            return new String(buf, "UTF-8");
        } catch (Exception e) {
            return "";
        }
    }

    public static synchronized void clear() {
        if (file != null) {
            file.delete();
        }
    }
}
'''

FILES['app/src/main/java/com/customheadunit/app/BootReceiver.java'] = r'''package com.customheadunit.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.provider.Settings;

public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        String a = (i == null) ? null : i.getAction();
        if (!Intent.ACTION_BOOT_COMPLETED.equals(a)) {
            return;
        }
        HLog.init(c);
        boolean on = c.getSharedPreferences("chu", Context.MODE_PRIVATE).getBoolean("autostart", true);
        boolean ov = Settings.canDrawOverlays(c);
        HLog.w("boot", "boot completed, startAtBoot=" + on + ", overlayPermission=" + ov);
        if (!on || !ov) {
            return;
        }
        try {
            Intent s = new Intent(c, MainActivity.class);
            s.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(s);
        } catch (Exception e) {
            HLog.w("boot", "start failed: " + e);
        }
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

EXTRAS_JS = r'''(function(){
  var A=window.Android;
  if(!A){return;}
  var ZONES=[['navwin','App window zone'],['radar','Weather radar zone'],['apps','Apps zone'],['map','Map zone'],['media','Media zone']];
  var cur=[],view=null;
  function parse(s,d){try{return JSON.parse(s);}catch(e){return d;}}
  function refresh(){cur=parse(A.widgetList(),[]);}
  function zname(z){for(var i=0;i<ZONES.length;i++){if(ZONES[i][0]===z){return ZONES[i][1];}}return z;}
  refresh();
  window.chuWidgetsChanged=function(){refresh();if(view){view();}};

  // Keep each native widget on top of its dashboard zone, and hide it when the zone is not on screen.
  setInterval(function(){
    var pk=document.getElementById('pick'),blocked=!!(pk&&!pk.hidden);
    cur.forEach(function(w){
      var el=document.getElementById('w-'+w.zone),vis=false,r={left:0,top:0,right:0,bottom:0};
      if(el&&!el.hidden&&!blocked){var b=el.getBoundingClientRect(),tb=el.querySelector('.tabs'),top=b.top;if(tb){top=tb.getBoundingClientRect().bottom;}if(b.width>60&&b.bottom-top>60){vis=true;r={left:b.left,top:top,right:b.right,bottom:b.bottom};}}
      try{A.widgetRect(w.zone,Math.round(r.left)+4,Math.round(r.top)+4,Math.round(r.right)-4,Math.round(r.bottom)-4,vis);}catch(e){}
    });
  },350);

  function picker(zone,H){
    var p=document.getElementById('pick');if(!p){return;}
    p.textContent='';
    var c=document.createElement('div');c.className='pickc';
    var t=document.createElement('b');t.textContent='Choose a widget for the '+zname(zone);c.appendChild(t);
    var q=document.createElement('input');q.className='in';q.type='search';q.placeholder='Search';
    var l=document.createElement('div');l.className='plist';
    var list=parse(A.widgetProviders(),[]);
    function draw(){
      l.textContent='';var s=q.value.toLowerCase();
      list.filter(function(w){return w.n.toLowerCase().indexOf(s)>-1;}).forEach(function(w){
        var r=document.createElement('button');r.type='button';r.className='prow';r.textContent=w.n;
        r.addEventListener('click',function(){
          p.hidden=true;
          var res=A.widgetAdd(zone,w.c);
          if(res==='bind'){H.toast('Approve the permission prompt');}
          else if(res==='err'){H.toast('Could not add that widget');}
        });
        l.appendChild(r);
      });
      if(!l.childNodes.length){var e=document.createElement('div');e.className='hint';e.textContent=list.length?'No match':'No widgets found on this tablet';l.appendChild(e);}
    }
    q.addEventListener('input',draw);draw();
    c.appendChild(q);c.appendChild(l);c.appendChild(H.btn('Cancel',function(){p.hidden=true;}));
    p.appendChild(c);p.hidden=false;
  }

  function align(key,title,H){
    var W=window.innerWidth,Hh=window.innerHeight;
    var d=A.getAlign(key);
    var defs={M:[320,0,1000,1000],L:[0,0,320,1000],F:[150,120,850,880]};
    var v=d?d.split(',').map(Number):defs[key];
    var R={l:v[0]*W/1000,t:v[1]*Hh/1000,r:v[2]*W/1000,b:v[3]*Hh/1000};
    var apps=parse(A.apps(),[]),pk='com.waze',have=false;
    apps.forEach(function(a){if(a[1]===pk){have=true;}});
    if(!have&&apps.length){pk=apps[0][1];}
    function pm(x,n){return Math.round(x*1000/n);}
    var ov=H.mk('div',null);
    ov.style.cssText='position:fixed;left:0;top:0;right:0;bottom:0;z-index:99999;background:rgba(0,0,0,.6);touch-action:none;color:#fff;font:14px sans-serif';
    var box=H.mk('div',null);
    box.style.cssText='position:absolute;border:3px solid #ffb347;background:rgba(255,179,71,.15);box-sizing:border-box;touch-action:none';
    var lab=H.mk('div',null);
    lab.style.cssText='position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);font-weight:700;text-align:center;pointer-events:none;white-space:pre';
    box.appendChild(lab);
    function mkpin(){var p=H.mk('div',null);p.style.cssText='position:absolute;width:64px;height:64px;margin:-32px 0 0 -32px;border-radius:50%;background:#ffb347;border:4px solid #fff;touch-action:none';return p;}
    var p1=mkpin(),p2=mkpin();
    function clamp(){var m=140;R.l=Math.max(0,Math.min(R.l,W-m));R.t=Math.max(0,Math.min(R.t,Hh-m));R.r=Math.min(W,Math.max(R.r,R.l+m));R.b=Math.min(Hh,Math.max(R.b,R.t+m));}
    function draw(){clamp();
      box.style.left=R.l+'px';box.style.top=R.t+'px';box.style.width=(R.r-R.l)+'px';box.style.height=(R.b-R.t)+'px';
      p1.style.left=R.l+'px';p1.style.top=R.t+'px';p2.style.left=R.r+'px';p2.style.top=R.b+'px';
      lab.textContent=title+'\n'+Math.round(R.l)+','+Math.round(R.t)+' to '+Math.round(R.r)+','+Math.round(R.b);}
    function drag(p,fx){
      p.addEventListener('pointerdown',function(e){p.setPointerCapture(e.pointerId);e.preventDefault();});
      p.addEventListener('pointermove',function(e){if(p.hasPointerCapture(e.pointerId)){fx(e.clientX,e.clientY);draw();}});
    }
    drag(p1,function(x,y){R.l=x;R.t=y;});
    drag(p2,function(x,y){R.r=x;R.b=y;});
    var mv=null;
    box.addEventListener('pointerdown',function(e){if(e.target!==box&&e.target!==lab){return;}box.setPointerCapture(e.pointerId);mv={x:e.clientX,y:e.clientY,l:R.l,t:R.t,w:R.r-R.l,h:R.b-R.t};});
    box.addEventListener('pointermove',function(e){if(!mv){return;}R.l=Math.max(0,Math.min(W-mv.w,mv.l+e.clientX-mv.x));R.t=Math.max(0,Math.min(Hh-mv.h,mv.t+e.clientY-mv.y));R.r=R.l+mv.w;R.b=R.t+mv.h;draw();});
    box.addEventListener('pointerup',function(){mv=null;});
    var panel=H.mk('div',null);
    panel.style.cssText='position:absolute;left:50%;transform:translateX(-50%);bottom:8px;background:#11151c;border:1px solid #2a2f3b;border-radius:12px;padding:8px;max-width:96%;z-index:3';
    var atTop=false;
    [['Left','l'],['Top','t'],['Right','r'],['Bottom','b']].forEach(function(e){
      var row=H.mk('div','erow');row.appendChild(H.mk('span',null,e[0]+' edge'));
      [-10,-1,1,10].forEach(function(n){row.appendChild(H.btn((n>0?'+':'')+n,function(){R[e[1]]+=n;draw();}));});
      panel.appendChild(row);
    });
    var pr=H.mk('div','erow');
    pr.appendChild(H.sel(apps.map(function(a){return [a[1],a[0]];}),pk,function(x){pk=x;}));
    pr.appendChild(H.btn('Test open',function(){clamp();var ok=false;try{ok=A.testWin(pk,pm(R.l,W),pm(R.t,Hh),pm(R.r,W),pm(R.b,Hh));}catch(x){}if(!ok){H.toast('App not found');}}));
    panel.appendChild(pr);
    var br=H.mk('div','erow');
    br.appendChild(H.btn('Save',function(){clamp();A.setAlign(key,pm(R.l,W),pm(R.t,Hh),pm(R.r,W),pm(R.b,Hh));H.toast('Saved');}));
    br.appendChild(H.btn('Reset',function(){A.clearAlign(key);var f=defs[key];R={l:f[0]*W/1000,t:f[1]*Hh/1000,r:f[2]*W/1000,b:f[3]*Hh/1000};draw();H.toast('Back to default');}));
    br.appendChild(H.btn('Panel up/down',function(){atTop=!atTop;panel.style.bottom=atTop?'auto':'8px';panel.style.top=atTop?'8px':'auto';}));
    br.appendChild(H.btn('Close',function(){ov.remove();}));
    panel.appendChild(br);
    ov.appendChild(box);ov.appendChild(p1);ov.appendChild(p2);ov.appendChild(panel);
    document.body.appendChild(ov);draw();
  }

  window.chuUI={
    widgets:function(g,H){
      var zone=ZONES[0][0],box=H.mk('div',null);
      function render(){
        box.textContent='';
        if(!cur.length){box.appendChild(H.mk('div','hint','No widgets yet.'));}
        cur.forEach(function(w){
          var row=H.mk('div','erow');
          row.appendChild(H.mk('span',null,w.label+' \u2192 '+zname(w.zone)));
          row.appendChild(H.btn('Remove',function(){A.widgetRemove(w.zone);}));
          box.appendChild(row);
        });
      }
      view=render;render();
      g.appendChild(box);
      g.appendChild(H.field('Show widget in',H.sel(ZONES,zone,function(v){zone=v;})));
      g.appendChild(H.btn('Choose widget\u2026',function(){picker(zone,H);}));
      g.appendChild(H.mk('div','hint','The widget fills the chosen zone. That zone must be on screen: set one of the Layout sections to it first (Basic tab, Layout). Widgets cover whatever the zone normally shows.'));
    },
    windows:function(g,H){
      var st=H.mk('div','hint','');
      function upd(){
        var c=parse(A.winCaps(),{});
        var ok=c.ff||c.s1===1||c.s2===1;
        st.textContent=ok?'Floating windows: switched on in Android, so app windows can be sized and placed exactly.':'Floating windows: NOT switched on in Android yet, so it ignores window sizes and may use split screen. Open Developer options and turn on \u201cEnable freeform windows\u201d and \u201cForce activities to be resizable\u201d, then restart the tablet.';
      }
      upd();document.addEventListener('visibilitychange',upd);
      g.appendChild(st);
      g.appendChild(H.btn('Open Developer options',function(){A.devSettings();}));
      g.appendChild(H.field('Open apps',H.sel([['float','Floating window (exact size)'],['split','Split screen'],['full','Full screen']],A.getWinMode(),function(v){A.setWinMode(v);})));
      [['M','Align main window (map area)'],['L','Align left window'],['F','Align floating window']].forEach(function(x){
        g.appendChild(H.btn(x[1],function(){align(x[0],x[1],H);}));
      });
      g.appendChild(H.mk('div','hint','Drag the two corner pins (or the whole box) to place a window anywhere, then use the nudge buttons for fine tuning and Test open to check. Taskbar apps set to that position open exactly there. Open this from the full-screen dashboard, not from split screen.'));
    },
    startup:function(g,H){
      g.appendChild(H.check('Start the dashboard when the tablet boots',function(){return !!A.getAutoStart();},function(v){A.setAutoStart(v);}));
      var st=H.mk('div','hint','');
      function upd(){st.textContent=A.hasOverlay()?'Display over other apps: allowed.':'Display over other apps: NOT allowed yet. Start-up at boot needs it.';}
      upd();document.addEventListener('visibilitychange',upd);
      g.appendChild(st);
      g.appendChild(H.btn('Allow display over other apps',function(){A.overlayPerm();}));
      g.appendChild(H.btn('Choose Home app',function(){A.homeSettings();}));
      g.appendChild(H.mk('div','hint','Choosing Custom Head Unit as the Home app opens it whenever you press Home. You can switch back in the same place.'));
    },
    logs:function(g,H){
      var ta=H.mk('textarea','in');ta.readOnly=true;ta.style.minHeight='220px';ta.style.fontSize='12px';
      function load(){var t=A.getLog();ta.value=t||'(log is empty)';ta.scrollTop=ta.scrollHeight;}
      var r=H.mk('div','erow');
      r.appendChild(H.btn('Refresh',load));
      r.appendChild(H.btn('Share log',function(){A.shareLog();}));
      r.appendChild(H.btn('Copy',function(){A.copyText(ta.value);H.toast('Copied');}));
      r.appendChild(H.btn('Clear',function(){A.clearLog();load();}));
      g.appendChild(r);g.appendChild(ta);
      g.appendChild(H.mk('div','hint','Records app launches, permissions, widgets, page errors and crashes. Tap Share log and send it to Claude when something goes wrong.'));
      load();
    }
  };
})();
'''

SETTINGS_PATCH = r'''if(APP&&window.chuUI){var H={btn:btn,mk:mk,sel:sel,field:field,check:check,toast:toast};g=grp(body,'APP WINDOWS');window.chuUI.windows(g,H);g=grp(body,'WIDGETS');window.chuUI.widgets(g,H);g=grp(body,'START-UP');window.chuUI.startup(g,H);g=grp(body,'LOGS & DIAGNOSTICS');window.chuUI.logs(g,H);}'''

KEYSTORE_B64 = '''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'''

for path, text in FILES.items():
    full = os.path.join("android", path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)
assets = os.path.join("android", "app", "src", "main", "assets")
os.makedirs(assets, exist_ok=True)
def patch_html(src, old, new):
    if src.count(old) != 1:
        print("WARNING: could not patch index.html at:", old[:50])
        return src
    return src.replace(old, new)


with open("index.html", encoding="utf-8") as f:
    html = f.read()
html = patch_html(html, "var VER='Alpha 3.1'", "var VER='Alpha 3.4'")
html = patch_html(html, "g=grp(body,'BACKUP & UPDATES');", SETTINGS_PATCH + "g=grp(body,'BACKUP & UPDATES');")
html = patch_html(html, "</body>", '<script src="extras.js"></script>\n</body>')
with open(os.path.join(assets, "index.html"), "w", encoding="utf-8") as f:
    f.write(html)
with open(os.path.join(assets, "extras.js"), "w", encoding="utf-8") as f:
    f.write(EXTRAS_JS)
with open(os.path.join("android", "app", "debug.keystore"), "wb") as f:
    f.write(base64.b64decode(KEYSTORE_B64))
print("Android project written to ./android")
