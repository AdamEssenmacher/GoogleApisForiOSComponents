import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import xml.etree.ElementTree as ET
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/firebase13'))
import native
import package_inspection as inspection
from archive_safety import preflight
from generate import generate


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(native.MANIFEST.read_text())

    def test_committed_schema_and_generation(self):
        self.assertEqual(len(native.validate_schema(self.manifest)), 23)

    def test_unverified_pack_fails_before_package_emission(self):
        guard=ET.parse(ROOT/self.manifest['packages'][0]['project']).find("Target[@Name='_RequireVerifiedFirebase13Producer']")
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp);project=work/'fixture.proj';output=work/'packed'
            project.write_text('<Project>'+ET.tostring(guard,encoding='unicode')+'<Target Name="GenerateNuspec"><WriteLinesToFile File="'+str(output)+'" Lines="packed" /></Target></Project>')
            command=['dotnet','msbuild',str(project),'-t:GenerateNuspec','-nologo']
            result=subprocess.run(command,capture_output=True,text=True)
            self.assertNotEqual(0,result.returncode)
            self.assertIn('firebase13.cake',result.stdout+result.stderr)
            self.assertFalse(output.exists())
            result=subprocess.run(command+['-p:Firebase13BuildInfoPath=producer-info.cs'],capture_output=True,text=True)
            self.assertEqual(0,result.returncode,result.stdout+result.stderr)
            self.assertTrue(output.exists())

    def test_conflicting_declarations_are_rejected(self):
        for fault, message in [('url','source URL'),('hash','digest'),('id','asset ID'),
                               ('owner','owner'),('path','Unsafe asset'),('native-owner','framework ownership'),
                               ('dependency','outside Firebase'),('platforms','Target frameworks differ'),
                               ('unknown-platform','Invalid framework platforms'),('platform-metadata','Platform metadata'),
                               ('switched-symbol','Kept symbols')]:
            m=copy.deepcopy(self.manifest)
            with self.subTest(fault=fault):
                if fault=='url':m['source']['url']='https://github.com/firebase/firebase-ios-sdk/releases/latest/download/Firebase.zip'
                elif fault=='hash':m['source']['sha256']='bad'
                elif fault=='id':m['packages'][1]['assets'][0]['id']=m['packages'][0]['assets'][0]['id']
                elif fault=='owner':m['packages'][0]['assets'][0]['owner']='Firebase.Auth'
                elif fault=='path':m['packages'][0]['assets'][0]['path']='Firebase/../escape'
                elif fault=='native-owner':m['packages'][1]['assets'][0]['path']=m['packages'][0]['assets'][0]['path']
                elif fault=='dependency':m['packages'][0]['dependencies'].append('AdamE.Google.iOS.SignIn')
                elif fault=='platforms':m['packages'][0]['assets'][0]['platforms']=['ios','maccatalyst']
                elif fault=='unknown-platform':m['packages'][0]['assets'][0]['platforms']=['ios','maccatalyst','macos','tvos']
                elif fault=='platform-metadata':next(a for p in m['packages'] for a in p['assets'] if a.get('platforms')==['ios'])['platformMetadata']={'macos':{'LinkerFlags':'-ObjC'}}
                elif fault=='switched-symbol':next(a for p in m['packages'] for a in p['assets'] if native.is_switchable(a))['symbols']=['GoogleAppMeasurementVersionString']
                with self.assertRaisesRegex(ValueError,message):native.validate_schema(m)

    def test_dependency_duplicates_and_cake_graph_drift_are_rejected(self):
        m=copy.deepcopy(self.manifest)
        m['packages'][0]['dependencies'].append(m['packages'][0]['dependencies'][0])
        with self.assertRaisesRegex(ValueError,'Duplicate manifest dependency'):native.validate_schema(m)
        text=(ROOT/'components.cake').read_text()
        wrong=text.replace('FIREBASE_CORE_ARTIFACT };','FIREBASE_CORE_ARTIFACT, FIREBASE_AUTH_ARTIFACT };',1)
        with self.assertRaisesRegex(ValueError,'Cake dependency graph'):native.validate_cake_graph(self.manifest,wrong)
        undeclared=text.replace('FIREBASE_CORE_ARTIFACT.MacOSMinimumSupportedVersion','FIREBASE_PERFORMANCE_MONITORING_ARTIFACT.MacOSMinimumSupportedVersion',1)
        self.assertNotEqual(text,undeclared)
        with self.assertRaisesRegex(ValueError,'Cake macOS declarations'):native.validate_cake_graph(self.manifest,undeclared)

    def test_each_platform_gets_its_own_frameworks_and_link_settings(self):
        targets=generate(self.manifest)
        def reference(package,framework):
            """A framework's link item and the condition of the group that holds it."""
            return next((n,group.get('Condition') or '') for group in ET.fromstring(targets[package+'.targets']).iter('ItemGroup')
                        for n in group.iter('NativeReference') if n.get('Include').endswith('/'+framework+'.xcframework.zip'))
        core,condition=reference('AdamE.Firebase.iOS.Core','FirebaseCore')
        self.assertEqual(condition,'')
        # MSBuild takes the last value whose condition holds, so the macOS one has to follow the default.
        self.assertEqual([(n.text,n.get('Condition')) for n in core.findall('Frameworks')],
                         [('Foundation UIKit',None),('Foundation AppKit',"'$(TargetPlatformIdentifier)' == 'macos'")])
        for name in ('AdamE.Firebase.iOS.InAppMessaging','AdamE.Firebase.iOS.PerformanceMonitoring','AdamE.Firebase.iOS.AppDistribution'):
            self.assertNotIn("'macos'",targets[name+'.targets'])
        _,condition=reference('AdamE.Google.iOS.AppCheckCore','RecaptchaInterop')
        self.assertIn("'maccatalyst'",condition);self.assertNotIn("'macos'",condition)
        self.assertEqual(sum('macos' in native.package_platforms(p) for p in self.manifest['packages']),20)

    def test_consumer_paths_do_not_depend_on_the_target_frameworks_casing(self):
        # "net10.0-iOS" makes the identifier "iOS"; the packed folders are lower case.
        for name,content in generate(self.manifest).items():
            if name.endswith('.targets'):
                self.assertNotIn('/$(TargetPlatformIdentifier)/',content,name)
        self.assertIn('frameworks/$(TargetPlatformIdentifier.ToLowerInvariant())/GoogleAppMeasurementIdentitySupport.xcframework.zip',
                      generate(self.manifest)['AdamE.Google.iOS.GoogleAppMeasurement.targets'])

    def test_a_consumer_run_on_a_runner_removes_its_own_workspace(self):
        import consumers
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp).resolve();registered=[]
            record=lambda function,*args,**kwargs:registered.append((function,args,kwargs))
            # One job runs several scopes, and the runner empties its temp folder only when the job ends.
            work=consumers.open_workspace(None,str(tmp),record)
            self.assertEqual(work.parent,tmp);(work/'obj').mkdir();(work/'obj/large').write_text('x')
            self.assertEqual(len(registered),1)
            function,args,kwargs=registered.pop();function(*args,**kwargs)
            self.assertFalse(work.exists())
            # A resumed workspace is the caller's, and off a runner one is kept to inspect.
            kept=tmp/'kept';kept.mkdir()
            self.assertEqual(consumers.open_workspace(kept,str(tmp),record),kept)
            local=consumers.open_workspace(None,None,record)
            try:self.assertTrue(local.is_dir())
            finally:shutil.rmtree(local)
            self.assertFalse(registered);self.assertTrue(kept.is_dir())

    def test_symbols_a_binding_looks_up_by_name_reach_the_application_build(self):
        targets=generate(self.manifest)
        for package,symbol in (('AdamE.Firebase.iOS.Auth','FirebaseAuthVersionString'),('AdamE.Firebase.iOS.CloudFunctions','FirebaseFunctionsVersionString')):
            with self.subTest(package=package):
                # An application exports only the native symbols its build is told to keep.
                target=ET.fromstring(targets[package+'.targets']).find('Target')
                self.assertEqual([(n.get('Include'),n.get('SymbolType')) for n in target.iter('ReferenceNativeSymbol')],[(symbol,'Field')])
                self.assertIn("'$(OutputType)' != 'Library'",target.get('Condition'))
                self.assertIn('build/'+package+'.targets',targets[package+'.props'])

    def test_package_dependency_ranges_cannot_be_open_ended(self):
        p=next(p for p in self.manifest['packages'] if p['dependencies'])
        versions={n['package']:n['version'].removesuffix('.0') for n in self.manifest['packages']}
        self.assertIn('macos',native.package_platforms(p))
        for fault,message in ((None,None),('open','exact bounded version'),('no-macos-group','Dependency groups differ')):
            spec=ET.Element('package');meta=ET.SubElement(spec,'metadata')
            ET.SubElement(meta,'id').text=p['package'];ET.SubElement(meta,'version').text=p['version']
            deps=ET.SubElement(meta,'dependencies')
            for framework in native.target_frameworks(p):
                # As NuGet writes them: the platform's SDK version follows its name.
                if fault=='no-macos-group' and framework=='net11.0-macos':continue
                group=ET.SubElement(deps,'group',targetFramework=framework+'26.0')
                for dep in p['dependencies']:
                    ET.SubElement(group,'dependency',id=dep,version=versions[dep] if fault=='open' else '['+versions[dep]+']')
            frameworks={framework+'26.0' for framework in native.target_frameworks(p)}
            with self.subTest(fault=fault):
                if fault is None:inspection.inspect_dependencies(spec,p,self.manifest,frameworks)
                else:
                    with self.assertRaisesRegex(ValueError,message):inspection.inspect_dependencies(spec,p,self.manifest,frameworks)

    def fixture_archive(self,path,package):
        """A small stand-in for the official archive: one framework with a slice no package ships."""
        framework=next(a for a in package['assets'] if a['kind']=='XCFramework')
        name=Path(framework['path']).stem
        libraries=[{'LibraryIdentifier':i,'LibraryPath':name+'.framework','SupportedPlatform':i.split('-')[0],'SupportedArchitectures':['arm64']} for i in native.SLICES]
        libraries.append({'LibraryIdentifier':'tvos-arm64','LibraryPath':name+'.framework','SupportedPlatform':'tvos','SupportedArchitectures':['arm64']})
        with zipfile.ZipFile(path,'w') as z:
            def link(entry,target):
                item=zipfile.ZipInfo(entry);item.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(item,target)
            root=framework['path']+'/'
            z.writestr(root+'Info.plist',plistlib.dumps({'AvailableLibraries':libraries,'CFBundlePackageType':'XFWK'}))
            z.writestr(root+'_CodeSignature/CodeResources','signature over every slice')
            for identifier in ('ios-arm64','ios-arm64_x86_64-simulator','tvos-arm64'):
                z.writestr(root+identifier+'/'+name+'.framework/'+name,identifier+' binary')
            for identifier in ('ios-arm64_x86_64-maccatalyst','macos-arm64_x86_64'):
                versioned=root+identifier+'/'+name+'.framework/'
                z.writestr(versioned+'Versions/A/'+name,identifier+' binary')
                link(versioned+'Versions/Current','A');link(versioned+name,'Versions/Current/'+name);link(versioned+'Resources','Versions/Current/Resources')
            for asset in package['assets']:
                if asset['kind']=='Bundle':z.writestr(asset['path']+'/PrivacyInfo.xcprivacy','privacy '+asset['id'])
        return inspection.Archive(path)

    def fixture_package(self,path,package,archive,fault=None):
        """Stage the fixture archive with the real producer and pack the result, optionally with one defect."""
        work=path.parent/'stage'
        shutil.rmtree(work,ignore_errors=True)
        with mock.patch.object(native,'STAGE',work):native.stage([package],archive.zip.filename)
        home=work/package['package']
        framework=next(a for a in package['assets'] if a['kind']=='XCFramework')
        name=Path(framework['path']).name;binary=Path(name).stem
        assembly=ET.parse(ROOT/package['project']).findtext('PropertyGroup/AssemblyName')
        staged=home/'frameworks/ios'/name
        if fault=='binary':(staged/'ios-arm64'/(binary+'.framework')/binary).write_text('rebuilt binary')
        if fault=='resource':next((home/'build/bundles').rglob('PrivacyInfo.xcprivacy')).write_text('substituted')
        if fault=='link':
            current=home/'frameworks/maccatalyst'/name/'ios-arm64_x86_64-maccatalyst'/(binary+'.framework')/'Versions/Current'
            current.unlink();current.symlink_to('B')
        if fault in ('slice','plist'):
            info=plistlib.loads((staged/'Info.plist').read_bytes())
            if fault=='slice':
                (staged/'tvos-arm64'/(binary+'.framework')).mkdir(parents=True);(staged/'tvos-arm64'/(binary+'.framework')/binary).write_text('tvos-arm64 binary')
                info['AvailableLibraries'].append({'LibraryIdentifier':'tvos-arm64','LibraryPath':binary+'.framework','SupportedPlatform':'tvos','SupportedArchitectures':['arm64']})
            else:info['AvailableLibraries'][0]['SupportedArchitectures']=['arm64','arm64e']
            (staged/'Info.plist').write_bytes(plistlib.dumps(info))
        if fault=='zip-entry':(home/'frameworks/ios/libextra.a').write_text('unowned')
        for platform in ('ios','maccatalyst') if fault in ('binary','link','slice','plist','zip-entry') else ():
            packed=home/'build/frameworks'/platform/(name+'.zip');packed.unlink()
            subprocess.run(['zip','-q','-r','-y','-X',str(packed),'.'],cwd=home/'frameworks'/platform,check=True)
        if fault=='unshipped':(home/'build/frameworks/macos'/(name+'.zip')).unlink()
        spec=ET.Element('package');meta=ET.SubElement(spec,'metadata')
        ET.SubElement(meta,'id').text=package['package'];ET.SubElement(meta,'version').text=package['version']
        versions={n['package']:n['version'].removesuffix('.0') for n in self.manifest['packages']}
        dependencies=ET.SubElement(meta,'dependencies')
        targeted=[f for f in native.target_frameworks(package) if fault!='missing-target' or f!='net11.0-macos']
        for framework in targeted:
            # A group for another platform version is not the assembly's group: NuGet then restores it with no dependencies.
            group=ET.SubElement(dependencies,'group',targetFramework=framework+('27.0' if fault=='group-version' and framework=='net10.0-ios' else '26.0'))
            for dependency in package['dependencies']:ET.SubElement(group,'dependency',id=dependency,version='['+versions[dependency]+']')
        generated=generate(self.manifest)
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('package.nuspec',ET.tostring(spec))
            z.writestr('UPSTREAM-NOTICES.txt',(ROOT/'source/Firebase/native/UPSTREAM-NOTICES.txt').read_bytes())
            z.writestr('build/'+package['package']+'.targets',generated[package['package']+'.targets'].replace('-lc++','') if fault=='settings' else generated[package['package']+'.targets'])
            z.writestr('buildTransitive/'+package['package']+'.targets',generated[native.TRANSITIVE])
            for file in sorted((home/'build').rglob('*')):
                if file.is_file():z.write(file,'build/'+file.relative_to(home/'build').as_posix())
            for name,source in inspection.own_build_files(package).items():
                z.writestr(name,'<Project/>' if fault=='emptied-build-file' else source.read_bytes())
            if fault=='loose':z.writestr('build/frameworks/ios/Extra.xcframework.zip','unowned')
            if fault=='stray':z.writestr('runtimes/ios-arm64/native/libextra.dylib','unowned')
            if fault=='root':z.writestr('upload-symbols','unowned')
            if fault=='metadata':z.writestr('package/libextra.a','unowned')
            if fault=='platform':z.writestr('lib/net10.0-tvos26.0/'+assembly+'.dll','managed fixture')
            if fault=='untargeted':z.writestr('lib/net10.0-macos26.0/'+assembly+'.dll','managed fixture')
            for framework in targeted:z.writestr('lib/'+framework+'26.0/'+assembly+'.dll','managed fixture')
            if fault=='repeated':z.writestr('lib/net11.0-ios26.0/'+assembly+'.resources.zip','frameworks again')

    def test_staged_packages_pass_and_altered_ones_do_not(self):
        package=next(p for p in self.manifest['packages'] if p['id']=='Google.Nanopb')
        with tempfile.TemporaryDirectory() as tmp:
            archive=self.fixture_archive(Path(tmp).resolve()/'Firebase.zip',package)
            for fault,message in ((None,None),('binary','Altered native file'),('link','Altered link'),('resource','Altered native file'),
                                  ('slice','Unexpected slices in build/frameworks/ios'),('plist','XCFramework metadata differs'),
                                  ('loose','Native files differ from the manifest'),('unshipped','Native files differ from the manifest'),
                                  ('zip-entry','Unexpected entries in build/frameworks/ios'),
                                  ('stray','Unexpected package entry'),('root','Unexpected package entry'),('metadata','Unexpected package entry'),('platform','Unexpected package entry'),
                                  ('repeated','Unexpected package entry: lib/net11.0-ios'),
                                  ('missing-target','Expected one managed assembly for net11.0-macos'),
                                  ('group-version','Dependency groups differ from the target frameworks'),
                                  ('settings','stale delivery target')):
                with self.subTest(fault=fault):
                    path=Path(tmp).resolve()/'package.nupkg';self.fixture_package(path,package,archive,fault)
                    if fault is None:inspection.inspect_package(path,package,self.manifest,archive)
                    else:
                        with self.assertRaisesRegex(ValueError,message):inspection.inspect_package(path,package,self.manifest,archive)

    def test_hand_written_build_files_must_match_their_source(self):
        crashlytics=next(p for p in self.manifest['packages'] if p['id']=='Firebase.Crashlytics')
        folder=(ROOT/crashlytics['project']).parent
        self.assertEqual(inspection.own_build_files(crashlytics),{
            'build/Firebase.Crashlytics.Upload.targets':folder/'Crashlytics.targets',
            'build/'+crashlytics['package']+'.props':folder/'Crashlytics.props',
            'buildTransitive/'+crashlytics['package']+'.props':folder/'Crashlytics.props'})
        # The comparison is the same for any package; a small one keeps the fixture archive small.
        package=next(p for p in self.manifest['packages'] if p['id']=='Google.Nanopb')
        self.assertEqual(inspection.own_build_files(package),{})
        with tempfile.TemporaryDirectory() as tmp:
            archive=self.fixture_archive(Path(tmp).resolve()/'Firebase.zip',package)
            path=Path(tmp).resolve()/'package.nupkg'
            with mock.patch.object(inspection,'own_build_files',lambda p:{'build/Upload.targets':folder/'Crashlytics.targets'}):
                self.fixture_package(path,package,archive);inspection.inspect_package(path,package,self.manifest,archive)
                # It still imports cleanly; the upload it was meant to add just never runs.
                self.fixture_package(path,package,archive,'emptied-build-file')
                with self.assertRaisesRegex(ValueError,'Build file differs from its source: build/Upload.targets'):
                    inspection.inspect_package(path,package,self.manifest,archive)
            self.fixture_package(path,package,archive)
            with mock.patch.object(inspection,'own_build_files',lambda p:{'build/Upload.targets':folder/'Crashlytics.targets'}):
                with self.assertRaisesRegex(ValueError,'Unexpected build files in NuGet'):
                    inspection.inspect_package(path,package,self.manifest,archive)

    def test_a_package_without_macos_ships_nothing_for_it(self):
        package=next(p for p in self.manifest['packages'] if p['id']=='Firebase.InAppMessaging')
        self.assertEqual(native.package_platforms(package),['ios','maccatalyst'])
        with tempfile.TemporaryDirectory() as tmp:
            archive=self.fixture_archive(Path(tmp).resolve()/'Firebase.zip',package)
            path=Path(tmp).resolve()/'package.nupkg'
            self.fixture_package(path,package,archive);inspection.inspect_package(path,package,self.manifest,archive)
            self.fixture_package(path,package,archive,'untargeted')
            with self.assertRaisesRegex(ValueError,'Unexpected package entry'):inspection.inspect_package(path,package,self.manifest,archive)
        self.assertNotIn("'macos'",generate(self.manifest)[package['package']+'.targets'])

    def test_trimming_keeps_only_the_named_slices(self):
        with tempfile.TemporaryDirectory() as tmp:
            framework=Path(tmp)/'F.xcframework'
            for identifier in list(native.SLICES)+['tvos-arm64']:
                (framework/identifier/'F.framework').mkdir(parents=True);(framework/identifier/'F.framework/F').write_text(identifier)
            (framework/'_CodeSignature').mkdir();(framework/'_CodeSignature/CodeResources').write_text('signature')
            (framework/'Info.plist').write_bytes(plistlib.dumps({'AvailableLibraries':[{'LibraryIdentifier':i,'LibraryPath':'F.framework'} for i in list(native.SLICES)+['tvos-arm64']]}))
            native.trim_xcframework(framework,native.slices_for('ios'))
            self.assertEqual({f.name for f in framework.iterdir()},{'Info.plist','ios-arm64','ios-arm64_x86_64-simulator'})
            self.assertEqual([x['LibraryIdentifier'] for x in plistlib.loads((framework/'Info.plist').read_bytes())['AvailableLibraries']],['ios-arm64','ios-arm64_x86_64-simulator'])
            with self.assertRaisesRegex(ValueError,'Slice missing'):native.trim_xcframework(framework,native.slices_for('maccatalyst'))

    def test_hostile_archive_paths_and_links(self):
        for fault in ('traversal','absolute','escaping-link','cycle','write-through','case-collision','file-parent'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'input.zip'
                with zipfile.ZipFile(path,'w') as z:
                    def link(name,target):
                        item=zipfile.ZipInfo(name);item.external_attr=(stat.S_IFLNK | 0o777)<<16;z.writestr(item,target)
                    if fault=='traversal':z.writestr('Firebase/../escape','x')
                    elif fault=='absolute':z.writestr('/escape','x')
                    elif fault=='escaping-link':link('Firebase/link','../../escape')
                    elif fault=='cycle':link('Firebase/a','b');link('Firebase/b','a')
                    elif fault=='write-through':link('Firebase/link','other');z.writestr('Firebase/link/payload','x')
                    elif fault=='case-collision':z.writestr('Firebase/a','x');z.writestr('Firebase/A','y')
                    elif fault=='file-parent':z.writestr('Firebase/a','x');z.writestr('Firebase/a/payload','y')
                with self.assertRaises(ValueError):preflight(path)

    def test_safe_internal_symlink_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'input.zip'
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('Firebase/F.framework/Versions/A/payload','x')
                item=zipfile.ZipInfo('Firebase/F.framework/Current');item.external_attr=(stat.S_IFLNK|0o777)<<16
                z.writestr(item,'Versions/A')
            preflight(path)

    def test_checksum_mismatch_fails_before_archive_is_opened(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'bad.zip';path.write_bytes(b'not an archive')
            with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):native.archive_validate(self.manifest,path)

    def consumer_fixture(self,work,package):
        """Lay out a restored package's build folders and a project that imports both of them."""
        targets=generate(self.manifest)
        (work/'build').mkdir();(work/'buildTransitive').mkdir()
        (work/'build'/(package['package']+'.targets')).write_text(targets[package['package']+'.targets'])
        (work/'buildTransitive'/(package['package']+'.targets')).write_text(targets[native.TRANSITIVE])
        for a in package['assets']:
            if a['kind']=='Bundle':
                bundle=work/'build'/native.bundle_folder(a);bundle.mkdir(parents=True)
                (bundle/'Info.plist').write_text('metadata');(bundle/'PrivacyInfo.xcprivacy').write_text('privacy')
        imports=''.join('<Import Project="'+str(work/folder/(package['package']+'.targets'))+'"/>' for folder in ('build','buildTransitive'))
        target='_FirebaseNative_'+package['package'].replace('.','_')
        project=work/'probe.proj'
        # Stands in for the SDK's RemoveDir, which also deletes on a paired Mac when it gets the session.
        remove='<UsingTask TaskName="RemoveDir" TaskFactory="RoslynCodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)/Microsoft.Build.Tasks.Core.dll"><ParameterGroup><SessionId/><Directories ParameterType="Microsoft.Build.Framework.ITaskItem[]"/></ParameterGroup><Task><Using Namespace="System.IO"/><Code Type="Fragment" Language="cs"><![CDATA[foreach (var d in Directories ?? new ITaskItem[0]) { File.AppendAllText(@"'+str(work/'removed.txt')+'", SessionId + "|" + d.ItemSpec + "\\n"); if (Directory.Exists(d.ItemSpec)) Directory.Delete(d.ItemSpec, true); }]]></Code></Task></UsingTask>'
        project.write_text('<Project><PropertyGroup><IsMacEnabled>true</IsMacEnabled><BuildSessionId>session</BuildSessionId><TargetPlatformIdentifier>ios</TargetPlatformIdentifier><RuntimeIdentifier>iossimulator-arm64</RuntimeIdentifier><OutputType>Exe</OutputType><DeviceSpecificIntermediateOutputPath>obj/</DeviceSpecificIntermediateOutputPath></PropertyGroup>'+remove+imports+'<Target Name="_BeforeCoreCompileInterfaceDefinitions"/><Target Name="Test" DependsOnTargets="_BeforeCoreCompileInterfaceDefinitions"><WriteLinesToFile File="'+str(work/'resources.txt')+'" Lines="@(BundleResource -&gt; &apos;%(LogicalName)&apos;)" Overwrite="true"/><WriteLinesToFile File="'+str(work/'frameworks.txt')+'" Lines="@(NativeReference -&gt; &apos;%(Identity)|%(Kind)|%(ForceLoad)&apos;)" Overwrite="true"/><WriteLinesToFile File="'+str(work/'link.txt')+'" Lines="@(_LinkNativeExecutableInputs)" Overwrite="true"/></Target></Project>')
        def build(properties):
            for name in ('resources.txt','frameworks.txt'):(work/name).unlink(missing_ok=True)
            result=subprocess.run(['dotnet','msbuild',str(project),'-t:Test','-nologo']+properties,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            return tuple((work/name).read_text().splitlines() if (work/name).exists() else [] for name in ('resources.txt','frameworks.txt'))
        return build

    def test_msbuild_resource_metadata_survives_two_import_paths(self):
        p=next(p for p in self.manifest['packages'] if p['id']=='Firebase.Core')
        with tempfile.TemporaryDirectory() as tmp:
            build=self.consumer_fixture(Path(tmp).resolve(),p)
            for label, properties, active, variant in (
                ('application', [], True, '-simulator'),
                ('device', ['-p:RuntimeIdentifier=ios-arm64'], True, '-device'),
                ('extension', ['-p:OutputType=Library','-p:IsAppExtension=True'], True, '-simulator'),
                ('library', ['-p:OutputType=Library'], False, '-simulator'),
                ('binding', ['-p:IsBindingProject=true'], False, '-simulator'),
                ('design', ['-p:DesignTimeBuild=true'], False, '-simulator'),
                ('outer', ['-p:IsCrossTargetingBuild=true'], False, '-simulator'),
                ('catalyst', ['-p:TargetPlatformIdentifier=maccatalyst','-p:RuntimeIdentifier=maccatalyst-arm64'], True, '-catalyst'),
                ('macos', ['-p:TargetPlatformIdentifier=macos','-p:RuntimeIdentifier=osx-arm64'], True, '-macos'),
                ('tvos', ['-p:TargetPlatformIdentifier=tvos','-p:RuntimeIdentifier=tvos-arm64'], False, '-device')):
                with self.subTest(shape=label):
                    resources,frameworks=build(properties)
                    expected={a['logical']+'/'+name for a in p['assets'] if a['kind']=='Bundle' and a['id'].endswith(variant) for name in ('Info.plist','PrivacyInfo.xcprivacy')} if active else set()
                    self.assertTrue(expected or not active)
                    self.assertEqual(set(resources),expected)
                    self.assertEqual(len(resources),len(expected))
                    platform=next((v.split('=')[1] for v in properties if 'TargetPlatformIdentifier' in v),'ios')
                    linked=[platform+'/'+native.framework_name(a)+'.zip' for a in p['assets'] if a['kind']=='XCFramework' and platform in native.platforms(a)] if active else []
                    self.assertTrue(linked or not active)
                    self.assertEqual(sorted(f.split('|')[0].split('frameworks/')[1] for f in frameworks),sorted(linked))

    def test_ad_id_frameworks_follow_the_consumer_switch(self):
        p=next(p for p in self.manifest['packages'] if p['id']=='Google.AppMeasurement')
        with tempfile.TemporaryDirectory() as tmp:
            build=self.consumer_fixture(Path(tmp).resolve(),p)
            catalyst=['-p:TargetPlatformIdentifier=maccatalyst','-p:RuntimeIdentifier=maccatalyst-arm64']
            macos=['-p:TargetPlatformIdentifier=macos','-p:RuntimeIdentifier=osx-arm64']
            always={'GoogleAppMeasurement.xcframework.zip'}
            for label, properties, expected in (
                ('ios', [], {'ios/GoogleAppMeasurementIdentitySupport.xcframework.zip','ios/GoogleAdsOnDeviceConversion.xcframework.zip'}),
                ('ios without ad id', ['-p:FirebaseWithoutAdIdSupport=True'], set()),
                ('catalyst', catalyst, {'maccatalyst/GoogleAppMeasurementIdentitySupport.xcframework.zip'}),
                ('catalyst without ad id', catalyst+['-p:FirebaseWithoutAdIdSupport=True'], set()),
                ('macos', macos, {'macos/GoogleAppMeasurementIdentitySupport.xcframework.zip'}),
                ('macos without ad id', macos+['-p:FirebaseWithoutAdIdSupport=True'], set()),
                ('library', ['-p:OutputType=Library'], set())):
                with self.subTest(shape=label):
                    _,frameworks=build(properties)
                    platform=next((v.split('=')[1] for v in properties if 'TargetPlatformIdentifier' in v),'ios')
                    linked=expected|({platform+'/'+name for name in always} if label!='library' else set())
                    self.assertEqual({f.split('|')[0].split('frameworks/')[1] for f in frameworks},linked)
                    self.assertEqual(len(frameworks),len(linked))
                    self.assertTrue(all(f.split('|')[1:]==['Framework','True'] for f in frameworks),frameworks)

    def test_an_updated_package_does_not_link_the_frameworks_unpacked_from_another_version(self):
        p=next(p for p in self.manifest['packages'] if p['id']=='Google.AppMeasurement')
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp).resolve();build=self.consumer_fixture(work,p)
            # The SDK unpacks into a folder named after the zip, and keeps it while it is newer than the zip.
            unpacked=work/'obj/GoogleAppMeasurement.xcframework.zip/GoogleAppMeasurement.xcframework'
            another=work/'obj/FirebaseAuth.xcframework.zip'
            current=work/'obj'/(p['package']+'.'+p['version']+'.unpacked')
            previous=work/'obj'/(p['package']+'.13.0.0.0.unpacked')
            for label,markers in (('no record',()),('updated',(previous,))):
                with self.subTest(label=label):
                    shutil.rmtree(work/'obj',ignore_errors=True)
                    unpacked.mkdir(parents=True);another.mkdir()
                    for marker in markers:marker.touch()
                    build([])
                    self.assertFalse(unpacked.exists());self.assertFalse(previous.exists())
                    self.assertTrue(current.exists());self.assertTrue(another.exists())
            # The unpacked files are older than the last build, so this record is what makes it link again.
            self.assertEqual((work/'link.txt').read_text().split(),['obj/'+current.name])
            # The same version again keeps what is unpacked, so an unchanged build stays incremental.
            unpacked.mkdir(parents=True);build([])
            self.assertTrue(unpacked.exists())
            # A build from Windows unpacks on the paired Mac: the SDK deletes there only with the session.
            removed=(work/'removed.txt').read_text().splitlines()
            self.assertIn('session|obj/GoogleAppMeasurement.xcframework.zip',removed)
            self.assertTrue(all(line.startswith('session|') for line in removed),removed)
            # With no Mac connected nothing can be deleted there, so nothing may be recorded either.
            shutil.rmtree(work/'obj');unpacked.mkdir(parents=True);previous.touch();build(['-p:IsMacEnabled=false'])
            self.assertFalse(current.exists());self.assertTrue(previous.exists())
            build([])
            self.assertTrue(current.exists());self.assertFalse(unpacked.exists())

    def test_missing_declared_payload_is_rejected(self):
        m=copy.deepcopy(self.manifest)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'missing.zip'
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('Firebase/NOTICES',(ROOT/'source/Firebase/native/UPSTREAM-NOTICES.txt').read_bytes())
                z.writestr('Firebase/METADATA.md',(ROOT/'tests/fixtures/firebase13/13.3.0/METADATA.md').read_bytes())
            m['source']['sha256']=native.digest(path)
            with self.assertRaisesRegex(ValueError,'Missing payload'):
                native.archive_validate(m,path)

    def test_generated_delivery_downloads_nothing(self):
        targets=generate(self.manifest)
        self.assertFalse([name for name,text in targets.items() if 'XamarinBuildDownload' in text or 'http' in text])
        self.assertIn('../build/$(MSBuildThisFile)',targets[native.TRANSITIVE])
        for p in self.manifest['packages']:
            # A binding assembly that carried its frameworks would repeat them for every target framework.
            self.assertNotIn('<NativeReference ',targets[p['package']+'.props'])
            text=targets[p['package']+'.targets']
            self.assertEqual(text.count('<NativeReference '),sum(a['kind']=='XCFramework' for a in p['assets']))
            for word in ('maccatalyst','DesignTimeBuild','IsAppExtension'):self.assertIn(word,text)
        gam=targets['AdamE.Google.iOS.GoogleAppMeasurement.targets']
        self.assertIn('FirebaseWithoutAdIdSupport',gam)
        self.assertNotIn('FirebaseWithoutAdIdSupport',targets['AdamE.Google.iOS.GoogleAppMeasurement.props'])


if __name__=='__main__':unittest.main()
