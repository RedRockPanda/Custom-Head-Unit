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
android.useAndroidX=true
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
        versionCode 9
        versionName '3.6-alpha'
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
dependencies {
    implementation 'dev.rikka.shizuku:api:13.1.5'
    implementation 'dev.rikka.shizuku:provider:13.1.5'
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

        <provider
            android:name="rikka.shizuku.ShizukuProvider"
            android:authorities="${applicationId}.shizuku"
            android:enabled="true"
            android:exported="true"
            android:multiprocess="false"
            android:permission="android.permission.INTERACT_ACROSS_USERS_FULL" />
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
    private volatile boolean keepTop = false;
    private final Set<String> shown = Collections.synchronizedSet(new HashSet<String>());
    private long lastRaise = 0;

    // Widgets are real Android views placed over the web page, one per dashboard zone.
    private FrameLayout root;
    private AppWidgetManager awm;
    private AppWidgetHost host;
    private final Map<String, AppWidgetHostView> wviews = new HashMap<String, AppWidgetHostView>();
    private final Map<String, String> lastRect = new HashMap<String, String>();
    private Embed embed;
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
        embed = new Embed(this, root);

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
        embed.restoreAll();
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
                        HLog.w("launch", "failed for " + pkg + ": " + e);
                    }
                }
            });
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    // First tap on an app button opens it, the second tap hides it behind the dashboard.
    private boolean toggledOff(String pkg) {
        if (embed != null && embed.hasPkg(pkg)) {
            return true;
        }
        if (!shown.remove(pkg)) {
            shown.add(pkg);
            return false;
        }
        pinned.remove(pkg);
        HLog.w("launch", "toggle off " + pkg);
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    Intent in = new Intent(MainActivity.this, MainActivity.class);
                    in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
                    startActivity(in);
                } catch (Exception e) {
                    HLog.w("launch", "back to dashboard failed: " + e);
                }
            }
        });
        return true;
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
            if (toggledOff(pkg)) {
                return true;
            }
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
            if (toggledOff(pkg)) {
                return true;
            }
            return startPkg(pkg, true, r);
        }

        @JavascriptInterface
        public boolean inSplit() {
            return isInMultiWindowMode();
        }

        @JavascriptInterface
        public boolean launchAdjacent(String pkg) {
            if (toggledOff(pkg)) {
                return true;
            }
            return startPkg(pkg, true, null);
        }

        @JavascriptInterface
        public boolean launchRect(String pkg, int l, int t, int r, int b) {
            float d = getResources().getDisplayMetrics().density;
            Rect rc = new Rect(Math.round(l * d), Math.round(t * d), Math.round(r * d), Math.round(b * d));
            if (toggledOff(pkg)) {
                return true;
            }
            return startPkg(pkg, true, rc);
        }

        // Turn the "bring app windows back to the front when the dashboard is tapped" behaviour on or off.
        @JavascriptInterface
        public void keepOnTop(boolean on) {
            keepTop = on;
            HLog.w("start", "keep windows in front set to " + on);
        }

        @JavascriptInterface
        public boolean getKeepOnTop() {
            return keepTop;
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
        public String embedStatus() {
            try {
                return embed.statusJson();
            } catch (Exception e) {
                return "{\"state\":0,\"svc\":false,\"zones\":[]}";
            }
        }

        @JavascriptInterface
        public void embedPermission() {
            embed.requestPermission();
        }

        @JavascriptInterface
        public void embedTick() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    embed.tick();
                }
            });
        }

        @JavascriptInterface
        public void embedAdd(final String zone, final String pkg) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    embed.add(zone, pkg);
                }
            });
        }

        @JavascriptInterface
        public void embedRemove(final String zone) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    embed.remove(zone);
                }
            });
        }

        @JavascriptInterface
        public void embedRect(final String zone, final int l, final int t, final int r, final int b, final boolean vis) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    embed.rect(zone, l, t, r, b, vis);
                }
            });
        }

        @JavascriptInterface
        public void embedKey(String zone, int keyCode) {
            embed.key(zone, keyCode);
        }

        @JavascriptInterface
        public void embedText(String zone, String text) {
            embed.text(zone, text);
        }

        @JavascriptInterface
        public void embedRestart(String zone) {
            embed.restart(zone);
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

FILES['app/src/main/java/com/customheadunit/app/VdService.java'] = r'''package com.customheadunit.app;

import android.content.AttributionSource;
import android.content.Context;
import android.content.ContextWrapper;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.os.Binder;
import android.os.Build;
import android.os.Looper;
import android.os.Parcel;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.Surface;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

// Runs inside Shizuku's shell process (uid 2000). It owns the virtual screens that real apps are opened on,
// and injects touch and key events into them. The technique follows scrcpy's "new display" mode.
public class VdService extends Binder {
    public static final String DESC = "chu.vd";
    public static final int CREATE = 1;
    public static final int RELEASE = 2;
    public static final int LAUNCH = 3;
    public static final int TOUCH = 4;
    public static final int KEY = 5;
    public static final int PING = 6;
    public static final int SET_SURFACE = 7;
    public static final int RESIZE = 8;
    public static final int TEXT = 9;
    public static final int SHELL = 10;
    private static final int DESTROY_A = 16777114;
    private static final int DESTROY_B = 16777115;
    private static final String SHELL_PKG = "com.android.shell";

    private static final int PUBLIC = 1;
    private static final int OWN_CONTENT_ONLY = 1 << 3;
    private static final int SUPPORTS_TOUCH = 1 << 6;
    private static final int ROTATES_WITH_CONTENT = 1 << 7;
    private static final int DESTROY_CONTENT_ON_REMOVAL = 1 << 8;
    private static final int TRUSTED = 1 << 10;
    private static final int OWN_DISPLAY_GROUP = 1 << 11;
    private static final int ALWAYS_UNLOCKED = 1 << 12;
    private static final int TOUCH_FEEDBACK_DISABLED = 1 << 13;
    private static final int OWN_FOCUS = 1 << 14;
    private static final int DEVICE_DISPLAY_GROUP = 1 << 15;
    private static final int STEAL_TOP_FOCUS_DISABLED = 1 << 16;

    private final Map<Integer, VirtualDisplay> displays = new HashMap<Integer, VirtualDisplay>();
    private DisplayManager dm;
    private Object inputMgr;
    private Method injectM;
    private Method setDisplayM;
    private int lastFlags;

    public VdService() {
    }

    @Override
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if (code == DESTROY_A || code == DESTROY_B) {
            releaseAll();
            if (reply != null) {
                reply.writeNoException();
            }
            new Thread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Thread.sleep(150);
                    } catch (Exception e) {
                    }
                    System.exit(0);
                }
            }).start();
            return true;
        }
        if (code < CREATE || code > SHELL) {
            return super.onTransact(code, data, reply, flags);
        }
        try {
            data.enforceInterface(DESC);
            switch (code) {
                case CREATE: {
                    String name = data.readString();
                    int w = data.readInt();
                    int h = data.readInt();
                    int dpi = data.readInt();
                    int req = data.readInt();
                    Surface s = Surface.CREATOR.createFromParcel(data);
                    VirtualDisplay vd = create(name, w, h, dpi, req, s);
                    int id = vd.getDisplay().getDisplayId();
                    synchronized (displays) {
                        displays.put(id, vd);
                    }
                    reply.writeInt(0);
                    reply.writeInt(id);
                    reply.writeInt(lastFlags);
                    break;
                }
                case RELEASE: {
                    int id = data.readInt();
                    VirtualDisplay vd;
                    synchronized (displays) {
                        vd = displays.remove(id);
                    }
                    if (vd != null) {
                        vd.release();
                    }
                    reply.writeInt(0);
                    break;
                }
                case LAUNCH: {
                    int id = data.readInt();
                    String comp = data.readString();
                    String out = run("am start --display " + id + " -n " + comp);
                    reply.writeInt(0);
                    reply.writeString(out);
                    break;
                }
                case TOUCH: {
                    int id = data.readInt();
                    int action = data.readInt();
                    float x = data.readFloat();
                    float y = data.readFloat();
                    long down = data.readLong();
                    long when = data.readLong();
                    MotionEvent e = MotionEvent.obtain(down, when, action, x, y, 0);
                    e.setSource(InputDevice.SOURCE_TOUCHSCREEN);
                    try {
                        inject(e, id);
                    } finally {
                        e.recycle();
                    }
                    break;
                }
                case KEY: {
                    int id = data.readInt();
                    int keyCode = data.readInt();
                    long now = SystemClock.uptimeMillis();
                    inject(new KeyEvent(now, now, KeyEvent.ACTION_DOWN, keyCode, 0, 0, KeyCharacterMap.VIRTUAL_KEYBOARD, 0, 0, InputDevice.SOURCE_KEYBOARD), id);
                    inject(new KeyEvent(now, now, KeyEvent.ACTION_UP, keyCode, 0, 0, KeyCharacterMap.VIRTUAL_KEYBOARD, 0, 0, InputDevice.SOURCE_KEYBOARD), id);
                    if (reply != null) {
                        reply.writeInt(0);
                    }
                    break;
                }
                case PING: {
                    reply.writeInt(0);
                    reply.writeInt(Process.myUid());
                    break;
                }
                case SET_SURFACE: {
                    int id = data.readInt();
                    int has = data.readInt();
                    Surface s = has != 0 ? Surface.CREATOR.createFromParcel(data) : null;
                    VirtualDisplay vd;
                    synchronized (displays) {
                        vd = displays.get(id);
                    }
                    if (vd != null) {
                        vd.setSurface(s);
                    }
                    reply.writeInt(0);
                    break;
                }
                case RESIZE: {
                    int id = data.readInt();
                    int w = data.readInt();
                    int h = data.readInt();
                    int dpi = data.readInt();
                    VirtualDisplay vd;
                    synchronized (displays) {
                        vd = displays.get(id);
                    }
                    if (vd != null) {
                        vd.resize(w, h, dpi);
                    }
                    reply.writeInt(0);
                    break;
                }
                case TEXT: {
                    int id = data.readInt();
                    String text = data.readString();
                    KeyCharacterMap kcm = KeyCharacterMap.load(KeyCharacterMap.VIRTUAL_KEYBOARD);
                    if (text != null) {
                        for (int i = 0; i < text.length(); i++) {
                            KeyEvent[] evs = kcm.getEvents(new char[]{text.charAt(i)});
                            if (evs == null) {
                                continue;
                            }
                            for (KeyEvent ev : evs) {
                                inject(ev, id);
                            }
                        }
                    }
                    if (reply != null) {
                        reply.writeInt(0);
                    }
                    break;
                }
                case SHELL: {
                    String cmd = data.readString();
                    String out = run(cmd);
                    reply.writeInt(0);
                    reply.writeString(out);
                    break;
                }
                default:
                    break;
            }
        } catch (Throwable t) {
            if (reply != null) {
                try {
                    reply.writeInt(1);
                    reply.writeString(t.getClass().getSimpleName() + ": " + t.getMessage());
                } catch (Throwable ignore) {
                }
            }
        }
        return true;
    }

    private void releaseAll() {
        synchronized (displays) {
            for (VirtualDisplay vd : displays.values()) {
                try {
                    vd.release();
                } catch (Throwable t) {
                }
            }
            displays.clear();
        }
    }

    private VirtualDisplay create(String name, int w, int h, int dpi, int requested, Surface surface) throws Exception {
        DisplayManager m = displayManager();
        List<Integer> ladder = new ArrayList<Integer>();
        if (requested != 0) {
            ladder.add(requested);
        } else {
            int basic = PUBLIC | OWN_CONTENT_ONLY | SUPPORTS_TOUCH | ROTATES_WITH_CONTENT | DESTROY_CONTENT_ON_REMOVAL;
            if (Build.VERSION.SDK_INT >= 34) {
                ladder.add(basic | TRUSTED | OWN_DISPLAY_GROUP | ALWAYS_UNLOCKED | TOUCH_FEEDBACK_DISABLED | OWN_FOCUS | DEVICE_DISPLAY_GROUP | STEAL_TOP_FOCUS_DISABLED);
                ladder.add(basic | TRUSTED | OWN_DISPLAY_GROUP | ALWAYS_UNLOCKED | TOUCH_FEEDBACK_DISABLED | OWN_FOCUS | DEVICE_DISPLAY_GROUP);
            }
            if (Build.VERSION.SDK_INT >= 33) {
                ladder.add(basic | TRUSTED | OWN_DISPLAY_GROUP | ALWAYS_UNLOCKED | TOUCH_FEEDBACK_DISABLED);
                ladder.add(basic | TRUSTED | OWN_DISPLAY_GROUP | TOUCH_FEEDBACK_DISABLED);
                ladder.add(basic | TRUSTED | OWN_DISPLAY_GROUP);
                ladder.add(basic | TRUSTED);
            }
            ladder.add(basic);
            ladder.add(PUBLIC | OWN_CONTENT_ONLY);
        }
        Throwable last = null;
        StringBuilder why = new StringBuilder();
        for (int f : ladder) {
            try {
                VirtualDisplay vd = m.createVirtualDisplay(name, w, h, dpi, surface, f);
                if (vd == null) {
                    throw new IllegalStateException("createVirtualDisplay returned null");
                }
                lastFlags = f;
                return vd;
            } catch (Throwable t) {
                last = t;
                why.append(Integer.toHexString(f)).append(": ").append(t.getClass().getSimpleName()).append(" ").append(t.getMessage()).append("; ");
            }
        }
        throw new IllegalStateException("no display flags accepted: " + why + (last == null ? "" : ""));
    }

    private DisplayManager displayManager() throws Exception {
        if (dm != null) {
            return dm;
        }
        if (Looper.getMainLooper() == null) {
            try {
                Looper.prepareMainLooper();
            } catch (Throwable t) {
            }
        }
        Class<?> at = Class.forName("android.app.ActivityThread");
        Object cur = null;
        try {
            cur = at.getMethod("currentActivityThread").invoke(null);
        } catch (Throwable t) {
        }
        if (cur == null) {
            cur = at.getMethod("systemMain").invoke(null);
        }
        Context base = (Context) at.getMethod("getSystemContext").invoke(cur);
        Constructor<DisplayManager> c = DisplayManager.class.getDeclaredConstructor(Context.class);
        c.setAccessible(true);
        dm = c.newInstance(new ShellContext(base));
        return dm;
    }

    // Presents itself as com.android.shell so the display service's package and uid check passes.
    private static final class ShellContext extends ContextWrapper {
        ShellContext(Context base) {
            super(base);
        }

        @Override
        public String getPackageName() {
            return SHELL_PKG;
        }

        public String getOpPackageName() {
            return SHELL_PKG;
        }

        @Override
        public Context getApplicationContext() {
            return this;
        }

        @Override
        public AttributionSource getAttributionSource() {
            if (Build.VERSION.SDK_INT >= 31) {
                return new AttributionSource.Builder(Process.myUid()).setPackageName(SHELL_PKG).build();
            }
            return super.getAttributionSource();
        }
    }

    private void inject(InputEvent e, int displayId) throws Exception {
        if (injectM == null) {
            Object im = null;
            try {
                im = Class.forName("android.hardware.input.InputManagerGlobal").getMethod("getInstance").invoke(null);
            } catch (Throwable t) {
            }
            if (im == null) {
                im = Class.forName("android.hardware.input.InputManager").getMethod("getInstance").invoke(null);
            }
            injectM = im.getClass().getMethod("injectInputEvent", InputEvent.class, int.class);
            setDisplayM = InputEvent.class.getMethod("setDisplayId", int.class);
            inputMgr = im;
        }
        setDisplayM.invoke(e, displayId);
        injectM.invoke(inputMgr, e, 0);
    }

    private String run(String cmd) throws Exception {
        java.lang.Process p = new ProcessBuilder("sh", "-c", cmd).redirectErrorStream(true).start();
        StringBuilder sb = new StringBuilder();
        BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream()));
        String line;
        while ((line = br.readLine()) != null && sb.length() < 3000) {
            sb.append(line).append('\n');
        }
        p.waitFor(10, TimeUnit.SECONDS);
        return sb.toString().trim();
    }
}
'''

FILES['app/src/main/java/com/customheadunit/app/Embed.java'] = r'''package com.customheadunit.app;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.IBinder;
import android.os.Parcel;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.widget.FrameLayout;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import rikka.shizuku.Shizuku;

// Shows real apps (Waze, Spotify...) inside dashboard zones: each app runs on a hidden virtual screen that
// Shizuku lets us create, and that screen is drawn into a SurfaceView placed over the zone.
public final class Embed {
    private static final int VERSION = 1;
    private final Activity act;
    private final FrameLayout root;
    private final SharedPreferences prefs;
    private final Map<String, Zone> zones = new ConcurrentHashMap<String, Zone>();
    private final ExecutorService exec = Executors.newSingleThreadExecutor();
    private volatile IBinder svc;
    private boolean binding;

    private static final class Zone {
        String zone;
        String pkg;
        EView view;
        volatile Surface surface;
        volatile int displayId = -1;
        volatile int w;
        volatile int h;
        volatile boolean creating;
        volatile String note = "";
        String lastRect = "";
    }

    private final ServiceConnection conn = new ServiceConnection() {
        @Override
        public void onServiceConnected(ComponentName n, IBinder b) {
            svc = b;
            binding = false;
            HLog.w("embed", "Shizuku service connected");
            act.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    for (Zone z : zones.values()) {
                        attempt(z);
                    }
                }
            });
        }

        @Override
        public void onServiceDisconnected(ComponentName n) {
            svc = null;
            binding = false;
            for (Zone z : zones.values()) {
                z.displayId = -1;
            }
            HLog.w("embed", "Shizuku service disconnected");
        }
    };

    public Embed(Activity act, FrameLayout root) {
        this.act = act;
        this.root = root;
        this.prefs = act.getSharedPreferences("chu_embed", Context.MODE_PRIVATE);
    }

    public int state() {
        try {
            if (!Shizuku.pingBinder()) {
                return 0;
            }
            return Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED ? 2 : 1;
        } catch (Throwable t) {
            return 0;
        }
    }

    public void requestPermission() {
        try {
            Shizuku.requestPermission(4242);
        } catch (Throwable t) {
            HLog.w("embed", "permission request failed: " + t);
        }
    }

    public boolean hasPkg(String pkg) {
        for (Zone z : zones.values()) {
            if (z.pkg.equals(pkg)) {
                return true;
            }
        }
        return false;
    }

    public String statusJson() throws Exception {
        JSONObject o = new JSONObject();
        o.put("state", state());
        IBinder b = svc;
        o.put("svc", b != null && b.isBinderAlive());
        JSONArray a = new JSONArray();
        for (Zone z : zones.values()) {
            JSONObject e = new JSONObject();
            e.put("zone", z.zone);
            e.put("pkg", z.pkg);
            e.put("display", z.displayId);
            e.put("note", z.note);
            a.put(e);
        }
        o.put("zones", a);
        return o.toString();
    }

    public void restoreAll() {
        for (Map.Entry<String, ?> en : prefs.getAll().entrySet()) {
            add(en.getKey(), String.valueOf(en.getValue()));
        }
    }

    public void add(String zone, String pkg) {
        remove(zone);
        prefs.edit().putString(zone, pkg).apply();
        Zone z = new Zone();
        z.zone = zone;
        z.pkg = pkg;
        z.view = new EView(act, z);
        z.view.setZOrderOnTop(true);
        z.view.getHolder().addCallback(z.view);
        z.view.setVisibility(View.GONE);
        root.addView(z.view, new FrameLayout.LayoutParams(1, 1));
        zones.put(zone, z);
        HLog.w("embed", "added " + pkg + " to zone " + zone);
    }

    public void remove(String zone) {
        final Zone z = zones.remove(zone);
        prefs.edit().remove(zone).apply();
        if (z == null) {
            return;
        }
        root.removeView(z.view);
        final int id = z.displayId;
        final IBinder b = svc;
        if (id >= 0 && b != null) {
            exec.execute(new Runnable() {
                @Override
                public void run() {
                    Parcel d = Parcel.obtain();
                    Parcel r = Parcel.obtain();
                    try {
                        d.writeInterfaceToken(VdService.DESC);
                        d.writeInt(id);
                        b.transact(VdService.RELEASE, d, r, 0);
                    } catch (Throwable t) {
                    } finally {
                        d.recycle();
                        r.recycle();
                    }
                }
            });
        }
        HLog.w("embed", "removed zone " + zone);
    }

    public void tick() {
        if (zones.isEmpty()) {
            return;
        }
        IBinder b = svc;
        if (b != null && !b.isBinderAlive()) {
            svc = null;
            for (Zone z : zones.values()) {
                z.displayId = -1;
            }
        }
        if (svc == null && !binding && state() == 2) {
            bind();
        }
    }

    private void bind() {
        binding = true;
        try {
            Shizuku.UserServiceArgs args = new Shizuku.UserServiceArgs(new ComponentName(act.getPackageName(), VdService.class.getName()))
                    .daemon(false).processNameSuffix("vd").debuggable(false).version(VERSION);
            Shizuku.bindUserService(args, conn);
            HLog.w("embed", "binding Shizuku service");
        } catch (Throwable t) {
            binding = false;
            HLog.w("embed", "bind failed: " + t);
        }
    }

    // Called from the page every few hundred ms with the zone's position, in CSS pixels.
    public void rect(String zone, int l, int t, int r, int b, boolean vis) {
        Zone z = zones.get(zone);
        if (z == null) {
            return;
        }
        float d = act.getResources().getDisplayMetrics().density;
        int left = Math.round(l * d);
        int top = Math.round(t * d);
        int w = Math.round((r - l) * d);
        int h = Math.round((b - t) * d);
        if (!vis || w < 64 || h < 64) {
            if (z.view.getVisibility() != View.GONE) {
                z.view.setVisibility(View.GONE);
            }
            return;
        }
        String key = left + "," + top + "," + w + "," + h;
        if (!key.equals(z.lastRect)) {
            z.lastRect = key;
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(w, h);
            lp.leftMargin = left;
            lp.topMargin = top;
            z.view.setLayoutParams(lp);
            boolean first = z.w <= 0;
            boolean changed = Math.abs(w - z.w) > 8 || Math.abs(h - z.h) > 8;
            if (first || changed) {
                z.w = w;
                z.h = h;
                z.view.getHolder().setFixedSize(w, h);
                if (z.displayId >= 0) {
                    resize(z);
                }
            }
        }
        if (z.view.getVisibility() != View.VISIBLE) {
            z.view.setVisibility(View.VISIBLE);
        }
    }

    private void resize(final Zone z) {
        final IBinder b = svc;
        if (b == null || z.displayId < 0) {
            return;
        }
        exec.execute(new Runnable() {
            @Override
            public void run() {
                Parcel d = Parcel.obtain();
                Parcel r = Parcel.obtain();
                try {
                    d.writeInterfaceToken(VdService.DESC);
                    d.writeInt(z.displayId);
                    d.writeInt(z.w);
                    d.writeInt(z.h);
                    d.writeInt(act.getResources().getDisplayMetrics().densityDpi);
                    b.transact(VdService.RESIZE, d, r, 0);
                } catch (Throwable t) {
                    HLog.w("embed", "resize failed: " + t);
                } finally {
                    d.recycle();
                    r.recycle();
                }
            }
        });
    }

    private void attempt(final Zone z) {
        final IBinder b = svc;
        final Surface s = z.surface;
        if (b == null || s == null || !s.isValid() || z.w <= 0) {
            return;
        }
        if (z.displayId >= 0) {
            sendSurface(z, s);
            return;
        }
        if (z.creating) {
            return;
        }
        z.creating = true;
        exec.execute(new Runnable() {
            @Override
            public void run() {
                Parcel d = Parcel.obtain();
                Parcel r = Parcel.obtain();
                try {
                    d.writeInterfaceToken(VdService.DESC);
                    d.writeString("CHU-" + z.zone);
                    d.writeInt(z.w);
                    d.writeInt(z.h);
                    d.writeInt(act.getResources().getDisplayMetrics().densityDpi);
                    d.writeInt(0);
                    s.writeToParcel(d, 0);
                    b.transact(VdService.CREATE, d, r, 0);
                    if (r.readInt() != 0) {
                        z.note = "Could not create a screen: " + r.readString();
                        HLog.w("embed", z.note);
                        return;
                    }
                    z.displayId = r.readInt();
                    int fl = r.readInt();
                    z.note = "";
                    HLog.w("embed", "created display " + z.displayId + " (" + z.w + "x" + z.h + ") flags=0x" + Integer.toHexString(fl) + " for " + z.pkg);
                } catch (Throwable t) {
                    z.note = "Create failed: " + t;
                    HLog.w("embed", z.note);
                    return;
                } finally {
                    z.creating = false;
                    d.recycle();
                    r.recycle();
                }
                launch(z);
            }
        });
    }

    private void launch(final Zone z) {
        final IBinder b = svc;
        if (b == null || z.displayId < 0) {
            return;
        }
        Intent li = act.getPackageManager().getLaunchIntentForPackage(z.pkg);
        if (li == null || li.getComponent() == null) {
            z.note = z.pkg + " is not installed";
            HLog.w("embed", z.note);
            return;
        }
        String comp = li.getComponent().flattenToShortString();
        Parcel d = Parcel.obtain();
        Parcel r = Parcel.obtain();
        try {
            d.writeInterfaceToken(VdService.DESC);
            d.writeInt(z.displayId);
            d.writeString(comp);
            b.transact(VdService.LAUNCH, d, r, 0);
            int st = r.readInt();
            String out = r.readString();
            HLog.w("embed", "launch " + comp + " on display " + z.displayId + ": " + out);
            z.note = st == 0 ? "" : out;
        } catch (Throwable t) {
            z.note = "Launch failed: " + t;
            HLog.w("embed", z.note);
        } finally {
            d.recycle();
            r.recycle();
        }
    }

    private void sendSurface(final Zone z, final Surface s) {
        final IBinder b = svc;
        if (b == null || z.displayId < 0) {
            return;
        }
        exec.execute(new Runnable() {
            @Override
            public void run() {
                Parcel d = Parcel.obtain();
                Parcel r = Parcel.obtain();
                try {
                    d.writeInterfaceToken(VdService.DESC);
                    d.writeInt(z.displayId);
                    if (s != null && s.isValid()) {
                        d.writeInt(1);
                        s.writeToParcel(d, 0);
                    } else {
                        d.writeInt(0);
                    }
                    b.transact(VdService.SET_SURFACE, d, r, 0);
                } catch (Throwable t) {
                    HLog.w("embed", "set surface failed: " + t);
                } finally {
                    d.recycle();
                    r.recycle();
                }
            }
        });
    }

    private void touch(Zone z, MotionEvent ev) {
        IBinder b = svc;
        if (b == null || z.displayId < 0 || z.view.getWidth() <= 0 || z.view.getHeight() <= 0) {
            return;
        }
        int act0 = ev.getActionMasked();
        int action;
        if (act0 == MotionEvent.ACTION_DOWN) {
            action = MotionEvent.ACTION_DOWN;
        } else if (act0 == MotionEvent.ACTION_MOVE) {
            action = MotionEvent.ACTION_MOVE;
        } else if (act0 == MotionEvent.ACTION_UP) {
            action = MotionEvent.ACTION_UP;
        } else if (act0 == MotionEvent.ACTION_CANCEL) {
            action = MotionEvent.ACTION_CANCEL;
        } else {
            return;
        }
        float x = ev.getX(0) * z.w / z.view.getWidth();
        float y = ev.getY(0) * z.h / z.view.getHeight();
        Parcel d = Parcel.obtain();
        try {
            d.writeInterfaceToken(VdService.DESC);
            d.writeInt(z.displayId);
            d.writeInt(action);
            d.writeFloat(x);
            d.writeFloat(y);
            d.writeLong(ev.getDownTime());
            d.writeLong(ev.getEventTime());
            b.transact(VdService.TOUCH, d, null, IBinder.FLAG_ONEWAY);
        } catch (Throwable t) {
        } finally {
            d.recycle();
        }
    }

    public void key(final String zone, final int keyCode) {
        final Zone z = zones.get(zone);
        final IBinder b = svc;
        if (z == null || b == null || z.displayId < 0) {
            return;
        }
        exec.execute(new Runnable() {
            @Override
            public void run() {
                Parcel d = Parcel.obtain();
                Parcel r = Parcel.obtain();
                try {
                    d.writeInterfaceToken(VdService.DESC);
                    d.writeInt(z.displayId);
                    d.writeInt(keyCode);
                    b.transact(VdService.KEY, d, r, 0);
                } catch (Throwable t) {
                    HLog.w("embed", "key failed: " + t);
                } finally {
                    d.recycle();
                    r.recycle();
                }
            }
        });
    }

    public void text(final String zone, final String text) {
        final Zone z = zones.get(zone);
        final IBinder b = svc;
        if (z == null || b == null || z.displayId < 0) {
            return;
        }
        exec.execute(new Runnable() {
            @Override
            public void run() {
                Parcel d = Parcel.obtain();
                Parcel r = Parcel.obtain();
                try {
                    d.writeInterfaceToken(VdService.DESC);
                    d.writeInt(z.displayId);
                    d.writeString(text);
                    b.transact(VdService.TEXT, d, r, 0);
                } catch (Throwable t) {
                    HLog.w("embed", "text failed: " + t);
                } finally {
                    d.recycle();
                    r.recycle();
                }
            }
        });
    }

    public void restart(final String zone) {
        final Zone z = zones.get(zone);
        final IBinder b = svc;
        if (z == null || b == null || z.displayId < 0) {
            return;
        }
        exec.execute(new Runnable() {
            @Override
            public void run() {
                Parcel d = Parcel.obtain();
                Parcel r = Parcel.obtain();
                try {
                    d.writeInterfaceToken(VdService.DESC);
                    d.writeString("am force-stop " + z.pkg);
                    b.transact(VdService.SHELL, d, r, 0);
                    Thread.sleep(700);
                } catch (Throwable t) {
                    HLog.w("embed", "restart failed: " + t);
                } finally {
                    d.recycle();
                    r.recycle();
                }
                launch(z);
            }
        });
    }

    private final class EView extends SurfaceView implements SurfaceHolder.Callback {
        private final Zone z;

        EView(Context c, Zone z) {
            super(c);
            this.z = z;
        }

        @Override
        public void surfaceCreated(SurfaceHolder h) {
            z.surface = h.getSurface();
            attempt(z);
        }

        @Override
        public void surfaceChanged(SurfaceHolder h, int format, int w, int hh) {
            z.surface = h.getSurface();
            attempt(z);
        }

        @Override
        public void surfaceDestroyed(SurfaceHolder h) {
            z.surface = null;
            sendSurface(z, null);
        }

        @Override
        public boolean onTouchEvent(MotionEvent ev) {
            touch(z, ev);
            return true;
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
    startup:function(g,H){
      g.appendChild(H.check('Keep app windows in front of the dashboard (experimental)',function(){return !!A.getKeepOnTop();},function(v){A.keepOnTop(v);}));
      g.appendChild(H.mk('div','hint','Tap an app button once to open it and again to hide it. Leave the switch above off unless you want windows forced back to the front.'));
      g.appendChild(H.field('Open apps',H.sel([['float','Floating window in the zone'],['full','Full screen']],A.getWinMode(),function(v){A.setWinMode(v);})));
      g.appendChild(H.mk('div','hint','Full screen avoids split screen. Use the floating dock (Basic settings, Location and voice) or the Home button to get back to the dashboard.'));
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

  // ===== embedded real apps (Shizuku virtual screens) =====
  var emb={state:0,svc:false,zones:[]};
  function embRefresh(){emb=parse(A.embedStatus(),emb);}
  window.chuEmbedZone=function(pkg){for(var i=0;i<emb.zones.length;i++){if(emb.zones[i].pkg===pkg){return emb.zones[i].zone;}}return '';};
  function embMsg(z){
    if(emb.state===0){return 'Shizuku is not running. Start it (wireless debugging) and this panel connects by itself.';}
    if(emb.state===1){return 'Allow Shizuku access: Settings > Advanced > Embedded apps.';}
    if(!emb.svc){return 'Connecting to Shizuku\u2026';}
    return z.note||('Starting '+z.pkg+'\u2026');
  }
  function buildBar(el,zone){
    var bar=document.createElement('div');bar.className='chuBar';
    bar.style.cssText='position:absolute;left:0;right:0;bottom:0;height:52px;display:flex;gap:6px;padding:6px 8px;align-items:center;background:var(--panel);z-index:5';
    function mkb(t,fn){var b=document.createElement('button');b.type='button';b.className='b sm';b.textContent=t;b.addEventListener('click',fn);return b;}
    var inp=document.createElement('input');inp.className='in';inp.type='text';inp.placeholder='Tap a field in the app, type here, press Send';inp.style.minHeight='38px';
    function send(){var v=inp.value;if(v){A.embedText(zone,v);inp.value='';}A.embedKey(zone,66);}
    bar.appendChild(mkb('Back',function(){A.embedKey(zone,4);}));
    var ex=el.querySelector('.ex');
    if(ex){bar.appendChild(mkb('\u2922',function(){ex.click();}));}
    bar.appendChild(inp);bar.appendChild(mkb('Send',send));
    inp.addEventListener('keydown',function(e){if(e.key==='Enter'){send();}});
    el.appendChild(bar);
  }
  function embDecorate(z){
    var el=document.getElementById('w-'+z.zone);if(!el){return;}
    var m=el.querySelector('.chuEmbMsg');
    if(!m){m=document.createElement('div');m.className='chuEmbMsg';m.style.cssText='position:absolute;left:12px;right:12px;top:40%;text-align:center;color:var(--dim);font-size:18px;z-index:1';el.appendChild(m);}
    m.textContent=z.display>=0?'':embMsg(z);m.style.display=z.display>=0?'none':'block';
    if(!el.querySelector('.chuBar')){buildBar(el,z.zone);}
  }
  embRefresh();
  setInterval(function(){try{A.embedTick();}catch(e){}embRefresh();emb.zones.forEach(embDecorate);},2000);
  setInterval(function(){
    var pk=document.getElementById('pick'),blocked=!!(pk&&!pk.hidden);
    emb.zones.forEach(function(z){
      var el=document.getElementById('w-'+z.zone),vis=false,r={left:0,top:0,right:0,bottom:0};
      if(el&&!el.hidden&&!blocked){
        var b=el.getBoundingClientRect(),tb=el.querySelector('.tabs'),top=b.top;
        if(tb){top=tb.getBoundingClientRect().bottom;}
        if(b.width>100&&b.bottom-top>160){vis=true;r={left:b.left+2,top:top+2,right:b.right-2,bottom:b.bottom-56};}
      }
      try{A.embedRect(z.zone,Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom),vis);}catch(e){}
    });
  },350);

  window.chuUI.embed=function(g,H){
    var st=H.mk('div','hint',''),box=H.mk('div',null),zone='map';
    function stText(){return emb.state===2?(emb.svc?'Shizuku: connected.':'Shizuku: ready, connecting\u2026'):(emb.state===1?'Shizuku is running, but CHU needs your permission.':'Shizuku is not running.');}
    function render(){
      embRefresh();st.textContent=stText();box.textContent='';
      if(!emb.zones.length){box.appendChild(H.mk('div','hint','No embedded apps yet.'));}
      emb.zones.forEach(function(z){
        var row=H.mk('div','erow');
        row.appendChild(H.mk('span',null,z.pkg+' \u2192 '+zname(z.zone)+(z.display>=0?' (running)':'')));
        row.appendChild(H.btn('Restart',function(){A.embedRestart(z.zone);}));
        row.appendChild(H.btn('Remove',function(){A.embedRemove(z.zone);setTimeout(render,400);}));
        box.appendChild(row);
      });
    }
    g.appendChild(st);
    g.appendChild(H.btn('Allow Shizuku access',function(){A.embedPermission();}));
    g.appendChild(box);
    g.appendChild(H.field('Show app in',H.sel(ZONES,zone,function(v){zone=v;})));
    g.appendChild(H.btn('Choose app\u2026',function(){H.pick(function(a){A.embedAdd(zone,a.t);H.toast('Added '+a.n);setTimeout(render,500);});}));
    g.appendChild(H.mk('div','hint','Runs the real app inside that zone. Use Map zone for your navigation app and Media zone for your music app. Close the app elsewhere first. To type, tap a field in the app, type in the bar under it and press Send. Shizuku must be running (start it with wireless debugging after each reboot).'));
    render();
  };

  // ===== day / night from the light sensor, with a range and a delay =====
  function luxCfg(){var c={n:100,d:180,t:20};try{var s=JSON.parse(localStorage.getItem('chu.lux'));if(s){for(var k in c){if(typeof s[k]==='number'){c[k]=s[k];}}}}catch(e){}if(c.d<c.n){c.d=c.n;}return c;}
  function luxSet(o){var c=luxCfg();for(var k in o){c[k]=o[k];}try{localStorage.setItem('chu.lux',JSON.stringify(c));}catch(e){}}
  var lst={night:null,since:0};
  window.chuLux=function(lux){
    var c=luxCfg(),now=Date.now();
    if(lst.night===null){lst.night=lux<(c.n+c.d)/2;return lst.night;}
    var want=lst.night;
    if(!lst.night&&lux<c.n){want=true;}else if(lst.night&&lux>c.d){want=false;}
    if(want===lst.night){lst.since=0;return lst.night;}
    if(!lst.since){lst.since=now;}
    if(now-lst.since>=c.t*1000){lst.night=want;lst.since=0;}
    return lst.night;
  };
  window.chuUI.lux=function(g,H){
    g.appendChild(H.slider('Switch to night below',1,400,' lux',function(){return luxCfg().n;},function(v){luxSet({n:v});},100));
    g.appendChild(H.slider('Switch back to day above',1,800,' lux',function(){return luxCfg().d;},function(v){luxSet({d:v});},180));
    g.appendChild(H.slider('Wait before switching',0,180,' s',function(){return luxCfg().t;},function(v){luxSet({t:v});},20));
    var live=H.mk('div','hint','');g.appendChild(live);
    function upd(){if(!document.body.contains(live)){return;}var l=-1;try{l=A.lux();}catch(e){}live.textContent='Light now: '+(l<0?'no reading':Math.round(l)+' lux')+'. Between the two levels the mode stays as it is, and a change only happens if the light stays past the level for the wait time (so a cloud or a tree does nothing).';setTimeout(upd,2000);}
    upd();
    g.appendChild(H.mk('div','hint','Applies when Basic > Display > Auto uses is set to Light sensor.'));
  };

  // ===== blank panels until the user chooses their own apps =====
  var st0=document.createElement('style');
  st0.textContent='body.chu-blank #w-map .fill{visibility:hidden}body.chu-blank #w-media .embed{visibility:hidden}';
  document.head.appendChild(st0);
  function prevOn(){try{return localStorage.getItem('chu.preview')==='1';}catch(e){return false;}}
  function prevApply(){document.body.classList.toggle('chu-blank',!prevOn());}
  prevApply();
  window.chuUI.panels=function(g,H){
    g.appendChild(H.check('Show the built-in map and Spotify previews',function(){return prevOn();},function(v){try{localStorage.setItem('chu.preview',v?'1':'0');}catch(e){}prevApply();}));
    g.appendChild(H.mk('div','hint','Off by default: those panels stay blank until you put your own apps in them (Embedded apps above).'));
  };
})();
'''

SETTINGS_PATCH = r'''if(APP&&window.chuUI){var H={btn:btn,mk:mk,sel:sel,field:field,check:check,toast:toast,slider:slider,pick:pickApp};g=grp(body,'EMBEDDED APPS');window.chuUI.embed(g,H);g=grp(body,'DAY / NIGHT LIGHT SENSOR');window.chuUI.lux(g,H);g=grp(body,'PANEL PREVIEWS');window.chuUI.panels(g,H);g=grp(body,'WIDGETS');window.chuUI.widgets(g,H);g=grp(body,'START-UP');window.chuUI.startup(g,H);g=grp(body,'LOGS & DIAGNOSTICS');window.chuUI.logs(g,H);}'''

KEYSTORE_B64 = '''MIIKZgIBAzCCChAGCSqGSIb3DQEHAaCCCgEEggn9MIIJ+TCCBcAGCSqGSIb3DQEHAaCCBbEEggWt\
MIIFqTCCBaUGCyqGSIb3DQEMCgECoIIFQDCCBTwwZgYJKoZIhvcNAQUNMFkwOAYJKoZIhvcNAQUM\
MCsEFKqoZxRlhxJ0u3l0WbBZjFdI/k+RAgInEAIBIDAMBggqhkiG9w0CCQUAMB0GCWCGSAFlAwQB\
KgQQOmKUm1hyMdkVh1oFh7H7+ASCBND7uhpPE7CnwqGe5C38dJalHwuKyn/hHBgeU3NddsyE/U2L\
m4hpNDsN54TBgWPhqv0hJFA0sqUn62jLNOPcrWt+6UiWLnklstnPu8Ue8mEvoN29U9c6Bia/Ip7N\
pICpKM/6OGlR6kDei+XYwpuKun/wB7KUldbVJiu+wZCt6/eOeq92Fm2ekhC2rZf8iRIKCspCZRCr\
5A6XTrPN33AlLVFtVBLlkhvtNqi6JRpZZKd+RDr8W0REqIYJkLcMvPGn2RBW4iFj6ukdJ56U+2ar\
jnQHTxIKSyzIP5mRfudynTowQWkYencWDjuM6KP9c/IVBqMtFHMxwNWYpDC87Tr8SEpvtGAdJzON\
dci/xE5mssPsJacgL7hJ+4DoUiPfOEJUOObd2nilkjbt6h23K2ewVih5jBz7Ow/6LPteSmuP1nQk\
LQ+lcIULJ3T9NsNWdZL6RINVYrfQ4ENn9eFxkR9prC+mb5DJTKrkC+DNZtRaE28iI6uzJu+Z8o5X\
WMQ/tTzCIefJRBg8ZOwkWvuDpyCUeqjzhFaZPCTa2yM7fRdjC2frJGmgH7LkJ9kbGflDp9/DBElG\
2bMNgM2m4L+2NIrRGgX3YyjoblZFe083hB050/f3ITiUY39EKnyFNyW2ife/PTCK33PydoFR/Ipd\
W+V6CllQ7e2Y9rNUOF4EYvBQxoMYHDF0cBe+85aUURA1W+yvoXi8apshgV6AHBb1Ksj1G9mq4rP6\
XCR5LtdDmcprAZui0mBSigkobQFKVBZ3vxr+9u7Y8BZx5Lw+ilKyy5hDz0ZR8RV5zKMDS36HFXka\
FJ1FYGeDC3Ab7qw0axRXBe5D2zx+1kBuzbCzeudc0hmbkguJq06+hFxSDHLbcGnm8kvkqgFFKpFj\
ScddEEFDFkiq9rfOk0WQsssmHZuOOUGY9P6B64FxlhXJnpCPZseEOIubHV42yExKm6GrjrnZny3f\
1kJjftNvJJQ7c74Cxxu5K2WfkLitJo60iVdais+DxMhwflKr1By7fPq5ByrSjmq/W8fZirc0wabw\
YZoK7yj2DBl8MrtpkIT5zMDIlSCF1RuGDqRth+I4HRk6BkO+3EEM7XFU5kT8Arkhu6sZV/r/K2hG\
0xXQcl4XpP6rVvsHPW7PZBOS3zQj8W04ts2IbEkkV0DNE1JEv/5a83Mqwg8yMxj+ZT/daXQErleT\
ZspKrkNTCUIW5j/3/eH9upe1jDxr8Mt6umQbqMg0DdduayDiRgU9XcsAFmqOw9yzf5mRtB05QC3V\
J04Wg++g0idv/3UFpvyM2eyKx5Axh6hY3v7bslnKgcRl1WiTnuQqlYzu84f7ajaGnoHHR6HQb8sd\
L7lJaLOffVAcTKXZrwmjWtVqsvh8y362Ee3mqKhuTMkEHiu2CrFB8bqbLCahqUGyUO1ktd1PKWDt\
7dLlDDrXRPSAC1K6n5RmygiLxWvKsr39+ZKqFoJsHtL288zCjRjAFkj1h5+6Yfz1nFCl/fsqWSLc\
/XuysfvN88RZ0VtkwfNL39yv+mAiJBpn15MriN4zf+m059cbA4UmOF+PXuC3qrNuF8J36JorwM23\
BOBURrOq8NMd8HUCgtg3MxJfK507mOIlPuFYn5V+O4w2TTAlywRhanfVcK445Xn8VoW4Ore2AEZz\
rDFSMC0GCSqGSIb3DQEJFDEgHh4AYQBuAGQAcgBvAGkAZABkAGUAYgB1AGcAawBlAHkwIQYJKoZI\
hvcNAQkVMRQEElRpbWUgMTc5NzM3OTIxMjY4NzCCBDEGCSqGSIb3DQEHBqCCBCIwggQeAgEAMIIE\
FwYJKoZIhvcNAQcBMGYGCSqGSIb3DQEFDTBZMDgGCSqGSIb3DQEFDDArBBS+o0k1TRsTAWM+VsjZ\
GPQXopaZ4AICJxACASAwDAYIKoZIhvcNAgkFADAdBglghkgBZQMEASoEELq8PJf8JzkuocNy4tfd\
pFuAggOgZItkS3JWtcDWsmLdJO739BuhhXsEhEUiV2DkfRLkqbZAYRipxCvr4z1C8QrmKKyWfTzv\
gpm43RnxKTgtK9gGMuxcAxEfsZ3cUnHdm1FpW6pM55YXeBXxTG4dJIzrTnQ3XnstBXi4SnFzuRrR\
MiuZzi6UeebYopwBkqUVcTcJEIs8/9wyIPWOevH0ldShmva+SEm9612R3K/a4QOUK9v+fhwxLKm3\
JzBhj4kH5RN0ftGHiHGEdU1LF/c2mdbZrzF3GzzrNwZH98KSTKvgMXdPrO5auf/sXMxwk8oHmeK6\
UiZi+/Vt+00JtJjxx2LHd39v5K5uermanZqus62YorWBlZIv8EECkOohoDmIseRTcRxYoz7AbTbW\
FEBlD9aS4r3ildoGbaDztYomZ0kmGC1eVyJ2e50Lp8QYmPnDE3Cg+cAw5e4lxU++vJZu8Bq7S7RE\
lrlYzoDMM1x+IazIMGSAz36OscU2DyZQDWQD88orSfVz2F4CZASkKXWV0EzbSc97IuKRuVnHeElS\
bHQx0wl8UBBauTrwwHy4ZEbt/4KnkXCupj+BAJvzS/uxP5rvbWE3D3LHUIttYZoGfee7kupDXAOu\
Kyhu9VTWbOxDsyYko3Vx5IN3IRt6VhcdeA7eSbsvr7Eyu6CBIxBP7bDh6gwuFO9v1gIJmP4dKcR3\
2gXmNTLpo1aFFxHoY82fwQYQc6vAMDuOLGHR0vuGeVV/llWjsaKelLZiMNCE6LSfEDlZ0C4UM5sK\
oHaIkQzc+UOgDmemqcwGaXSQHcVf3R1rTYXpshq8/JT0BgtmekH/izeFxNP3ajQA7LTdTocBZuTf\
ez0XGAOiS4Eh5pnRR0u+7EEjK7G3KaWoi85TlC0MHGLer3IoanO5YqJX8VsNnvOJl7aDc0kfpCnA\
SfVx1yMoF076PO83pfWcTUDMmd9RUtmSjoQF0/RfqXwGAyLoHtHJ8XOoZOf4Fr7ITfN91cK8cJ2o\
/QchcxP3Bp5+2PDY9qDiLrX4OjoF9aF2lEDU/7UHsxWLWPFPChxiwp5YVmeOn0EA6vpR9TpP3D6S\
46nNenxaB8ujMkrypJRoNfmCgoGoAWvz910LNLS6l2NFS37qUgjCYtzgYe52U2JBQkpV2qrlBTxm\
JVLt/H320FSO2PksjHGkMTiVhZYWAiTy82BH0aUx3lqN4V0Z5Iu+mGO0aFEBSgH2TBZcn6fkaSYf\
p2dqrKC7+95WRGLbbjiIX8MThnhVfTBNMDEwDQYJYIZIAWUDBAIBBQAEIGHn2PG01bZAv9ZDmGB5\
asNgkeuTxPjeyKnFfLO+g7AlBBQkT8MbWu9Res4i0GtpmCmwZERRDgICJxA='''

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
html = patch_html(html, "var VER='Alpha 3.1'", "var VER='Alpha 3.6'")
EXTRA_PATCHES = [
    (r"""if(SET.asrc==='light'&&APP&&LUX>=0)return LUX<SET.lux;""",
     r"""if(SET.asrc==='light'&&APP&&LUX>=0)return window.chuLux?window.chuLux(LUX,SET):LUX<SET.lux;"""),
    (r"""var pk=pkgOf(it),pz=it.pos||'M';""",
     r"""var pk=pkgOf(it),pz=it.pos||'M';var ez=window.chuEmbedZone?window.chuEmbedZone(pk):'';if(ez){if(ez==='navwin'){if(focus==='navwin'&&NAVP===pk){focus=null;}else{NAVP=pk;NAVN=it.n;focus='navwin';}apply();}else if(ez==='map'){focus=null;apply();}else{toggleFocus(ez);}return;}"""),
]
for _o, _n in EXTRA_PATCHES:
    html = patch_html(html, _o, _n)
html = patch_html(html, "g=grp(body,'BACKUP & UPDATES');", SETTINGS_PATCH + "g=grp(body,'BACKUP & UPDATES');")
html = patch_html(html, "</body>", '<script src="extras.js"></script>\n</body>')
with open(os.path.join(assets, "index.html"), "w", encoding="utf-8") as f:
    f.write(html)
with open(os.path.join(assets, "extras.js"), "w", encoding="utf-8") as f:
    f.write(EXTRAS_JS)
with open(os.path.join("android", "app", "debug.keystore"), "wb") as f:
    f.write(base64.b64decode(KEYSTORE_B64))
print("Android project written to ./android")
