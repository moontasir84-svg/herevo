package com.herevo.app;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.core.content.FileProvider;

import java.io.File;
import java.util.ArrayList;
import java.util.Locale;

/**
 * HerEvo for Android: its own app, not a browser tab. The HerEvo pages run inside this app's WebView; the app adds
 * what a web page cannot do alone: the phone's microphone permission, the camera for papers, the dialler for
 * emergency numbers, and the phone's own text-to-speech voice (offline, also for Bangla where the phone has it).
 */
public class MainActivity extends Activity {
    private static final String HOME = "https://herevo.onrender.com/#home";
    private static final String HOST = "herevo.onrender.com";
    private static final int REQ_MIC = 1, REQ_FILE = 2;

    private WebView web;
    private PermissionRequest pendingMic;
    private ValueCallback<Uri[]> pendingFiles;
    private Uri photoUri;
    private TextToSpeech tts;
    private boolean ttsReady;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        web = new WebView(this);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setUserAgentString(s.getUserAgentString() + " HerEvoApp/1");

        tts = new TextToSpeech(this, status -> ttsReady = status == TextToSpeech.SUCCESS);
        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String id) {}
            @Override public void onDone(String id) { done(); }
            @Override public void onError(String id) { done(); }
            private void done() { runOnUiThread(() -> web.evaluateJavascript("window.__herevoSpeechDone && window.__herevoSpeechDone()", null)); }
        });
        web.addJavascriptInterface(new Native(), "HerEvoNative");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if ("https".equals(u.getScheme()) && HOST.equals(u.getHost())) return false;  // HerEvo stays in the app
                open(u);  // phone numbers, email, other websites: the phone's own apps
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest req) {
                for (String r : req.getResources()) {
                    if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) {
                        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                            req.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                        } else {
                            pendingMic = req;
                            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
                        }
                        return;
                    }
                }
                req.deny();
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (pendingFiles != null) pendingFiles.onReceiveValue(null);
                pendingFiles = cb;
                Intent pick = params.createIntent();
                ArrayList<Intent> extra = new ArrayList<>();
                String[] types = params.getAcceptTypes();
                boolean image = types.length == 0 || types[0].isEmpty() || types[0].startsWith("image");
                if (image) {
                    try {  // the camera, for a photo of a paper
                        File f = File.createTempFile("paper", ".jpg", getCacheDir());
                        photoUri = FileProvider.getUriForFile(MainActivity.this, getPackageName() + ".files", f);
                        Intent cam = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, photoUri)
                                .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        extra.add(cam);
                    } catch (Exception e) { photoUri = null; }
                }
                Intent chooser = Intent.createChooser(pick, null);
                chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, extra.toArray(new Intent[0]));
                try {
                    startActivityForResult(params.isCaptureEnabled() && !extra.isEmpty() ? extra.get(0) : chooser, REQ_FILE);
                } catch (ActivityNotFoundException e) {
                    pendingFiles = null;
                    return false;
                }
                return true;
            }
        });
        web.setDownloadListener((url, ua, cd, mime, len) -> open(Uri.parse(url)));

        if (saved != null) web.restoreState(saved);
        else {
            Uri link = getIntent() != null ? getIntent().getData() : null;
            web.loadUrl(link != null && HOST.equals(link.getHost()) ? link.toString() : HOME);
        }
    }

    /** A shortcut or a link tapped while HerEvo is already open: go straight to that page. */
    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        Uri link = intent != null ? intent.getData() : null;
        if (link != null && HOST.equals(link.getHost()) && web != null) web.loadUrl(link.toString());
    }

    private void open(Uri u) {
        Intent i = "tel".equals(u.getScheme()) ? new Intent(Intent.ACTION_DIAL, u) : new Intent(Intent.ACTION_VIEW, u);
        try { startActivity(i); } catch (ActivityNotFoundException ignored) {}
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code == REQ_MIC && pendingMic != null) {
            if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) pendingMic.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            else pendingMic.deny();
            pendingMic = null;
        }
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code != REQ_FILE || pendingFiles == null) return;
        Uri[] out = null;
        if (result == RESULT_OK) {
            if (data != null && data.getData() != null) out = new Uri[]{data.getData()};
            else if (data != null && data.getClipData() != null) {
                out = new Uri[data.getClipData().getItemCount()];
                for (int i = 0; i < out.length; i++) out[i] = data.getClipData().getItemAt(i).getUri();
            } else if (photoUri != null) out = new Uri[]{photoUri};
        }
        pendingFiles.onReceiveValue(out);
        pendingFiles = null;
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onDestroy() {
        if (tts != null) tts.shutdown();
        web.destroy();
        super.onDestroy();
    }

    private static Locale locale(String lang) {
        switch (lang == null ? "" : lang.toLowerCase(Locale.ROOT).substring(0, Math.min(2, lang.length()))) {
            case "bn": return new Locale("bn", "BD");
            case "sw": return new Locale("sw", "KE");
            case "es": return new Locale("es", "MX");
            default: return Locale.US;
        }
    }

    /** What the HerEvo page can ask the phone for (window.HerEvoNative). */
    class Native {
        @JavascriptInterface public boolean isApp() { return true; }

        @JavascriptInterface public boolean hasVoice(String lang) {
            return ttsReady && tts.isLanguageAvailable(locale(lang)) >= TextToSpeech.LANG_AVAILABLE;
        }

        @JavascriptInterface public boolean speak(String text, String lang) {
            if (!ttsReady) return false;
            tts.setLanguage(locale(lang));
            tts.setSpeechRate(0.95f);
            tts.setPitch(1.0f);
            return tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "herevo") == TextToSpeech.SUCCESS;
        }

        /** The same, with a pitch: lower for a man in a practice talk (0.7), 1.0 for HerEvo herself. */
        @JavascriptInterface public boolean speakAs(String text, String lang, float pitch) {
            if (!ttsReady) return false;
            tts.setLanguage(locale(lang));
            tts.setSpeechRate(0.95f);
            tts.setPitch(Math.max(0.5f, Math.min(1.5f, pitch)));
            boolean ok = tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "herevo") == TextToSpeech.SUCCESS;
            return ok;
        }

        @JavascriptInterface public void stop() { if (tts != null) tts.stop(); }
    }
}
