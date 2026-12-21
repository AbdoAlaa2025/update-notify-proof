# update-notify-proof

Proof, on a real Android runtime, that a published APK actually shows the background
"new version available" notification — not just that the code compiles.

Why it exists: none of the 15 apps has ever been observed showing that notification on a
device. Reading the code proves the intent; only running the app proves the notification
appears (channel created, permission granted, worker/alarm fired, `notify()` reached the
system).

## How it works

1. Downloads the APK you give it (normally the release **one or two versions behind** the
   latest, so the feed has something newer to announce).
2. Boots an Android emulator (`api-level` input, default 34 = the father's OPPO level).
3. Installs the APK, records its version, grants `POST_NOTIFICATIONS`.
4. Opens the app, then forces the scheduled check: every registered JobScheduler job of the
   package is run with `cmd jobscheduler run -f`, and if nothing appears the clock is moved
   forward to trip AlarmManager/WorkManager timers.
5. Dumps `dumpsys notification --noredact`, greps for the package and for the expected
   version string, and takes a screenshot of the notification shade.
6. Fails the run (red) unless the notification is found; uploads the dump + screenshot.

## Run it

```bash
gh workflow run notify-proof.yml -f apk_url=<url> -f pkg=<package> -f expect=<version string> -f label=<app>
```

## What it cannot prove

- The father's specific phone (OPPO/ColorOS battery optimisation, OEM auto-start blocks).
- Delivery after a reboot on a device whose OEM killed the job.
- Anything about the feed's content beyond what the installed build sees.

---

## version-guard — إلزامي قبل أي نشر

`tools/version_audit.py` بيقرا رقم النسخة الحقيقي من مانيفست الـAPK (من غير aapt) وبيقارنه بكل ملف نسخة جوه الـAPK، وبأي ثابت نسخة في السورس لو ادهتله. **أي فرق = النشر بيقف.**

المشكلة اللي بيمنعها: تطبيق بيقرا رقمه من ملف/ثابت قديم → بيفضل فاكر نفسه على نسخة أقدم → «فيه تحديث» على طول + إعادة تنزيل كل مرة + النسخة على الجهاز عمرها ما بتتحدّث في نظره. حصل في نيو زي (130 مقابل 139) والإعلانات (16 مقابل 17).

```bash
python3 tools/version_audit.py <apk-url-or-path>
python3 tools/version_audit.py app.apk --expect-code 139 --expect-name 0.9.95
python3 tools/version_audit.py app.apk --source-file lib/core/version.dart \
  --source-pattern "appVersionCode\s*=\s*(\d+)"
```

كخطوة إلزامية في أي وركفلو نشر:

```yaml
  version-guard:
    uses: AbdoAlaa2025/update-notify-proof/.github/workflows/version-guard.yml@main
    with:
      apk_url: ${{ needs.build.outputs.apk_url }}
    secrets: inherit
  publish:
    needs: version-guard
    ...
```

**القاعدة:** أي تطبيق بياخد رقم نسخته من ملف أو ثابت → الملف بيتولّد من المانيفست قبل التصدير، والبناء بيفشل لو مش متطابق. اللي بيقرا من النظام (`PackageManager`) مايحتاجش حاجة.
