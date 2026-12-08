// SPDX-License-Identifier: Apache-2.0
package org.lsiwo.reos.shell;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.widget.GridLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class HomeActivity extends Activity {
    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
    private GradientDrawable panel(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(24));
        d.setStroke(dp(1), 0x44FFFFFF);
        return d;
    }
    private TextView text(String value, int size) {
        TextView t = new TextView(this);
        t.setText(value);
        t.setTextColor(Color.WHITE);
        t.setTextSize(size);
        return t;
    }
    private void startSafely(Intent i) {
        try { startActivity(i); }
        catch (android.content.ActivityNotFoundException | SecurityException e) {
            Toast.makeText(this, "Application unavailable", Toast.LENGTH_SHORT).show();
        }
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(0xFF121829);
        getWindow().setNavigationBarColor(0xFF121829);
    }
    @Override protected void onResume() {
        super.onResume();
        render();
    }
    private void render() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackground(new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{0xFF121829, 0xFF263856, 0xFF1D293A}));
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20),dp(24),dp(20),dp(24));
        scroll.addView(root);
        TextView title = text("Re:OS", 34);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        root.addView(title);
        TextView sub = text("Re:Shell  •  Preview", 14);
        sub.setPadding(0,0,0,dp(22));
        root.addView(sub);
        TextView settings = text("System settings", 18);
        settings.setBackground(panel(0x33FFFFFF));
        settings.setPadding(dp(18),dp(16),dp(18),dp(16));
        settings.setOnClickListener(v -> startSafely(new Intent(Settings.ACTION_SETTINGS)));
        root.addView(settings, new LinearLayout.LayoutParams(-1,-2));
        Intent assistIntent = new Intent(Intent.ACTION_MAIN)
                .setComponent(new ComponentName("org.lsiwo.reos.assist",
                        "org.lsiwo.reos.assist.AssistActivity"));
        boolean assistAvailable = assistIntent.resolveActivity(getPackageManager()) != null;
        TextView assist = text(assistAvailable ? "Re:Assist  •  Local AI preview"
                : "Re:Assist  •  Not installed", 18);
        assist.setBackground(panel(0x33FFFFFF));
        assist.setPadding(dp(18),dp(16),dp(18),dp(16));
        assist.setEnabled(assistAvailable);
        if (assistAvailable) assist.setOnClickListener(v -> startSafely(assistIntent));
        LinearLayout.LayoutParams assistLayout = new LinearLayout.LayoutParams(-1,-2);
        assistLayout.topMargin = dp(12);
        root.addView(assist, assistLayout);
        TextView heading = text("Applications", 20);
        heading.setPadding(0,dp(24),0,dp(12));
        root.addView(heading);
        GridLayout grid = new GridLayout(this);
        int columns = Math.max(2, Math.min(5, getResources().getConfiguration().screenWidthDp / 112));
        grid.setColumnCount(columns);
        grid.setUseDefaultMargins(true);
        root.addView(grid, new LinearLayout.LayoutParams(-1,-2));
        Intent query = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> apps = new ArrayList<>(getPackageManager().queryIntentActivities(query,0));
        apps.sort(Comparator.comparing(a -> a.loadLabel(getPackageManager()).toString(),
                String.CASE_INSENSITIVE_ORDER));
        Set<ComponentName> seen = new HashSet<>();
        for (ResolveInfo app : apps) {
            if (app.activityInfo == null || app.activityInfo.packageName.equals(getPackageName())) continue;
            ComponentName name = new ComponentName(app.activityInfo.packageName, app.activityInfo.name);
            if (!seen.add(name)) continue;
            TextView tile = text(app.loadLabel(getPackageManager()).toString(), 13);
            tile.setMaxLines(2);
            tile.setEllipsize(android.text.TextUtils.TruncateAt.END);
            tile.setGravity(Gravity.CENTER);
            tile.setPadding(dp(6),dp(10),dp(6),dp(10));
            tile.setBackground(panel(0x26FFFFFF));
            android.graphics.drawable.Drawable icon = app.loadIcon(getPackageManager());
            if (icon != null) {
                icon.setBounds(0,0,dp(44),dp(44));
                tile.setCompoundDrawables(null,icon,null,null);
                tile.setCompoundDrawablePadding(dp(8));
            }
            tile.setOnClickListener(v -> startSafely(new Intent(Intent.ACTION_MAIN)
                    .addCategory(Intent.CATEGORY_LAUNCHER).setComponent(name)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));
            GridLayout.LayoutParams lp = new GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED),
                    GridLayout.spec(GridLayout.UNDEFINED,1f));
            lp.width = 0;
            lp.height = dp(104);
            lp.setMargins(dp(4),dp(4),dp(4),dp(4));
            grid.addView(tile,lp);
        }
        if (seen.isEmpty()) root.addView(text("No launchable applications available.",14));
        setContentView(scroll);
    }
}
