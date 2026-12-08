// SPDX-License-Identifier: Apache-2.0
package org.lsiwo.reos.assist;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.PowerManager;
import android.os.Build;
import android.os.PerformanceHintManager;
import android.widget.CheckBox;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class AssistActivity extends Activity {
    private static final String FIXTURE_SHA="047bf46455a544931cff6fef14d7910154c56afbc23ab1c5e56a72e69912c04b";
    private static final long MAX_BYTES=16L*1024*1024;
    private static final int PICK=11;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private Button select,generate;
    private CheckBox efficiency;
    // All session state is confined to the single inference worker.
    private PerformanceHintManager.Session hintSession;
    private boolean hintEnabled;
    private boolean hintAttempted;
    private boolean hintReported;
    private TextView status,result;
    private EditText prompt;
    private File model;
    private boolean busy;
    private volatile boolean destroyed;
    private volatile boolean foreground;
    private volatile boolean stopRequested;
    private PowerManager power;
    private static native byte[] nativeGenerate(byte[] path, byte[] prompt, int threads, int tokens, AssistActivity activity) throws IOException;
    private int thermalStatus() {
        if(power==null) return -1;
        try { return power.getCurrentThermalStatus(); } catch(RuntimeException e) { return -1; }
    }
    public boolean shouldStopInference() {
        return destroyed || !foreground || stopRequested || WorkloadBudget.forStatus(thermalStatus()).blocked;
    }
    public void reportDecodeDuration(long ns) {
        if(!hintEnabled || shouldStopInference() || ns<=0 || ns>10_000_000_000L) return;
        try {
            if(!hintAttempted) {
                hintAttempted=true;
                PerformanceHintManager manager=getSystemService(PerformanceHintManager.class);
                if(manager==null) return;
                // Relaxed target based on an actual token decode, not prefill.
                long target=Math.max(100_000_000L,ns);
                hintSession=manager.createHintSession(new int[]{android.os.Process.myTid()},target);
                if(hintSession!=null) hintSession.setPreferPowerEfficiency(true);
                return;
            }
            if(hintSession!=null) {
                hintSession.reportActualWorkDuration(ns);
                hintReported=true;
            }
        } catch(RuntimeException | LinkageError e) { closeHint(); hintEnabled=false; }
    }
    private void closeHint() {
        PerformanceHintManager.Session session=hintSession;
        hintSession=null;
        if(session!=null) try { session.close(); } catch(RuntimeException | LinkageError ignored) {}
    }
    @Override protected void onResume() { super.onResume(); foreground=true; }
    @Override protected void onPause() { foreground=false; stopRequested=true; super.onPause(); }
    private int dp(int n) { return Math.round(n*getResources().getDisplayMetrics().density); }
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        power=getSystemService(PowerManager.class);
        model=new File(getFilesDir(),"fixture.gguf");
        ScrollView scroll=new ScrollView(this);
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20),dp(24),dp(20),dp(20));
        scroll.addView(root);
        TextView title=new TextView(this);
        title.setText("Re:Assist • Preview");
        title.setTextSize(30);
        root.addView(title);
        TextView description=new TextView(this);
        description.setText("Offline CPU text continuation. Only the checksum-pinned research fixture is accepted. No chat model or system actions.");
        root.addView(description);
        select=new Button(this);
        select.setText("Import verified test GGUF");
        root.addView(select);
        select.setOnClickListener(v -> {
            Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("application/octet-stream");
            try { startActivityForResult(i,PICK); }
            catch(android.content.ActivityNotFoundException e) { status.setText("File picker unavailable."); }
        });
        prompt=new EditText(this);
        prompt.setHint("Enter a short text prefix");
        prompt.setSingleLine(true);
        root.addView(prompt);
        efficiency=new CheckBox(this);
        efficiency.setText("Experimental Android power-efficiency hint (single thread)");
        efficiency.setEnabled(Build.VERSION.SDK_INT>=35);
        efficiency.setChecked(false);
        root.addView(efficiency);
        generate=new Button(this);
        generate.setText("Continue text locally");
        root.addView(generate);
        status=new TextView(this);
        root.addView(status);
        result=new TextView(this);
        result.setTextIsSelectable(true);
        root.addView(result);
        generate.setOnClickListener(v -> runInference());
        setContentView(scroll);
        update(false,model.isFile()?"Fixture present; hash checked before inference.":"Import the approved research fixture.");
    }
    private void update(boolean working,String message) {
        busy=working;
        status.setText(message);
        select.setEnabled(!working);
        efficiency.setEnabled(!working && Build.VERSION.SDK_INT>=35);
        generate.setEnabled(!working && model.isFile());
    }
    private void complete(String message,String text) {
        runOnUiThread(() -> {
            if (destroyed) return;
            update(false,message);
            if(text!=null) result.setText(text);
        });
    }
    private static String hex(byte[] bytes) {
        StringBuilder s=new StringBuilder();
        for(byte b:bytes) s.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
        return s.toString();
    }
    private static void verify(File file) throws Exception {
        if(!file.isFile() || file.length()<16 || file.length()>MAX_BYTES)
            throw new IOException("invalid file");
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)) {
            byte[] buf=new byte[32768];
            long total=0;
            for(int n;(n=in.read(buf))!=-1;) {
                total+=n;
                if(total>MAX_BYTES) throw new IOException("file too large");
                digest.update(buf,0,n);
            }
        }
        if(!FIXTURE_SHA.equals(hex(digest.digest()))) throw new IOException("fixture mismatch");
    }
    @Override protected void onActivityResult(int request,int response,Intent data) {
        super.onActivityResult(request,response,data);
        if(request!=PICK || response!=RESULT_OK || data==null || data.getData()==null || busy) return;
        final Uri uri=data.getData();
        update(true,"Checking model...");
        worker.execute(() -> {
            File tmp=null;
            try {
                tmp=File.createTempFile("import-",".gguf",getFilesDir());
                try(InputStream in=getContentResolver().openInputStream(uri);
                    OutputStream out=new FileOutputStream(tmp)) {
                    if(in==null) throw new IOException("no input");
                    byte[] buf=new byte[32768];
                    long total=0;
                    for(int n;(n=in.read(buf))!=-1;) {
                        total+=n;
                        if(total>MAX_BYTES) throw new IOException("file too large");
                        out.write(buf,0,n);
                    }
                }
                verify(tmp);
                if(!tmp.renameTo(model)) throw new IOException("could not save fixture");
                complete("Verified fixture imported.",null);
            } catch(Exception e) { complete("Import rejected: not the approved fixture or file unavailable.",null); }
            finally { if(tmp!=null) tmp.delete(); }
        });
    }
    private void runInference() {
        if(busy) return;
        final WorkloadBudget budget=WorkloadBudget.forStatus(thermalStatus());
        if(budget.blocked || !foreground) { status.setText("Inference deferred: thermal state unavailable or too high."); return; }
        stopRequested=false;
        byte[] input=prompt.getText().toString().getBytes(StandardCharsets.UTF_8);
        if(input.length==0 || input.length>4096) {
            status.setText("Enter 1–4096 UTF-8 bytes.");
            return;
        }
        final boolean useHint=Build.VERSION.SDK_INT>=35 && efficiency.isChecked();
        final int threads=useHint?1:budget.threads;
        update(true,"Local inference running ("+threads+" thread(s), up to "+budget.tokens+" tokens)...");
        result.setText("");
        worker.execute(() -> {
            hintEnabled=useHint;
            hintAttempted=false;
            hintReported=false;
            try {
                verify(model);
                System.loadLibrary("reassist_jni");
                if(shouldStopInference()) throw new IOException("thermal or lifecycle stop");
                byte[] output=nativeGenerate(model.getAbsolutePath().getBytes(StandardCharsets.UTF_8),input,threads,budget.tokens,this);
                if(output==null) throw new IOException("no output");
                complete("Local continuation complete."+(useHint?(hintReported?" ADPF duration reported.":" ADPF unavailable or no report."):""),new String(output,StandardCharsets.UTF_8));
            } catch(Exception | LinkageError e) { complete(shouldStopInference()?"Inference stopped to limit heat or background work.":"Inference failed. Verify the fixture and device compatibility.",null); }
            finally { closeHint(); hintEnabled=false; }
        });
    }
    @Override protected void onDestroy() {
        destroyed=true;
        worker.shutdownNow();
        super.onDestroy();
    }
}
