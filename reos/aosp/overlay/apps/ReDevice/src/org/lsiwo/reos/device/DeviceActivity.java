// SPDX-License-Identifier: Apache-2.0
package org.lsiwo.reos.device;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.hardware.input.InputManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.Display;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.ArrayDeque;

public final class DeviceActivity extends Activity implements InputManager.InputDeviceListener {
    private static final String TRIGGER_DEVICE = "xm_gamekey";
    private final ArrayDeque<String> events = new ArrayDeque<>();
    private TextView report, eventView;
    private InputManager inputs;
    private boolean registered;
    private int dp(int n) { return Math.round(n*getResources().getDisplayMetrics().density); }
    private TextView label(String t,int size) {
        TextView v=new TextView(this);
        v.setText(t);
        v.setTextSize(size);
        v.setPadding(0,dp(8),0,dp(8));
        return v;
    }
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        inputs=getSystemService(InputManager.class);
        ScrollView scroll=new ScrollView(this);
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20),dp(24),dp(20),dp(24));
        scroll.addView(root);
        root.addView(label("Re:Device",30));
        root.addView(label("Read-only hardware diagnostics. Feature declarations are not functional test results. Trigger events are observed only in this foreground screen.",14));
        report=label("",15);
        root.addView(report);
        Button refresh=new Button(this);
        refresh.setText("Refresh device report");
        refresh.setOnClickListener(v -> refresh());
        root.addView(refresh);
        root.addView(label("Physical trigger test",22));
        root.addView(label("Open, close and press both triggers. Only input from xm_gamekey is accepted; no touch injection.",14));
        eventView=label("No matching events yet.",15);
        eventView.setTextIsSelectable(true);
        root.addView(eventView);
        Button clear=new Button(this);
        clear.setText("Clear session");
        clear.setOnClickListener(v -> { events.clear(); eventView.setText("No matching events yet."); });
        root.addView(clear);
        setContentView(scroll);
    }
    @Override protected void onResume() {
        super.onResume();
        if(inputs!=null&&!registered) {
            inputs.registerInputDeviceListener(this,null);
            registered=true;
        }
        refresh();
    }
    @Override protected void onPause() {
        if(registered) {
            inputs.unregisterInputDeviceListener(this);
            registered=false;
        }
        super.onPause();
    }
    @Override public void onInputDeviceAdded(int id) { refresh(); }
    @Override public void onInputDeviceChanged(int id) { refresh(); }
    @Override public void onInputDeviceRemoved(int id) { refresh(); }
    private void refresh() {
        if(report==null) return;
        StringBuilder s=new StringBuilder();
        s.append("Device: ").append(Build.DEVICE).append("\nAndroid: ").append(Build.VERSION.RELEASE)
         .append("\nKernel: ").append(System.getProperty("os.version","unavailable"))
         .append("\nSecurity patch: ").append(Build.VERSION.SECURITY_PATCH);
        Display display=getDisplay();
        if(display!=null) {
            s.append("\nActive refresh: ").append(display.getRefreshRate()).append(" Hz");
            s.append("\nReported display modes:");
            for(Display.Mode mode:display.getSupportedModes())
                s.append("\n  ").append(mode.getPhysicalWidth()).append("x").append(mode.getPhysicalHeight())
                 .append(" @ ").append(mode.getRefreshRate()).append(" Hz");
        }
        PowerManager power=getSystemService(PowerManager.class);
        if(power!=null) s.append("\nAndroid thermal status: ").append(power.getCurrentThermalStatus());
        Intent battery=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if(battery!=null) {
            int temp=battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE,Integer.MIN_VALUE);
            if(temp!=Integer.MIN_VALUE) s.append("\nBattery temperature: ").append(temp/10f).append(" °C");
        }
        s.append("\n\nDeclared hardware features:");
        PackageManager pm=getPackageManager();
        String[] flags={PackageManager.FEATURE_CAMERA_ANY,PackageManager.FEATURE_WIFI,PackageManager.FEATURE_BLUETOOTH,
            PackageManager.FEATURE_NFC,PackageManager.FEATURE_LOCATION_GPS,PackageManager.FEATURE_TELEPHONY,
            PackageManager.FEATURE_FINGERPRINT,PackageManager.FEATURE_VULKAN_HARDWARE_LEVEL,PackageManager.FEATURE_CONSUMER_IR};
        for(String flag:flags) s.append("\n").append(flag).append(": ").append(pm.hasSystemFeature(flag)?"declared":"not declared");
        boolean found=false;
        if(inputs!=null) for(int id:inputs.getInputDeviceIds()) {
            InputDevice device=inputs.getInputDevice(id);
            if(device!=null&&TRIGGER_DEVICE.equals(device.getName())) found=true;
        }
        s.append("\n\nxm_gamekey: ").append(found?"visible to Android":"not visible to this app");
        report.setText(s.toString());
    }
    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        InputDevice device=e.getDevice();
        if(device==null || !TRIGGER_DEVICE.equals(device.getName()) || eventView==null) return super.dispatchKeyEvent(e);
        int key=e.getKeyCode(), action=e.getAction();
        if(key<KeyEvent.KEYCODE_F1 || key>KeyEvent.KEYCODE_F6) return super.dispatchKeyEvent(e);
        if(action!=KeyEvent.ACTION_DOWN && action!=KeyEvent.ACTION_UP) return super.dispatchKeyEvent(e);
        if(e.getRepeatCount()!=0) return true;
        String message;
        if(key==KeyEvent.KEYCODE_F1||key==KeyEvent.KEYCODE_F2) {
            message=(key==KeyEvent.KEYCODE_F1?"Left":"Right")+(action==KeyEvent.ACTION_DOWN?" pressed":" released");
        } else {
            if(action==KeyEvent.ACTION_UP) return true;
            String[] labels={"Left opened","Left closed","Right opened","Right closed"};
            message=labels[key-KeyEvent.KEYCODE_F3];
        }
        if(events.size()==32) events.removeFirst();
        events.addLast(message);
        eventView.setText(android.text.TextUtils.join("\n",events));
        return true;
    }
}
