#!/usr/bin/env python3
"""Screenshots from a published WIRD APK on a real emulator.

Installs the release build exactly as a user would get it, gets past the first-run screens, and shoots the main
places: home, the kids hub, the Quran reader and settings. Every shot is evidence from a device, not a JVM render.

R = out/report, shots go to R/shots.
"""
import os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

PKG = "com.aladdinadv.wird"
R = os.environ.get("R", "out/report")
SHOTS = f"{R}/shots"; UI = f"{R}/ui"
os.makedirs(SHOTS, exist_ok=True); os.makedirs(UI, exist_ok=True)
W, H = 720, 1612
n = 0
results = []


def adb(*a, timeout=120):
    return subprocess.run(["adb", *a], capture_output=True, text=True, timeout=timeout).stdout


def shot(name):
    global n
    n += 1
    fn = f"{n:02d}_{re.sub(r'[^A-Za-z0-9_]+', '_', name)}.png"
    with open(f"{SHOTS}/{fn}", "wb") as f:
        f.write(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True).stdout)
    print(f"SHOT {fn}", flush=True)
    return fn


def dump(name):
    adb("shell", "uiautomator", "dump", "--compressed", "/sdcard/ui.xml")
    xml = adb("exec-out", "cat", "/sdcard/ui.xml")
    open(f"{UI}/{name}.xml", "w").write(xml or "")
    try:
        return ET.fromstring(xml)
    except Exception:
        return None


def nodes(root):
    if root is None:
        return
    for e in root.iter("node"):
        b = re.findall(r"\d+", e.get("bounds", ""))
        if len(b) == 4:
            x1, y1, x2, y2 = map(int, b)
            yield e, ((x1 + x2) // 2, (y1 + y2) // 2)


def find(root, labels, exact=False):
    for lab in labels:
        for e, c in nodes(root):
            t = (e.get("text") or "") + "|" + (e.get("content-desc") or "")
            if (exact and lab in t.split("|")) or (not exact and lab in t):
                return c
    return None


def tap(x, y):
    adb("shell", "input", "tap", str(x), str(y))


def back():
    adb("shell", "input", "keyevent", "4")


def scroll_down():
    adb("shell", "input", "swipe", *map(str, (W // 2, int(H * .75), W // 2, int(H * .30), 300)))


def record(step, status, note=""):
    results.append((step, status, note))
    print(f"[{status}] {step} {note}", flush=True)


def clear_system_dialogs(tries=8):
    for _ in range(tries):
        root = dump("system_dialog")
        c = find(root, ["Wait", "انتظر"])
        if not c:
            if find(root, ["Close app", "إغلاق التطبيق"]):
                c = find(root, ["Close app", "إغلاق التطبيق"])
                tap(*c); time.sleep(3)
            return
        tap(*c); time.sleep(3)


def clear_permission_dialogs():
    for _ in range(4):
        root = dump("perm_dialog")
        c = find(root, ["أثناء استخدام التطبيق", "السماح", "Allow", "While using the app", "موافق"])
        if not c:
            return
        tap(*c); time.sleep(1.5)


def pass_onboarding(root):
    for _ in range(8):
        c = find(root, ["تم"], exact=True)
        if c:
            tap(*c); time.sleep(3); clear_system_dialogs(); clear_permission_dialogs(); return True
        scroll_down(); time.sleep(.8); root = dump("onboarding_scroll")
    return False


def clear_modals(root):
    for i in range(6):
        skip = find(root, ["لاحقًا", "لاحقا", "تخطي", "Skip", "بعدين", "Later", "مش دلوقتي", "Not now"])
        if not skip:
            return root
        tap(*skip); time.sleep(2.5); root = dump(f"after_modal{i + 1}")
    return root


def main():
    adb("shell", "am", "force-stop", PKG); time.sleep(1)
    for _ in range(3):
        back(); time.sleep(.4)
    adb("shell", "am", "start", "-W", "-n", f"{PKG}/.MainActivity"); time.sleep(10)
    clear_system_dialogs(); time.sleep(4)
    if find(dump("after_cold"), ["isn't responding", "لا يستجيب"]):
        adb("shell", "am", "force-stop", PKG); time.sleep(2)
        adb("shell", "am", "start", "-W", "-n", f"{PKG}/.MainActivity"); time.sleep(12)
        clear_system_dialogs(); time.sleep(4)
    root = dump("home")
    if find(root, ["لنضبط التنبيهات", "تم"]):
        pass_onboarding(root)
        root = dump("home_after_onboarding")
    root = clear_modals(root)
    shot("home")
    record("home", "OK")

    # kids hub
    c = find(root, ["قسم الأطفال", "الأطفال", "حصن طفلك", "Kids"])
    for _ in range(6):
        if c:
            break
        scroll_down(); time.sleep(.8); root = dump("home_scroll"); c = find(root, ["قسم الأطفال", "الأطفال", "حصن طفلك", "Kids"])
    if c:
        tap(*c); time.sleep(3.5); root = dump("kids_hub")
        root = clear_modals(root)
        shot("kids_hub")
        record("kids hub", "OK")
        back(); time.sleep(2)
    else:
        record("kids hub", "FAIL", "kids entry not found; see ui/home*.xml")

    # quran
    root = dump("home2")
    c = find(root, ["القرآن", "المصحف", "Quran"])
    if c:
        tap(*c); time.sleep(4); root = dump("quran")
        root = clear_modals(root)
        shot("quran")
        record("quran", "OK")
        back(); time.sleep(2)
    else:
        record("quran", "FAIL", "quran entry not found")

    # settings
    root = dump("home3")
    c = find(root, ["الإعدادات", "Settings"])
    if c:
        tap(*c); time.sleep(3.5); root = dump("settings")
        shot("settings")
        record("settings", "OK")
    else:
        record("settings", "FAIL", "settings entry not found")
    return 0


if __name__ == "__main__":
    rc = 1
    try:
        rc = main()
    except Exception as e:
        print("WALK ERROR", e, flush=True)
    with open(f"{R}/verdict.txt", "w") as f:
        for s, st, note in results:
            f.write(f"{st}\t{s}\t{note}\n")
        f.write(f"rc={rc}\n")
    print("VERDICT rc=%d" % rc, flush=True)
    sys.exit(rc)
