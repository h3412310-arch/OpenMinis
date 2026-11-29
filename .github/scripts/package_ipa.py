#!/usr/bin/env python3
"""Validate shipping bundles, copy preserving symlinks, and create Payload IPA."""
from pathlib import Path
import hashlib
import json
import plistlib
import shutil
import subprocess

root = Path.cwd()
app = root / 'build-derived/Build/Products/Release-iphoneos/Minis.app'
assert app.is_dir(), f'Expected device app not found: {app}'
main = plistlib.loads((app / 'Info.plist').read_bytes())
assert main['CFBundleIdentifier'] == 'app.sunrise9562.malachite5762'
assert main['CFBundleDisplayName'] == 'Minis 自签'
schemes = [s for entry in main.get('CFBundleURLTypes', []) for s in entry.get('CFBundleURLSchemes', [])]
assert 'minisss' in schemes and 'minis' not in schemes, schemes
expected = {'app.sunrise9562.malachite5762' + s for s in ('.ShareExtension', '.FileProvider', '.AgentWidget')}
actual = set()
for extension in (app / 'PlugIns').glob('*.appex'):
    info = plistlib.loads((extension / 'Info.plist').read_bytes())
    actual.add(info['CFBundleIdentifier'])
assert actual == expected, f'Extensions missing or changed: {actual}'
assert list(app.rglob('alpine-rootfs.zip')), 'Full Alpine rootfs is missing from app'
staging = root / 'ipa-staging'
if staging.exists():
    shutil.rmtree(staging)
(staging / 'Payload').mkdir(parents=True)
subprocess.run(['ditto', str(app), str(staging / 'Payload/Minis.app')], check=True)
ipa = root / 'out/Minis-selfsign-unsigned.ipa'
if ipa.exists():
    ipa.unlink()
subprocess.run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', 'Payload', str(ipa)], cwd=staging, check=True)
h = hashlib.sha256()
with ipa.open('rb') as f:
    for chunk in iter(lambda: f.read(1024 * 1024), b''):
        h.update(chunk)
(root / 'out/SHA256SUMS.txt').write_text(h.hexdigest() + '  ' + ipa.name + '\n')
(root / 'out/build-info.json').write_text(json.dumps({
    'bundle_id': main['CFBundleIdentifier'], 'display_name': main['CFBundleDisplayName'],
    'version': main.get('CFBundleShortVersionString'), 'build': main.get('CFBundleVersion'),
    'minimum_os': main.get('MinimumOSVersion'), 'extension_ids': sorted(actual),
    'registered_schemes': schemes, 'signed_for_installation': False,
}, ensure_ascii=False, indent=2) + '\n')
print('Packaged full unsigned IPA:', ipa, ipa.stat().st_size, 'bytes')
