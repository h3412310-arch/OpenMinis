#!/usr/bin/env python3
"""Run once on a clean upstream checkout. Fail closed if project layout drifts."""
from pathlib import Path
import json
import plistlib
import re
import shutil

ROOT = Path.cwd()
IOS = ROOT / 'src/ios'
BUNDLE = 'app.sunrise9562.malachite5762'
GROUP = 'group.c62c547e05ec8894.1'
PROJ = IOS / 'Minis.xcodeproj/project.pbxproj'
assert PROJ.exists(), 'Run from repository root'
assert not (IOS / 'MinisCoexistenceFix.m').exists(), 'Use a fresh checkout, not an already-patched tree'


def edit_once(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, f'Upstream drift: expected one match in {path}: {old!r}'
    path.write_text(text.replace(old, new))


# Replace group first: app-group identifiers are NOT derived from the new bundle ID.
changed = []
for p in IOS.rglob('*'):
    if not p.is_file() or p.suffix not in {'.swift', '.m', '.h', '.plist', '.entitlements', '.pbxproj', '.strings', '.xcconfig'}:
        continue
    try:
        text = p.read_text()
    except UnicodeDecodeError:
        continue
    new = (text.replace('group.com.openminis.app', GROUP)
           .replace('com.openminis.app', BUNDLE)
           .replace('minis-mcp', 'minisss-mcp'))
    if p.name == 'InfoPlist.strings':
        new = re.sub(r'("?CFBundleDisplayName"?\s*=\s*)"[^"]*"', r'\1"Minis 自签"', new)
    if new != text:
        p.write_text(new)
        changed.append(str(p.relative_to(ROOT)))

# Keep internal minis:// file/resource URLs intact; only the external registration
# and share-extension outbound link change. Normalize ALL app ingress paths.
info = IOS / 'Info.plist'
data = plistlib.loads(info.read_bytes())
data['CFBundleDisplayName'] = 'Minis 自签'
found = 0
for item in data.get('CFBundleURLTypes', []):
    schemes = item.get('CFBundleURLSchemes', [])
    for i, value in enumerate(schemes):
        if value == 'minis':
            schemes[i] = 'minisss'
            found += 1
assert found == 1, 'Expected exactly one external minis URL registration'
info.write_bytes(plistlib.dumps(data, sort_keys=False))
edit_once(IOS / 'ShareExtension/ShareViewController.swift', '"minis://share"', '"minisss://share"')
router = IOS / 'Shared/DeepLinkRouter.swift'
edit_once(router, 'enum DeepLinkRouter {', '''enum DeepLinkRouter {
    // External self-signed URL -> existing internal minis routing/resource scheme.
    static func coexistenceURL(_ url: URL) -> URL {
        guard url.scheme?.lowercased() == "minisss",
              var parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return url }
        parts.scheme = "minis"
        return parts.url ?? url
    }
''')
edit_once(router, 'static func handle(url: URL, shareCoordinator: ShareCoordinator) {',
          'static func handle(url: URL, shareCoordinator: ShareCoordinator) {\n        let url = coexistenceURL(url)')
edit_once(IOS / 'MinisApp.swift', '.onOpenURL { url in',
          '.onOpenURL { url in\n                    let url = DeepLinkRouter.coexistenceURL(url)')
edit_once(IOS / 'AppDelegate.swift', 'let url = context.url',
          'let url = DeepLinkRouter.coexistenceURL(context.url)')

# Compile the supplied runtime fallback/picker fix into every shipping target.
# No dylib injection, no post-build binary modification, no signing credentials.
fix = Path(__file__).with_name('MinisGroupFix2.m').read_text()
assert 'group.CHANGE.ME' in fix
(IOS / 'MinisCoexistenceFix.m').write_text(fix.replace('group.CHANGE.ME', GROUP))
text = PROJ.read_text()
ref = 'C062547E05EC889400000001'
assert ref not in text
text = text.replace('/* Begin PBXFileReference section */',
    '/* Begin PBXFileReference section */\n\t\t' + ref + ' /* MinisCoexistenceFix.m */ = {isa = PBXFileReference; lastKnownFileType = sourcecode.c.objc; path = MinisCoexistenceFix.m; sourceTree = SOURCE_ROOT; };')
# Read Sources phase identifiers from each actual PBXNativeTarget rather than guessing.
for index, target in enumerate(('Minis', 'MinisShare', 'MinisFileProvider', 'AgentWidgetExtension'), 2):
    blocks = re.findall(r'\n\t\t\w+ /\* [^\n]+ \*/ = \{\n\t\t\tisa = PBXNativeTarget;.*?\n\t\t\};', text, re.S)
    matches = [b for b in blocks if f'\n\t\t\tname = {target};' in b]
    assert len(matches) == 1, f'Missing or ambiguous target {target}'
    phase = re.search(r'(\w+) /\* Sources \*/', matches[0]).group(1)
    build_id = f'C062547E05EC8894{index:08X}'
    text = text.replace('/* Begin PBXBuildFile section */',
        '/* Begin PBXBuildFile section */\n\t\t' + build_id + ' /* MinisCoexistenceFix.m in Sources */ = {isa = PBXBuildFile; fileRef = ' + ref + '; };')
    pattern = r'(\n\t\t' + phase + r' /\* Sources \*/ = \{\s*isa = PBXSourcesBuildPhase;\s*buildActionMask = \d+;\s*files = \()'
    text, count = re.subn(pattern, lambda m: m[1] + '\n\t\t\t\t' + build_id + ' /* MinisCoexistenceFix.m in Sources */,', text)
    assert count == 1, f'Could not patch source phase for {target}'
PROJ.write_text(text)

config = IOS / 'Configs/ProviderCustomization.xcconfig'
if not config.exists():
    shutil.copyfile(config.with_suffix('.xcconfig.example'), config)

out = ROOT / 'out/signing-reference'
out.mkdir(parents=True, exist_ok=True)
for p in IOS.rglob('*.entitlements'):
    ent = plistlib.loads(p.read_bytes())
    groups = ent.get('com.apple.security.application-groups', [])
    assert groups == [GROUP], f'Unexpected app groups in {p}'
    shutil.copyfile(p, out / (p.parent.name + '-' + p.name))
(out / 'identifiers.json').write_text(json.dumps({
    'app': BUNDLE, 'extensions': [BUNDLE + s for s in ('.ShareExtension', '.FileProvider', '.AgentWidget')],
    'app_group': GROUP, 'display_name': 'Minis 自签', 'external_scheme': 'minisss',
    'internal_resource_scheme': 'minis', 'note': 'References only, not provisioning profiles. Re-sign with authorized entitlements.'
}, ensure_ascii=False, indent=2) + '\n')
print('Patched coexistence settings; touched', len(changed), 'identifier/localization files')
