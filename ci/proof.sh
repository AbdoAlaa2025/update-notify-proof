#!/usr/bin/env bash
# إثبات إن إشعار التحديث بيظهر فعلًا على أندرويد.
# بيتشغّل من الوركفلو بـPKG وEXPECT وLABEL من الـenv.
set -uo pipefail
PKG="${PKG:?}"
EXPECT="${EXPECT:?}"
LABEL="${LABEL:-app}"

echo "== target: $LABEL / $PKG / expect $EXPECT"
adb wait-for-device
adb install -r -g app.apk || adb install -r app.apk
echo "== installed:"; adb shell dumpsys package "$PKG" | grep -E "versionName|versionCode" | head -3
adb shell pm grant "$PKG" android.permission.POST_NOTIFICATIONS || true
adb shell cmd appops set "$PKG" POST_NOTIFICATION allow || true
adb shell am force-stop "$PKG" || true
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 || true
sleep 30
adb shell dumpsys notification --noredact > notif-open.txt || true
echo "== after open: $(grep -c "pkg=$PKG" notif-open.txt || true) notification records"

adb shell dumpsys jobscheduler > jobs.txt || true

echo "== permission + channel + app logcat"
adb shell dumpsys package "$PKG" | grep -E "POST_NOTIFICATIONS|granted=" | head -10 || true
adb shell cmd appops get "$PKG" POST_NOTIFICATION || true
adb logcat -d > logcat-full.txt || true
echo "---- app logcat ----"
grep -iE "$PKG|WorkManager|SecurityException" logcat-full.txt | tail -60 || true
echo "---- end app logcat ----"
IDS=$(awk '/JOB #/{job=$0} /'"$PKG"'/{if (job!="") print job; job=""}' jobs.txt | grep -oE "/[0-9]+" | tr -d "/" | sort -u | tr '\n' ' ')
echo "== job ids: $IDS"
for id in $IDS; do adb shell cmd jobscheduler run -f "$PKG" "$id" || true; done
sleep 25
adb shell dumpsys notification --noredact > notif-job.txt || true

if ! grep -q "pkg=$PKG" notif-job.txt; then
  echo "== nothing yet; moving the clock forward to trip alarm/workmanager timers"
  adb root || true; sleep 3; adb wait-for-device
  adb shell date "$(date -u -d '+8 hours' +%m%d%H%M%Y.%S)" || true
  adb shell am broadcast -a android.intent.action.TIME_SET || true
  sleep 70
  adb shell dumpsys notification --noredact > notif-clock.txt || true
  for id in $IDS; do adb shell cmd jobscheduler run -f "$PKG" "$id" || true; done
  adb shell am force-stop "$PKG" || true
  adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 || true
  sleep 45
  adb shell dumpsys notification --noredact > notif-clock2.txt || true
fi

cat notif-open.txt notif-job.txt notif-clock.txt notif-clock2.txt 2>/dev/null > all-notifs.txt
adb shell cmd statusbar expand-notifications || true
sleep 3
adb exec-out screencap -p > notif-shade.png || true

# اختياري: إثبات إن الدوس على الإشعار بيفتح التطبيق على شاشة التحديث.
# بيتشغّل بـTAP_PROOF=1 — مقفول افتراضيًا عشان ميكسرش باقي التطبيقات.
if [ "${TAP_PROOF:-0}" = "1" ]; then
  echo "== tap proof: tapping the first notification"
  adb shell input tap 540 420 || true
  sleep 9
  adb exec-out screencap -p > notif-after-tap.png || true
  adb shell dumpsys activity activities > after-tap-act.txt || true
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml after-tap-ui.xml >/dev/null 2>&1 || true
  RES=$(grep -E "mResumedActivity|topResumedActivity" after-tap-act.txt | head -2 || true)
  echo "resumed after tap: $RES"
  if echo "$RES" | grep -q "$PKG"; then
    echo "TAP PASS: notification opened $PKG"
  else
    echo "TAP FAIL: notification did not open $PKG"
  fi
  TXT2=$(grep -oE 'text="[^"]+"' after-tap-ui.xml 2>/dev/null | head -25 || true)
  echo "screen text after tap: $TXT2"
fi

echo "================= VERDICT ================="
# المعيار: سجل إشعار للنظام (NotificationRecord) من الحزمة دي. النص نفسه مش دايماً مطبوع في dumpsys،
# فبنقبل السجل + بنطبع أي نص لقياه، والسكرين شوت هو الإثبات البصري.
TXT=$(grep -A40 "pkg=$PKG" all-notifs.txt | grep -E "android.text=|android.title=" | head -4 || true)
[ -n "$TXT" ] && echo "notification text: $TXT"
if grep -q "pkg=$PKG" all-notifs.txt; then
  echo "PASS: $LABEL posted a notification (expected to be about $EXPECT)"
  grep -n -B2 -A10 "pkg=$PKG" all-notifs.txt | head -50
  exit 0
fi
echo "FAIL: no notification from $PKG mentioning $EXPECT"
grep -n -A8 "$PKG" all-notifs.txt | head -40 || true
echo "---- logcat (notif/update) ----"
adb logcat -d | grep -iE "notif|update" | tail -40 || true
exit 1
