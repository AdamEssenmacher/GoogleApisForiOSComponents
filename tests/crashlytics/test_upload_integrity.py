"""Execute the real upload targets with a fixture tool and a recording remote-task shim."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TARGETS = ROOT / 'source/Firebase/Crashlytics/Crashlytics.targets'
# The fixture tool records that it ran and the arguments it was given.
TOOL = b'#!/bin/sh\nprintf executed >> "$TEST_UPLOAD_MARKER"\nprintf \'%s\\n\' "$@" >> "$TEST_UPLOAD_MARKER.args"\n'
TOOL += b'case "$5" in *.appex.dSYM) exit "${TEST_EXTENSION_EXIT:-0}";; esac\n'

# Model the SDK's app generation list separately from what exists on disk.
APP_SYMBOL_ITEMS = """
<PropertyGroup>
  <AppBundleExtension>.app</AppBundleExtension>
  <AppBundleDir Condition="'$(AppBundleDir)'==''">$(DeviceSpecificOutputPath)$(AssemblyName).app</AppBundleDir>
  <_AppBundleName>$([System.IO.Path]::GetFileNameWithoutExtension($(AppBundleDir)))</_AppBundleName>
</PropertyGroup>
<ItemGroup Condition="'$(NoDSymUtil)'!='true'">
  <_GenerateDSymItems Include="$(AppBundleDir)/Contents/MacOS/$(AssemblyName)">
    <DSymName>$(_AppBundleName).app.dSYM</DSymName><DSymDir>$(AppBundleDir).dSYM</DSymDir>
  </_GenerateDSymItems>
</ItemGroup>
"""



def targets_property(name):
    value = ET.parse(TARGETS).findtext('.//' + name)
    if not value:
        raise AssertionError('Crashlytics.targets is missing ' + name)
    return value.strip()
DOWNLOAD_TARGET = r'''
<!-- Stands in for Xamarin.Build.Download, which these fixtures do not import: the cache is seeded directly. -->
<Target Name="_XamarinBuildDownload">
  <Error Condition="'$(TestDownloadUnavailable)'=='true'" Text="fixture download unavailable" />
</Target>
'''
REMOTE_TASKS = r'''
<UsingTask TaskName="Exec" TaskFactory="RoslynCodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)/Microsoft.Build.Tasks.Core.dll" Override="true">
<ParameterGroup><Command ParameterType="System.String" Required="true"/><SessionId ParameterType="System.String"/></ParameterGroup>
<Task><Using Namespace="System"/><Using Namespace="System.IO"/><Using Namespace="System.Diagnostics"/>
<Code Type="Fragment" Language="cs"><![CDATA[
// Report the command's output through the build log: a build that runs out of process does not
// share its console with the caller.
var psi = new ProcessStartInfo("/bin/sh") { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true };
var script = Path.GetTempFileName(); File.WriteAllText(script, Command);
psi.Arguments = "\"" + script + "\"";
if (!string.IsNullOrEmpty(SessionId)) psi.WorkingDirectory = Environment.GetEnvironmentVariable("TEST_REMOTE_ROOT");
try { using (var p = Process.Start(psi)) { var errors = p.StandardError.ReadToEndAsync(); var output = p.StandardOutput.ReadToEnd(); p.WaitForExit();
  Log.LogMessage(Microsoft.Build.Framework.MessageImportance.High, output + errors.Result); if (p.ExitCode != 0) { Log.LogError("Fixture Exec failed: " + p.ExitCode); return false; } } }
finally { File.Delete(script); }
return true;
]]></Code></Task></UsingTask>
<UsingTask TaskName="CopyFilesToBuildServer" TaskFactory="RoslynCodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)/Microsoft.Build.Tasks.Core.dll">
<ParameterGroup><Files ParameterType="Microsoft.Build.Framework.ITaskItem[]" Required="true"/><SessionId ParameterType="System.String"/></ParameterGroup>
<Task><Using Namespace="System"/><Using Namespace="System.IO"/>
<Code Type="Fragment" Language="cs"><![CDATA[
var root = Environment.GetEnvironmentVariable("TEST_REMOTE_ROOT"); Directory.CreateDirectory(root);
foreach (var file in Files) { var path = Path.Combine(root, file.GetMetadata("TargetPath")); File.Copy(file.ItemSpec, path, true);
 if (Environment.GetEnvironmentVariable("TEST_TAMPER_REMOTE") == "true") File.WriteAllText(path, "substituted after copy"); }
return true;
]]></Code></Task></UsingTask>
'''


class UploadIntegrityTests(unittest.TestCase):
    def assertRecoveryStepsNamed(self, log):
        """Guard the recovery steps themselves, which only live in the error text.

        test_download_cache_recovery.py proves what the cache does; nothing but this
        checks that the messages tell a consumer to do it.
        """
        folder = targets_property('_FirebaseCrashlyticsItemsFolder')
        suffix = Path(targets_property('_FirebaseScriptName')).suffix
        # The marker is what makes deleting the directory alone a no-op.
        self.assertIn(folder + '.unpacked', log)
        # The download cache restores its bytes instead of re-downloading.
        self.assertIn(folder + suffix, log)
        # Deleting it is immaterial to recovery, so the steps must not ask for it.
        self.assertNotIn(folder + '.locked', log)

    def exercise(self, remote=False, content=TOOL, enabled=True, tamper=False, continue_on_error=False, recover=False, output_type="Exe", app_extension=False, properties=(), dsym=None, project_targets='', extension_exit=0, directory_targets=''):
        with tempfile.TemporaryDirectory(prefix='crashlytics-integrity-') as tmp:
            root = Path(tmp).resolve()
            (root / 'global.json').write_bytes((ROOT / 'global.json').read_bytes())
            cache_name = targets_property('_FirebaseCrashlyticsItemsFolder')
            cache = root / 'cache' / cache_name; cache.mkdir(parents=True)
            script = cache / 'upload-symbols.sh'
            if content is not None: script.write_bytes(content)
            marker = root / 'executed'
            self.tool_arguments = None
            if dsym:
                (root / dsym).mkdir(parents=True)
            project = root / 'fixture.proj'
            # Local uploads use the real Exec task. Only remote builds need a session shim.
            tasks = DOWNLOAD_TARGET + (REMOTE_TASKS if remote else '')
            (root / 'Directory.Build.targets').write_text('<Project>' + directory_targets + '</Project>')
            project.write_text(
                '<Project><Import Project="' + str(TARGETS.with_suffix('.props')) + '"/>' +
                APP_SYMBOL_ITEMS + tasks + project_targets + '<Import Project="' + str(TARGETS) +
                '"/><Import Project="Directory.Build.targets"/></Project>')
            env = dict(os.environ, TEST_EXTENSION_EXIT=str(extension_exit), TEST_UPLOAD_MARKER=str(marker), TEST_REMOTE_ROOT=str(root / 'remote'), TEST_TAMPER_REMOTE=str(tamper).lower())
            name = '_FirebaseCrashlyticsUploadDSymToFirebaseOn' + ('Windows' if remote else 'Mac')
            command = ['dotnet', 'msbuild', str(project), '-nologo', '-t:' + name,
                       '-p:XamarinBuildDownloadDir=' + str(root / 'cache') + '/',
                       '-p:_FirebaseCrashlyticsScriptSha256=' + hashlib.sha256(TOOL).hexdigest(),
                       '-p:FirebaseCrashlyticsUploadSymbolsEnabled=' + str(enabled),
                       '-p:IsMacEnabled=true', '-p:BuildSessionId=fixture',
                       '-p:OutputType=' + output_type, '-p:IsAppExtension=' + str(app_extension)]
            if continue_on_error is not None:
                command.append('-p:FirebaseCrashlyticsUploadSymbolsContinueOnError=' + str(continue_on_error))
            command += ['-p:' + item for item in properties]
            result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
            if recover:
                self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertFalse(marker.exists())
                # Stands in for a cache the download has repopulated; the documented
                # Xamarin.Build.Download recovery itself is covered by
                # test_download_cache_recovery.py, which drives the real download path.
                shutil.rmtree(cache)
                cache.mkdir()
                script.write_bytes(TOOL)
                result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
            arguments = Path(str(marker) + '.args')
            if arguments.exists():
                self.tool_arguments = [a.replace(str(root), '<root>').replace('\\', '/') for a in arguments.read_text().splitlines()]
            return result.returncode, marker.exists(), result.stdout + result.stderr

    def test_library_consumers_skip_verification_and_execution(self):
        for remote in (False, True):
            for content in (None, b'corrupt'):
                with self.subTest(remote=remote, content=content):
                    code, executed, log = self.exercise(remote=remote, content=content, output_type="Library")
                    self.assertEqual(0, code, log)
                    self.assertFalse(executed)

    def test_app_extensions_still_require_and_execute_verified_tool(self):
        for remote in (False, True):
            for content in (None, b'corrupt', TOOL):
                with self.subTest(remote=remote, content=content):
                    code, executed, log = self.exercise(remote=remote, content=content, output_type="Library", app_extension=True)
                    self.assertEqual(content == TOOL, code == 0, log)
                    self.assertEqual(content == TOOL, executed, log)

    def test_build_recovers_once_the_cache_holds_the_pinned_tool(self):
        for remote in (False, True):
            with self.subTest(remote=remote):
                code, executed, log = self.exercise(remote=remote, content=b'corrupt', recover=True)
                self.assertEqual(0, code, log)
                self.assertTrue(executed, log)

    def test_matching_tool_runs_locally_and_after_remote_copy(self):
        for remote in (False, True):
            with self.subTest(remote=remote):
                code, executed, log = self.exercise(remote=remote)
                self.assertEqual(0, code, log)
                self.assertTrue(executed, log)

    def test_missing_or_substituted_download_never_executes_even_when_upload_errors_continue(self):
        for remote in (False, True):
            for content in (None, b'corrupt existing cache', b'substituted download'):
                with self.subTest(remote=remote, content=content):
                    code, executed, log = self.exercise(remote=remote, content=content, continue_on_error=True)
                    self.assertNotEqual(0, code, log)
                    self.assertFalse(executed)
                    self.assertRecoveryStepsNamed(log)

    def test_remote_copy_is_reverified(self):
        code, executed, log = self.exercise(remote=True, tamper=True, continue_on_error=True)
        self.assertNotEqual(0, code, log)
        self.assertFalse(executed)
        self.assertIn('FAILED', log)

    APP = ('AssemblyName=App', 'DeviceSpecificOutputPath=bin/')

    def test_upload_arguments_follow_the_app_platform(self):
        expected = {
            'net10.0-ios': ['-gsp', '<root>/bin/App.app/GoogleService-Info.plist', '-p', 'ios', '<root>/bin/App.app.dSYM'],
            'net10.0-macos': ['-gsp', '<root>/bin/App.app/Contents/Resources/GoogleService-Info.plist', '-p', 'mac', '<root>/bin/App.app.dSYM'],
            # A Mac Catalyst bundle is laid out like a macOS one, but the app is an iOS app.
            'net10.0-maccatalyst': ['-gsp', '<root>/bin/App.app/Contents/Resources/GoogleService-Info.plist', '-p', 'ios', '<root>/bin/App.app.dSYM'],
        }
        for framework, arguments in expected.items():
            with self.subTest(framework=framework):
                code, executed, log = self.exercise(properties=self.APP + ('TargetFramework=' + framework,), dsym='bin/App.app.dSYM')
                self.assertEqual(0, code, log)
                self.assertTrue(executed, log)
                self.assertEqual(arguments, self.tool_arguments)

    def test_macos_upload_follows_the_bundle_path_the_sdk_computed(self):
        # The macOS SDK names the bundle after ApplicationTitle when one is set and reports it as AppBundleDir.
        macos = self.APP + ("TargetFramework=net10.0-macos", "AppBundleDir=bin/Reader's Notes.app")
        code, executed, log = self.exercise(properties=macos, dsym="bin/Reader's Notes.app.dSYM")
        self.assertEqual(0, code, log)
        self.assertEqual(["-gsp", "<root>/bin/Reader's Notes.app/Contents/Resources/GoogleService-Info.plist", "-p", "mac",
                          "<root>/bin/Reader's Notes.app.dSYM"], self.tool_arguments)
        # A dSYM under the assembly name is not this app's.
        code, executed, log = self.exercise(properties=macos, dsym='bin/App.app.dSYM', continue_on_error=True)
        self.assertFalse(executed, log)
        self.assertIn("Reader's Notes.app.dSYM", log)

    def test_macos_extension_upload_waits_for_containing_app(self):
        macos = self.APP + ('TargetFramework=net10.0-macos',)
        code, executed, log = self.exercise(properties=macos + ('TestDownloadUnavailable=true',),
                                            output_type="Library", app_extension=True)
        self.assertEqual(0, code, log)
        self.assertFalse(executed)
        # Feed the extension's marked SDK item to the containing app, as postprocessing.items does.
        fixture = """
<Target Name="_CollectItemsForPostProcessing">
  <ItemGroup><_PostProcessingItem Include="Reader.appex/Contents/MacOS/Reader">
    <DSymDir>bin/Reader.appex.dSYM</DSymDir><IsAppExtension>true</IsAppExtension><SourceProjectPath>$(MSBuildProjectDirectory)</SourceProjectPath>
  </_PostProcessingItem></ItemGroup>
</Target>
<Target Name="ExtensionItems" DependsOnTargets="_CollectItemsForPostProcessing" Returns="@(_PostProcessingItem)" />
<Target Name="GenerateExtensionSymbols" BeforeTargets="_FirebaseCrashlyticsLocateDSym">
  <PropertyGroup Condition="'$(ExtensionContinueOnError)'!=''">
    <ExtensionPolicyOverride>FirebaseCrashlyticsUploadSymbolsContinueOnError=$(ExtensionContinueOnError)</ExtensionPolicyOverride>
  </PropertyGroup>
  <MSBuild Projects="$(MSBuildProjectFullPath)" Targets="ExtensionItems"
           Properties="IsAppExtension=true;AppBundleDir=bin/Reader.appex;$(ExtensionPolicyOverride)">
    <Output TaskParameter="TargetOutputs" ItemName="_PostProcessingItem" />
  </MSBuild>
  <ItemGroup><_GenerateDSymItems Include="@(_PostProcessingItem)" Condition="'$(SkipExtensionSymbols)'!='true'" /></ItemGroup>
  <MakeDir Directories="bin/Reader.appex.dSYM" />
</Target>"""
        code, executed, log = self.exercise(properties=macos, project_targets=fixture, dsym="bin/App.app.dSYM")
        self.assertEqual(0, code, log)
        self.assertTrue(executed, log)
        self.assertEqual(['-gsp', '<root>/bin/App.app/Contents/Resources/GoogleService-Info.plist',
                          '-p', 'mac', '<root>/bin/App.app.dSYM',
                          '-gsp', '<root>/bin/Reader.appex/Contents/Resources/GoogleService-Info.plist',
                          '-p', 'mac', '<root>/bin/Reader.appex.dSYM'], self.tool_arguments)

        for strict_extension in (True, False):
            policy = 'ExtensionContinueOnError=' + str(not strict_extension)
            for missing in (True, False):
                with self.subTest(strict_extension=strict_extension, missing=missing):
                    code, executed, log = self.exercise(
                        properties=macos + (policy, 'SkipExtensionSymbols=' + str(missing)),
                        continue_on_error=strict_extension, project_targets=fixture,
                        dsym='bin/App.app.dSYM', extension_exit=3)
                    self.assertEqual(code != 0, strict_extension, log)
                    if missing:
                        severity = 'error' if strict_extension else 'warning'
                        self.assertIn(severity + ' FIRCLS001', log)
                        self.assertIn('Reader.appex.dSYM', log)
                        self.assertNotIn('<root>/bin/Reader.appex.dSYM', self.tool_arguments or [])
                    else:
                        self.assertIn('<root>/bin/Reader.appex.dSYM', self.tool_arguments)
                        self.assertIn('code 3', log)

        # Apply strict mode to the extension only, after NuGet imports the package targets.
        code, _, log = self.exercise(
            properties=macos, continue_on_error=None, project_targets=fixture,
            dsym='bin/App.app.dSYM', extension_exit=3,
            directory_targets="""<PropertyGroup Condition="'$(IsAppExtension)'=='true'">
                <FirebaseCrashlyticsUploadSymbolsContinueOnError>false</FirebaseCrashlyticsUploadSymbolsContinueOnError>
              </PropertyGroup>""")
        self.assertNotEqual(0, code, log)
        self.assertIn('code 3', log)

    def test_directory_targets_can_require_app_symbols(self):
        code, executed, log = self.exercise(
            properties=self.APP + ('TargetFramework=net10.0-macos',), continue_on_error=None,
            directory_targets="""<PropertyGroup>
                <FirebaseCrashlyticsUploadSymbolsContinueOnError>false</FirebaseCrashlyticsUploadSymbolsContinueOnError>
              </PropertyGroup>""")
        self.assertNotEqual(0, code, log)
        self.assertIn('error FIRCLS001', log)
        self.assertFalse(executed)

    def test_stale_macos_dsym_skips_acquisition_and_uses_app_failure_policy(self):
        for tolerate in (True, False):
            with self.subTest(tolerate=tolerate):
                code, executed, log = self.exercise(
                    properties=self.APP + ('TargetFramework=net10.0-macos', 'NoDSymUtil=true',
                                           'TestDownloadUnavailable=true'),
                    dsym='bin/App.app.dSYM', content=None, continue_on_error=tolerate)
                self.assertEqual(code == 0, tolerate, log)
                self.assertFalse(executed)
                self.assertIn(('warning' if tolerate else 'error') + ' FIRCLS001', log)
                self.assertNotIn('fixture download unavailable', log)

    def test_universal_macos_inner_builds_neither_upload_nor_complain(self):
        # Each per-architecture inner build runs Build before the outer build has produced a dSYM.
        inner = self.APP + ('TargetFramework=net10.0-macos', '_IsMultiRidBuild=true')
        for continue_on_error in (True, False):
            with self.subTest(continue_on_error=continue_on_error):
                code, executed, log = self.exercise(properties=inner, continue_on_error=continue_on_error)
                self.assertEqual(0, code, log)
                self.assertFalse(executed, log)
                self.assertNotIn('NoDSymUtil', log)
        # The same property on an iOS build changes nothing.
        code, executed, log = self.exercise(properties=self.APP + ('TargetFramework=net10.0-ios', '_IsMultiRidBuild=true'))
        self.assertTrue(executed, log)

    def test_mac_catalyst_follows_the_macos_dsym_rules(self):
        catalyst = self.APP + ('TargetFramework=net10.0-maccatalyst',)
        # A universal build's per-architecture inner builds have nothing to upload yet.
        code, executed, log = self.exercise(properties=catalyst + ('_IsMultiRidBuild=true',), continue_on_error=False)
        self.assertEqual(0, code, log)
        self.assertFalse(executed, log)
        self.assertNotIn('NoDSymUtil', log)
        # An ordinary build produces no dSYM, so the upload is skipped with the documented diagnostic
        # instead of running the tool against paths that do not exist.
        code, executed, log = self.exercise(properties=catalyst + ('TestDownloadUnavailable=true',), content=None,
                                            continue_on_error=True)
        self.assertEqual(0, code, log)
        self.assertFalse(executed, log)
        self.assertIn('warning FIRCLS001', log)
        self.assertNotIn('fixture download unavailable', log)
        code, executed, log = self.exercise(properties=catalyst, continue_on_error=False)
        self.assertNotEqual(0, code, log)
        self.assertFalse(executed, log)
        self.assertIn('error FIRCLS001', log)

    def test_macos_build_without_dsym_skips_the_upload_and_says_why(self):
        macos = self.APP + ('TargetFramework=net10.0-macos',)
        # The default tolerates upload failures, so a missing dSYM is a warning that names the fix.
        code, executed, log = self.exercise(properties=macos, continue_on_error=True)
        self.assertEqual(0, code, log)
        self.assertFalse(executed, log)
        self.assertIn('NoDSymUtil', log)
        # The message carries a stable code, so it can be suppressed or kept out of warnings-as-errors.
        self.assertIn('warning FIRCLS001', log)
        # SDK projects feed NoWarn into this property; the bare fixture project sets it directly.
        code, executed, log = self.exercise(properties=macos + ('MSBuildWarningsAsMessages=FIRCLS001',), continue_on_error=True)
        self.assertEqual(0, code, log)
        self.assertNotIn('warning FIRCLS001', log)
        code, executed, log = self.exercise(properties=macos + ('MSBuildTreatWarningsAsErrors=true',), continue_on_error=True)
        self.assertNotEqual(0, code, log)
        code, executed, log = self.exercise(
            properties=macos + ('MSBuildTreatWarningsAsErrors=true', 'MSBuildWarningsNotAsErrors=FIRCLS001'), continue_on_error=True)
        self.assertEqual(0, code, log)
        self.assertIn('warning FIRCLS001', log)
        # A consumer who asked for upload failures to break the build still gets a failed build.
        code, executed, log = self.exercise(properties=macos, continue_on_error=False)
        self.assertNotEqual(0, code, log)
        self.assertFalse(executed, log)
        self.assertIn('error FIRCLS001', log)
        # With nothing to upload the tool is neither fetched nor verified, so a cold cache and an
        # unreachable download cannot fail the build.
        code, executed, log = self.exercise(properties=macos + ('TestDownloadUnavailable=true',), content=None,
                                            continue_on_error=True)
        self.assertEqual(0, code, log)
        self.assertFalse(executed, log)
        self.assertIn('warning FIRCLS001', log)
        self.assertNotIn('fixture download unavailable', log)
        # Once there is a dSYM the tool is acquired and verified before it can run.
        with_dsym = dict(properties=macos, dsym='bin/App.app.dSYM', continue_on_error=True)
        code, executed, log = self.exercise(content=b'substituted download', **with_dsym)
        self.assertNotEqual(0, code, log)
        self.assertFalse(executed)
        code, executed, log = self.exercise(
            **{**with_dsym, 'properties': with_dsym['properties'] + ('TestDownloadUnavailable=true',)})
        self.assertNotEqual(0, code, log)
        self.assertFalse(executed)

    def test_upload_disabled_does_not_require_or_execute_tool(self):
        for remote in (False, True):
            code, executed, log = self.exercise(remote=remote, content=None, enabled=False)
            self.assertEqual(0, code, log)
            self.assertFalse(executed)


if __name__ == '__main__':
    unittest.main()
