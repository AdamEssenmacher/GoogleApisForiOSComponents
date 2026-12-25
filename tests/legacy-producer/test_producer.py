import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
producer=load('legacy_producer_tests','tools/legacy/producer.py')
release=load('legacy_release_tests','scripts/firebase-release/release.py')


class LegacyProducerTests(unittest.TestCase):
    def setUp(self):
        self.data=producer.lock()
        self.manifest=json.loads((ROOT/'source/Firebase/native-assets.json').read_text())

    def test_signin_uses_unchanged_five_package_baseline(self):
        plan=producer.plan(self.data,self.manifest,'Google.SignIn')
        self.assertEqual(plan['firebase13'],[])
        self.assertEqual(plan['legacy'],['Google.SignIn'])
        records={p['key']:p for p in plan['legacyPackages']}
        self.assertEqual(len(records),5)
        self.assertEqual(records['Google.SignIn']['version'],'10.1.0.2')
        self.assertTrue(records['Google.AppCheckCore']['version'].startswith('11.'))
        self.assertTrue(records['Google.GTMSessionFetcher']['version'].startswith('3.'))

    def test_deferred_products_keep_their_historical_closures(self):
        for key in ('Google.Cast','Google.TagManager','MLKit.Core','MLKit.BarcodeScanning'):
            with self.subTest(key=key):
                plan=producer.plan(self.data,self.manifest,key)
                self.assertFalse(plan['firebase13']);self.assertFalse(plan['direct'])
                self.assertIn(key,[p['key'] for p in plan['legacyPackages']])
                for p in plan['legacyPackages']:
                    if p['id'].startswith('AdamE.Firebase.'):
                        self.assertTrue(p['version'].startswith('12.'))

    def test_a_product_with_no_migrated_dependency_builds_from_the_checkout(self):
        # Nothing in the lock describes how these build, so an edit to one never waits on a new baseline.
        for mode in ('auto','legacy'):
            for key in ('Google.Maps','Google.Places','Google.UserMessagingPlatform','Google.Analytics'):
                with self.subTest(key=key,mode=mode):
                    plan=producer.plan(self.data,self.manifest,key,mode)
                    self.assertEqual((plan['direct'],plan['legacy'],plan['firebase13'],plan['legacyPackages']),([key],[],[],[]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=self.git_fixture(root)
            with producer.source_tree(root) as stage:
                (root/'source/Google/Maps/Maps.csproj').write_text('changed binding')
                (root/'source/Google/Maps/New.cs').write_text('class New {}')
                # The fixture has no declaration normalizer to run; only its input list matters here.
                with mock.patch.object(producer,'run',lambda *a,**k:(root/'output/legacy-components.json').write_text('same')):
                    producer.verify_nonfirebase_inputs(root,stage,data,self.MIGRATED)
                self.assertEqual(json.loads((root/'output/legacy-selected.json').read_text()),['Google.SignIn'])
        build=(ROOT/'build.cake').read_text()
        self.assertIn('Argument("producer", "auto") != "direct"',build)
        # Cake accepts a target in any case; one the dispatch did not recognise would build from this checkout.
        self.assertIn('.Contains(TARGET, StringComparer.OrdinalIgnoreCase) && Argument("producer", "auto") != "direct"',build)
        self.assertNotIn('TARGET ==',build)
        # Release fingerprints and inspection follow the source that builds the package.
        records={p['key']:{'id':p['id'],'version':p['version']} for p in self.data['artifacts']}
        self.assertFalse(producer.matches_metadata([records['Google.Maps']]))
        self.assertFalse(producer.matches_metadata([records['Google.Places']]))
        self.assertTrue(producer.matches_metadata([records['Google.SignIn'],records['Google.GoogleUtilities']]))
        self.assertTrue(producer.matches_metadata([records['Firebase.Core']]))

    def test_a_baseline_from_after_the_migration_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=self.git_fixture(root)
            (root/producer.MANIFEST).parent.mkdir(parents=True);(root/producer.MANIFEST).write_text('{"packages":[]}')
            data.update(self.commit(root,'migrate'));(root/producer.LOCK).write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'must predate the Firebase 13 migration'):
                with producer.source_tree(root):pass

    def test_default_and_mixed_selections_partition_without_mutating_the_manifest(self):
        default=producer.plan(self.data,self.manifest,'')
        self.assertEqual(len(default['firebase13']),23)
        self.assertEqual(set(default['legacy'])|set(default['firebase13'])|set(default['direct']),{p['key'] for p in self.data['artifacts']})
        self.assertEqual(len(default['legacy'])+len(default['firebase13'])+len(default['direct']),len(self.data['artifacts']))
        self.assertEqual(default['legacy'],['Google.Cast','Google.SignIn','Google.TagManager','MLKit.Core','MLKit.BarcodeScanning'])
        mixed=producer.plan(self.data,self.manifest,'Google.SignIn,Firebase.Auth,Google.Maps')
        self.assertEqual(mixed['legacy'],['Google.SignIn']);self.assertEqual(mixed['firebase13'],['Firebase.Auth']);self.assertEqual(mixed['direct'],['Google.Maps'])
        modern=producer.plan(self.data,self.manifest,'Google.GoogleAppMeasurement')
        self.assertEqual(modern['firebase13'],['Google.GoogleAppMeasurement'])
        self.assertEqual(self.manifest,json.loads((ROOT/'source/Firebase/native-assets.json').read_text()))

    def test_explicit_legacy_fixture_selection_remains_firebase12(self):
        plan=producer.plan(self.data,self.manifest,'Firebase.Auth,Firebase.Analytics,Firebase.CloudFirestore','legacy')
        self.assertFalse(plan['firebase13'])
        self.assertTrue(all(not p['id'].startswith('AdamE.Firebase.') or p['version'].startswith('12.') for p in plan['legacyPackages']))
        with self.assertRaisesRegex(ValueError,'Unknown component'):producer.plan(self.data,self.manifest,'MLKit.NotRegistered')
        with self.assertRaisesRegex(ValueError,'cycle'):
            data=copy.deepcopy(self.data);data['artifacts'][0]['dependencies']=[data['artifacts'][0]['key']]
            producer.closure(data,[data['artifacts'][0]['key']])

    def test_no_publication_command_exists(self):
        result=subprocess.run(['python3',str(ROOT/'tools/legacy/producer.py'),'publish'],capture_output=True,text=True)
        self.assertNotEqual(0,result.returncode);self.assertIn('invalid choice',result.stderr)

    def test_materialization_is_pinned_and_never_copies_untracked_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.git_fixture(root)
            (root/'tracked.txt').write_text('current checkout')
            (root/'secret').write_text('fixture must never be archived')
            with producer.source_tree(root) as stage:
                self.assertEqual((stage/'tracked.txt').read_text(),'baseline')
                self.assertFalse((stage/'secret').exists())
                location=stage
            self.assertFalse(location.exists())
            self.assertEqual((root/'tracked.txt').read_text(),'current checkout')

    MIGRATED={'packages':[{'id':'Google.GoogleUtilities'}]}

    def commit(self,root,message):
        subprocess.run(['git','add','.'],cwd=root,check=True)
        subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--quiet','-m',message],cwd=root,check=True)
        return {'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),
                'tree':subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=root,text=True).strip()}

    def git_fixture(self,root):
        """A repository whose lock holds Sign-In, which depends on a migrated package, and Maps, which does not."""
        subprocess.run(['git','init','--quiet',str(root)],check=True)
        (root/'tracked.txt').write_text('baseline')
        (root/'.gitignore').write_text('secret\noutput\n')
        path=root/'source/Google/SignIn/SignIn.csproj';path.parent.mkdir(parents=True)
        path.write_text('<Project><ItemGroup><None Include="../../../README.md" Pack="true" /></ItemGroup></Project>')
        for name in ('GoogleUtilities','Maps'):
            (root/'source/Google'/name).mkdir();(root/'source/Google'/name/(name+'.csproj')).write_text('<Project />')
        (root/'README.md').write_text('baseline notice')
        for name in ('Directory.Build.props','global.json','.config/dotnet-tools.json','source/AssemblyInfo.cs','common.cake','poco.cake','custom_externals_download.cake'):
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text('fixture input')
        def artifact(name,dependencies):
            return dict(key='Google.'+name,artifactId='Google.'+name,id='AdamE.Google.iOS.'+name,version='10.1.0.0',project='source/Google/'+name+'/'+name+'.csproj',dependencies=dependencies)
        data={'schema':1,**self.commit(root,'fixture'),'artifacts':[artifact('SignIn',['Google.GoogleUtilities']),artifact('GoogleUtilities',[]),artifact('Maps',[])]}
        (root/'eng').mkdir();(root/producer.LOCK).write_text(json.dumps(data));return data

    def test_future_product_edits_fail_instead_of_silently_using_stale_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=self.git_fixture(root)
            with producer.source_tree(root) as stage:
                (root/data['artifacts'][0]['project']).write_text('changed binding')
                with self.assertRaisesRegex(ValueError,'Non-Firebase product changed'):
                    producer.verify_nonfirebase_inputs(root,stage,data,self.MIGRATED)
            data['tree']='0'*40;(root/producer.LOCK).write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'tree differs'):
                with producer.source_tree(root):pass

    def test_a_deleted_product_file_is_a_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=self.git_fixture(root)
            loader=root/'source/Google/SignIn/Loader.cs';loader.write_text('class Loader {}')
            data.update(self.commit(root,'add'));(root/producer.LOCK).write_text(json.dumps(data))
            with producer.source_tree(root) as stage:
                subprocess.run(['git','rm','--quiet','source/Google/SignIn/Loader.cs'],cwd=root,check=True)
                subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--quiet','-m','delete'],cwd=root,check=True)
                with self.assertRaisesRegex(ValueError,'Loader.cs was removed'):
                    producer.verify_nonfirebase_inputs(root,stage,data,self.MIGRATED)

    def test_a_product_gets_its_dependencies_frameworks_back_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'root';stage=Path(tmp)/'stage';selected=[]
            for name,framework in (('SignIn','GoogleSignIn'),('GTMSessionFetcher','GTMSessionFetcher')):
                project=stage/'source/Google'/name/(name+'.csproj');project.parent.mkdir(parents=True)
                project.write_text('<Project><ItemGroup><NativeReference Include="..\\..\\..\\externals\\'+framework+'.xcframework" /></ItemGroup></Project>')
                (stage/'externals'/(framework+'.xcframework')).mkdir(parents=True)
                (stage/'externals'/(framework+'.xcframework')/'Info.plist').write_text(name)
                selected.append({'project':str(project.relative_to(stage))})
            (stage/'externals/Unrelated.xcframework').mkdir()
            producer.copy_product_externals(root,stage,selected)
            self.assertEqual({p.name for p in (root/'externals').iterdir()},{'GoogleSignIn.xcframework','GTMSessionFetcher.xcframework'})

    def test_packed_readme_edits_are_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=self.git_fixture(root)
            with producer.source_tree(root) as stage:
                (root/'README.md').write_text('changed package documentation')
                with self.assertRaisesRegex(ValueError,'Legacy producer input changed.*README.md'):
                    producer.verify_nonfirebase_inputs(root,stage,data,self.MIGRATED)

    def test_wrong_missing_or_extra_package_outputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);stage=root/'stage';(stage/'output').mkdir(parents=True)
            item=next(p for p in self.data['artifacts'] if p['key']=='Google.SignIn')
            with self.assertRaisesRegex(ValueError,'Missing legacy output'):producer.copy_outputs(root,stage,[item],True)
            file=stage/'output/fixture.nupkg'
            def package(id,version):
                with zipfile.ZipFile(file,'w') as z:z.writestr('fixture.nuspec',f'<package><metadata><id>{id}</id><version>{version}</version></metadata></package>')
            package(item['id'],'10.1.0.1')  # An earlier revision is not the locked one.
            with self.assertRaisesRegex(ValueError,'version changed'):producer.copy_outputs(root,stage,[item],True)
            package('AdamE.Unrelated','10.1.0')
            with self.assertRaisesRegex(ValueError,'Unexpected legacy output'):producer.copy_outputs(root,stage,[item],True)
            package(item['id'],item['version']);producer.copy_outputs(root,stage,[item],True)
            self.assertEqual((root/'output/fixture.nupkg').read_bytes(),file.read_bytes())

    def test_effective_inputs_match_the_published_fingerprints(self):
        fixture=json.loads((ROOT/'tests/fixtures/legacy-producer/signin-10.1.0.2.json').read_text())
        release.configure_channel('signin')
        try:
            actual=release.snapshot(fixture['metadata'])
            self.assertEqual([{k:p[k] for k in ('id','version','fingerprint')} for p in actual],fixture['expected'])
        finally:release.configure_channel('firebase')


if __name__=='__main__':unittest.main()
