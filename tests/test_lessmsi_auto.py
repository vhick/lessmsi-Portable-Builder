import copy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from builder import lessmsi_auto as a

TAG = 'v2.12.10'
HASH = a.PINNED[TAG]

def fixture(tag=TAG, digest='sha256:'+HASH):
    name = f'lessmsi-{tag}.zip'
    return dict(tag_name=tag, draft=False, prerelease=False, assets=[dict(name=name, digest=digest, browser_download_url=f'https://github.com/activescott/lessmsi/releases/download/{tag}/{name}')])

class Tests(unittest.TestCase):
    def test_latest(self): self.assertEqual(a.normalize(''), 'latest')
    def test_explicit(self): self.assertEqual(a.normalize('2.12.10'), TAG)
    def test_bad_tag(self):
        with self.assertRaises(ValueError): a.normalize('v2.12.10-beta')
    def test_selection(self): self.assertEqual(a.selection(fixture(), 'latest'), (TAG,HASH))
    def test_pin_fallback(self): self.assertEqual(a.selection(fixture(digest=None), TAG), (TAG,HASH))
    def test_missing_future_digest(self):
        with self.assertRaises(ValueError): a.selection(fixture('v2.12.11', None), 'latest')
    def test_bad_hash(self):
        with self.assertRaises(ValueError): a.selection(fixture(digest='sha256:'+'0'*64), TAG)
    def test_wrong_requested_version(self):
        with self.assertRaises(ValueError): a.selection(fixture(), 'v2.12.11')
    def test_prerelease(self):
        r=fixture(); r['prerelease']=True
        with self.assertRaises(ValueError): a.selection(r,'latest')
    def test_wrong_asset(self):
        r=fixture(); r['assets'][0]['browser_download_url']='https://example.org/foo.zip'
        with self.assertRaises(ValueError): a.selection(r,'latest')
    def test_two_assets(self):
        r=fixture(); r['assets'] *= 2
        with self.assertRaises(ValueError): a.selection(r,'latest')
    def test_identity_both(self):
        v,t,title,names=a.identity(TAG,'both','r2')
        self.assertEqual(t,'portable-v2.12.10-lessmsi-both-r2')
        self.assertEqual(names,['lessmsiPortable-2.12.10.zip','lessmsiPortable_2.12.10.0_custom-nsis-r2.paf.exe','lessmsiPortable_2.12.10.0_official-r2.paf.exe'])
    def test_bad_revision(self):
        with self.assertRaises(ValueError): a.identity(TAG,'both','../r1')
    def test_complete(self):
        _,_,title,names=a.identity(TAG,'official','r1')
        r=dict(name=title,draft=False,prerelease=False,assets=[dict(name=n,size=1) for n in names+['SHA256SUMS.txt']])
        self.assertTrue(a.existing_complete(r,title,names))
        r['assets'].pop()
        with self.assertRaises(ValueError): a.existing_complete(r,title,names)
    def test_guard_before_extraction(self):
        text=a.ANCHOR+'\nExpand-Archive -LiteralPath $archive -DestinationPath $extract'
        s=a.guarded_source(text)
        self.assertLess(s.index('$env:LESSMSI_SHA256'),s.index('Expand-Archive'))
    def test_guard_changed_builder(self):
        with self.assertRaises(ValueError): a.guarded_source('modified')
    def test_discovery_states(self):
        for publish,event,expected in [('false','schedule','false'),('false','workflow_dispatch','true'),('true','workflow_dispatch','true')]:
            with self.subTest(publish=publish,event=event), tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp)/'out'
                env=dict(GITHUB_EVENT_NAME=event,GITHUB_REPOSITORY='vhick/lessmsi-Portable-Builder',GITHUB_OUTPUT=str(out),REQUEST_VERSION='latest',REQUEST_ENGINE='custom-nsis',REQUEST_REVISION='r1',REQUEST_PUBLISH=publish)
                with patch.dict(os.environ,env),patch.object(a,'api',side_effect=lambda path,missing_ok=False: None if missing_ok else fixture()): a.discover()
                self.assertIn('build='+expected+'\n',out.read_text())
    def test_duplicate_and_conflict(self):
        _,_,title,names=a.identity(TAG,'custom-nsis','r1')
        r=dict(name=title,draft=False,prerelease=False,assets=[dict(name=n,size=1) for n in names+['SHA256SUMS.txt']])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out'
            env=dict(GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_REPOSITORY='vhick/lessmsi-Portable-Builder',GITHUB_OUTPUT=str(out),REQUEST_VERSION='latest',REQUEST_ENGINE='custom-nsis',REQUEST_REVISION='r1',REQUEST_PUBLISH='true')
            with patch.dict(os.environ,env),patch.object(a,'api',side_effect=lambda path,missing_ok=False: r if missing_ok else fixture()):
                a.discover(); self.assertIn('build=false\n',out.read_text())
                r['name']='wrong version'
                with self.assertRaises(ValueError): a.discover()
    def test_root_and_private_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for n in ['lessmsiPortable.exe','App/LessMsi/lessmsi-gui.exe','App/LessMsi/lessmsi.exe','App/LessMsi/lessmsi.core.dll','App/LessMsi/mspack.dll','App/LessMsi/libmspackn.dll','App/AppInfo/appicon.ico','Other/Source/UPSTREAM-LICENSE.txt'] + [f'App/AppInfo/appicon_{n}.png' for n in [16,32,75,128,256]]:
                p=root/n; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b'fixture')
            (root/'Data/Settings').mkdir(parents=True)
            (root/'App/AppInfo/appinfo.ini').write_text('[Details]\nAppID=lessmsiPortable\n[Control]\nStart=lessmsiPortable.exe\n[Version]\nPackageVersion=2.12.10.0\nDisplayVersion=2.12.10\n')
            (root/'Other/Source/BUILD-INFO.txt').write_text(f'upstream={TAG}\nsha256={HASH}\n')
            a.verify_root(root,TAG,HASH)
            (root/'Data/Settings/private.xml').write_text('private')
            with self.assertRaises(ValueError): a.verify_root(root,TAG,HASH)

if __name__=='__main__': unittest.main()
