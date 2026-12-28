#!/usr/bin/env python3
"""Build direct and transitive consumers of the packed Firebase packages with the network blocked.

Restore is the only step allowed online. Every build then has to find its frameworks, resource
bundles and tools inside the restored packages. Each application is built for every .NET version
the packages target, and those builds share one copy of the frameworks.
"""
import argparse
import atexit
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from generate import DOTNET_VERSIONS, ROOT, MANIFEST, bundle_folder, bundle_variant, framework_file, is_switchable, package_platforms, platforms
from native import digest

PROBE = '''using System; using System.IO; using System.Runtime.InteropServices; using Foundation; using UIKit;
class Program { static void Main(string[] args) => UIApplication.Main(args, null, typeof(AppDelegate)); }
[Register("AppDelegate")] public class AppDelegate : UIApplicationDelegate { public override bool FinishedLaunching(UIApplication app, NSDictionary options) => true; }
[Register("SceneDelegate")] public class SceneDelegate : UIWindowSceneDelegate {
 public override UIWindow Window {get;set;}
 [DllImport("/usr/lib/libobjc.dylib")] static extern IntPtr objc_getClass(string name);
 public override void WillConnect(UIScene scene, UISceneSession session, UISceneConnectionOptions connectionOptions) {
  Window=new UIWindow((UIWindowScene)scene) { RootViewController=new UIViewController() }; Window.MakeKeyAndVisible();
  string result;
  try {
   CHECKS
  } catch(Exception e) {result=e.ToString();}
  File.WriteAllText(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),"firebase13-result.txt"),result);
 }
}'''
# A native macOS app has no scene to wait for: it checks at startup and writes where the harness asks.
MAC_PROBE = '''using System; using System.IO; using System.Runtime.InteropServices; using AppKit; using Foundation;
class Program {
 [DllImport("/usr/lib/libobjc.dylib")] static extern IntPtr objc_getClass(string name);
 static void Main(string[] args) {
  NSApplication.Init();
  string result;
  try {
   CHECKS
  } catch(Exception e) {result=e.ToString();}
  File.WriteAllText(Environment.GetEnvironmentVariable("FIREBASE13_RESULT"),result);
 }
}'''
CHECKS = '''if (!Firebase.Core.App.FirebaseVersion.Equals("EXPECTED_FIREBASE_VERSION")) throw new Exception("Wrong Firebase runtime");
   foreach (var name in new[] { CLASS_NAMES }) if(objc_getClass(name)==IntPtr.Zero) throw new Exception("Missing class "+name);
   EXTRA_PROBE
   result="PASS Firebase " + Firebase.Core.App.FirebaseVersion + " on .NET " + Environment.Version;'''
RIDS = {'ios': ['iossimulator-arm64', 'ios-arm64'], 'maccatalyst': ['maccatalyst-arm64'], 'macos': ['osx-arm64']}
MINIMUM_OS = {'ios': '15.0', 'maccatalyst': '17.0', 'macos': '14.0'}


def sign(app):
    """Ad-hoc sign an app built with signing off; the libraries the SDK copied in are signed one by one first."""
    for lib in sorted(app.rglob('*.dylib')):subprocess.run(['codesign','--force','--sign','-',str(lib)],check=True,capture_output=True)
    subprocess.run(['codesign','--force','--deep','--sign','-',str(app)],check=True,capture_output=True)


def require_pass(name, text):
    """The app reported the Firebase runtime, from the .NET version its project is named for."""
    major=re.match(r'net(\d+)-',name).group(1)
    assert text.startswith('PASS Firebase 13.') and ' on .NET '+major+'.' in text,name+': '+text


def snapshot(path):
    return {str(p.relative_to(path)): digest(p) for p in path.rglob('*') if p.is_file() and not p.name.endswith('.locked')}


def open_workspace(resume, runner_temp, at_exit=atexit.register):
    """The folder a run restores and builds in: tens of gigabytes for the larger scopes.

    A runner empties RUNNER_TEMP only when the job ends, and one job runs several scopes, so there
    each run removes its own workspace as it exits, pass or fail; its logs and results are in
    output/firebase13-results. Elsewhere the workspace is kept to inspect, or to resume.
    """
    if resume:return resume.resolve()
    work=Path(tempfile.mkdtemp(prefix='firebase13-consumer-',dir=runner_temp or None)).resolve()
    if runner_temp:at_exit(shutil.rmtree,work,ignore_errors=True)
    return work


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',type=Path)
    parser.add_argument('--platform',choices=['ios','maccatalyst','macos'])
    parser.add_argument('--dotnet',choices=DOTNET_VERSIONS,help='One .NET version; the default is every version the packages target')
    parser.add_argument('--scope',choices=['core','combined','all'],default='combined')
    parser.add_argument('--without-ad-id',action='store_true')
    parser.add_argument('--quick',action='store_true',help='Direct iOS simulator only; the default includes device/Catalyst/macOS/transitive shapes')
    args=parser.parse_args()
    m=json.loads(MANIFEST.read_text());feed=ROOT/'output/firebase13'
    label=args.scope+('-without-ad-id' if args.without_ad_id else '')
    roots={'core':['Core'],'combined':['Analytics','Auth','CloudFirestore'],'all':[p['id'].split('.',1)[1] for p in m['packages'] if p['id'].startswith('Firebase.')]}[args.scope]
    work=open_workspace(args.resume,os.environ.get('RUNNER_TEMP'));print('WORKSPACE',work,flush=True)
    results=ROOT/'output/firebase13-results';results.mkdir(parents=True,exist_ok=True)
    (results/(label+'-workspace.txt')).write_text(str(work))
    shutil.copy2(ROOT/'global.json',work/'global.json')
    # Nothing may download at build time; a populated download cache would be evidence that something did.
    cache=work/'download-cache-must-stay-empty';cache.mkdir(exist_ok=True)
    env=dict(os.environ,NUGET_PACKAGES=str(work/'nuget'),NUGET_HTTP_CACHE_PATH=str(work/'http'),XamarinBuildDownloadDir=str(cache))
    # A shared build server keeps the proxy settings of whoever started it, so an online restore could be
    # refused, or an offline build could reach the network. Every command here gets its own processes.
    env.update(DOTNET_CLI_USE_MSBUILD_SERVER='0',MSBUILDDISABLENODEREUSE='1')
    tools=work/'tools';tools.mkdir(exist_ok=True);pod=tools/'pod';pod.write_text('#!/bin/sh\ntouch "'+str(work/'pod-invoked')+'"\nexit 97\n');pod.chmod(0o755);env['PATH']=str(tools)+os.pathsep+env['PATH']
    offline=dict(env,NO_PROXY='localhost,127.0.0.1',no_proxy='localhost,127.0.0.1',NUGET_CERT_REVOCATION_MODE='offline')
    for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy'):offline[k]='http://127.0.0.1:9'
    (work/'NuGet.config').write_text(f'<configuration><packageSources><clear/><add key="local" value="{feed}"/><add key="nuget" value="https://api.nuget.org/v3/index.json"/></packageSources><packageSourceMapping><packageSource key="local"><package pattern="AdamE.*"/></packageSource><packageSource key="nuget"><package pattern="*"/></packageSource></packageSourceMapping></configuration>')
    def run(name,cmd,blocked=False):
        print(name,flush=True)
        with (results/(label+'-'+name+'.log')).open('w') as output:
            p=subprocess.run(cmd,cwd=work,env=offline if blocked else env,stdout=output,stderr=subprocess.STDOUT)
        if p.returncode:raise RuntimeError((results/(label+'-'+name+'.log')).read_text()[-10000:])
    projects=[]
    targeting={p['id'].split('.',1)[1]:package_platforms(p) for p in m['packages'] if p['id'].startswith('Firebase.')}
    for platform in ([args.platform] if args.platform else ['ios'] if args.quick else ['ios','maccatalyst','macos']):
        for dotnet,transitive in ((d,t) for d in ([args.dotnet] if args.dotnet else DOTNET_VERSIONS) for t in ([False] if args.quick else [False,True])):
            project=work/(dotnet.removesuffix('.0')+'-'+platform+('-transitive' if transitive else '-direct'));project.mkdir(exist_ok=True)
            versions={p['id'].split('.',1)[1]:p['version'] for p in m['packages'] if p['id'].startswith('Firebase.')}
            # A product without a slice for this platform has no package to restore for it.
            refs=''.join(f'<PackageReference Include="AdamE.Firebase.iOS.{name}" Version="[{versions[name]}]"/>' for name in roots if platform in targeting[name])
            if transitive:
                lib=project/'Library';lib.mkdir(exist_ok=True)
                (lib/'Library.csproj').write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>{dotnet}-{platform}</TargetFramework></PropertyGroup><ItemGroup>{refs}</ItemGroup></Project>')
                (lib/'Class.cs').write_text('public class BindingConsumer { public static string Version => Firebase.Core.App.FirebaseVersion; }')
                refs='<ProjectReference Include="Library/Library.csproj"/>'
            minimum_os=MINIMUM_OS[platform]
            (project/'Probe.csproj').write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>{dotnet}-{platform}</TargetFramework><RuntimeIdentifiers Condition="&apos;$(RuntimeIdentifier)&apos; == &apos;&apos;">{";".join(RIDS[platform])}</RuntimeIdentifiers><OutputType>Exe</OutputType><SupportedOSPlatformVersion>{minimum_os}</SupportedOSPlatformVersion><EnableCodeSigning>false</EnableCodeSigning><EnableDefaultCompileItems>false</EnableDefaultCompileItems><MtouchLink>None</MtouchLink><LinkMode>None</LinkMode></PropertyGroup><ItemGroup>{refs}<Compile Include="Main.cs"/></ItemGroup><Target Name="ReportFirebaseAssets" AfterTargets="_BeforeCoreCompileInterfaceDefinitions"><WriteLinesToFile File="$(MSBuildProjectDirectory)/native-assets.txt" Lines="@(NativeReference)" Overwrite="true"/><WriteLinesToFile File="$(MSBuildProjectDirectory)/bundle-assets.txt" Lines="@(BundleResource -&gt; &apos;%(Identity)|%(LogicalName)&apos;)" Overwrite="true"/></Target></Project>')
            classes=['FIRApp']+([] if args.scope=='core' else ['FIRAnalytics','FIRAuth','FIRTOTPSecret','FIRFirestore','__FIRExprBridge','__FIRSortStageBridge'])
            extra=''
            if args.scope!='core':
                extra='''var sortType=typeof(Firebase.CloudFirestore.SortStageBridge);
                if(sortType==null) throw new Exception("Missing managed Firestore bridge");
                using var field=new Firebase.CloudFirestore.FieldBridge("field"); if(field.FieldName!="field") throw new Exception("Firestore bridge roundtrip failed");
                using var objectId=new Firebase.CloudFirestore.BsonObjectId("507f1f77bcf86cd799439011");
                using var sameId=new Firebase.CloudFirestore.BsonObjectId("507f1f77bcf86cd799439011"); if(!objectId.IsEqual(sameId)) throw new Exception("Inherited NSObject equality failed");
                using var timestamp=new Firebase.CloudFirestore.BsonTimestamp(7,2);
                using var integer=new Firebase.CloudFirestore.Int32Value(42);
                using var number=new Firebase.CloudFirestore.Decimal128Value("1.25");
                using var regex=new Firebase.CloudFirestore.RegexValue("a","i");
                using var bytes=NSData.FromArray(new byte[]{1,2});
                using var blob=Firebase.CloudFirestore.Blob.FromBsonBinary(bytes,128);
                using var expression=new Firebase.CloudFirestore.ConstantBridge(new NSString("value"));
                using var fields=NSDictionary<NSString,Firebase.CloudFirestore.ExprBridge>.FromObjectsAndKeys(new Firebase.CloudFirestore.ExprBridge[]{expression},new NSString[]{new NSString("field")});
                using var updateStage=new Firebase.CloudFirestore.UpdateStageBridge(fields);
                using var upsertStage=new Firebase.CloudFirestore.UpsertStageBridge(fields,null,null);
                using var literalsStage=new Firebase.CloudFirestore.LiteralsSourceStageBridge(new[]{fields});
                if(typeof(Firebase.CloudFirestore.UpdateStageBridge).GetConstructor(new[]{typeof(NSDictionary)})!=null ||
                   typeof(Firebase.CloudFirestore.UpsertStageBridge).GetConstructor(new[]{typeof(NSDictionary),typeof(string),typeof(Firebase.CloudFirestore.ExprBridge)})!=null ||
                   typeof(Firebase.CloudFirestore.LiteralsSourceStageBridge).GetConstructor(new[]{typeof(NSDictionary[])})!=null)
                    throw new Exception("Untyped stage initializer must remain internal");
                using var ordering=new Firebase.CloudFirestore.OrderingBridge(field,"ascending");
                using var window=new Firebase.CloudFirestore.WindowSpecBridge(new Firebase.CloudFirestore.ExprBridge[]{field},new[]{ordering},new NSString("unbounded"),NSNumber.FromInt32(0),"documents",null);
                using var emptyWindow=new Firebase.CloudFirestore.WindowSpecBridge(System.Array.Empty<Firebase.CloudFirestore.ExprBridge>(),null,null,null,null,null);
                using var sum=new Firebase.CloudFirestore.AggregateFunctionBridge("sum",new Firebase.CloudFirestore.ExprBridge[]{field});
                using var framedSum=new Firebase.CloudFirestore.AggregateFunctionBridge("sum",new Firebase.CloudFirestore.ExprBridge[]{field},window);
                using var windowFields=NSDictionary<NSString,Firebase.CloudFirestore.AggregateFunctionBridge>.FromObjectsAndKeys(new[]{sum,framedSum},new[]{new NSString("total"),new NSString("running")});
                using var windowStage=new Firebase.CloudFirestore.AddWindowFieldsStageBridge(window,windowFields,null);
                using var windowStageWithOptions=new Firebase.CloudFirestore.AddWindowFieldsStageBridge(emptyWindow,windowFields,fields);
                if(string.IsNullOrEmpty(windowStage.Name) || typeof(Firebase.CloudFirestore.AddWindowFieldsStageBridge).GetConstructor(new[]{typeof(Firebase.CloudFirestore.WindowSpecBridge),typeof(NSDictionary),typeof(NSDictionary)})!=null)
                    throw new Exception("Firestore window stage failed");
                using var totp=Firebase.Auth.TotpMultiFactorGenerator.GetAssertionForSignIn("enrollment","123456");
                using var actionCode=new Firebase.Auth.ActionCodeSettings { LinkDomain="links.example.com" };
                if(totp.FactorId!=(string)Firebase.Auth.MultiFactor.TotpMultiFactorId || totp.FactorId!="totp" || actionCode.LinkDomain!="links.example.com" || (string)Firebase.Auth.EmailAuthProvider.LinkSignInMethod!="emailLink")
                    throw new Exception("Auth TOTP or email link API failed");
                using var databaseStage=new Firebase.CloudFirestore.DatabaseSourceStageBridge();
                using var deleteStage=new Firebase.CloudFirestore.DeleteStageBridge();
                if(objectId.Value!="507f1f77bcf86cd799439011" || timestamp.Seconds!=7 || timestamp.Increment!=2 || integer.Value!=42 || number.Value!="1.25" || regex.Pattern!="a" || regex.Options!="i" || blob.Subtype!=128 || blob.Bytes.Length!=2 || Firebase.CloudFirestore.MinKey.SharedInstance is null || Firebase.CloudFirestore.MaxKey.SharedInstance is null)
                    throw new Exception("Firebase13 BSON value roundtrip failed");'''
            if args.scope=='all':
                extra += """using(var metadata=new Firebase.Storage.StorageMetadata()) {
                 using var copy=metadata.Copy(); if(!metadata.IsEqual(copy) || metadata.Description==null) throw new Exception("Inherited Storage API failed");
                }
                Action<Firebase.Storage.StorageDownloadTask> downloadApi=task=>{task.Enqueue();task.Pause();task.Cancel();task.Resume();};
                Action<Firebase.Storage.StorageUploadTask> uploadApi=task=>{task.Enqueue();task.Pause();task.Cancel();task.Resume();};
                GC.KeepAlive(downloadApi); GC.KeepAlive(uploadApi);
                """
            (project/'Main.cs').write_text((MAC_PROBE if platform=='macos' else PROBE).replace('CHECKS',CHECKS).replace('EXPECTED_FIREBASE_VERSION',m['releaseVersion']).replace('CLASS_NAMES',','.join('"'+n+'"' for n in classes)).replace('EXTRA_PROBE',extra))
            bundle='com.googleapisforioscomponents.firebase13.'+work.name.split('-')[-1]+'.'+dotnet.removesuffix('.0')+'.'+platform+('.transitive' if transitive else '.direct')
            (project/'Info.plist').write_text(f'<plist version="1.0"><dict><key>CFBundleIdentifier</key><string>{bundle}</string><key>CFBundleShortVersionString</key><string>1.0</string><key>CFBundleVersion</key><string>1</string><key>UIApplicationSceneManifest</key><dict><key>UIApplicationSupportsMultipleScenes</key><false/><key>UISceneConfigurations</key><dict><key>UIWindowSceneSessionRoleApplication</key><array><dict><key>UISceneConfigurationName</key><string>Default Configuration</string><key>UISceneDelegateClassName</key><string>SceneDelegate</string></dict></array></dict></dict></dict></plist>')
            projects.append((project,platform,bundle))
    for project,platform,bundle in projects:run('restore-'+project.name,['dotnet','restore',str(project/'Probe.csproj'),'--force','--configfile',str(work/'NuGet.config')])
    assert not (work/'nuget/xamarin.build.download').exists(),'A Firebase package still depends on a build-time downloader'
    for p in m['packages']:
        version=p['version'].removesuffix('.0')
        restored=work/'nuget'/p['package'].lower()/version/(p['package'].lower()+'.'+version+'.nupkg')
        if restored.exists():
            assert digest(restored)==digest(feed/(p['package']+'.'+version+'.nupkg')), 'Restored package differs from current candidate; rerun in a fresh workspace: '+p['package']
    restored_packages=snapshot(work/'nuget')
    simulators=[];mac_apps=[]
    for project,platform,bundle in projects:
        for rid in (RIDS[platform][:1] if args.quick else RIDS[platform]):
            cmd=['dotnet','build',str(project/'Probe.csproj'),'-c','Debug','--no-restore','-p:RuntimeIdentifier='+rid,'-p:UseSharedCompilation=false','-p:BuildInParallel=false']
            if args.without_ad_id:cmd+=['-p:FirebaseWithoutAdIdSupport=True']
            if platform=='ios':cmd+=['-p:Platform='+('iPhoneSimulator' if 'simulator' in rid else 'iPhone'),'-p:SdkIsSimulator='+('true' if 'simulator' in rid else 'false')]
            run(project.name+'-'+rid,cmd,blocked=True)
            assert not any(cache.iterdir()),'A build downloaded native files'
            # The packages' targets add every framework; one they leave out is in the package but never linked.
            assets=(project/'native-assets.txt').read_text().splitlines()
            assert len(assets)==len(set(assets)),'Duplicate native references'
            shipped=[home/framework_file(asset,platform) for package in m['packages']
                     for home in (work/'nuget'/package['package'].lower()).glob('*/build')
                     for asset in package['assets'] if asset['kind']=='XCFramework' and platform in platforms(asset) and not (args.without_ad_id and is_switchable(asset))]
            assert shipped and all(f.is_file() for f in shipped),'A restored package lacks a framework'
            unlinked=sorted({f.name for f in shipped}^{Path(a).name for a in assets})
            assert not unlinked,'Frameworks linked differ from those the restored packages ship: '+', '.join(unlinked[:5])
            app=next(project.glob('bin/**/'+rid+'/Probe.app'))
            executable=app/'Probe' if (app/'Probe').exists() else app/'Contents/MacOS/Probe'
            assert not [f.name for f in app.rglob('*.framework') if f.name.startswith(('Firebase','Google','grpc','absl','openssl','FBL','nanopb','leveldb','GTM','AppCheck','Recaptcha'))],'A static framework was embedded in the app'
            for row in (project/'bundle-assets.txt').read_text().splitlines():
                source, logical = row.split('|',1)
                if source.endswith('PrivacyInfo.xcprivacy'):
                    candidates=[app/logical,app/'Contents/Resources'/logical]
                    assert any(p.exists() and digest(p)==digest(Path(source)) for p in candidates), 'Missing/altered privacy resource: '+logical
            bundles=[p.name for p in app.rglob('*.bundle')]
            assert len(bundles)==len(set(bundles)),'Duplicate logical bundles'
            # Every bundle of every restored package has to reach the app; a build that adds none still succeeds.
            variant={'maccatalyst':'catalyst','macos':'macos'}.get(platform) or ('simulator' if 'simulator' in rid else 'device')
            resources=app if platform=='ios' else app/'Contents/Resources'
            expected=0
            for package in m['packages']:
                home=next((work/'nuget'/package['package'].lower()).glob('*/build'),None)
                for asset in package['assets'] if home else []:
                    if asset['kind']!='Bundle' or bundle_variant(asset)!=variant:continue
                    packed=[f for f in (home/bundle_folder(asset)).rglob('*') if f.is_file()]
                    assert packed,'Package ships an empty bundle: '+asset['id']
                    missing=[str(f.relative_to(home/bundle_folder(asset))) for f in packed if not (resources/asset['logical']/f.relative_to(home/bundle_folder(asset))).is_file()]
                    assert not missing,'Bundle files missing from the app: '+asset['logical']+': '+', '.join(missing[:5])
                    expected+=1
            assert expected,'No resource bundle was expected, so nothing was checked'
            if args.scope!='core':
                assert ('GoogleAdsOnDeviceConversion.xcframework' in '\n'.join(assets)) == (platform=='ios' and not args.without_ad_id)
                assert ('GoogleAppMeasurementIdentitySupport.xcframework' in '\n'.join(assets)) == (not args.without_ad_id)
                # The switch has to reach the linker: the ad-ID classes are in the app only when it is on.
                # Read the runtime's class list, not the symbol table: a .NET 11 device build strips the symbols.
                linked=set(re.findall(r'@interface (\w+)',subprocess.check_output(['xcrun','dyld_info','-arch','arm64','-objc',str(executable)],text=True,errors='replace')))
                assert 'FIRAnalytics' in linked,'Analytics was not linked'
                for name,expected in (('GoogleAppMeasurementIdentitySupport',not args.without_ad_id),('GoogleAdsOnDeviceConversion',platform=='ios' and not args.without_ad_id)):
                    packed=next((work/'nuget/adame.google.ios.googleappmeasurement').glob('*/build/frameworks/'+platform+'/'+name+'.xcframework.zip'),None)
                    if packed is None:
                        assert name=='GoogleAdsOnDeviceConversion' and platform!='ios','Missing switchable framework: '+name
                        continue
                    home=work/'switchable'/platform
                    if not (home/(name+'.xcframework')).exists():
                        home.mkdir(parents=True,exist_ok=True);subprocess.run(['unzip','-q',str(packed),'-d',str(home)],check=True)
                    binary=next(f for f in (home/(name+'.xcframework')).rglob(name) if f.is_file() and not f.is_symlink() and ('simulator' in f.relative_to(home).as_posix())==('simulator' in rid))
                    classes=set(re.findall(r'_OBJC_CLASS_\$_(\w+)',subprocess.check_output(['nm','-arch','arm64','-U',str(binary)],text=True,stderr=subprocess.DEVNULL)))
                    assert classes,'No Objective-C classes to look for in '+name
                    assert (classes<=linked if expected else not classes&linked),name+(' was not linked' if expected else ' was linked despite FirebaseWithoutAdIdSupport')
            if platform=='macos':mac_apps.append((project.name,app,executable))
            elif 'simulator' in rid and project.name.endswith('-direct'):simulators.append((project.name,app,bundle))
    assert snapshot(work/'nuget')==restored_packages,'Consumer modified restored package bytes'
    assert not (work/'pod-invoked').exists(),'Consumer invoked CocoaPods'
    # A native macOS app runs here directly, so each one is started and has to report the Firebase runtime.
    for name,app,executable in mac_apps:
        sign(app)
        result=work/(name+'-result.txt');result.unlink(missing_ok=True)
        launched=subprocess.run([str(executable)],env=dict(offline,FIREBASE13_RESULT=str(result)),capture_output=True,text=True,timeout=120)
        text=result.read_text() if result.exists() else 'No result; exit '+str(launched.returncode)+': '+(launched.stdout+launched.stderr)[-2000:]
        require_pass(name,text)
        (results/(label+'-'+name+'-result.json')).write_text(json.dumps({'success':True,'runtime':text,'workspace':str(work),'platform':'macos'},indent=2))
        print('PASS macOS launch',name+':',text,flush=True)
    if args.platform=='macos':
        return
    if args.platform=='maccatalyst':
        (results/(label+'-catalyst-result.json')).write_text(json.dumps({'success':True,'workspace':str(work),'platform':'maccatalyst'},indent=2))
        print('PASS Mac Catalyst direct/transitive offline builds',flush=True)
        return
    device=subprocess.check_output([str(ROOT/'tools/e2e/select-simulator.sh')],text=True).strip()
    subprocess.run(['xcrun','simctl','boot',device],capture_output=True)
    subprocess.run(['xcrun','simctl','bootstatus',device,'-b'],check=True,stdout=subprocess.DEVNULL)
    runtimes={}
    for name,app,bundle in simulators:
        sign(app)
        # A resumed run reuses its bundle identifier, and installing over the app keeps the result file its last launch wrote.
        subprocess.run(['xcrun','simctl','uninstall',device,bundle],capture_output=True)
        try:
            subprocess.run(['xcrun','simctl','install',device,str(app)],check=True)
            subprocess.run(['xcrun','simctl','launch',device,bundle],check=True)
            container=Path(subprocess.check_output(['xcrun','simctl','get_app_container',device,bundle,'data']).decode().strip())
            result=container/'Documents/firebase13-result.txt'
            for _ in range(30):
                if result.exists():break
                time.sleep(1)
            text=result.read_text() if result.exists() else 'timeout'
        finally:
            subprocess.run(['xcrun','simctl','uninstall',device,bundle],capture_output=True)
        require_pass(name,text)
        runtimes[name]=text
        print(name+':',text,flush=True)
    (results/(label+'-result.json')).write_text(json.dumps({'success':True,'runtime':runtimes,'workspace':str(work),'sourceCommit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip(),'scope':args.scope,'quick':args.quick},indent=2))


if __name__=='__main__':main()
