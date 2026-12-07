"""Discovery, guarded reuse of the original lessmsi builder, package checks."""
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = 'activescott/lessmsi'
ENGINES = ('custom-nsis', 'official', 'both')
PINNED = {'v2.12.10': 'b4848a10ddd66ef34310d1266b69a4cc96b77aba7c35297c490a34ea52b17016'}
ANCHOR = "$actualHash = (Get-FileHash $archive -Algorithm SHA256).Hash.ToLowerInvariant()"
GUARD = '''
# Auto-Latest: enforce the digest selected by discovery BEFORE extraction.
if ($tag -cne $env:LESSMSI_TAG -or $actualHash -cne $env:LESSMSI_SHA256) {
    throw 'Auto-Latest: selected tag or SHA-256 differs from discovery; refusing extraction.'
}
'''


def require(condition, message):
    if not condition:
        raise ValueError(message)


def api(path, missing_ok=False):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'lessmsi-auto-builder',
               'X-GitHub-Api-Version': '2022-11-28'}
    if os.environ.get('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    req = urllib.request.Request('https://api.github.com/' + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=45) as res:
            return json.load(res)
    except urllib.error.HTTPError as exc:
        if missing_ok and exc.code == 404:
            return None
        raise


def normalize(raw):
    raw = raw.strip()
    if raw in ('', 'latest'):
        return 'latest'
    require(re.fullmatch(r'v?\d+\.\d+\.\d+', raw), 'Use latest or a stable vX.Y.Z tag.')
    return 'v' + raw.removeprefix('v')


def selection(release, requested):
    tag = release['tag_name']
    require(re.fullmatch(r'v\d+\.\d+\.\d+', tag) and not release['draft'] and not release['prerelease'], 'Not a stable release.')
    require(requested == 'latest' or requested == tag, 'Unexpected upstream tag.')
    name = f'lessmsi-{tag}.zip'
    assets = [a for a in release['assets'] if a['name'] == name]
    require(len(assets) == 1, 'Expected exactly one official ZIP: ' + name)
    a = assets[0]
    require(a['browser_download_url'] == f'https://github.com/{UPSTREAM}/releases/download/{tag}/{name}', 'Unexpected asset URL.')
    digest = a.get('digest') or ''
    if digest:
        require(re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest), 'Invalid upstream SHA-256 digest.')
        digest = digest.split(':')[1].lower()
        require(tag not in PINNED or PINNED[tag] == digest, 'Upstream digest differs from reviewed pin.')
    else:
        digest = PINNED.get(tag, '')
    require(re.fullmatch(r'[0-9a-f]{64}', digest), 'No trusted SHA-256 for this version; stop for review.')
    return tag, digest


def identity(tag, engine, revision):
    require(re.fullmatch(r'v\d+\.\d+\.\d+', tag), 'Invalid release tag.')
    require(engine in ENGINES, 'Invalid installer engine.')
    require(re.fullmatch(r'r[1-9]\d{0,5}', revision), 'Use revision r1, r2, etc.')
    version = tag[1:]
    release_tag = f'portable-{tag}-lessmsi-{engine}-{revision}'
    title = f'lessmsi Portable {tag} ({engine}, {revision})'
    chosen = ENGINES[:2] if engine == 'both' else (engine,)
    names = [f'lessmsiPortable-{version}.zip'] + [f'lessmsiPortable_{version}.0_{e}-{revision}.paf.exe' for e in chosen]
    return version, release_tag, title, names


def existing_complete(release, title, names):
    require(not release['draft'] and not release['prerelease'] and release['name'] == title, 'Existing release metadata conflicts; inspect it or select a new revision.')
    assets = release['assets']
    expected = set(names + ['SHA256SUMS.txt'])
    require(len(assets) == len(expected) and {a['name'] for a in assets} == expected and all(a['size'] > 0 for a in assets), 'Existing release assets incomplete or unexpected; inspect or select a new revision.')
    return True


def discover():
    requested = normalize(os.environ.get('REQUEST_VERSION', 'latest'))
    engine = os.environ.get('REQUEST_ENGINE', '') or 'custom-nsis'
    revision = os.environ.get('REQUEST_REVISION', '') or 'r1'
    publish = os.environ.get('REQUEST_PUBLISH', '') == 'true'
    scheduled = os.environ['GITHUB_EVENT_NAME'] == 'schedule'
    endpoint = 'latest' if requested == 'latest' else 'tags/' + requested
    tag, digest = selection(api(f'repos/{UPSTREAM}/releases/{endpoint}'), requested)
    version, release_tag, title, names = identity(tag, engine, revision)
    repo = os.environ['GITHUB_REPOSITORY']
    current = api(f'repos/{repo}/releases/tags/{release_tag}', missing_ok=True)
    build = True
    if publish and current is not None:
        existing_complete(current, title, names)
        build = False
        print('SKIP: matching published release already exists (metadata and filenames checked).')
    elif publish and api(f'repos/{repo}/git/ref/tags/{release_tag}', missing_ok=True) is not None:
        raise ValueError('A tag exists without a matching release. Use a new package revision or inspect the tag.')
    elif scheduled and not publish:
        build = False
        print('CHECK ONLY: scheduled publishing is disabled.')
    else:
        print('BUILD: ' + ('publishing enabled' if publish else 'validation only, no release'))
    values = dict(tag=tag, version=version, digest=digest, release_tag=release_tag, title=title,
                  engine=engine, revision=revision, build=str(build).lower(), publish=str(publish).lower())
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
        for k, v in values.items():
            print(f'{k}={v}', file=out)
    print(json.dumps(values, indent=2))


def guarded_source(text):
    require(text.count(ANCHOR) == 1, 'Original builder checksum code changed; review integration before building.')
    require(text.count('Expand-Archive -LiteralPath $archive') == 1 and text.index(ANCHOR) < text.index('Expand-Archive -LiteralPath $archive'), 'Original extraction code changed; review integration.')
    return text.replace(ANCHOR, ANCHOR + GUARD, 1)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def verify_root(root, tag, digest):
    version = tag[1:]
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(root / 'App/AppInfo/appinfo.ini', encoding='utf-8-sig')
    require(ini['Details']['AppID'] == 'lessmsiPortable' and ini['Control']['Start'] == 'lessmsiPortable.exe', 'Wrong portable identity.')
    require(ini['Version']['PackageVersion'] == version + '.0' and ini['Version']['DisplayVersion'] == version, 'AppInfo version mismatch.')
    info = dict(line.split('=', 1) for line in (root / 'Other/Source/BUILD-INFO.txt').read_text(encoding='utf-8-sig').splitlines() if '=' in line)
    require(info.get('upstream') == tag and info.get('sha256') == digest, 'Build provenance mismatch.')
    for name in ['lessmsiPortable.exe', 'App/LessMsi/lessmsi-gui.exe', 'App/LessMsi/lessmsi.exe', 'App/LessMsi/lessmsi.core.dll', 'App/LessMsi/mspack.dll', 'App/LessMsi/libmspackn.dll', 'App/AppInfo/appicon.ico', 'Other/Source/UPSTREAM-LICENSE.txt']:
        p = root / name
        require(p.is_file() and p.stat().st_size > 0, 'Missing or empty required file: ' + name)
    for name in ['appicon_16.png','appicon_32.png','appicon_75.png','appicon_128.png','appicon_256.png']:
        require((root/'App/AppInfo'/name).is_file(), 'Missing icon ' + name)
    require(not (root / 'App/LessMsi/AddWindowsExplorerShortcut.exe').exists(), 'Explorer registration helper must not ship.')
    require((root / 'Data/Settings').is_dir(), 'Missing settings directory.')
    require(not any(p.is_file() for p in (root / 'Data').rglob('*')), 'Private Data files must not ship.')


def build():
    tag, digest = os.environ['LESSMSI_TAG'], os.environ['LESSMSI_SHA256']
    require(re.fullmatch(r'v\d+\.\d+\.\d+', tag) and re.fullmatch(r'[0-9a-f]{64}', digest), 'Invalid discovery outputs.')
    original = ROOT / 'scripts/build.ps1'
    temporary = original.with_name(f'.autolatest-{uuid.uuid4().hex}.ps1')
    try:
        temporary.write_text(guarded_source(original.read_text(encoding='utf-8-sig')), encoding='utf-8-sig')
        subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-File', str(temporary), '-ReleaseTag', tag], cwd=ROOT, check=True)
    finally:
        temporary.unlink(missing_ok=True)
    root = ROOT / '_work/lessmsiPortable'
    verify_root(root, tag, digest)
    require(sha(ROOT / '_work' / f'lessmsi-{tag}.zip') == digest, 'Downloaded ZIP provenance mismatch.')
    (root / 'help.html').write_bytes((ROOT / 'builder/lessmsi-help.html').read_bytes())
    # Recreate the existing ZIP with the help page and empty Data directories.
    output = ROOT / '_dist' / f'lessmsiPortable-{tag[1:]}.zip'
    require(output.is_file(), 'Original ZIP missing.')
    temp_zip = output.with_suffix('.tmp')
    with zipfile.ZipFile(temp_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(root.rglob('*')):
            require(not p.is_symlink() and not getattr(p, 'is_junction', lambda: False)(), 'Unexpected link in portable folder.')
            z.write(p, p.relative_to(root.parent).as_posix())
    with zipfile.ZipFile(temp_zip) as z:
        require(z.testzip() is None and 'lessmsiPortable/help.html' in z.namelist(), 'ZIP verification failed.')
    temp_zip.replace(output)
    print('Verified portable ZIP:', output, sha(output))


def final_check():
    tag, digest = os.environ['LESSMSI_TAG'], os.environ['LESSMSI_SHA256']
    version, _, _, names = identity(tag, os.environ['LESSMSI_ENGINE'], os.environ['LESSMSI_REVISION'])
    require(os.environ['PACKAGE_APP_ID'] == 'lessmsiPortable' and os.environ['PACKAGE_APP_VERSION'] == version + '.0', 'Shared builder metadata mismatch.')
    root = ROOT / '_work/lessmsiPortable'
    verify_root(root, tag, digest)
    dist = ROOT / '_dist'
    actual = {p.name for p in dist.iterdir() if p.is_file() and (p.name.endswith('.zip') or p.name.endswith('.paf.exe'))}
    require(actual == set(names), 'Unexpected package filenames: ' + str(actual))
    for name in names[1:]:
        p = dist / name
        with p.open('rb') as f:
            require(f.read(2) == b'MZ', 'Invalid installer header.')
        metadata = json.loads(Path(str(p) + '.json').read_text(encoding='utf-8-sig'))
        engine = name.split('_')[-1].removesuffix('-' + os.environ['LESSMSI_REVISION'] + '.paf.exe')
        require(metadata['app_id'] == 'lessmsiPortable' and metadata['version'] == version + '.0' and metadata['engine'] == engine and metadata['sha256'] == sha(p), 'Installer provenance or hash mismatch.')
    print('Ready for publisher: ' + ', '.join(names))


if __name__ == '__main__':
    {'discover': discover, 'build': build, 'verify': final_check}[sys.argv[1]]()
