#!/system/bin/sh
# Read-only device baseline. Does not tune or flash anything.
set -eu
readnode() {
  if [ -r "$1" ]; then
    printf '%s: ' "$1"
    cat "$1" 2>/dev/null || printf 'unavailable\n'
  else
    printf '%s: unavailable\n' "$1"
  fi
}
device="$(getprop ro.product.device)"
vendor="$(getprop ro.product.vendor.device)"
if [ "$device" != ingres ] && [ "$vendor" != ingres ]; then
  echo "Unsupported device: $device / $vendor" >&2
  exit 1
fi
printf 'device=%s vendor=%s\n' "$device" "$vendor"
for p in ro.board.platform ro.soc.model ro.product.cpu.abi ro.build.version.release ro.build.version.sdk ro.build.version.security_patch ro.build.fingerprint ro.vendor.build.fingerprint ro.vendor.build.version.release ro.boot.verifiedbootstate ro.boot.vbmeta.device_state ro.boot.flash.locked ro.boot.slot_suffix; do
  printf '%s=%s\n' "$p" "$(getprop "$p")"
done
uname -r
readnode /proc/version
readnode /proc/modules
readnode /proc/meminfo
for d in /sys/devices/system/cpu/cpufreq/policy*; do
  [ -d "$d" ] || continue
  for n in related_cpus scaling_driver scaling_governor scaling_available_governors scaling_available_frequencies cpuinfo_min_freq cpuinfo_max_freq scaling_min_freq scaling_max_freq scaling_cur_freq schedutil/rate_limit_us stats/time_in_state; do
    readnode "$d/$n"
  done
done
for d in /sys/class/thermal/thermal_zone*; do
  [ -d "$d" ] || continue
  readnode "$d/type"
  readnode "$d/temp"
done
for d in /sys/class/thermal/cooling_device*; do
  [ -d "$d" ] || continue
  for n in type cur_state max_state; do readnode "$d/$n"; done
done
for n in gpuclk gpubusy max_gpuclk devfreq/governor devfreq/available_frequencies devfreq/cur_freq devfreq/min_freq devfreq/max_freq; do
  readnode "/sys/class/kgsl/kgsl-3d0/$n"
done
for n in temp current_now voltage_now status; do readnode "/sys/class/power_supply/battery/$n"; done
readnode /proc/pressure/cpu
readnode /proc/pressure/memory
readnode /proc/pressure/io
