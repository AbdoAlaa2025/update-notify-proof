#!/usr/bin/env python3
"""Fleet audit — does every app's live update feed describe the APK it points at?

The guard in a build workflow catches a bad version at publish time, but four apps
(مِصراف، متجري، فكرة، نيو زي) are published by hand to Cloudflare, which no workflow
intercepts. This runs daily instead: it downloads each app's published APK, reads the
real versionCode/versionName out of the manifest, reads the number the feed advertises,
and fails if they disagree. Worst case, a mismatch lives 24 hours.

Writes a markdown table to $GITHUB_STEP_SUMMARY. Exit 1 on any mismatch or read error.
"""
import io
import json
import os
import sys
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from version_audit import manifest_info  # noqa: E402

UA = {'User-Agent': 'fleet-audit/1.0'}
GH = 'https://api.github.com/repos/AbdoAlaa2025/'
TOKEN = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')

# name, feed kind, feed url, where the APK url lives
APPS = [
    ('وِرد', 'gh_release', 'wird-releases', None),
    ('رِواق', 'json', 'https://riwaq-download.pages.dev/version.json', 'apkUrl'),
    ('مِصراف', 'json', 'https://expense-updates.pages.dev/release.json', 'downloadUrl'),
    ('متجري', 'json', 'https://idarat-almahalat.pages.dev/version.json', 'apkUrl'),
    ('فكرة', 'json', 'https://ideora-updates.pages.dev/version.json', 'apks'),
    ('AI Community', 'json', 'https://aicommunity-updates.pages.dev/version.json', 'apk'),
    ('صيدليتي', 'gh_release', 'saydalyaty-releases', None),
    ('دَلِيل', 'json', 'https://daleel-download.pages.dev/manifest.json', 'apkUrl'),
    ('قهوة', 'gh_release', 'qahwa-releases', None),
    ('مزرعتي', 'json', 'https://farmworld-updates.pages.dev/update.json', 'apk_url'),
    ('الإعلانات', 'json', 'https://raw.githubusercontent.com/AbdoAlaa2025/aladdin-ads-releases/main/version.json', 'apkUrl'),
    ('نيو زي', 'json', 'https://raw.githubusercontent.com/AbdoAlaa2025/newzy-releases/main/version.json', 'apkUrl'),
    ('عربيتي', 'gh_release', 'arabyti-releases', None),
]


def fetch(url, timeout=180):
    req = urllib.request.Request(url, headers=UA)
    if TOKEN and url.startswith(GH):
        req.add_header('Authorization', 'Bearer ' + TOKEN)
        req.add_header('Accept', 'application/vnd.github+json')
    return urllib.request.urlopen(req, timeout=timeout).read()


def resolve(base, url):
    if url.startswith('http'):
        return url
    parts = base.split('/')
    root = parts[0] + '//' + parts[2]
    return root + ('' if url.startswith('/') else '/') + url


def gh_release(repo):
    """Latest release: use its version.json asset when it has one, else the tag."""
    rel = json.loads(fetch(GH + repo + '/releases/latest'))
    assets = {a['name']: a['browser_download_url'] for a in rel.get('assets', [])}
    apk = next((u for n, u in assets.items() if n.endswith('.apk')), None)
    code = name = None
    if 'version.json' in assets:
        d = json.loads(fetch(assets['version.json']))
        code = d.get('versionCode', d.get('version_code'))
        name = d.get('versionName', d.get('version_name', d.get('version')))
        apk = apk or d.get('apkUrl')
    tag = rel.get('tag_name', '') or ''
    if name is None:
        name = tag.lstrip('v').split('-')[0] or None
    if code is None:
        import re as _re
        m = _re.search(r'-vc(\d+)', tag)
        if m:
            code = int(m.group(1))
    return {'versionCode': code, 'versionName': name, 'apk': apk, 'tag': rel.get('tag_name')}


def json_feed(url, key):
    d = json.loads(fetch(url))
    code = d.get('versionCode', d.get('version_code'))
    name = d.get('versionName', d.get('version_name', d.get('version')))
    apk = d.get(key) if key else None
    if isinstance(apk, dict):  # ideora: {"arm64": {"url": ...}, "arm32": {...}}
        apk = (apk.get('arm64') or next(iter(apk.values()))).get('url')
    if isinstance(apk, str):
        apk = resolve(url, apk)
    return {'versionCode': code, 'versionName': name, 'apk': apk}


rows, bad = [], 0
for name, kind, src, key in APPS:
    try:
        feed = gh_release(src) if kind == 'gh_release' else json_feed(src, key)
        apk_url = feed.get('apk')
        if not apk_url:
            raise RuntimeError('الفيد ملهوش لينك APK')
        blob = fetch(apk_url)
        m = manifest_info(zipfile.ZipFile(io.BytesIO(blob)).read('AndroidManifest.xml'))
        real_c, real_n = m.get('versionCode'), m.get('versionName')
        feed_c, feed_n = feed.get('versionCode'), feed.get('versionName')
        match = True
        if feed_c is not None and str(feed_c) != str(real_c):
            match = False
        if feed_n and str(feed_n) != str(real_n):
            match = False
        rows.append((name, f'{real_n}/{real_c}', f'{feed_n}/{feed_c}' if feed_c is not None else f'{feed_n}/—',
                     '✅' if match else '❌', ''))
        if not match:
            bad += 1
    except Exception as e:
        rows.append((name, '—', '—', '⚠️', f'{type(e).__name__}: {str(e)[:60]}'))
        bad += 1

lines = ['| التطبيق | الـAPK المنشور | الفيد بيعلن | متطابق؟ | ملاحظة |', '|---|---|---|---|---|']
for r in rows:
    lines.append('| ' + ' | '.join(r) + ' |')
table = '\n'.join(lines)
print(table)

summary = os.environ.get('GITHUB_STEP_SUMMARY')
if summary:
    with open(summary, 'a', encoding='utf-8') as f:
        f.write('## تدقيق أسطول التطبيقات — الفيد مقابل الـAPK\n\n' + table + '\n')
        f.write(f'\n**{len(rows) - bad}/{len(rows)} متطابق**\n')

if bad:
    print(f'\nFAIL: {bad} app(s) disagree with their feed.')
    sys.exit(1)
print('\nOK: every feed describes the APK it points at.')
