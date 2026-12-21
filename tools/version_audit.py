#!/usr/bin/env python3
"""Version consistency guard for a published or freshly built APK.

Why: a build can bump the version in the manifest while the app still reads its
"current version" from a file or constant that nobody updated. The app then
believes it is older than it is, offers an update forever, and re-downloads the
same build on every check. This guard catches that before publishing.

What it compares
  1. the APK manifest's real versionCode / versionName (parsed from binary XML,
     no aapt needed)
  2. every bundled JSON that carries a version (build_info.json and friends)
  3. optionally, a version declared in the source tree (--source-file with
     --source-pattern), e.g. a Flutter lib/core/version.dart constant

Exit codes: 0 = consistent, 1 = a mismatch was found, 2 = the APK could not be read.

Usage
  python3 tools/version_audit.py <apk-url-or-path>
  python3 tools/version_audit.py app.apk --expect-code 139 --expect-name 0.9.95
  python3 tools/version_audit.py app.apk --source-file lib/core/version.dart \
      --source-pattern "appVersionCode\\s*=\\s*(\\d+)"
"""
import argparse
import io
import json
import re
import struct
import sys
import urllib.request
import zipfile

VERSION_JSON = re.compile(r'(build_info|version|app_info|about)\.json$', re.I)


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def parse_axml(b):
    assert u16(b, 0) == 0x0003, 'not binary XML'
    total = u32(b, 4)
    strings, off, events = [], 8, []
    while off + 8 <= min(total, len(b)):
        ctype, _hsize, csize = u16(b, off), u16(b, off + 2), u32(b, off + 4)
        if csize <= 0:
            break
        if ctype == 0x0001:  # string pool
            cnt, flags, sstart = u32(b, off + 8), u32(b, off + 16), u32(b, off + 20)
            utf8 = bool(flags & 0x100)
            for i in range(cnt):
                so = off + sstart + u32(b, off + 28 + i * 4)
                if utf8:
                    n = b[so]
                    so += 2 if (n & 0x80) else 1
                    n = b[so]
                    so += 2 if (n & 0x80) else 1
                    strings.append(b[so:so + n].decode('utf-8', 'replace'))
                else:
                    n = u16(b, so)
                    so += 2
                    if n & 0x8000:
                        n = ((n & 0x7fff) << 16) | u16(b, so)
                        so += 2
                    strings.append(b[so:so + n * 2].decode('utf-16-le', 'replace'))
        elif ctype == 0x0102:  # start element
            name = strings[u32(b, off + 20)] if u32(b, off + 20) < len(strings) else ''
            acount, astart = u16(b, off + 28), u16(b, off + 24)
            attrs = {}
            for i in range(acount):
                ao = off + 16 + astart + i * 20
                aname = strings[u32(b, ao + 4)] if u32(b, ao + 4) < len(strings) else ''
                raw, dtype, data = u32(b, ao + 8), b[ao + 15], u32(b, ao + 16)
                if raw != 0xFFFFFFFF and raw < len(strings):
                    val = strings[raw]
                elif dtype == 0x10:
                    val = data
                elif dtype == 0x12:
                    val = bool(data)
                else:
                    val = strings[data] if data < len(strings) else data
                attrs[aname] = val
            events.append((name, attrs))
        off += csize
    return events


def manifest_info(axml):
    for name, attrs in parse_axml(axml):
        if name == 'manifest':
            return {'package': attrs.get('package'),
                    'versionCode': attrs.get('versionCode'),
                    'versionName': attrs.get('versionName')}
    return {}


def load_apk(src):
    if re.match(r'https?://', src):
        req = urllib.request.Request(src, headers={'User-Agent': 'curl/8'})
        data = urllib.request.urlopen(req, timeout=180).read()
    else:
        data = open(src, 'rb').read()
    return zipfile.ZipFile(io.BytesIO(data)), len(data)


def bundled_versions(z):
    out = []
    for n in z.namelist():
        if not VERSION_JSON.search(n) or z.getinfo(n).file_size > 200_000:
            continue
        try:
            d = json.loads(z.read(n).decode('utf-8', 'replace'))
        except Exception:
            continue
        if isinstance(d, dict):
            vc = d.get('versionCode', d.get('version_code'))
            vn = d.get('versionName', d.get('version_name', d.get('version')))
            if vc is not None or vn is not None:
                out.append({'path': n, 'versionCode': vc, 'versionName': vn})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('apk')
    ap.add_argument('--expect-code', type=int)
    ap.add_argument('--expect-name')
    ap.add_argument('--source-file')
    ap.add_argument('--source-pattern', help='regex with one capture group holding the version code')
    a = ap.parse_args()

    try:
        z, size = load_apk(a.apk)
        m = manifest_info(z.read('AndroidManifest.xml'))
    except Exception as e:
        print(f'ERROR: cannot read the APK: {type(e).__name__}: {e}')
        return 2

    real_code, real_name = m.get('versionCode'), m.get('versionName')
    print(f"apk          {a.apk.split('/')[-1]} ({size / 1048576:.1f} MB)")
    print(f"package      {m.get('package')}")
    print(f"manifest     versionName={real_name}  versionCode={real_code}")

    problems = []

    for b in bundled_versions(z):
        print(f"bundled      {b['path']}: versionName={b['versionName']} versionCode={b['versionCode']}")
        if b['versionCode'] is not None and real_code is not None and int(b['versionCode']) != int(real_code):
            problems.append(f"{b['path']} says versionCode {b['versionCode']}, the manifest says {real_code}")
        if b['versionName'] and real_name and str(b['versionName']) != str(real_name):
            problems.append(f"{b['path']} says versionName {b['versionName']}, the manifest says {real_name}")

    if a.source_file and a.source_pattern:
        src = open(a.source_file, encoding='utf-8', errors='replace').read()
        mm = re.search(a.source_pattern, src)
        if not mm:
            problems.append(f'{a.source_file}: pattern not found')
        else:
            declared = int(mm.group(1))
            print(f"source       {a.source_file}: versionCode={declared}")
            if real_code is not None and declared != int(real_code):
                problems.append(f'{a.source_file} declares versionCode {declared}, the manifest says {real_code}')

    if a.expect_code is not None and real_code is not None and int(real_code) != a.expect_code:
        problems.append(f'expected versionCode {a.expect_code}, the manifest says {real_code}')
    if a.expect_name and real_name and str(real_name) != a.expect_name:
        problems.append(f'expected versionName {a.expect_name}, the manifest says {real_name}')

    if problems:
        print('\nMISMATCH — do not publish:')
        for p in problems:
            print('  - ' + p)
        return 1
    print('\nOK — every version marker matches the manifest.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
