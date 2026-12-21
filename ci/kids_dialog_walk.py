#!/usr/bin/env python3
"""Proof of the kids name dialog on a real emulator.

Robolectric cannot settle a Material3 dialog that holds a text field (a bare dialog with one text field fails the
same way, with no app code at all), so the dialog's behaviour is proved here instead: open the kids hub, open the name
dialog, type a name, save, and shoot the banner before and after.

Screenshots that matter:
  1_kids_hub_before.png   the banner as it starts
  2_name_dialog.png       the name dialog open
  3_name_typed.png        the name typed in the field
  4_banner_after.png      the banner greeting the new name

Exit code 0 only when the banner really changed. Everything else is a FAIL with the reason printed.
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


def adb(*a, timeout=90):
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


def find_class(root, cls):
    for e, c in nodes(root):
        if (e.get("class") or "").endswith(cls):
            return c
    return None


def tap(x, y):
    adb("shell", "input", "tap", str(x), str(y))


def back():
    adb("shell", "input", "keyevent", "4")


def swipe(x1, y1, x2, y2, ms=300):
    adb("shell", "input", "swipe", *map(str, (x1, y1, x2, y2, ms)))


def scroll_down():
    swipe(W // 2, int(H * .75), W // 2, int(H * .30))


def texts(root):
    return [e.get("text") for e, _ in nodes(root) if e.get("text")]


def record(step, status, note=""):
    results.append((step, status, note))
    print(f"[{status}] {step} {note}", flush=True)


def clear_system_dialogs(tries=8):
    """A slow emulator pops "<app> isn't responding" over everything: answer "Wait" and let it settle.

    The app itself can throw this on a cold start under swiftshader; tapping Wait keeps it alive instead of killing it.
    """
    for _ in range(tries):
        root = dump("system_dialog")
        c = find(root, ["Wait", "انتظر"])
        if not c:
            c = find(root, ["Close app", "إغلاق التطبيق"])
            if not c:
                return True
            tap(*c); time.sleep(3)
            return False
        tap(*c); time.sleep(3)
    return True


def clear_permission_dialogs():
    """After onboarding, Android may ask for location / notifications: answer them so the app can settle."""
    for _ in range(4):
        root = dump("perm_dialog")
        c = find(root, ["أثناء استخدام التطبيق", "السماح", "Allow", "While using the app", "موافق", "OK"])
        if not c:
            return
        tap(*c); time.sleep(1.5)


def pass_onboarding(root):
    """A fresh install opens the alerts setup screen before home; it ends with a "تم" button at the bottom."""
    for _ in range(8):
        c = find(root, ["تم"], exact=True)
        if c:
            tap(*c); time.sleep(3)
            clear_system_dialogs(); clear_permission_dialogs()
            return True
        scroll_down(); time.sleep(.8); root = dump("onboarding_scroll")
    return False


def open_kids_hub():
    """From anywhere: launch the app and reach the kids section."""
    clear_system_dialogs()
    for _ in range(3):
        back(); time.sleep(.4)
    adb("shell", "am", "start", "-W", "-n", f"{PKG}/.MainActivity"); time.sleep(10)
    clear_system_dialogs()
    time.sleep(5)
    # a cold start under swiftshader is slow enough to throw an ANR; a warm second launch settles
    if find(dump("after_cold"), ["isn't responding", "لا يستجيب"]):
        adb("shell", "am", "force-stop", PKG); time.sleep(2)
        adb("shell", "am", "start", "-W", "-n", f"{PKG}/.MainActivity"); time.sleep(12)
        clear_system_dialogs(); time.sleep(5)
    root = dump("home")
    shot("after_launch")
    # a fresh install opens the alerts setup screen (لنضبط التنبيهات) which ends with "تم"
    if find(root, ["لنضبط التنبيهات", "تم"]):
        pass_onboarding(root)
        root = dump("home_after_onboarding")
        shot("after_onboarding")
    # a fresh install stacks modals in front of home: the first-run tour, then "download the Quran?" and friends.
    # Clear them all before looking for the kids section.
    for i in range(6):
        skip = find(root, ["لاحقًا", "لاحقا", "تخطي", "Skip", "بعدين", "Later", "مش دلوقتي", "Not now"])
        if not skip:
            break
        tap(*skip); time.sleep(2.5); root = dump(f"home_after_skip{i + 1}")
    labels = ["قسم الأطفال", "الأطفال", "حصن طفلك", "Kids"]
    c = find(root, labels)
    for _ in range(5):
        if c:
            break
        scroll_down(); time.sleep(.8); root = dump("home_scroll"); c = find(root, labels)
    if not c:
        record("open kids hub", "FAIL", "kids section not found; see ui/home*.xml")
        return False
    tap(*c); time.sleep(3.5)
    root = dump("kids_hub")
    if find(root, ["أهلًا يا", "Hello,", "حصن طفلك"]) is None:
        record("open kids hub", "FAIL", "kids hub did not open")
        return False
    record("open kids hub", "OK")
    return True


def main():
    adb("shell", "am", "force-stop", PKG); time.sleep(1)
    if not open_kids_hub():
        return 1

    root = dump("hub_before")
    before = texts(root)
    greeting_before = next((t for t in before if t.startswith("أهلًا يا") or t.startswith("Hello,")), None)
    record("banner before", "OK" if greeting_before else "WARN", str(greeting_before))
    shot("kids_hub_before")

    # open the name dialog by tapping the banner greeting
    c = find(root, ["أهلًا يا", "Hello,", "اضغط واكتب اسمك"])
    if not c:
        record("open name dialog", "FAIL", "banner greeting not found")
        return 1
    tap(*c); time.sleep(2.5)
    root = dump("name_dialog")
    shot("name_dialog")
    field = find_class(root, "EditText")
    if not field:
        record("open name dialog", "FAIL", "no text field on screen after tapping the banner")
        return 1
    record("open name dialog", "OK")

    # type a name. adb input text only carries ASCII, so the proof name is Latin; the path through the dialog, the
    # save button and the banner is exactly the same one an Arabic name takes.
    name = os.environ.get("KIDS_NAME", "Adam")
    tap(*field); time.sleep(1)
    adb("shell", "input", "text", name); time.sleep(1.2)
    root = dump("name_typed")
    typed = [t for t in texts(root) if name in t]
    shot("name_typed")
    if not typed:
        record("type name", "FAIL", f"field does not show {name}; see ui/name_typed.xml")
        return 1
    record("type name", "OK", name)

    # save
    c = find(root, ["تمام", "OK"])
    if not c:
        record("save", "FAIL", "save button not found")
        return 1
    tap(*c); time.sleep(3)
    root = dump("hub_after")
    shot("banner_after")
    after = texts(root)
    greeting_after = next((t for t in after if t.startswith("أهلًا يا") or t.startswith("Hello,")), None)
    record("banner after", "OK" if greeting_after else "WARN", str(greeting_after))
    ok = bool(greeting_after and name in greeting_after)
    record("banner greets the saved name", "OK" if ok else "FAIL", f"{greeting_before} -> {greeting_after}")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        rc = main()
    except Exception as e:  # a broken walk must still leave the shots behind
        print("WALK ERROR", e, flush=True)
        rc = 1
    with open(f"{R}/verdict.txt", "w") as f:
        for s, st, note in results:
            f.write(f"{st}\t{s}\t{note}\n")
        f.write(f"rc={rc}\n")
    print("VERDICT rc=%d" % rc, flush=True)
    sys.exit(rc)
