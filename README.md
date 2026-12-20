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
