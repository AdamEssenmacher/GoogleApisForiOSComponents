import copy
import importlib.util
import json
import os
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


class LegacyProducerTests(unittest.TestCase):
    def setUp(self):
        self.data=producer.lock()
        self.manifest=json.loads((ROOT/'source/Firebase/native-assets.json').read_text())

    def test_signin_builds_from_its_own_producer(self):
        for mode in ('auto','legacy'):
            with self.subTest(mode=mode):
                plan=producer.plan(self.data,self.manifest,'Google.SignIn',mode)
                self.assertEqual((plan['rebuilt'],plan['legacy'],plan['firebase13'],plan['direct']),(['Google.SignIn'],[],[],[]))
        # The lock still records it, but neither compares it with the checkout nor builds it.
        self.assertNotIn('Google.SignIn',producer.partition(self.data,self.manifest)[1])
        for target,command in (('externals','externals'),('nuget','nuget'),('libs','nuget')):
            with self.subTest(target=target),mock.patch('sys.argv',['producer.py','build','--target',target,'--names','Google.SignIn']),\
                 mock.patch.object(producer,'run') as run,mock.patch.object(producer,'source_tree') as source:
                producer.main()
                run.assert_called_once_with(['python3','tools/signin-native/build.py',command]);source.assert_not_called()

    def test_signin_is_built_against_support_packages_packed_in_the_same_command(self):
        shared={'Google.AppCheckCore','Google.GTMSessionFetcher','Google.GoogleUtilities','Google.PromisesObjC'}
        files={p['id']:p['package']+'.'+p['version'].removesuffix('.0')+'.nupkg' for p in self.manifest['packages']}
        def build(target,names):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);packed=root/'output/firebase13';calls=[]
                (root/'eng').mkdir();(root/'source/Firebase').mkdir(parents=True);packed.mkdir(parents=True)
                (root/producer.MANIFEST).write_text(json.dumps(self.manifest))
                (packed/'AdamE.Google.iOS.GoogleUtilities.8.1.5.2.nupkg').write_text('left by an earlier build')
                def run(args,*rest,**kwargs):
                    calls.append(args)
                    if args[1].endswith('native.py') and args[2]=='nuget':
                        for key in args[4].replace('Google.GoogleAppMeasurement','Google.AppMeasurement').split(','):(packed/files[key]).write_text(key)
                    if '--feed' in args:
                        self.assertEqual({p.name for p in Path(args[-1]).iterdir()},{files[key] for key in shared})
                registry=producer.checkout_registry()
                with mock.patch.object(producer,'ROOT',root),mock.patch.object(producer,'run',run),\
                     mock.patch.object(producer,'lock',lambda:self.data),mock.patch.object(producer,'checkout_registry',lambda:registry),\
                     mock.patch('sys.argv',['producer.py','build','--target',target,'--names',names]):
                    producer.main()
                native,signin=calls
                return set(native[4].split(',')),'--feed' in signin
        # Naming one of them, or a package that depends on one, packs all four.
        self.assertEqual(build('nuget','Google.GoogleUtilities,Google.SignIn'),(shared,True))
        self.assertEqual(build('nuget','Firebase.Core,Google.SignIn'),(shared|{'Firebase.Core'},True))
        self.assertEqual(build('nuget','Google.GoogleAppMeasurement,Google.SignIn'),(shared|{'Google.GoogleAppMeasurement'},True))
        # Otherwise nothing it needs was packed here, and it restores from nuget.org.
        self.assertEqual(build('nuget','Google.Nanopb,Google.SignIn'),({'Google.Nanopb'},False))
        self.assertEqual(build('libs','Google.GoogleUtilities,Google.SignIn'),({'Google.GoogleUtilities'},False))

    def test_deferred_products_keep_their_historical_closures(self):
        for key in ('Google.Cast','Google.TagManager'):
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
            for key in ('Google.Maps','Google.Places','Google.UserMessagingPlatform','Google.Analytics','MLKit.Core','MLKit.BarcodeScanning'):
                with self.subTest(key=key,mode=mode):
                    plan=producer.plan(self.data,self.manifest,key,mode)
                    self.assertEqual((plan['direct'],plan['legacy'],plan['firebase13'],plan['legacyPackages']),([key],[],[],[]))
        # The checkout's build packs whatever a product depends on in components.cake, so these may only depend on each other.
        registry=producer.checkout_registry()
        self.assertEqual({key:registry[key] for key in producer.UNLOCKED},{'MLKit.Core':[],'MLKit.BarcodeScanning':['MLKit.Core']})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=self.git_fixture(root)
            with producer.source_tree(root) as stage:
                (root/'source/Google/Maps/Maps.csproj').write_text('changed binding')
                (root/'source/Google/Maps/New.cs').write_text('class New {}')
                # The fixture has no declaration normalizer to run; only its input list matters here.
                with mock.patch.object(producer,'run',lambda *a,**k:(root/'output/legacy-components.json').write_text('same')):
                    producer.verify_nonfirebase_inputs(root,stage,data,self.MIGRATED)
                self.assertEqual(json.loads((root/'output/legacy-selected.json').read_text()),['Google.Cast'])
        build=(ROOT/'build.cake').read_text()
        self.assertIn('Argument("producer", "auto") != "direct"',build)
        # Cake accepts a target in any case; one the dispatch did not recognise would build from this checkout.
        self.assertIn('.Contains(TARGET, StringComparer.OrdinalIgnoreCase) && Argument("producer", "auto") != "direct"',build)
        self.assertNotIn('TARGET ==',build)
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
        self.assertEqual(set(default['legacy'])|set(default['firebase13'])|set(default['rebuilt'])|set(default['direct']),{p['key'] for p in self.data['artifacts']})
        self.assertEqual(len(default['legacy'])+len(default['firebase13'])+len(default['rebuilt'])+len(default['direct']),len(self.data['artifacts']))
        self.assertEqual(default['legacy'],['Google.Cast','Google.TagManager'])
        mixed=producer.plan(self.data,self.manifest,'Google.SignIn,Google.Cast,Firebase.Auth,Google.Maps')
        self.assertEqual(mixed['rebuilt'],['Google.SignIn']);self.assertEqual(mixed['legacy'],['Google.Cast']);self.assertEqual(mixed['firebase13'],['Firebase.Auth']);self.assertEqual(mixed['direct'],['Google.Maps'])
        modern=producer.plan(self.data,self.manifest,'Google.GoogleAppMeasurement')
        self.assertEqual(modern['firebase13'],['Google.GoogleAppMeasurement'])
        self.assertEqual(self.manifest,json.loads((ROOT/'source/Firebase/native-assets.json').read_text()))

    def test_a_component_registered_after_the_lock_builds_from_the_checkout(self):
        locked=[p['key'] for p in self.data['artifacts']]
        # The checkout may register more than the lock lists, but never drops what it does.
        self.assertLessEqual(set(locked),set(producer.checkout_components()))
        self.assertIn('Google.GoogleUtilities',producer.checkout_registry()['Google.SignIn'])
        checkout={**{key:[] for key in locked},'Google.Independent':[],'MLKit.FaceDetection':['Firebase.Core','Google.GoogleUtilities','MLKit.Core']}
        named=producer.plan(self.data,self.manifest,'Google.Independent,Google.Cast',checkout=checkout)
        self.assertEqual(named['direct'],['Google.Independent']);self.assertEqual(named['legacy'],['Google.Cast'])
        self.assertNotIn('Google.Independent',[p['key'] for p in named['legacyPackages']])
        # One that needs packages the producer packs elsewhere is refused by name, and in an unfiltered build.
        for names in ('MLKit.FaceDetection',''):
            with self.assertRaisesRegex(ValueError,'MLKit.FaceDetection cannot build from this checkout: it depends on Firebase.Core, Google.GoogleUtilities, which'):
                producer.plan(self.data,self.manifest,names,checkout=checkout)
        del checkout['MLKit.FaceDetection']
        default=producer.plan(self.data,self.manifest,'',checkout=checkout)
        self.assertIn('Google.Independent',default['direct'])
        self.assertEqual(len(default['legacy'])+len(default['firebase13'])+len(default['rebuilt'])+len(default['direct']),len(locked)+1)
        with self.assertRaisesRegex(ValueError,'Unknown component'):producer.plan(self.data,self.manifest,'MLKit.NotRegistered',checkout=checkout)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'components.cake').write_text(
                'var ARTIFACTS = new Dictionary<string, Artifact> {\n\t{ "A.One", ONE },\n\t// { "A.Off", OFF },\n    { "A.Two",  TWO },\n\t{ "A.Three", THREE },\n};\n'
                'void Set () {\n\tTWO.Dependencies = new [] { ONE };\n\tOFF.Dependencies = new [] { TWO };\n\tTHREE.Dependencies   = new [] { OFF };\n\tONE.Dependencies = null;\n}\n')
            self.assertEqual(producer.checkout_registry(Path(tmp)),{'A.One':[],'A.Two':['A.One'],'A.Three':['A.One','A.Two']})

    def test_metadata_exports_ignore_what_the_checkout_cannot_build(self):
        from contextlib import contextmanager
        registry={**producer.checkout_registry(),'MLKit.FaceDetection':['Firebase.Core','MLKit.Core']}
        calls=[]
        @contextmanager
        def source():yield Path('/locked-source')
        with tempfile.TemporaryDirectory() as tmp,mock.patch.object(producer,'checkout_registry',lambda:registry),\
             mock.patch.object(producer,'source_tree',source),mock.patch.object(producer,'verify_nonfirebase_inputs',lambda *a:calls.append('inputs')),\
             mock.patch.object(producer,'cake',lambda stage,target,names='',output=None:calls.append((str(stage),target))):
            with mock.patch('sys.argv',['producer.py','metadata','--mode','legacy','--channel','firebase','--output',tmp+'/firebase.json']):
                producer.main()
                # The pinned source and its input check still run; only the registration check is left out.
                self.assertEqual(calls,['inputs',('/locked-source','firebase-publish-metadata')])
            # Building or planning everything does meet the registration, and stops there.
            for command in ('build','plan'):
                with self.subTest(command=command),mock.patch('sys.argv',['producer.py',command]):
                    calls.clear()
                    with self.assertRaisesRegex(ValueError,'MLKit.FaceDetection cannot build from this checkout'):producer.main()
                    self.assertFalse(calls)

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
        """A repository whose lock holds Cast, which depends on a migrated package, and Maps, which does not."""
        subprocess.run(['git','init','--quiet',str(root)],check=True)
        (root/'tracked.txt').write_text('baseline')
        (root/'.gitignore').write_text('secret\noutput\n')
        path=root/'source/Google/Cast/Cast.csproj';path.parent.mkdir(parents=True)
        path.write_text('<Project><ItemGroup><None Include="../../../README.md" Pack="true" /></ItemGroup></Project>')
        for name in ('GoogleUtilities','Maps'):
            (root/'source/Google'/name).mkdir();(root/'source/Google'/name/(name+'.csproj')).write_text('<Project />')
        (root/'README.md').write_text('baseline notice')
        for name in ('Directory.Build.props','global.json','.config/dotnet-tools.json','source/AssemblyInfo.cs','common.cake','poco.cake','custom_externals_download.cake'):
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text('fixture input')
        def artifact(name,dependencies):
            return dict(key='Google.'+name,artifactId='Google.'+name,id='AdamE.Google.iOS.'+name,version='10.1.0.0',project='source/Google/'+name+'/'+name+'.csproj',dependencies=dependencies)
        data={'schema':1,**self.commit(root,'fixture'),'artifacts':[artifact('Cast',['Google.GoogleUtilities']),artifact('GoogleUtilities',[]),artifact('Maps',[])]}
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
            loader=root/'source/Google/Cast/Loader.cs';loader.write_text('class Loader {}')
            data.update(self.commit(root,'add'));(root/producer.LOCK).write_text(json.dumps(data))
            with producer.source_tree(root) as stage:
                subprocess.run(['git','rm','--quiet','source/Google/Cast/Loader.cs'],cwd=root,check=True)
                subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--quiet','-m','delete'],cwd=root,check=True)
                with self.assertRaisesRegex(ValueError,'Loader.cs was removed'):
                    producer.verify_nonfirebase_inputs(root,stage,data,self.MIGRATED)

    def test_a_product_gets_its_dependencies_frameworks_back_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'root';stage=Path(tmp)/'stage';selected=[]
            for name,framework in (('Cast','GoogleCast'),('GTMSessionFetcher','GTMSessionFetcher')):
                project=stage/'source/Google'/name/(name+'.csproj');project.parent.mkdir(parents=True)
                project.write_text('<Project><ItemGroup><NativeReference Include="..\\..\\..\\externals\\'+framework+'.xcframework" /></ItemGroup></Project>')
                (stage/'externals'/(framework+'.xcframework')).mkdir(parents=True)
                (stage/'externals'/(framework+'.xcframework')/'Info.plist').write_text(name)
                selected.append({'project':str(project.relative_to(stage))})
            (stage/'externals/Unrelated.xcframework').mkdir()
            producer.copy_product_externals(root,stage,selected)
            self.assertEqual({p.name for p in (root/'externals').iterdir()},{'GoogleCast.xcframework','GTMSessionFetcher.xcframework'})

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
            item=next(p for p in self.data['artifacts'] if p['key']=='Google.Cast')
            with self.assertRaisesRegex(ValueError,'Missing legacy output'):producer.copy_outputs(root,stage,[item],True)
            file=stage/'output/fixture.nupkg'
            def package(id,version):
                with zipfile.ZipFile(file,'w') as z:z.writestr('fixture.nuspec',f'<package><metadata><id>{id}</id><version>{version}</version></metadata></package>')
            package(item['id'],'1.0.0.1')  # An earlier revision is not the locked one.
            with self.assertRaisesRegex(ValueError,'version changed'):producer.copy_outputs(root,stage,[item],True)
            package('AdamE.Unrelated','10.1.0')
            with self.assertRaisesRegex(ValueError,'Unexpected legacy output'):producer.copy_outputs(root,stage,[item],True)
            package(item['id'],item['version']);producer.copy_outputs(root,stage,[item],True)
            self.assertEqual((root/'output/fixture.nupkg').read_bytes(),file.read_bytes())


CAKE=['dotnet','tool','run','dotnet-cake','--']
def cake_available():
    try:return subprocess.run(CAKE+['--version'],cwd=ROOT,capture_output=True,timeout=300).returncode==0
    except (OSError,subprocess.SubprocessError):return False


class CakeEntryPointTests(unittest.TestCase):
    """Cake evaluates a script before it applies --dryrun, --tree or --description."""

    @unittest.skipUnless(cake_available(),'the Cake tool is not restored')
    def test_listing_modes_never_start_the_producer(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp).resolve();record=tmp/'calls';stub=tmp/'bin/python3';stub.parent.mkdir()
            # Stands in for the interpreter the scripts start the producer with, and only records the call.
            stub.write_text('#!/bin/sh\necho "$@" >> "$PRODUCER_CALLS"\n');stub.chmod(0o755)
            env=dict(os.environ,PATH=str(stub.parent)+os.pathsep+os.environ['PATH'],PRODUCER_CALLS=str(record))
            def run(*args):
                return subprocess.run(CAKE+list(args),cwd=ROOT,env=env,capture_output=True,text=True)
            metadata='--metadata-output='+str(tmp/'metadata.json')
            for args in (('--dryrun','--target=nuget','--names=Firebase.Core','--archive=missing.zip'),('--tree',),('--description',),
                         ('--dryrun','--target=firebase-publish-metadata','--producer=legacy',metadata),
                         ('legacy.cake','--dryrun'),('legacy.cake','--tree'),
                         ('signin_publish.cake','--dryrun',metadata),('signin_publish.cake','--tree',metadata)):
                with self.subTest(args=args):
                    record.unlink(missing_ok=True)
                    result=run(*args)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                    self.assertFalse(record.exists(),record.read_text() if record.exists() else '')
                    self.assertFalse((tmp/'metadata.json').exists())
            # The same commands without a listing mode do reach the producer.
            for args,expected in ((('--target=NuGet','--names=Firebase.Core'),'build --target nuget --names Firebase.Core'),
                                  (('--target=Libs','--names=Firebase.Core'),'build --target libs --names Firebase.Core'),
                                  # The task Cake lists for these targets can be named itself, and then packs.
                                  (('--target=producer-build','--names=Firebase.Core'),'build --target nuget --names Firebase.Core'),
                                  (('--target=producer-firebase-publish-metadata',metadata),'metadata --mode legacy --channel firebase'),
                                  (('legacy.cake','--target=plan'),'plan --target nuget')):
                with self.subTest(args=args):
                    record.unlink(missing_ok=True)
                    self.assertEqual(run(*args).returncode,0)
                    self.assertIn(expected,record.read_text())
            # From this checkout there is no producer to run, and the task says so instead of passing the mode on.
            record.unlink(missing_ok=True)
            self.assertNotEqual(run('--target=producer-build','--producer=direct').returncode,0)
            self.assertFalse(record.exists())

if __name__=='__main__':unittest.main()
