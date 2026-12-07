#!/system/bin/sh
# Read-only capability inventory. Run on ingres; never writes sysfs/tracefs.
set -eu
if [ "$(getprop ro.product.device)" != ingres ] && [ "$(getprop ro.product.vendor.device)" != ingres ]; then
  echo "Unsupported device" >&2
  exit 1
fi
echo "=== GPU governor and limits ==="
for n in governor available_governors available_frequencies cur_freq min_freq max_freq; do
  p="/sys/class/kgsl/kgsl-3d0/devfreq/$n"
  if [ -r "$p" ]; then printf '%s: ' "$p"; cat "$p"; fi
done
echo "=== devfreq nodes ==="
for d in /sys/class/devfreq/*; do
  [ -d "$d" ] || continue
  printf '%s\n' "$d"
  for n in name governor available_governors cur_freq min_freq max_freq; do
    if [ -r "$d/$n" ]; then printf '%s: ' "$n"; cat "$d/$n"; fi
  done
done
echo "=== relevant trace events (if readable) ==="
for f in /sys/kernel/tracing/available_events /sys/kernel/debug/tracing/available_events; do
  if [ -r "$f" ]; then
    grep -Ei '(^sched:|cpu_frequency|cpu_idle|walt|kgsl|adreno|memlat|bw_hwmon|thermal|devfreq|interconnect|rpmh)' "$f" || :
    break
  fi
done
echo "=== experimental GPU parameter paths ==="
for p in /sys/module/*/parameters/burst_max_steps; do
  if [ -r "$p" ]; then printf '%s: ' "$p"; cat "$p"; fi
done
