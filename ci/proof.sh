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
echo "== after open: $(grep -c "$PKG" notif-open.txt || true) lines mention the package"

adb shell dumpsys jobscheduler > jobs.txt || true
IDS=$(grep -oE "JOB #u0a[0-9]+/[0-9]+" jobs.txt | sed 's|.*/||' | sort -u | tr '\n' ' ')
echo "== job ids: $IDS"
for id in $IDS; do adb shell cmd jobscheduler run -f "$PKG" "$id" || true; done
sleep 25
adb shell dumpsys notification --noredact > notif-job.txt || true

if ! grep -q "$PKG" notif-job.txt; then
  echo "== nothing yet; moving the clock forward to trip alarm/workmanager timers"
  adb root || true; sleep 3; adb wait-for-device
  adb shell date "$(date -u -d '+8 hours' +%m%d%H%M%Y.%S)" || true
  adb shell am broadcast -a android.intent.action.TIME_SET || true
  sleep 70
  adb shell dumpsys notification --noredact > notif-clock.txt || true
fi

cat notif-open.txt notif-job.txt notif-clock.txt 2>/dev/null > all-notifs.txt
adb shell cmd statusbar expand-notifications || true
sleep 3
adb exec-out screencap -p > notif-shade.png || true

echo "================= VERDICT ================="
if grep -q "$PKG" all-notifs.txt && grep -q "$EXPECT" all-notifs.txt; then
  echo "PASS: $LABEL showed a notification for $EXPECT"
  grep -n -B2 -A8 "$PKG" all-notifs.txt | head -60
  exit 0
fi
echo "FAIL: no notification from $PKG mentioning $EXPECT"
grep -n -A8 "$PKG" all-notifs.txt | head -40 || true
echo "---- logcat (notif/update) ----"
adb logcat -d | grep -iE "notif|update" | tail -40 || true
exit 1
