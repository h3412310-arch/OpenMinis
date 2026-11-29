#!/usr/bin/env python3
"""Choose newest non-beta installed Xcode with iOS SDK >= 26.2."""
import glob
import os
import pathlib
import re
import subprocess


def version(text):
    return tuple(int(x) for x in re.findall(r"\d+", text)[:3])


candidates = []
for app in glob.glob('/Applications/Xcode*.app'):
    if 'beta' in app.lower():
        continue
    dev = app + '/Contents/Developer'
    env = dict(os.environ, DEVELOPER_DIR=dev)
    try:
        sdk = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-version'], env=env, text=True).strip()
        xc = subprocess.check_output(['xcodebuild', '-version'], env=env, text=True).splitlines()[0]
        if version(sdk) >= (26, 2):
            candidates.append((version(xc), version(sdk), dev))
    except subprocess.CalledProcessError:
        pass
if not candidates:
    raise SystemExit('ERROR: No installed stable Xcode has iOS SDK >= 26.2. Choose a newer standard macOS runner; do not lower the SDK requirement.')
_, _, selected = max(candidates)
subprocess.run(['sudo', 'xcode-select', '-s', selected], check=True)
with open(os.environ['GITHUB_ENV'], 'a') as f:
    f.write('DEVELOPER_DIR=' + selected + '\n')
subprocess.run(['xcodebuild', '-version'], check=True)
subprocess.run(['xcrun', '--sdk', 'iphoneos', '--show-sdk-version'], check=True)
print('Selected:', selected)
