#!/usr/bin/env python3
"""Notes guard — the "what's new" text a user sees must be Arabic prose, not a file dump.

A publish script that drops a whole notes *file* into the feed's `notes` field shows the
user raw JSON with braces and English keys (this happened in فكرة: `{"app_name": "فكرة",
"version_code": "77" ...}` on screen). Empty notes and English notes are the same failure
from the user's side: they open the update dialog and learn nothing.

Broken when the text: is empty · contains { } · looks like a JSON key ("x": ...) ·
contains feed field names (version_code, app_name, apkUrl, versionCode, versionName) ·
has no Arabic letters at all.

Exit 1 if any app is broken. Writes a markdown table to $GITHUB_STEP_SUMMARY.
"""
import json
import os
import re
import sys
import urllib.request

UA = {'User-Agent': 'notes-guard/1.0'}
TOKEN = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')
GH = 'https://api.github.com/repos/AbdoAlaa2025/'

FEEDS = [
    ('وِرد', 'gh', 'wird-releases'),
    ('رِواق', 'json', 'https://riwaq-download.pages.dev/version.json'),
    ('مِصراف', 'json', 'https://expense-updates.pages.dev/release.json'),
    ('متجري', 'json', 'https://idarat-almahalat.pages.dev/version.json'),
    ('فكرة', 'json', 'https://ideora-updates.pages.dev/version.json'),
    ('AI Community', 'json', 'https://aicommunity-updates.pages.dev/version.json'),
    ('صيدليتي', 'gh', 'saydalyaty-releases'),
    ('دَلِيل', 'json', 'https://daleel-download.pages.dev/manifest.json'),
    ('قهوة', 'gh', 'qahwa-releases'),
    ('مزرعتي', 'json', 'https://farmworld-updates.pages.dev/update.json'),
    ('الإعلانات', 'json', 'https://raw.githubusercontent.com/AbdoAlaa2025/aladdin-ads-releases/main/version.json'),
    ('نيو زي', 'json', 'https://raw.githubusercontent.com/AbdoAlaa2025/newzy-releases/main/version.json'),
    ('عربيتي', 'gh', 'arabyti-releases'),
]

NOTES_KEYS = ['notes', 'notesAr', 'notes_ar', 'whatsNew', 'whats_new', 'changes', 'releaseNotes']
ARABIC = re.compile(r'[\u0600-\u06FF]')
JSON_SHAPE = re.compile(r'[{}]|"\s*[A-Za-z_][A-Za-z0-9_]*\s*:')
FEED_FIELDS = re.compile(r'version_code|version_name|app_name|apkUrl|apk_url|versionCode|versionName', re.I)
LATIN = re.compile(r'[A-Za-z]')


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    if 'api.github.com' in url and TOKEN:
        req.add_header('Authorization', 'Bearer ' + TOKEN)
    return urllib.request.urlopen(req, timeout=90).read()


def feed(app, kind, src):
    if kind == 'gh':
        rel = json.loads(fetch(GH + src + '/releases/latest'))
        assets = {a['name']: a['browser_download_url'] for a in rel.get('assets', [])}
        for name in ('version.json', 'update.json'):
            if name in assets:
                d = json.loads(fetch(assets[name]))
                return d, d.get('versionName') or d.get('version') or rel.get('tag_name')
        return {}, rel.get('tag_name')
    d = json.loads(fetch(src))
    return d, d.get('versionName') or d.get('version_name') or d.get('version')


def notes_of(d):
    for k in NOTES_KEYS:
        if k in d and d[k]:
            v = d[k]
            return k, (' · '.join(str(x) for x in v) if isinstance(v, list) else str(v))
    return None, None


def verdict(text):
    if text is None:
        return 'مفيش حقل ملاحظات'
    t = text.strip()
    if not t:
        return 'فاضي'
    if JSON_SHAPE.search(t) or FEED_FIELDS.search(t):
        return 'JSON خام'
    if not ARABIC.search(t):
        return 'إنجليزي'
    arabic = len(ARABIC.findall(t))
    latin = len(LATIN.findall(t))
    if latin > arabic * 2 and arabic < 25:
        return 'إنجليزي غالب'
    return 'سليم'


def main():
    rows, bad = [], 0
    for app, kind, src in FEEDS:
        try:
            d, ver = feed(app, kind, src)
            key, text = notes_of(d)
            v = verdict(text)
            rows.append((app, str(ver or '—'), key or '—', v, (text or '').replace('\n', ' ')[:60]))
            if v != 'سليم':
                bad += 1
        except Exception as e:
            rows.append((app, '—', '—', 'خطأ قراءة', f'{type(e).__name__}: {str(e)[:50]}'))
            bad += 1

    lines = ['| التطبيق | النسخة | الحقل | الحكم | أول ٦٠ حرف |', '|---|---|---|---|---|']
    for r in rows:
        lines.append('| ' + ' | '.join(x.replace('|', '/') for x in r) + ' |')
    table = '\n'.join(lines)
    print(table)

    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as f:
            f.write('## حارس ملاحظات التحديث\n\n' + table + '\n')
            f.write(f'\n**{len(rows) - bad}/{len(rows)} سليم**\n')

    if bad:
        print(f'\nFAIL: {bad} feed(s) show the user bad notes.')
        sys.exit(1)
    print('\nOK: every feed shows Arabic notes.')


if __name__ == "__main__":
    sys.exit(main())
