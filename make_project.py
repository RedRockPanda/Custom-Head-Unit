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
        versionCode 14
        versionName '4.1-alpha'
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

        <receiver
            android:name=".ReminderReceiver"
            android:exported="false" />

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
import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.IntentFilter;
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
    private BroadcastReceiver powerRx;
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
        powerRx = new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent i) {
                HLog.w("power", "charger unplugged");
                saveCutLocation();
                wv.post(new Runnable() {
                    @Override
                    public void run() {
                        wv.evaluateJavascript("window.chuParked&&window.chuParked()", null);
                    }
                });
            }
        };
        try {
            IntentFilter pf = new IntentFilter(Intent.ACTION_POWER_DISCONNECTED);
            if (Build.VERSION.SDK_INT >= 33) {
                registerReceiver(powerRx, pf, Context.RECEIVER_EXPORTED);
            } else {
                registerReceiver(powerRx, pf);
            }
        } catch (Exception e) {
            HLog.w("power", "receiver failed: " + e);
        }
    }

    @Override
    protected void onDestroy() {
        try {
            if (powerRx != null) {
                unregisterReceiver(powerRx);
            }
        } catch (Exception e) {
        }
        super.onDestroy();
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
        if (embed != null && embed.sendBack()) {
            return;
        }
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

    // The moment car power stops, remember where the tablet is (works even if the page is asleep).
    private void saveCutLocation() {
        try {
            android.location.LocationManager lm = (android.location.LocationManager) getSystemService(Context.LOCATION_SERVICE);
            android.location.Location best = null;
            for (String pv : new String[]{"gps", "fused", "network"}) {
                try {
                    android.location.Location l = lm.getLastKnownLocation(pv);
                    if (l != null && (best == null || l.getTime() > best.getTime())) {
                        best = l;
                    }
                } catch (Exception e) {
                }
            }
            if (best != null) {
                getSharedPreferences("chu_park", MODE_PRIVATE).edit()
                        .putString("lat", String.valueOf(best.getLatitude()))
                        .putString("lon", String.valueOf(best.getLongitude()))
                        .putLong("t", System.currentTimeMillis()).apply();
                HLog.w("power", "location kept at power cut");
            }
        } catch (Exception e) {
            HLog.w("power", "location failed: " + e);
        }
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
        public void embedRemove(final String pkg) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    embed.remove(pkg);
                }
            });
        }

        @JavascriptInterface
        public String embedActivate(String pkg) {
            return embed.activate(pkg);
        }

        @JavascriptInterface
        public void embedDeactivate(String zone) {
            embed.deactivate(zone);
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
        public void embedRestart(String pkg) {
            embed.restart(pkg);
        }

        @JavascriptInterface
        public void embedVoice(String pkg) {
            embed.voiceTap(pkg);
        }

        @JavascriptInterface
        public void embedInspect(String pkg) {
            embed.inspect(pkg);
        }

        @JavascriptInterface
        public String powerCutLocation() {
            try {
                SharedPreferences p = MainActivity.this.getSharedPreferences("chu_park", MODE_PRIVATE);
                long t = p.getLong("t", 0);
                if (t == 0 || System.currentTimeMillis() - t > 15 * 60000L) {
                    return "";
                }
                JSONObject o = new JSONObject();
                o.put("lat", Double.parseDouble(p.getString("lat", "0")));
                o.put("lon", Double.parseDouble(p.getString("lon", "0")));
                o.put("t", t);
                return o.toString();
            } catch (Exception e) {
                return "";
            }
        }

        @JavascriptInterface
        public boolean extraDim(int level) {
            return embed != null && embed.extraDim(level);
        }

        @JavascriptInterface
        public String appZone(String pkg) {
            return Embed.zoneFor(MainActivity.this, pkg);
        }

        @JavascriptInterface
        public String appCategory(String pkg) {
            return Embed.categoryOf(MainActivity.this, pkg);
        }

        @JavascriptInterface
        public void shareText(final String t) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        Intent s = new Intent(Intent.ACTION_SEND);
                        s.setType("text/plain");
                        s.putExtra(Intent.EXTRA_TEXT, t);
                        startActivity(Intent.createChooser(s, "Share"));
                    } catch (Exception e) {
                        HLog.w("share", "failed: " + e);
                    }
                }
            });
        }

        @JavascriptInterface
        public void scheduleReminder(int minutes, String title) {
            try {
                AlarmManager am = (AlarmManager) getSystemService(Context.ALARM_SERVICE);
                Intent i = new Intent(MainActivity.this, ReminderReceiver.class);
                i.putExtra("title", title);
                PendingIntent pi = PendingIntent.getBroadcast(MainActivity.this, 7001, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + minutes * 60000L, pi);
                HLog.w("reminder", "set for " + minutes + " min: " + title);
            } catch (Exception e) {
                HLog.w("reminder", "failed: " + e);
            }
        }

        @JavascriptInterface
        public void cancelReminder() {
            try {
                AlarmManager am = (AlarmManager) getSystemService(Context.ALARM_SERVICE);
                Intent i = new Intent(MainActivity.this, ReminderReceiver.class);
                am.cancel(PendingIntent.getBroadcast(MainActivity.this, 7001, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
                HLog.w("reminder", "cancelled");
            } catch (Exception e) {
            }
        }

        @JavascriptInterface
        public String assistNow(String method) {
            if (embed != null && embed.assist(method)) {
                return "shizuku";
            }
            return assist();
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
    public static final int FINDTAP = 11;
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
        if (code < CREATE || code > FINDTAP) {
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
                case FINDTAP: {
                    int id = data.readInt();
                    String regex = data.readString();
                    boolean inspect = data.readInt() != 0;
                    String file = "/data/local/tmp/chu_ui.xml";
                    String xml = runAll("uiautomator dump --display " + id + " " + file + " 2>&1; cat " + file, 400000);
                    String res = inspect ? summarize(xml) : tapMatch(xml, regex, id);
                    reply.writeInt(0);
                    reply.writeString(res);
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

    private static String attr(String node, String name) {
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("\\s" + name + "=\"([^\"]*)\"").matcher(node);
        return m.find() ? m.group(1) : "";
    }

    private String summarize(String xml) {
        if (!xml.contains("<node")) {
            return "no screen tree: " + xml.substring(0, Math.min(200, xml.length()));
        }
        StringBuilder sb = new StringBuilder();
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("<node [^>]*>").matcher(xml);
        int n = 0;
        while (m.find() && n < 80) {
            String nd = m.group();
            String d = attr(nd, "content-desc");
            String t = attr(nd, "text");
            if (d.length() == 0 && t.length() == 0) {
                continue;
            }
            n++;
            sb.append("desc=[").append(d).append("] text=[").append(t).append("] ").append(attr(nd, "bounds")).append(" clickable=").append(attr(nd, "clickable")).append("\n");
        }
        return sb.toString();
    }

    private String tapMatch(String xml, String regex, int display) throws Exception {
        java.util.regex.Pattern want = java.util.regex.Pattern.compile(regex, java.util.regex.Pattern.CASE_INSENSITIVE);
        java.util.regex.Pattern bounds = java.util.regex.Pattern.compile("\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]");
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("<node [^>]*>").matcher(xml);
        while (m.find()) {
            String nd = m.group();
            String label = (attr(nd, "content-desc") + " " + attr(nd, "text")).trim();
            if (label.length() == 0 || !want.matcher(label).find()) {
                continue;
            }
            java.util.regex.Matcher b = bounds.matcher(attr(nd, "bounds"));
            if (!b.find()) {
                continue;
            }
            float x = (Integer.parseInt(b.group(1)) + Integer.parseInt(b.group(3))) / 2f;
            float y = (Integer.parseInt(b.group(2)) + Integer.parseInt(b.group(4))) / 2f;
            long now = SystemClock.uptimeMillis();
            MotionEvent down = MotionEvent.obtain(now, now, MotionEvent.ACTION_DOWN, x, y, 0);
            down.setSource(InputDevice.SOURCE_TOUCHSCREEN);
            inject(down, display);
            down.recycle();
            Thread.sleep(70);
            MotionEvent up = MotionEvent.obtain(now, SystemClock.uptimeMillis(), MotionEvent.ACTION_UP, x, y, 0);
            up.setSource(InputDevice.SOURCE_TOUCHSCREEN);
            inject(up, display);
            up.recycle();
            return "tapped " + (int) x + "," + (int) y + " on [" + label + "]";
        }
        return "none matched";
    }

    private String runAll(String cmd, int max) throws Exception {
        java.lang.Process p = new ProcessBuilder("sh", "-c", cmd).redirectErrorStream(true).start();
        StringBuilder sb = new StringBuilder();
        BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream()));
        String line;
        while ((line = br.readLine()) != null && sb.length() < max) {
            sb.append(line).append('\n');
        }
        p.waitFor(15, TimeUnit.SECONDS);
        return sb.toString();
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

// Shows real apps inside dashboard zones. Each app runs on its own hidden virtual screen (made possible by
// Shizuku) and that screen is drawn into a SurfaceView over the zone. A zone can hold several apps; one is shown.
public final class Embed {
    private static final int VERSION = 1;
    private final Activity act;
    private final FrameLayout root;
    private final SharedPreferences prefs;
    private final Map<String, Zone> zones = new ConcurrentHashMap<String, Zone>();
    private final Map<String, String> active = new ConcurrentHashMap<String, String>();
    private final ExecutorService exec = Executors.newSingleThreadExecutor();
    private volatile IBinder svc;
    private volatile String lastTouch = "";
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
        long lastFront;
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
        this.prefs = act.getSharedPreferences("chu_embed2", Context.MODE_PRIVATE);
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
        return zones.containsKey(pkg);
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
            e.put("active", z.pkg.equals(active.get(z.zone)));
            a.put(e);
        }
        o.put("zones", a);
        return o.toString();
    }

    public void restoreAll() {
        SharedPreferences old = act.getSharedPreferences("chu_embed", Context.MODE_PRIVATE);
        if (!old.getAll().isEmpty()) {
            for (Map.Entry<String, ?> en : old.getAll().entrySet()) {
                String zone = en.getKey();
                String pkg = String.valueOf(en.getValue());
                prefs.edit().putString(pkg, zone).putString("@active:" + zone, pkg).apply();
            }
            old.edit().clear().apply();
        }
        for (Map.Entry<String, ?> en : prefs.getAll().entrySet()) {
            String k = en.getKey();
            String v = String.valueOf(en.getValue());
            if (k.startsWith("@active:")) {
                active.put(k.substring(8), v);
            } else {
                add(k, v);
            }
        }
    }

    public void add(String zone, String pkg) {
        remove(pkg);
        prefs.edit().putString(pkg, zone).apply();
        Zone z = new Zone();
        z.zone = zone;
        z.pkg = pkg;
        z.view = new EView(act, z);
        z.view.setZOrderOnTop(true);
        z.view.getHolder().addCallback(z.view);
        z.view.setVisibility(View.GONE);
        root.addView(z.view, new FrameLayout.LayoutParams(1, 1));
        zones.put(pkg, z);
        HLog.w("embed", "added " + pkg + " to zone " + zone);
    }

    public void remove(String pkg) {
        final Zone z = zones.remove(pkg);
        prefs.edit().remove(pkg).apply();
        if (z == null) {
            return;
        }
        if (pkg.equals(active.get(z.zone))) {
            active.remove(z.zone);
            prefs.edit().remove("@active:" + z.zone).apply();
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
        HLog.w("embed", "removed " + pkg);
    }

    // Choose which app a zone shows. Returns the zone name, or "" if the app is not set up.
    public String activate(String pkg) {
        Zone z = zones.get(pkg);
        if (z == null) {
            return "";
        }
        active.put(z.zone, pkg);
        prefs.edit().putString("@active:" + z.zone, pkg).apply();
        HLog.w("embed", "showing " + pkg + " in " + z.zone);
        return z.zone;
    }

    public void deactivate(String zone) {
        active.remove(zone);
        prefs.edit().remove("@active:" + zone).apply();
        HLog.w("embed", "zone " + zone + " cleared");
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
        float d = act.getResources().getDisplayMetrics().density;
        int left = Math.round(l * d);
        int top = Math.round(t * d);
        int w = Math.round((r - l) * d);
        int h = Math.round((b - t) * d);
        String shown = active.get(zone);
        for (Zone z : zones.values()) {
            if (!z.zone.equals(zone)) {
                continue;
            }
            boolean on = vis && z.pkg.equals(shown) && w >= 64 && h >= 64;
            if (!on) {
                if (z.view.getVisibility() != View.GONE) {
                    z.view.setVisibility(View.GONE);
                }
                continue;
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
            bringFront(z);
            return;
        }
        if (act.getPackageManager().getLaunchIntentForPackage(z.pkg) == null) {
            z.note = z.pkg + " is not installed on this tablet";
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
                    d.writeString("CHU-" + z.pkg);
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
                launch(z, true);
            }
        });
    }

    private String shell(IBinder b, String cmd) {
        Parcel d = Parcel.obtain();
        Parcel r = Parcel.obtain();
        try {
            d.writeInterfaceToken(VdService.DESC);
            d.writeString(cmd);
            b.transact(VdService.SHELL, d, r, 0);
            r.readInt();
            return r.readString();
        } catch (Throwable t) {
            return "error: " + t;
        } finally {
            d.recycle();
            r.recycle();
        }
    }

    private String startOn(IBinder b, int display, String comp) {
        Parcel d = Parcel.obtain();
        Parcel r = Parcel.obtain();
        try {
            d.writeInterfaceToken(VdService.DESC);
            d.writeInt(display);
            d.writeString(comp);
            b.transact(VdService.LAUNCH, d, r, 0);
            int st = r.readInt();
            String out = r.readString();
            return st == 0 ? String.valueOf(out) : "error: " + out;
        } catch (Throwable t) {
            return "error: " + t;
        } finally {
            d.recycle();
            r.recycle();
        }
    }

    private void launch(final Zone z, boolean first) {
        final IBinder b = svc;
        if (b == null || z.displayId < 0) {
            return;
        }
        Intent li = act.getPackageManager().getLaunchIntentForPackage(z.pkg);
        if (li == null || li.getComponent() == null) {
            z.note = z.pkg + " is not installed on this tablet";
            HLog.w("embed", z.note);
            return;
        }
        String comp = li.getComponent().flattenToShortString();
        String out = startOn(b, z.displayId, comp);
        HLog.w("embed", "launch " + comp + " on display " + z.displayId + ": " + out);
        if (first && out.contains("not started")) {
            HLog.w("embed", z.pkg + " was already running elsewhere: restarting it on its own screen");
            shell(b, "am force-stop " + z.pkg);
            try {
                Thread.sleep(700);
            } catch (Exception e) {
            }
            out = startOn(b, z.displayId, comp);
            HLog.w("embed", "second launch: " + out);
        }
        z.note = out.startsWith("error:") ? out : "";
    }

    // After the screen is shown again, bring the app back to the front of its own screen.
    private void bringFront(final Zone z) {
        long now = System.currentTimeMillis();
        if (now - z.lastFront < 1500) {
            return;
        }
        z.lastFront = now;
        final IBinder b = svc;
        Intent li = act.getPackageManager().getLaunchIntentForPackage(z.pkg);
        if (b == null || li == null || li.getComponent() == null) {
            return;
        }
        final String cmd = "am start --display " + z.displayId + " -f 0x10020000 -n " + li.getComponent().flattenToShortString();
        exec.execute(new Runnable() {
            @Override
            public void run() {
                shell(b, cmd);
            }
        });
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
        lastTouch = z.pkg;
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

    public void key(final String pkg, final int keyCode) {
        final Zone z = zones.get(pkg);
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

    // The tablet's own Back button goes to the embedded app you touched last.
    public boolean sendBack() {
        Zone z = zones.get(lastTouch);
        if (z == null || z.view.getVisibility() != View.VISIBLE || z.displayId < 0) {
            z = null;
            for (Zone q : zones.values()) {
                if (q.view.getVisibility() == View.VISIBLE && q.displayId >= 0) {
                    z = q;
                    break;
                }
            }
        }
        if (z == null) {
            return false;
        }
        key(z.pkg, 4);
        return true;
    }

    // Same as holding the power button: asks the system to open your default assistant (Claude).
    public boolean assist(String method) {
        final IBinder b = svc;
        if (b == null) {
            return false;
        }
        final String cmd = "show".equals(method) ? "cmd voiceinteraction show" : "input keyevent KEYCODE_ASSIST";
        exec.execute(new Runnable() {
            @Override
            public void run() {
                HLog.w("embed", "assistant via " + cmd + ": " + shell(b, cmd));
            }
        });
        return true;
    }

    // Android's built-in Extra dim, for going darker than the normal minimum backlight.
    public boolean extraDim(int level) {
        final IBinder b = svc;
        if (b == null) {
            return false;
        }
        final String cmd = level > 0
                ? "settings put secure reduce_bright_colors_level " + level + "; settings put secure reduce_bright_colors_activated 1"
                : "settings put secure reduce_bright_colors_activated 0";
        exec.execute(new Runnable() {
            @Override
            public void run() {
                shell(b, cmd);
            }
        });
        return true;
    }

    static String categoryOf(Context c, String pkg) {
        try {
            int cat = c.getPackageManager().getApplicationInfo(pkg, 0).category;
            if (cat == android.content.pm.ApplicationInfo.CATEGORY_GAME) {
                return "game";
            }
            if (cat == android.content.pm.ApplicationInfo.CATEGORY_VIDEO) {
                return "video";
            }
            if (cat == android.content.pm.ApplicationInfo.CATEGORY_AUDIO) {
                return "audio";
            }
            if (cat == android.content.pm.ApplicationInfo.CATEGORY_MAPS) {
                return "maps";
            }
            if (cat == android.content.pm.ApplicationInfo.CATEGORY_SOCIAL) {
                return "social";
            }
        } catch (Throwable t) {
        }
        return "";
    }

    // Which dashboard window an app belongs in by default: small everyday apps go to Media, everything else to Map.
    static String zoneFor(Context c, String pkg) {
        String p = pkg.toLowerCase();
        String[] nav = {"waze", "maps", "navigation", "osmand", "sygic", "tomtom", "garmin", "organicmaps", "mapswithme", "here.app", "cardo", "navi"};
        for (String k : nav) {
            if (p.contains(k)) {
                return "map";
            }
        }
        String cat = categoryOf(c, pkg);
        if (cat.equals("maps") || cat.equals("game") || cat.equals("video")) {
            return "map";
        }
        String[] small = {"dialer", "contacts", "messag", "sms", "calculator", "clock", "anthropic", "spotify", "music", "radio", "podcast", "audible", "deezer", "soundcloud", "tunein", "pandora", "telecom", "phone", "whatsapp"};
        for (String k : small) {
            if (p.contains(k)) {
                return "media";
            }
        }
        if (cat.equals("audio") || cat.equals("social")) {
            return "media";
        }
        return "map";
    }

    private String findTap(IBinder b, int display, String regex, boolean inspect) {
        Parcel d = Parcel.obtain();
        Parcel r = Parcel.obtain();
        try {
            d.writeInterfaceToken(VdService.DESC);
            d.writeInt(display);
            d.writeString(regex);
            d.writeInt(inspect ? 1 : 0);
            b.transact(VdService.FINDTAP, d, r, 0);
            int st = r.readInt();
            String out = r.readString();
            return st == 0 ? String.valueOf(out) : "error: " + out;
        } catch (Throwable t) {
            return "error: " + t;
        } finally {
            d.recycle();
            r.recycle();
        }
    }

    // Presses the voice button inside an embedded app. If none is found, falls back to the system assistant.
    public void voiceTap(final String pkg) {
        final Zone z = zones.get(pkg);
        final IBinder b = svc;
        if (z == null || b == null || z.displayId < 0) {
            assist("key");
            return;
        }
        exec.execute(new Runnable() {
            @Override
            public void run() {
                String r = findTap(b, z.displayId, "voice|speak|microphone|dictat|talk", false);
                HLog.w("embed", "voice button in " + pkg + ": " + r);
                if (!r.startsWith("tapped")) {
                    HLog.w("embed", "no voice button found, using the system assistant instead");
                    shell(b, "input keyevent KEYCODE_ASSIST");
                }
            }
        });
    }

    // Writes the labelled buttons of an embedded app's screen to the log, so we can see what it offers.
    public void inspect(final String pkg) {
        final Zone z = zones.get(pkg);
        final IBinder b = svc;
        if (z == null || b == null || z.displayId < 0) {
            HLog.w("embed", "inspect: " + pkg + " is not showing in a window");
            return;
        }
        exec.execute(new Runnable() {
            @Override
            public void run() {
                HLog.w("embed", "screen of " + pkg + ":\n" + findTap(b, z.displayId, "", true));
            }
        });
    }

    public void restart(final String pkg) {
        final Zone z = zones.get(pkg);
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
                launch(z, true);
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

FILES['app/src/main/java/com/customheadunit/app/ReminderReceiver.java'] = r'''package com.customheadunit.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

// Shows the parking meter reminder.
public class ReminderReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        String title = (i == null) ? null : i.getStringExtra("title");
        if (title == null) {
            title = "Reminder";
        }
        HLog.init(c);
        HLog.w("reminder", "fired: " + title);
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        nm.createNotificationChannel(new NotificationChannel("reminders", "Reminders", NotificationManager.IMPORTANCE_HIGH));
        Notification.Builder b = new Notification.Builder(c, "reminders");
        b.setContentTitle("Custom Head Unit").setContentText(title).setSmallIcon(R.drawable.ic_launcher).setAutoCancel(true);
        nm.notify(7002, b.build());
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
  var ZONES=[['media','Media window'],['map','Map window'],['radar','Weather radar zone'],['apps','Apps zone']];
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
      g.appendChild(H.check('Start the dashboard when the tablet boots',function(){return !!A.getAutoStart();},function(v){A.setAutoStart(v);}));
      var st=H.mk('div','hint','');
      function upd(){st.textContent=A.hasOverlay()?'Display over other apps: allowed.':'Display over other apps: NOT allowed yet. Starting at boot needs it.';}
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
      r.appendChild(H.btn('Inspect Claude screen',function(){try{A.embedInspect('com.anthropic.claude');}catch(e){}H.toast('Done. Refresh the log in a few seconds.');}));
      g.appendChild(r);g.appendChild(ta);
      g.appendChild(H.mk('div','hint','Records app launches, permissions, widgets, page errors and crashes. Tap Share log and send it to Claude when something goes wrong.'));
      load();
    }
  };

  // ===== real apps inside the Map and Media windows (Shizuku virtual screens) =====
  var emb={state:0,svc:false,zones:[]};
  var ZONES2=[['media','Media window'],['map','Map window']];
  function z2name(z){return z==='map'?'Map window':(z==='media'?'Media window':z);}
  function embFind(pkg){for(var i=0;i<emb.zones.length;i++){if(emb.zones[i].pkg===pkg){return emb.zones[i];}}return null;}
  function embCfg(){var c={zone:'media',auto:true};try{var s=JSON.parse(localStorage.getItem('chu.emb'));if(s){if(s.zone==='map'||s.zone==='media'){c.zone=s.zone;}if(typeof s.auto==='boolean'){c.auto=s.auto;}}}catch(e){}return c;}
  function embCfgSet(o){var c=embCfg();for(var k in o){c[k]=o[k];}try{localStorage.setItem('chu.emb',JSON.stringify(c));}catch(e){}}
  function embClasses(){
    var m=false,p=false;
    emb.zones.forEach(function(z){if(z.active){if(z.zone==='media'){m=true;}if(z.zone==='map'){p=true;}}});
    document.body.classList.toggle('chu-emb-media',m);
    document.body.classList.toggle('chu-emb-map',p);
  }
  function embRefresh(){emb=parse(A.embedStatus(),emb);embClasses();}
  function say(t){if(window.chuToast){window.chuToast(t);}}
  var suppressTab=false;
  function selectAppTab(pkg){
    var tabs=document.querySelectorAll('#w-media .tab'),want=null,first=null,sel=null,i;
    for(i=0;i<tabs.length;i++){
      var t=tabs[i];
      if(t.getAttribute('data-k')==='app'){if(!first){first=t;}if(t.getAttribute('data-v')===pkg&&!want){want=t;}}
      if(t.getAttribute('aria-selected')==='true'){sel=t;}
    }
    var pick=want||((sel&&sel.getAttribute('data-k')==='app')?null:first);
    if(!pick&&!first&&tabs.length&&sel!==tabs[0]){pick=tabs[0];}
    if(pick&&pick!==sel){suppressTab=true;pick.click();suppressTab=false;}
  }
  // The embedded app is only visible while an App button (or no button) is selected in the Media window.
  function embAppTab(el,zn){
    if(zn!=='media'){return true;}
    var tabs=el.querySelectorAll('.tab'),sel=el.querySelector('.tab[aria-selected="true"]'),hasApp=false,i;
    for(i=0;i<tabs.length;i++){if(tabs[i].getAttribute('data-k')==='app'){hasApp=true;}}
    if(hasApp){return !sel||sel.getAttribute('data-k')==='app';}
    return tabs.length===0||sel===tabs[0];
  }
  function embMsg(z){
    if(emb.state===0){return 'Shizuku is not running. Start it (wireless debugging) and this window connects by itself.';}
    if(emb.state===1){return 'Allow Shizuku access: Settings > Advanced > Embedded apps.';}
    if(!emb.svc){return 'Connecting to Shizuku\u2026';}
    return z.note||('Starting '+z.pkg+'\u2026');
  }
  function embDecorate(){
    ['media','map'].forEach(function(zn){
      var el=document.getElementById('w-'+zn);if(!el){return;}
      var a=null;emb.zones.forEach(function(z){if(z.zone===zn&&z.active){a=z;}});
      var m=el.querySelector('.chuEmbMsg');
      if(!m){m=document.createElement('div');m.className='chuEmbMsg';m.style.cssText='position:absolute;left:12px;right:12px;top:40%;text-align:center;color:var(--dim);font-size:18px;z-index:1;pointer-events:none';el.appendChild(m);}
      if(a&&a.display<0){m.textContent=embMsg(a);m.style.display='block';}else{m.style.display='none';}
      var lb=el.querySelector('.chuLabel');
      if(!lb){lb=document.createElement('div');lb.className='chuLabel';lb.style.cssText='position:absolute;left:0;right:0;top:45%;text-align:center;color:var(--dim);opacity:.4;font-size:30px;letter-spacing:.18em;font-weight:700;z-index:1;pointer-events:none';lb.textContent=zn==='map'?'MAIN WINDOW':'MEDIA WINDOW';el.appendChild(lb);}
      lb.style.display=(!a&&embAppTab(el,zn))?'block':'none';
    });
  }
  // ===== taskbar buttons: apps, groups, switching back =====
  var labels=null,hist={media:[],map:[]};
  function labelOf(p){if(!labels){labels={};try{JSON.parse(A.apps()).forEach(function(r){labels[r[1]]=r[0];});}catch(e){}}return labels[p]||p;}
  function pkgFrom(v){v=v||'';var m=v.match(/package=([A-Za-z0-9_.]+)/);if(m){return m[1];}return /^[A-Za-z][\w]*(\.[A-Za-z][\w]*)+$/.test(v)?v:'';}
  function appsOf(it){
    if(it.a==='claude'){return ['com.anthropic.claude'];}
    if(it.a==='win'||it.a==='open'){if(it.apps&&it.apps.length){return it.apps;}var p=pkgFrom(it.v);return p?[p]:[];}
    return [];
  }
  function claudeCfg(){var c={mode:'listen',method:'key'};try{var s=JSON.parse(localStorage.getItem('chu.claude'));if(s){if(s.mode==='listen'||s.mode==='window'){c.mode=s.mode;}if(s.method==='key'||s.method==='show'){c.method=s.method;}}}catch(e){}return c;}
  function claudeSet(o){var c=claudeCfg();for(var k in o){c[k]=o[k];}try{localStorage.setItem('chu.claude',JSON.stringify(c));}catch(e){}}
  function setActiveLocal(zone,pkg){emb.zones.forEach(function(z){if(z.zone===zone){z.active=(z.pkg===pkg);}});embClasses();}
  function zoneActive(zn){var a='';emb.zones.forEach(function(z){if(z.zone===zn&&z.active){a=z.pkg;}});return a;}
  function showApp(pkg){
    var e=embFind(pkg);if(!e){return;}
    var cur=zoneActive(e.zone);
    if(cur&&cur!==pkg){hist[e.zone]=hist[e.zone].filter(function(p){return p!==cur;});hist[e.zone].push(cur);}
    hist[e.zone]=hist[e.zone].filter(function(p){return p!==pkg;});
    A.embedActivate(pkg);setActiveLocal(e.zone,pkg);
    if(e.zone==='media'){selectAppTab(pkg);}
  }
  // Tapping the app that is showing goes back to the one that was there before, so the window never sits empty.
  function hideApp(pkg){
    var e=embFind(pkg);if(!e){return;}
    var h=hist[e.zone],prev='';
    while(h.length&&!prev){var p=h.pop();if(p!==pkg&&embFind(p)){prev=p;}}
    if(prev){A.embedActivate(prev);setActiveLocal(e.zone,prev);}
    else{A.embedDeactivate(e.zone);setActiveLocal(e.zone,'');}
  }
  function safeCfg(){var c={on:false,spd:0};try{var s=JSON.parse(localStorage.getItem('chu.safe'));if(s){if(typeof s.on==='boolean'){c.on=s.on;}if(typeof s.spd==='number'){c.spd=s.spd;}}}catch(e){}return c;}
  function safeSet(o){var c=safeCfg();for(var k in o){c[k]=o[k];}try{localStorage.setItem('chu.safe',JSON.stringify(c));}catch(e){}}
  function lockedOut(pkg){
    var c=safeCfg();if(!c.on||c.spd<=0){return false;}
    var sp=(window.chuCtx&&window.chuCtx.speed)?window.chuCtx.speed():null;
    if(sp==null||sp*3.6<=c.spd){return false;}
    var cat='';try{cat=A.appCategory(pkg);}catch(e){}
    return cat==='game'||cat==='video';
  }
  function defZone(pkg){var z='map';try{z=A.appZone(pkg)||'map';}catch(e){}return z==='media'?'media':'map';}
  function openApp(pkg,forceZone){
    if(lockedOut(pkg)){say('Games and video are only available when parked');return;}
    var e=embFind(pkg);
    if(e&&(!forceZone||e.zone===forceZone)){showApp(pkg);return;}
    if(emb.state!==2){say('Shizuku is not running, opening full screen');A.launch(pkg);return;}
    var zone=forceZone||defZone(pkg);
    if(e){e.zone=zone;e.active=false;}else{emb.zones.push({zone:zone,pkg:pkg,display:-1,note:'',active:false});}
    A.embedAdd(zone,pkg);
    setTimeout(function(){showApp(pkg);embRefresh();},250);
  }
  window.chuTabApp=function(pkg){if(suppressTab){return;}openApp(pkg,'media');};
  function claudeVoice(){
    var pkg='com.anthropic.claude';
    if(emb.state!==2){A.assistNow('key');return;}
    var e=embFind(pkg);
    if(!e||!e.active){openApp(pkg);}
    setTimeout(function(){try{A.embedVoice(pkg);}catch(x){A.assistNow('key');}},1200);
  }
  function embTap(pkg){
    var e=embFind(pkg);
    if(e&&e.active){hideApp(pkg);}
    else{if(e&&emb.state!==2){say('Shizuku is not running: start it first');}openApp(pkg);}
    setTimeout(embRefresh,200);
  }
  window.chuAct=function(it,pk){
    if(it.a!=='win'&&it.a!=='open'&&it.a!=='claude'){return false;}
    var list=appsOf(it);
    if(!list.length){say('Choose an app for this button: Settings > Apps & taskbar');return true;}
    var pkg=(it.last&&list.indexOf(it.last)>-1)?it.last:list[0];
    if(it.last!==pkg&&list.length>1){it.last=pkg;if(window.chuCtx){window.chuCtx.save();}}
    embTap(pkg);
    return true;
  };
  function itemById(id){var c=window.chuCtx;if(!c){return null;}var t=c.get().tbi;for(var i=0;i<t.length;i++){if(t[i].id===id){return t[i];}}return null;}
  function pickFromGroup(it){
    var p=document.getElementById('pick');if(!p){return;}
    p.textContent='';var c=document.createElement('div');c.className='pickc';
    var t=document.createElement('b');t.textContent='Open which app?';c.appendChild(t);
    var l=document.createElement('div');l.className='plist';
    appsOf(it).forEach(function(pkg){
      var r=document.createElement('button');r.type='button';r.className='prow';r.textContent=labelOf(pkg)+(it.last===pkg?'  (last used)':'');
      r.addEventListener('click',function(){p.hidden=true;it.last=pkg;window.chuCtx.save();openApp(pkg);});
      l.appendChild(r);
    });
    c.appendChild(l);
    var cl=document.createElement('button');cl.type='button';cl.className='b';cl.textContent='Cancel';cl.addEventListener('click',function(){p.hidden=true;});c.appendChild(cl);
    p.appendChild(c);p.hidden=false;
  }
  // Hold a button with two or more apps for 2 seconds to choose another one.
  (function(){
    var strip=document.getElementById('strip'),holdT=null,suppress=false;
    if(!strip){return;}
    function clearHold(){if(holdT){clearTimeout(holdT);holdT=null;}Array.prototype.forEach.call(strip.querySelectorAll('.chu-hold'),function(b){b.classList.remove('chu-hold');});}
    strip.addEventListener('pointerdown',function(e){
      var b=e.target.closest?e.target.closest('.ic'):null;if(!b){return;}
      var it=itemById(b.getAttribute('data-id'));if(!it||(appsOf(it).length<2&&it.a!=='claude')){return;}
      b.classList.add('chu-hold');
      holdT=setTimeout(function(){holdT=null;b.classList.remove('chu-hold');suppress=true;if(it.a==='claude'){claudeVoice();}else{pickFromGroup(it);}},2000);
    });
    ['pointerup','pointercancel','pointerleave'].forEach(function(ev){strip.addEventListener(ev,function(){clearHold();if(suppress){setTimeout(function(){suppress=false;},500);}});});
    strip.addEventListener('click',function(e){if(suppress){suppress=false;e.stopPropagation();e.preventDefault();}},true);
    strip.addEventListener('contextmenu',function(e){e.preventDefault();});
  })();
  embRefresh();
  setInterval(function(){try{A.embedTick();}catch(e){}embRefresh();embDecorate();},2000);
  setInterval(function(){
    var pk=document.getElementById('pick'),blocked=!!(pk&&!pk.hidden);
    ['media','map'].forEach(function(zn){
      if(!emb.zones.some(function(z){return z.zone===zn;})){return;}
      var el=document.getElementById('w-'+zn),vis=false,r={left:0,top:0,right:0,bottom:0};
      if(el&&!el.hidden&&!blocked){
        var b=el.getBoundingClientRect(),tb=el.querySelector('.tabs'),top=b.top;
        if(tb&&tb.offsetParent!==null){top=tb.getBoundingClientRect().bottom;}
        var appTab=embAppTab(el,zn);
        if(appTab&&b.width>100&&b.bottom-top>120){vis=true;r={left:b.left+3,top:top+3,right:b.right-3,bottom:b.bottom-3};}
      }
      try{A.embedRect(zn,Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom),vis);}catch(e){}
    });
  },350);

  function zoneOfPkg(p){var e=embFind(p);return e?e.zone:defZone(p);}
  function kindText(it){
    if(it.a==='focus'){return 'Opens the list of all apps';}
    if(it.a==='mode'){return 'Switches between day and night';}
    if(it.a==='settings'){return 'Opens Settings (this button always stays)';}
    if(it.a==='full'){return 'Full screen on and off';}
    return 'Opens a link';
  }
  var FINDS=[['OBD2 and car gauges','OBD2 bluetooth car scanner'],['Dash cam and reverse camera','USB camera dash cam viewer'],['Radio scanner and UHF','radio scanner police fire'],['Road trip and trivia games','road trip trivia games'],['Tyre pressure (TPMS)','bluetooth tyre pressure monitor'],['Retro game emulators','retro game emulator']];
  window.chuUI.apps=function(g,H){
    var ctx=window.chuCtx;if(!ctx){return;}
    var st=H.mk('div','hint',''),list=H.mk('div',null);
    function stText(){return emb.state===2?(emb.svc?'Shizuku: connected.':'Shizuku: ready, connecting\u2026'):(emb.state===1?'Shizuku is running, but CHU needs your permission.':'Shizuku is not running. Start it (wireless debugging) so apps can open inside the dashboard.');}
    embRefresh();st.textContent=stText();
    g.appendChild(st);
    g.appendChild(H.btn('Allow Shizuku access',function(){A.embedPermission();}));
    g.appendChild(H.mk('div','hint','Each row is a button on the taskbar. Every app picks a window by type (maps, games and video in the Map window; phone, messages, music, Claude and similar in the Media window), and you can change it. Give one button two or more apps (for example Waze and Google Maps): tap it for the one you used last, or hold it for 2 seconds to pick another. Tap an app that is showing to go back to the one before it.'));
    function done(){ctx.save();ctx.strip();}
    function move(i,d){var t=ctx.get().tbi,j=i+d;if(j<0||j>=t.length){return;}var x=t[i];t[i]=t[j];t[j]=x;done();render();}
    function row(it,i){
      var ed=H.mk('div','ed'),top=H.mk('div','erow');
      var nm=document.createElement('input');nm.className='in';nm.type='text';nm.value=it.n||'';nm.placeholder='Button name';
      nm.addEventListener('input',function(){it.n=nm.value;done();});
      top.appendChild(nm);
      top.appendChild(H.btn('\u2191',function(){move(i,-1);}));
      top.appendChild(H.btn('\u2193',function(){move(i,1);}));
      if(it.a!=='settings'){top.appendChild(H.btn('\u00d7',function(){ctx.get().tbi.splice(i,1);done();render();}));}
      ed.appendChild(top);
      var ir=H.mk('div','erow');ir.appendChild(H.mk('span',null,'Icon'));
      ir.appendChild(H.sel(ctx.icons.map(function(k){return [k,k];}),it.ic,function(v){it.ic=v;it.img='';done();}));
      ed.appendChild(ir);
      var isApp=(it.a==='win'||it.a==='open'||it.a==='claude');
      if(!isApp){ed.appendChild(H.mk('div','hint',kindText(it)));return ed;}
      appsOf(it).forEach(function(pkg){
        var r=H.mk('div','erow');
        r.appendChild(H.mk('span',null,labelOf(pkg)));
        r.appendChild(H.sel(ZONES2,zoneOfPkg(pkg),function(v){A.embedAdd(v,pkg);setTimeout(embRefresh,300);}));
        if(it.a!=='claude'){r.appendChild(H.btn('Remove',function(){it.apps=appsOf(it).filter(function(q){return q!==pkg;});it.v=it.apps[0]||'';if(it.last===pkg){it.last='';}done();render();}));}
        ed.appendChild(r);
      });
      if(it.a==='claude'){
        ed.appendChild(H.mk('div','hint','Tap: opens Claude in its window, keeping your conversation going. Hold for 2 seconds: opens Claude in its window and presses its voice button. If CHU cannot find that button it uses the system assistant instead (a pop-up, like holding the power button).'));
      }else{
        ed.appendChild(H.btn('+ Add app to this button',function(){
          H.pick(function(a){
            var cur=appsOf(it).slice();if(cur.indexOf(a.t)<0){cur.push(a.t);}
            it.apps=cur;it.v=cur[0];it.a='win';
            if(!embFind(a.t)){A.embedAdd(defZone(a.t),a.t);setTimeout(embRefresh,300);}
            if(!it.n||it.n==='New'){it.n=a.n;}
            done();render();
          });
        }));
      }
      return ed;
    }
    function render(){list.textContent='';ctx.get().tbi.forEach(function(it,i){list.appendChild(row(it,i));});}
    g.appendChild(list);
    g.appendChild(H.btn('+ Add taskbar button',function(){ctx.get().tbi.push({id:'c'+Date.now(),n:'New',a:'win',v:'',apps:[],ic:'grid'});done();render();}));
    g.appendChild(H.mk('div','hint','Find more apps (opens the Play Store). Anything you install shows up in the app list above:'));
    var fr=H.mk('div','erow');
    FINDS.forEach(function(f){fr.appendChild(H.btn(f[0],function(){window.location.href='market://search?q='+encodeURIComponent(f[1])+'&c=apps';}));});
    g.appendChild(fr);
    render();
  };

  // ===== radio: search by name or genre, always saved with a working link =====
  var RBASES=['https://de1.api.radio-browser.info','https://nl1.api.radio-browser.info','https://at1.api.radio-browser.info'];
  function rbGet(path,i,ok,fail){
    fetch(RBASES[i]+path).then(function(r){if(!r.ok){throw 0;}return r.json();}).then(ok)
      .catch(function(){if(i+1<RBASES.length){rbGet(path,i+1,ok,fail);}else{fail();}});
  }
  function stationsOf(S){return S.st.split('\n').map(function(l){var p=l.split('|');return {n:(p[0]||'').trim(),u:p.slice(1).join('|').trim()};}).filter(function(x){return x.n;});}
  function normN(t){return String(t).toLowerCase().replace(/\b\d{2,3}\s?k(bps)?\b/g,'').replace(/\b(aac\+?|mp3|ogg|flac|hd|hq|lq|stream)\b/g,'').replace(/\b\d{2,3}\.\d\b/g,'').replace(/[^a-z0-9]/g,'');}
  // Turn name-only stations into real links, but only when the match is exact (never guess a different city).
  function radioFix(){
    var ctx=window.chuCtx;if(!ctx||!navigator.onLine){return;}
    var S=ctx.get(),list=stationsOf(S),todo=list.filter(function(x){return !x.u;});
    if(!todo.length){return;}
    var done=[],miss=[],i=0;
    function next(){
      if(i>=todo.length){
        if(done.length){
          var S2=ctx.get(),cur=stationsOf(S2);
          cur.forEach(function(c){if(!c.u&&done[c.n]){c.u=done[c.n];}});
          S2.st=cur.map(function(x){return x.n+(x.u?' | '+x.u:'');}).join('\n');ctx.save();ctx.media();
        }
        try{localStorage.setItem('chu.radiomsg',miss.length?('Could not match exactly: '+miss.join(', ')+'. Search for them below.'):'');}catch(e){}
        return;
      }
      var s=todo[i++],cc=S.rcc||'AU';
      rbGet('/json/stations/search?name='+encodeURIComponent(s.n)+'&countrycode='+cc+'&hidebroken=true&order=clickcount&reverse=true&limit=15',0,function(l){
        var hit=null;l.forEach(function(x){if(!hit&&x.url_resolved&&normN(x.name)===normN(s.n)){hit=x;}});
        if(hit){done.push(0);done[s.n]=hit.url_resolved;}else{miss.push(s.n);}
        next();
      },function(){miss.push(s.n);next();});
    }
    next();
  }
  setTimeout(radioFix,4000);
  window.chuUI.radio=function(g,H){
    var ctx=window.chuCtx;if(!ctx){return;}
    var box=H.mk('div',null),res=H.mk('div',null),status=H.mk('div','hint','');
    var note=''; try{note=localStorage.getItem('chu.radiomsg')||'';}catch(e){}
    function write(a){ctx.get().st=a.map(function(x){return x.n+(x.u?' | '+x.u:'');}).join('\n');ctx.save();ctx.media();render();}
    function render(){
      box.textContent='';var a=stationsOf(ctx.get());
      if(!a.length){box.appendChild(H.mk('div','hint','No stations yet.'));}
      a.forEach(function(s,i){
        var r=H.mk('div','erow');
        r.appendChild(H.mk('span',null,s.n));
        r.appendChild(H.btn('\u2191',function(){if(i>0){var t=a[i];a[i]=a[i-1];a[i-1]=t;write(a);}}));
        r.appendChild(H.btn('\u2193',function(){if(i<a.length-1){var t=a[i];a[i]=a[i+1];a[i+1]=t;write(a);}}));
        r.appendChild(H.btn('\u00d7',function(){a.splice(i,1);write(a);}));
        box.appendChild(r);
      });
    }
    var q=document.createElement('input');q.className='in';q.type='search';q.placeholder='Station name or genre, e.g. Triple M, rock, news';
    function search(){
      var name=q.value.trim();if(!name){return;}
      status.textContent='Searching\u2026';res.textContent='';
      var cc=ctx.get().rcc||'AU',tail='&countrycode='+cc+'&hidebroken=true&order=clickcount&reverse=true&limit=20',got=[],pending=2,failed=0;
      function fin(){
        if(--pending>0){return;}
        var seen={},list=got.filter(function(x){if(!x.url_resolved||seen[x.url_resolved]){return false;}seen[x.url_resolved]=1;return true;}).slice(0,25);
        if(!list.length){status.textContent=failed===2?'Search failed. Check the internet connection.':'Nothing found. Try a shorter name, a genre, or another country below.';return;}
        status.textContent='Tap a station to add it:';
        list.forEach(function(x){
          var b=H.mk('button','prow',x.name.trim()+'  \u00b7  '+(x.bitrate?x.bitrate+'k ':'')+(x.codec||'')+(x.state?'  \u00b7  '+x.state:''));b.type='button';
          b.addEventListener('click',function(){var a=stationsOf(ctx.get());a.push({n:x.name.trim(),u:x.url_resolved});write(a);H.toast('Added '+x.name.trim());});
          res.appendChild(b);
        });
      }
      rbGet('/json/stations/search?name='+encodeURIComponent(name)+tail,0,function(l){got=got.concat(l);fin();},function(){failed++;fin();});
      rbGet('/json/stations/search?tag='+encodeURIComponent(name)+tail,0,function(l){got=got.concat(l);fin();},function(){failed++;fin();});
    }
    q.addEventListener('keydown',function(e){if(e.key==='Enter'){search();}});
    g.appendChild(H.mk('div','hint','Type a station name or a genre (for example rock, news or country) to see a list, then tap a station to add it. These are the buttons on the Radio tab. Use the arrows to reorder and \u00d7 to remove.'));
    if(note){g.appendChild(H.mk('div','hint',note));}
    g.appendChild(box);
    g.appendChild(q);g.appendChild(H.btn('Search',search));g.appendChild(status);g.appendChild(res);
    g.appendChild(H.field('Search in',H.sel([['AU','Australia'],['NZ','New Zealand'],['US','United States'],['GB','United Kingdom'],['CA','Canada']],ctx.get().rcc||'AU',function(v){ctx.get().rcc=v;ctx.save();})));
    render();
  };

  // ===== parking spot, meter reminder, safety =====
  function parkGet(){try{return JSON.parse(localStorage.getItem('chu.parked'));}catch(e){return null;}}
  function parkSave(useCut){
    var c=window.chuCtx,p=(c&&c.place)?c.place():null,o=null,pc='';
    if(useCut){try{pc=A.powerCutLocation();}catch(e){}}
    if(pc){try{var j=JSON.parse(pc);if(j&&typeof j.lat==='number'&&(j.lat!==0||j.lon!==0)){o={lat:j.lat,lon:j.lon,name:(p&&p.name)?p.name:'',t:j.t};}}catch(e){}}
    if(!o&&p&&typeof p.lat==='number'){o={lat:p.lat,lon:p.lon,name:p.name||'',t:Date.now()};}
    if(!o){return null;}
    try{localStorage.setItem('chu.parked',JSON.stringify(o));}catch(e){}
    return o;
  }
  function mapLink(o){return 'https://www.google.com/maps/search/?api=1&query='+o.lat.toFixed(6)+','+o.lon.toFixed(6);}
  function meterCfg(){var c={m:60,w:10};try{var s=JSON.parse(localStorage.getItem('chu.meter'));if(s){if(typeof s.m==='number'){c.m=s.m;}if(typeof s.w==='number'){c.w=s.w;}}}catch(e){}return c;}
  function meterSet(o){var c=meterCfg();for(var k in o){c[k]=o[k];}try{localStorage.setItem('chu.meter',JSON.stringify(c));}catch(e){}}
  function startMeter(mins){
    var w=meterCfg().w,m=Math.max(1,mins-w);
    try{A.scheduleReminder(m,'Parking meter: about '+w+' minutes left');}catch(e){}
    say('Meter reminder set for '+m+' minutes from now');
  }
  function parkDialog(auto){
    var p=document.getElementById('pick');if(!p){return;}
    p.textContent='';var c=document.createElement('div');c.className='pickc';
    var t=document.createElement('b');t.textContent=auto?'Engine off. Your parking spot is saved.':'Remember where you parked?';c.appendChild(t);
    var timer=null;
    function close(){if(timer){clearTimeout(timer);}p.hidden=true;}
    function btn(label,fn){var b=document.createElement('button');b.type='button';b.className='prow';b.textContent=label;b.addEventListener('click',function(){close();fn();});c.appendChild(b);}
    if(!auto){btn('Save my parking spot',function(){say(parkSave(false)?'Parking spot saved':'No GPS fix yet');});}
    [[30,'30 minutes'],[60,'1 hour'],[120,'2 hours'],[240,'4 hours'],[1440,'24 hours (all day)']].forEach(function(x){btn('Meter reminder: '+x[1],function(){if(!auto){parkSave(false);}startMeter(x[0]);});});
    var n=document.createElement('button');n.type='button';n.className='b';n.textContent=auto?'Done':'Not now';n.addEventListener('click',close);c.appendChild(n);
    p.appendChild(c);p.hidden=false;
    if(auto){timer=setTimeout(function(){p.hidden=true;},40000);}
  }
  window.chuLastMove=0;
  setInterval(function(){var sp=(window.chuCtx&&window.chuCtx.speed)?window.chuCtx.speed():null;if(sp!=null&&sp>2){window.chuLastMove=Date.now();}},2000);
  // The tablet loses car power when the engine stops. Only ask if the car was moving a few minutes ago.
  window.chuParked=function(){if(Date.now()-window.chuLastMove<5*60000){var o=parkSave(true);parkDialog(!!o);}};
  window.chuUI.parking=function(g,H){
    var info=H.mk('div','hint','');
    function ago(t){var m=Math.round((Date.now()-t)/60000);return m<1?'just now':(m<60?m+' min ago':(Math.round(m/6)/10)+' h ago');}
    function show(){var o=parkGet();info.textContent=o?('Saved '+ago(o.t)+(o.name?' near '+o.name:'')+'.'):'No parking spot saved yet. CHU asks when the car power cuts, or save one here.';}
    show();g.appendChild(info);
    var r=H.mk('div','erow');
    r.appendChild(H.btn('Save my parking spot now',function(){var o=parkSave();show();H.toast(o?'Parking spot saved':'No GPS fix yet');}));
    r.appendChild(H.btn('Share location',function(){var o=parkGet();if(o){A.shareText('I parked here: '+mapLink(o));}else{H.toast('Save a spot first');}}));
    r.appendChild(H.btn('Clear',function(){try{localStorage.removeItem('chu.parked');}catch(e){}show();}));
    g.appendChild(r);
    g.appendChild(delayRow(H,'Meter time (1440 = 24 hours)',' min',1440,function(){return meterCfg().m;},function(v){meterSet({m:v});}));
    g.appendChild(delayRow(H,'Warn me before',' min',60,function(){return meterCfg().w;},function(v){meterSet({w:v});}));
    var r2=H.mk('div','erow');
    r2.appendChild(H.btn('Start meter reminder',function(){startMeter(meterCfg().m);}));
    r2.appendChild(H.btn('Cancel reminder',function(){try{A.cancelReminder();}catch(e){}H.toast('Reminder cancelled');}));
    r2.appendChild(H.btn('Show the engine-off prompt',function(){parkDialog();}));
    g.appendChild(r2);
    g.appendChild(H.check('Only allow games and video when parked',function(){return safeCfg().on;},function(v){safeSet({on:v});}));
    g.appendChild(delayRow(H,'Counts as moving above (0 = off)',' km/h',40,function(){return safeCfg().spd;},function(v){safeSet({spd:v});}));
  };

  // ===== night dimming below the normal minimum (Android Extra dim) =====
  var dimLvl=-1,dimT=null;
  window.chuDim=function(pct){
    var lvl=pct<20?Math.round((20-pct)/19*100):0;
    if(lvl===dimLvl){return;}
    dimLvl=lvl;clearTimeout(dimT);
    dimT=setTimeout(function(){var ok=false;try{ok=A.extraDim(lvl);}catch(e){}if(!ok){dimLvl=-1;}},500);
  };

  // ===== window roles: Main, Media, Information =====
  function layCfg(){
    var c={info:0};
    try{var s=JSON.parse(localStorage.getItem('chu.lay'));if(s&&(s.info===1||s.info===2||s.info===3)){c.info=s.info;}}catch(e){}
    if(!c.info){var n=0,l=(window.chuCtx&&window.chuCtx.lay)?window.chuCtx.lay():[];for(var i=0;i<l.length;i++){if(/^i\d$/.test(l[i])){n++;}}c.info=Math.max(1,Math.min(3,n||1));}
    return c;
  }
  function layWanted(I){var a=[],k;for(k=1;k<=I;k++){a.push('i'+k);}a.push('media');a.push('map');while([2,3,4,6,8].indexOf(a.length)<0){a.push('radar');}return a;}
  function layEnsure(){
    var c=window.chuCtx;if(!c||!c.setLay){return;}
    var want=layWanted(layCfg().info);
    if(JSON.stringify(c.lay())!==JSON.stringify(want)){c.setLay(want);}
  }
  window.chuLayout=function(){
    var c=window.chuCtx;if(!c){return;}
    var b=document.body;if(b.classList.contains('focus')||b.classList.contains('narrow')){return;}
    var S=c.get(),I=layCfg().info,dash=document.getElementById('dash');if(!dash){return;}
    var tw=S.tbw+'px',names=['ia','ib','ic'],cols=[],r1=[],r2=[],k;
    for(k=0;k<I;k++){cols.push('minmax('+(I===1?260:130)+'px,'+(S.lw/I)+'%)');r1.push(names[k]);r2.push('am');}
    cols.push('1fr');r1.push('main');r2.push('main');
    var cs=cols.join(' ');
    dash.style.gridTemplateColumns=S.tbl?tw+' '+cs:cs+' '+tw;
    dash.style.gridTemplateRows='minmax(0,'+S.th+'fr) minmax(0,'+(100-S.th)+'fr)';
    var a1=(S.tbl?'st ':'')+r1.join(' ')+(S.tbl?'':' st'),a2=(S.tbl?'st ':'')+r2.join(' ')+(S.tbl?'':' st');
    dash.style.gridTemplateAreas='"'+a1+'" "'+a2+'"';
    function put(id,area){var el=document.getElementById('w-'+id);if(!el){return;}if(area){el.hidden=false;el.style.gridArea=area;}else{el.hidden=true;}}
    put('map','main');put('media','am');
    ['i1','i2','i3'].forEach(function(id,j){put(id,j<I?names[j]:'');});
    put('i4','');put('apps','');put('radar','');put('navwin','');
  };
  layEnsure();
  function flipSec(){try{var v=parseInt(localStorage.getItem('chu.flip'),10);return isNaN(v)?0:v;}catch(e){return 0;}}
  var flipN=0;
  setInterval(function(){
    var sec=flipSec();if(sec<=0){flipN=0;return;}
    flipN+=1;if(flipN<sec){return;}flipN=0;
    ['i1','i2','i3','i4'].forEach(function(id){var w=document.getElementById('w-'+id),t=document.getElementById('info-'+id);if(w&&!w.hidden&&t){t.click();}});
  },1000);
  window.chuUI.layout=function(g,H){
    g.appendChild(H.mk('div','hint','The Main window (your map app) is always the large one. The Media window sits under the Information windows. Adding Information windows never shrinks the Main window.'));
    g.appendChild(H.field('Information windows',H.sel([['1','1'],['2','2'],['3','3']],String(layCfg().info),function(v){try{localStorage.setItem('chu.lay',JSON.stringify({info:+v}));}catch(e){}layEnsure();if(window.chuLayout){window.chuLayout();}})));
    g.appendChild(delayRow(H,'Flip pages every',' sec',60,flipSec,function(v){try{localStorage.setItem('chu.flip',String(v));}catch(e){}}));
    g.appendChild(H.mk('div','hint','0 = pages only change when you tap an Information window. What each page shows is set under Advanced > Info pages (it includes trip time, average speed and top speed).'));
  };

  // ===== trip statistics for the information pages =====
  var trip={sec:0,max:0};
  window.chuTripReset=function(){trip.sec=0;trip.max=0;};
  setInterval(function(){
    var c=window.chuCtx;if(!c||!c.speed){return;}
    var sp=c.speed();if(sp==null){return;}
    if(sp>1){trip.sec+=1;}
    var kmh=sp*3.6;if(kmh>trip.max&&kmh<300){trip.max=kmh;}
  },1000);
  window.chuTripVal=function(k){
    var c=window.chuCtx,km=(c&&c.trip)?c.trip():0;
    if(k==='time'){var m=Math.floor(trip.sec/60);return Math.floor(m/60)+':'+('0'+(m%60)).slice(-2);}
    if(k==='avg'){return trip.sec>30?String(Math.round(km/(trip.sec/3600))):'--';}
    if(k==='max'){return String(Math.round(trip.max));}
    return '--';
  };

  // ===== media buttons: App and Radio =====
  window.chuUI.mediaTabs=function(g,H){
    var ctx=window.chuCtx;if(!ctx){return;}
    g.appendChild(H.mk('div','hint','The big buttons across the top of the Media window. An App button opens that app in the Media window (Spotify, a UHF app, a scanner app and so on). Radio opens your radio stations. The buttons share the width equally, so two are very large and more simply get narrower.'));
    var list=H.mk('div',null);
    function done(){ctx.save();ctx.media();}
    function useMedia(pkg){var e=embFind(pkg);if(!e||e.zone!=='media'){A.embedAdd('media',pkg);setTimeout(embRefresh,300);}}
    function render(){
      list.textContent='';
      ctx.get().mb.forEach(function(b,i){
        var ed=H.mk('div','ed'),top=H.mk('div','erow');
        var nm=document.createElement('input');nm.className='in';nm.type='text';nm.value=b.n||'';nm.placeholder='Button name';
        nm.addEventListener('input',function(){b.n=nm.value;done();});
        top.appendChild(nm);
        top.appendChild(H.btn('\u2191',function(){var a=ctx.get().mb;if(i>0){var t=a[i];a[i]=a[i-1];a[i-1]=t;done();render();}}));
        top.appendChild(H.btn('\u2193',function(){var a=ctx.get().mb;if(i<a.length-1){var t=a[i];a[i]=a[i+1];a[i+1]=t;done();render();}}));
        top.appendChild(H.btn('\u00d7',function(){var a=ctx.get().mb;if(a.length>1){a.splice(i,1);done();render();}}));
        ed.appendChild(top);
        var kinds=[['app','App'],['radio','Radio stations']];
        if(b.k!=='app'&&b.k!=='radio'){kinds.push([b.k,'Older web button']);}
        var r=H.mk('div','erow');
        r.appendChild(H.sel(kinds,b.k,function(v){b.k=v;if(v!=='app'){b.v='';}done();render();}));
        if(b.k==='app'){
          r.appendChild(H.mk('span',null,b.v?labelOf(b.v):'No app chosen'));
          r.appendChild(H.btn('Choose app\u2026',function(){H.pick(function(a){b.v=a.t;if(!b.n||b.n==='New'||b.n==='App'){b.n=a.n;}useMedia(a.t);done();render();});}));
        }
        ed.appendChild(r);
        list.appendChild(ed);
      });
    }
    g.appendChild(list);
    g.appendChild(H.btn('+ Add media button',function(){var a=ctx.get().mb;if(a.length>=5){H.toast('Five buttons is the most that fit');return;}a.push({k:'app',n:'New',v:'',ic:'music'});done();render();}));
    render();
  };

  // ===== day and night =====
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
  window.chuSunDelay=function(){try{var v=parseInt(localStorage.getItem('chu.sundelay'),10);return isNaN(v)?0:v;}catch(e){return 0;}};
  function dualRange(min,max,step,lo,hi,cb){
    var w=document.createElement('div');w.style.cssText='position:relative;height:52px;margin:6px 20px 2px';
    var tr=document.createElement('div');tr.style.cssText='position:absolute;left:0;right:0;top:23px;height:6px;border-radius:3px;background:var(--edge)';
    var fl=document.createElement('div');fl.style.cssText='position:absolute;top:23px;height:6px;border-radius:3px;background:var(--amber)';
    function handle(t){var h=document.createElement('div');h.textContent=t;h.style.cssText='position:absolute;top:8px;width:36px;height:36px;margin-left:-18px;border-radius:50%;background:var(--amber);color:var(--on);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:22px;touch-action:none;cursor:pointer';return h;}
    var h1=handle('\u2039'),h2=handle('\u203a');
    w.appendChild(tr);w.appendChild(fl);w.appendChild(h1);w.appendChild(h2);
    function pct(v){return (v-min)/(max-min)*100;}
    function draw(){h1.style.left=pct(lo)+'%';h2.style.left=pct(hi)+'%';fl.style.left=pct(lo)+'%';fl.style.width=(pct(hi)-pct(lo))+'%';}
    function bind(h,isLo){
      h.addEventListener('pointerdown',function(e){h.setPointerCapture(e.pointerId);e.preventDefault();});
      h.addEventListener('pointermove',function(e){
        if(!h.hasPointerCapture(e.pointerId)){return;}
        var r=tr.getBoundingClientRect(),f=(e.clientX-r.left)/r.width;f=Math.max(0,Math.min(1,f));
        var v=Math.round((min+f*(max-min))/step)*step;
        if(isLo){lo=Math.min(v,hi);}else{hi=Math.max(v,lo);}
        draw();cb(lo,hi);
      });
    }
    bind(h1,true);bind(h2,false);draw();
    return w;
  }
  function delayRow(H,label,unit,max,get,set){
    var row=H.mk('div','cr');row.appendChild(H.mk('span',null,label));
    var w=H.mk('div','sl'),r=document.createElement('input'),n=document.createElement('input');
    r.type='range';r.min=0;r.max=max;r.value=get();
    n.type='number';n.className='in';n.min=0;n.max=max;n.value=get();n.style.maxWidth='90px';
    r.addEventListener('input',function(){n.value=r.value;set(+r.value);});
    n.addEventListener('change',function(){var v=Math.max(0,Math.min(max,Math.round(+n.value||0)));n.value=v;r.value=v;set(v);});
    w.appendChild(r);w.appendChild(n);w.appendChild(H.mk('span','val',unit));row.appendChild(w);return row;
  }
  window.chuUI.luxBasic=function(g,H){
    var c=luxCfg();
    g.appendChild(H.mk('div','hint','Light sensor. Drag the left handle to set how dark it must get before night mode starts. Drag the right handle to set how bright it must get before day mode comes back. Between the handles nothing changes. The delay is how long the light must stay past a handle before the mode switches (0 = straight away), so a passing cloud or tree does nothing.'));
    var read=H.mk('div','hint','');
    function txt(lo,hi){read.textContent='Night below '+lo+' lux \u00b7 Day above '+hi+' lux'+(function(){var l=-1;try{l=A.lux();}catch(e){}return l<0?'':'  (light now: '+Math.round(l)+')';})();}
    g.appendChild(dualRange(0,600,5,c.n,c.d,function(lo,hi){luxSet({n:lo,d:hi});txt(lo,hi);H.look();}));
    txt(c.n,c.d);g.appendChild(read);
    g.appendChild(delayRow(H,'Delay',' sec',300,function(){return luxCfg().t;},function(v){luxSet({t:v});}));
  };
  window.chuUI.sunBasic=function(g,H){
    g.appendChild(delayRow(H,'Delay',' min',120,function(){return window.chuSunDelay();},function(v){try{localStorage.setItem('chu.sundelay',String(v));}catch(e){}H.look();}));
    g.appendChild(H.mk('div','hint','Night starts this many minutes after sunset, and day this many minutes after sunrise. Leave at 0 for exactly sunrise and sunset.'));
  };

  // ===== panels, sliders =====
  var st0=document.createElement('style');
  st0.textContent='body.chu-blank #w-map .fill{visibility:hidden}body.chu-blank #w-media .embed{visibility:hidden}input[type=range]{touch-action:pan-y}.sl{touch-action:pan-y}@keyframes chuhold{from{box-shadow:inset 0 0 0 0 var(--amber)}to{box-shadow:inset 0 0 0 7px var(--amber)}}.ic.chu-hold{animation:chuhold 2s linear forwards}#w-media .tab{height:68px;min-height:68px;max-height:68px}#w-media .tab .tl{font-size:clamp(15px,calc(9cqw/var(--nb,1)),26px)}#w-media .tab svg,#w-media .tab img{width:30px;height:30px}';
  document.head.appendChild(st0);
  function prevOn(){try{return localStorage.getItem('chu.preview')==='1';}catch(e){return false;}}
  function prevApply(){document.body.classList.toggle('chu-blank',!prevOn());}
  prevApply();
  window.chuUI.panels=function(g,H){
    g.appendChild(H.check('Show the built-in map and Spotify previews',function(){return prevOn();},function(v){try{localStorage.setItem('chu.preview',v?'1':'0');}catch(e){}prevApply();}));
    g.appendChild(H.mk('div','hint','Off by default: those panels stay blank until you put your own apps in them.'));
  };
})();
'''

SETTINGS_PATCH = ''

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
html = patch_html(html, "var VER='Alpha 3.1'", "var VER='Alpha 4.1'")
BASIC_NEW = r"""g=grp(body,'LAYOUT',['layout']);secSelects(g);
      if(window.chuUI&&window.chuUI.apps){
        var HB={btn:btn,mk:mk,sel:sel,field:field,check:check,toast:toast,slider:slider,pick:pickApp};
        g=grp(body,'APPS & TASKBAR');window.chuUI.apps(g,HB);
        g=grp(body,'RADIO STATIONS');window.chuUI.radio(g,HB);
        g=grp(body,'START-UP');window.chuUI.startup(g,HB);
      }else{
        g=grp(body,'TASKBAR',['tbi']);taskEditor(g);
        g=grp(body,'MEDIA',['mb','st']);mediaEditor(g);
      }
      """

NEW_REGION = r"""{D}
      if(adv){
{SIZES}{COLOURS}{FONTS}      }
      if(window.chuUI&&window.chuUI.layout){g=grp(body,'LAYOUT');window.chuUI.layout(g,{btn:btn,mk:mk,sel:sel,field:field,check:check,toast:toast,slider:slider,pick:pickApp});}
      if(window.chuUI&&window.chuUI.apps){
        var HB={btn:btn,mk:mk,sel:sel,field:field,check:check,toast:toast,slider:slider,pick:pickApp};
        g=grp(body,'APPS & TASKBAR');window.chuUI.apps(g,HB);
        if(adv){g=grp(body,'WIDGETS');window.chuUI.widgets(g,HB);g=grp(body,'PANEL PREVIEWS');window.chuUI.panels(g,HB);}
        g=grp(body,'MEDIA BUTTONS');window.chuUI.mediaTabs(g,HB);
        g=grp(body,'RADIO STATIONS');window.chuUI.radio(g,HB);
        g=grp(body,'PARKING & SAFETY');window.chuUI.parking(g,HB);
        g=grp(body,'START-UP');window.chuUI.startup(g,HB);
        if(adv){
          g=grp(body,'EXTRAS');
          g.appendChild(check('Follow GPS for place name, weather and map',function(){return SET.follow;},function(v){SET.follow=v;}));
          g.appendChild(check('Keep the screen on while the dashboard is open',function(){return SET.awake;},function(v){SET.awake=v;if(v)keepAwake();else if(wl){try{wl.release();}catch(e){}}}));
          g.appendChild(check('Lock Settings while the car is moving',function(){return SET.lockon;},function(v){SET.lockon=v;}));
          g.appendChild(slider('Lock above (0 = never)',0,60,'km/h',function(){return SET.lockspd;},function(v){SET.lockspd=v;},10));
          g.appendChild(btn('Reset trip distance',function(){S.trip=0;if(window.chuTripReset)window.chuTripReset();renderInfo();toast('Trip reset');}));
          g=grp(body,'INFO PAGES',['sp']);pageEditor(g);
{BACKUP}          g=grp(body,'LOGS & DIAGNOSTICS');window.chuUI.logs(g,HB);
        }
      }
      g=grp(body,'RESET');g.appendChild(btn('Reset all settings to default',resetAll));
    """

EXTRA_PATCHES = [
    (r"""if(SET.asrc==='light'&&APP&&LUX>=0)return LUX<SET.lux;""",
     r"""if(SET.asrc==='light'&&APP&&LUX>=0)return window.chuLux?window.chuLux(LUX,SET):LUX<SET.lux;"""),
    (r"""function act(it){""",
     r"""function act(it){if(window.chuAct&&window.chuAct(it,pkgOf(it)))return;"""),
    (r"""function toast(t){var e=$('toast');""",
     r"""window.chuToast=toast;function toast(t){var e=$('toast');"""),
    (r"""d.setProperty('--rad',SET.rad+'px');""",
     r"""d.setProperty('--rad',Math.min(SET.rad,5)+'px');"""),
    (r"""g.appendChild(slider('Corner roundness',0,32,'px',function(){return SET.rad;},function(v){SET.rad=v;},16));""",
     r"""g.appendChild(slider('Corner roundness',0,5,'px',function(){return Math.min(SET.rad,5);},function(v){SET.rad=v;},5));"""),
    (r"""var IDS=['i1','i2','i3','i4','media','map','apps','radar','navwin'],ALL=IDS.concat(['settings'])""",
     r"""var IDS=['i1','i2','i3','i4','media','map','apps','radar'],ALL=IDS.concat(['navwin','settings'])"""),
    (r""",['navwin','App window (real app)']""", r""""""),
    (r"""g=grp(body,'MAP & NAVIGATION',['msrc','navpkg','navname']);mapGroup(g);""", r""""""),
    (r"""if(it.a==='win')row.appendChild(sel([['M','Main area (map moves left)'],['R','Right side'],['L','Left side'],['F','Floating']],it.pos||'M',function(v){it.pos=v;saveS();}));""", r""""""),
    (r"""'Open app in a window'""", r"""'Open app in its window'"""),
    (r""",{id:'full',n:'Full',a:'full',v:'',ic:'full'}""", r""""""),
    (r"""m3:false,""", r"""m3:false,m4:false,m5:false,m6:false,m7:false,"""),
    (r"""if(!SET.tbi.some(function(x){return x.a==='settings';}))SET.tbi.push(""",
     r"""if(!SET.m7){SET.m7=true;SET.mb=[{k:'app',n:'Spotify',v:'com.spotify.music',ic:'music'},{k:'radio',n:'Radio',v:'',ic:'radio'}];}if(!SET.m6){SET.m6=true;SET.mb=[{k:'spotify',n:'App',v:'',ic:'music'},{k:'radio',n:'Radio',v:'',ic:'radio'},{k:'now',n:'Now playing',v:'',ic:'music'}];}if(!SET.m5){SET.m5=true;if(SET.th>=28)SET.th=20;}if(!SET.m4){SET.m4=true;SET.tbi=SET.tbi.filter(function(x){return x.a!=='full';});}SET.tbi.forEach(function(x){if(x.a==='open'&&/^[A-Za-z][\w]*(\.[A-Za-z][\w]*)+$/.test(x.v||''))x.a='win';});if(!SET.tbi.some(function(x){return x.a==='settings';}))SET.tbi.push("""),
    (r"""if(SET.asrc==='light'&&APP)g.appendChild(slider('Night when darker than',1,200,' lux',function(){return SET.lux;},function(v){SET.lux=v;},20));""",
     r"""if(window.chuUI&&window.chuUI.luxBasic){var H0={mk:mk,look:applyLook};if(SET.asrc==='light'&&APP)window.chuUI.luxBasic(g,H0);if(SET.asrc==='sun')window.chuUI.sunBasic(g,H0);}"""),
    (r"""return n<a||n>=b;""", r"""var D=window.chuSunDelay?window.chuSunDelay():0;return n<a+D||n>=b+D;"""),
    (r"""Paste a link for this button in Settings, then Media.""", r"""Tap an app on the taskbar to open it here."""),
    (r"""[['Basic',false],['Advanced',true]].forEach(function(t){var b=mk('button','tab',t[0]);b.type='button';b.setAttribute('aria-selected',adv===t[1]);b.addEventListener('click',function(){adv=t[1];buildSettings();});seg.appendChild(b);});""",
     r"""(function(){var b=mk('button','tab','Advanced: '+(adv?'On':'Off'));b.type='button';b.setAttribute('aria-selected',adv);b.addEventListener('click',function(){adv=!adv;buildSettings(true);});seg.appendChild(b);})();"""),
    (r"""g.appendChild(slider('Night brightness',20,100,'%',function(){return SET.bnight;},function(v){SET.bnight=v;},60));""",
     r"""g.appendChild(slider('Night brightness',1,100,'%',function(){return SET.bnight;},function(v){SET.bnight=v;},60));"""),
    (r"""Brightness darkens the picture. Real backlight control and the light sensor need the Android app.""",
     r"""Below 20% the screen also uses Extra dim (built into Android) to go darker than the normal minimum. Shizuku must be running."""),
    (r"""Android.setBrightness(night?SET.bnight:SET.bday);""",
     r"""var bp=night?SET.bnight:SET.bday;Android.setBrightness(bp<20?5:bp);if(window.chuDim){window.chuDim(bp);}"""),
    (r"""lw:32,th:28,""", r"""lw:32,th:20,"""),
    (r"""function apply(){""", r"""function apply(){applyOrig();if(window.chuLayout){window.chuLayout();}}function applyOrig(){"""),
    (r"""var t=mk('button','tab');t.type='button';t.setAttribute('role','tab');""", r"""var t=mk('button','tab');t.type='button';t.setAttribute('role','tab');t.setAttribute('data-k',b.k);t.setAttribute('data-v',b.v||'');"""),
    (r"""mact=i;showMedia();});""", r"""mact=i;showMedia();if(b.k==='app'&&window.chuTabApp){window.chuTabApp(b.v);}});"""),
    (r"""net:'Connection'};""", r"""net:'Connection',triptime:'Trip time',avgspeed:'Average speed',maxspeed:'Top speed'};"""),
    (r"""else if(id==='net'){""", r"""else if(id==='triptime'){c.appendChild(dv('v',window.chuTripVal?window.chuTripVal('time'):'--'));c.appendChild(dv('l2','trip time'));}else if(id==='avgspeed'){c.appendChild(dv('v',window.chuTripVal?window.chuTripVal('avg'):'--'));c.appendChild(dv('l2','avg km/h'));}else if(id==='maxspeed'){c.appendChild(dv('v',window.chuTripVal?window.chuTripVal('max'):'--'));c.appendChild(dv('l2','top km/h'));}else if(id==='net'){"""),
    (r"""if(SET.lockon&&S.speed!=null""", r"""if(SET.lockon&&SET.lockspd>0&&S.speed!=null"""),
    (r"""lay.forEach(function(id,n){g.appendChild(slider('Border, section '+(n+1),0,10,'px',function(){return SET.bw[n];},function(v){SET.bw[n]=v;},1));});""", r""""""),
    (r"""function saveS(){try{localStorage.setItem('dash.set2',JSON.stringify(SET));}catch(e){}}""", r"""function saveS(){try{localStorage.setItem('dash.set2',JSON.stringify(SET));}catch(e){}}window.chuCtx={get:function(){return SET;},save:saveS,strip:function(){renderStrip();},media:function(){buildMedia();},icons:ICN,speed:function(){return S.speed;},place:function(){return pos;},trip:function(){return S.trip;},lay:function(){return lay;},setLay:function(a){lay=a;saveL();apply();}};"""),
    (r"""function(v){SET.th=v;},28));""", r"""function(v){SET.th=v;},20));"""),
]
for _o, _n in EXTRA_PATCHES:
    html = patch_html(html, _o, _n)


def cut_html(src, a, b, new):
    i = src.find(a)
    j = src.find(b, i + 1) if i >= 0 else -1
    if i < 0 or j < 0:
        print("WARNING: could not restructure settings at:", a[:50])
        return src
    return src[:i] + new + src[j:]


html = cut_html(html, "g=grp(body,'LAYOUT',['layout']);secSelects(g);", "g=grp(body,'RESET');g.appendChild(btn('Reset all settings to default',resetAll));\n    }else{", BASIC_NEW)
html = cut_html(html, "g=grp(body,'AUDIO');", "g=grp(body,'BACKUP & UPDATES');", "")


def restructure_settings(src):
    i0 = src.find("if(!adv){")
    j0 = src.find("body.scrollTop=top;", i0) if i0 >= 0 else -1
    if i0 < 0 or j0 < 0:
        print("WARNING: could not find the settings screen to restructure")
        return src

    def part(a, b, end=None):
        i = src.find(a, i0)
        j = src.find(b, i + 1) if end is None else end
        if i < 0 or j < 0 or j < i:
            return None
        return src[i:j]

    lay = "g=grp(body,'LAYOUT',['layout']);secSelects(g);"
    d = part("g=grp(body,'DISPLAY',", lay)
    sizes = part("g=grp(body,'SIZES & BORDERS',", "g=grp(body,'COLOURS & ICONS',")
    colours = part("g=grp(body,'COLOURS & ICONS',", "g=grp(body,'FONTS',")
    fonts = part("g=grp(body,'FONTS',", "g=grp(body,'BACKUP & UPDATES');")
    last_reset = src.rfind("g=grp(body,'RESET');", i0, j0)
    backup = part("g=grp(body,'BACKUP & UPDATES');", "", end=last_reset)
    if None in (d, sizes, colours, fonts, backup):
        print("WARNING: could not split the settings groups, leaving them as they are")
        return src
    new = (NEW_REGION.replace("{D}", d).replace("{SIZES}", sizes).replace("{COLOURS}", colours)
           .replace("{FONTS}", fonts).replace("{BACKUP}", backup))
    return src[:i0] + new.rstrip() + "\n    " + src[j0:]


html = restructure_settings(html)
html = patch_html(html, "g=grp(body,'BACKUP & UPDATES');", SETTINGS_PATCH + "g=grp(body,'BACKUP & UPDATES');")
html = patch_html(html, "</body>", '<script src="extras.js"></script>\n</body>')
with open(os.path.join(assets, "index.html"), "w", encoding="utf-8") as f:
    f.write(html)
with open(os.path.join(assets, "extras.js"), "w", encoding="utf-8") as f:
    f.write(EXTRAS_JS)
with open(os.path.join("android", "app", "debug.keystore"), "wb") as f:
    f.write(base64.b64decode(KEYSTORE_B64))
print("Android project written to ./android")
