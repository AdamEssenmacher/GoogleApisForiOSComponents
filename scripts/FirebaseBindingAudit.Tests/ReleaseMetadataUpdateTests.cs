using System.Reflection;
using System.Security.Cryptography;
using System.Xml.Linq;
using FirebaseBindingAudit;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Xunit;

public class ReleaseMetadataUpdateTests
{
    // Execute the production Cake transforms and archive verifier with only the
    // filesystem/logging aliases stubbed. No vendor downloads or Apple SDK needed.
    static readonly Lazy<Type> Helpers = new(CompileHelpers);

    static string RepositoryRoot()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
            if (File.Exists(Path.Combine(dir.FullName, "firebase_release.cake"))) return dir.FullName;
        throw new InvalidOperationException("Repository root not found");
    }

    static Type CompileHelpers()
    {
        CompilationUnitSyntax Parse(string file) => CSharpSyntaxTree.ParseText(
            File.ReadAllText(Path.Combine(RepositoryRoot(), file)),
            new CSharpParseOptions(kind: SourceCodeKind.Script)).GetCompilationUnitRoot();
        var release = Parse("firebase_release.cake");
        var downloads = Parse("custom_externals_download.cake");
        string Method(CompilationUnitSyntax root, string name) => root.Members.OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == name)
            .WithModifiers(SyntaxFactory.TokenList(SyntaxFactory.Token(SyntaxKind.PublicKeyword), SyntaxFactory.Token(SyntaxKind.StaticKeyword)))
            .NormalizeWhitespace().ToFullString();
        string Class(CompilationUnitSyntax root, string name) => root.Members.OfType<ClassDeclarationSyntax>()
            .Single(c => c.Identifier.ValueText == name)
            .WithModifiers(SyntaxFactory.TokenList(SyntaxFactory.Token(SyntaxKind.PublicKeyword)))
            .NormalizeWhitespace().ToFullString();
        var source = """
            using System;
            using System.IO;
            using System.Collections.Generic;
            using System.Linq;
            using System.Text.Json;
            using System.Text.RegularExpressions;
            """ + Class(release, "FirebaseReleaseDownloadInfo") + Class(release, "FirebaseReleaseNativeMetadata")
                + Class(downloads, "ExternalDownloadSource") + """
            public record FilePath(string FullPath);
            public static class CakeHelpers {
              public static void Information(string message) { }
            """ + Method(release, "UpdateFirebaseReleaseExternalDownloadsCake")
                + Method(release, "ReplaceFirebaseReleasePackageReferenceVersion")
                + Method(release, "UpdateFirebaseReleaseTargetsFile")
                + Method(release, "ResolveFirebaseNativeReleaseVersion")
                + string.Concat(new[] {
                    "KeepFirebaseReleaseBindingRevision", "ReplaceFirebaseReleaseVersion", "ReplaceFirebaseReleaseArtifactVersion",
                    "ReplaceFirebaseReleaseXmlElement", "ReplaceFirebaseReleasePackageVersion",
                    "UpdateFirebaseReleaseBindingSurfaceCoverageManifest", "UpdateFirebaseReleaseNativeReferences",
                    "GetFirebaseReleaseFrameworkNameFromInclude", "UpdateFirebaseReleaseNativeReferenceElement",
                    "UpdateFirebaseReleaseMacOSNativeReferenceElement", "ReadFirebaseReleaseNativeReferenceTokens",
                    "MergeFirebaseReleaseNativeMetadataTokens", "SetFirebaseReleaseNativeReferenceElementValue",
                    "ReadFirebaseReleasePodSpecNativeMetadata", "AddFirebaseReleaseNativeMetadataFromPlatformElement",
                    "AddFirebaseReleaseNativeMetadataFromElement", "AddFirebaseReleaseJsonStringOrArray",
                    "AddFirebaseReleaseLibraries", "GetFirebaseReleaseJsonStringOrArrayValues",
                    "SplitFirebaseReleaseNativeMetadataTokens", "AddFirebaseReleaseXcconfigLinkerFlags",
                    "NormalizeFirebaseReleaseLinkerToken", "RemoveFirebaseReleasePodFrameworkReferences",
                    "AddFirebaseReleaseUniqueToken" }.Select(name => Method(release, name)))
                + Method(downloads, "VerifyArchiveHash") + """
              static Dictionary<string, FirebaseReleaseNativeMetadata> Frameworks(string framework, string[] frameworks) =>
                frameworks == null ? null : new Dictionary<string, FirebaseReleaseNativeMetadata> {
                  [framework] = new FirebaseReleaseNativeMetadata { FrameworkName = framework, Frameworks = frameworks.ToList() }
                };
              public static string UpdateFrameworks(string text, string framework, string[] from, string[] target, string[] fromMacOS, string[] targetMacOS) =>
                UpdateFirebaseReleaseNativeReferences(text, Frameworks(framework, from), Frameworks(framework, target),
                  Frameworks(framework, fromMacOS), Frameworks(framework, targetMacOS));
              public static string PodSpecMetadata(string json, string platform) {
                var metadata = ReadFirebaseReleasePodSpecNativeMetadata(json, "Fixture", new[] { "Chosen" }, new HashSet<string> { "FirebaseCore" }, platform);
                return string.Join(" ", metadata.Frameworks) + " | " + string.Join(" ", metadata.WeakFrameworks) + " | " + string.Join(" ", metadata.LinkerFlags);
              }
              public static string UpdateDownload(string text, string version, string key, string hash) =>
                UpdateFirebaseReleaseExternalDownloadsCake(text, new Dictionary<string, FirebaseReleaseDownloadInfo> {
                  ["FirebaseAnalytics"] = new FirebaseReleaseDownloadInfo { Id="FirebaseAnalytics", Version=version, ArchiveKey=key, ExpectedSha256=hash }
                });
              public static void VerifyFile(string path, string hash) =>
                VerifyArchiveHash(new ExternalDownloadSource("Fixture", "1.0.0", "key", expectedSha256: hash), new FilePath(path));
            }
            """;
        var references = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!).Split(Path.PathSeparator)
            .Select(p => MetadataReference.CreateFromFile(p));
        var compilation = CSharpCompilation.Create("CakeHelpers" + Guid.NewGuid().ToString("N"),
            [CSharpSyntaxTree.ParseText(source)], references,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        using var output = new MemoryStream();
        var result = compilation.Emit(output);
        Assert.True(result.Success, string.Join("\n", result.Diagnostics));
        return Assembly.Load(output.ToArray()).GetType("CakeHelpers")!;
    }

    static object? Invoke(string name, params object?[] args)
    {
        try { return Helpers.Value.GetMethod(name)!.Invoke(null, args); }
        catch (TargetInvocationException e) when (e.InnerException is not null) { throw e.InnerException; }
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void SurfaceHostRequestsEachPackagesOwnVersionForTargetAndExtraPackages(bool macOS)
    {
        var root = RepositoryRoot();
        var config = ConfigurationLoader.Load(Path.Combine(root, "scripts", "firebase-binding-audit.json"));
        var manifest = BindingSurfaceCoverageManifestLoader.Load(
            Path.Combine(root, "tests", "E2E", "Firebase.Foundation", "binding-surface-coverage.json"));
        // The macOS host takes its own path through the builder's package versions, so both are checked.
        // These are the views the E2E runner asks for by platform id.
        var builder = new BindingSurfaceCoverageBuilder(config, BindingSourcePlatform.FromId(macOS ? "macos" : "ios"));
        var document = builder.Build(root, manifest, "all");
        Assert.Equal(macOS, builder.SkippedTargets.Count > 0);
        Assert.Equal(
            manifest.Targets.Select(target => target.Id).Except(builder.SkippedTargets).Order(StringComparer.Ordinal),
            document.Targets.Select(target => target.Id).Order(StringComparer.Ordinal));

        // Each generated reference must name the version its own project packs, because that is the
        // version that gets published. The release number is not a stand-in for it.
        var packedVersions = Directory
            .EnumerateFiles(Path.Combine(root, "source", "Firebase"), "*.csproj", SearchOption.AllDirectories)
            .Select(XDocument.Load)
            .Where(project => project.Descendants("PackageId").Any())
            .ToDictionary(
                project => project.Descendants("PackageId").Single().Value,
                project => project.Descendants("PackageVersion").Single().Value);
        var references = document.Targets
            .SelectMany(target => target.RequiredPackages.Select(package => (Target: target.Id, package.Id, package.Version)))
            .ToList();
        Assert.Contains(references, reference => reference.Id != manifest.Targets.Single(t => t.Id == reference.Target).PackageId);

        // The hosts reference these four in every run, so each is handed over at its own project's
        // version whichever targets are selected.
        string[] hostPackages =
        [
            "AdamE.Firebase.iOS.Analytics", "AdamE.Firebase.iOS.Core", "AdamE.Firebase.iOS.Installations",
            "AdamE.Google.iOS.GoogleAppMeasurement"
        ];
        var hostVersions = Directory
            .EnumerateFiles(Path.Combine(root, "source"), "*.csproj", SearchOption.AllDirectories)
            .Select(static project => XDocument.Load(project))
            .Where(static project => project.Descendants("PackageId").Any())
            .ToDictionary(
                static project => project.Descendants("PackageId").First().Value,
                static project => project.Descendants("PackageVersion").First().Value);
        var singleTarget = new BindingSurfaceCoverageBuilder(config, BindingSourcePlatform.FromId(macOS ? "macos" : "ios"));
        singleTarget.Build(root, manifest, "Auth");
        foreach (var hostBuilder in new[] { builder, singleTarget })
        {
            Assert.Equal(hostPackages, hostBuilder.HostBasePackages.Select(static package => package.Id));
            Assert.All(hostBuilder.HostBasePackages, package => Assert.Equal(hostVersions[package.Id], package.Version));
        }

        // AppCheck's reCAPTCHA helper is compiled for iOS only, so only the iOS inventory lists it.
        var recaptchaHelper = document.Targets.Single(target => target.Id == "AppCheck").Surfaces.Any(surface =>
            surface.RuntimeTypeName == "Firebase.AppCheck.RecaptchaProvider" && surface.MemberName == "Create");
        Assert.Equal(!macOS, recaptchaHelper);
        foreach (var reference in references)
        {
            Assert.True(packedVersions.TryGetValue(reference.Id, out var packed),
                $"{reference.Target}: no project under source/Firebase packs {reference.Id}");
            Assert.True(packed == reference.Version,
                $"{reference.Target}: references {reference.Id} {reference.Version}, but its project packs {packed}");
        }
    }

    [Fact]
    public void CrashlyticsToolPinAndDigestUpdateTogether()
    {
        var text = "<Project><_FirebaseCrashlyticsAssemblyName>Firebase.Crashlytics, Version=12.14.0, Culture=neutral</_FirebaseCrashlyticsAssemblyName>"
            + "<_FirebaseCrashlyticsItemsFolder>FCrshlytcs-12.14.0</_FirebaseCrashlyticsItemsFolder>"
            + "<_FirebaseCrashlyticsScriptSha256>" + new string('a', 64) + "</_FirebaseCrashlyticsScriptSha256>"
            + "<Url>https://raw.githubusercontent.com/firebase/firebase-ios-sdk/old/Crashlytics/upload-symbols</Url></Project>";
        var hash = new string('b', 64);
        var updated = (string)Invoke("UpdateFirebaseReleaseTargetsFile", text, "12.15.0", "new", hash)!;
        var xml = XDocument.Parse(updated);
        Assert.Equal(hash, xml.Descendants("_FirebaseCrashlyticsScriptSha256").Single().Value);
        Assert.Contains("/new/Crashlytics/upload-symbols", updated);
        Assert.Contains("FCrshlytcs-12.15.0", updated);
        Assert.Equal(updated, Invoke("UpdateFirebaseReleaseTargetsFile", updated, "12.15.0", "new", hash));
        Assert.Throws<Exception>(() => Invoke("UpdateFirebaseReleaseTargetsFile", text, "12.15.0", "new", "bad"));
        Assert.Throws<Exception>(() => Invoke("UpdateFirebaseReleaseTargetsFile", "<Project/>", "12.15.0", "new", hash));
    }

    [Theory]
    [InlineData("Firebase", "12.19.3")]
    [InlineData("Firebase/AppDistribution", "12.19.3")]
    [InlineData("FirebaseCore", "12.19.3")]
    [InlineData("FirebaseFirestore", "12.19.3")]
    [InlineData("FirebaseFirestoreInternal", "12.19.3")]
    [InlineData("FirebaseCoreInternal", "12.19.0")]
    [InlineData("FirebaseCoreExtension", "12.19.0")]
    [InlineData("FirebaseSharedSwift", "12.19.0")]
    [InlineData("FirebaseAnalytics", "12.19.0")]
    [InlineData("GoogleAppMeasurement", "12.19.0")]
    [InlineData("FirebaseSessions", "12.19.0")]
    public void SecurityPatch_UsesOnlyPublishedNativeVersions(string pod, string expected)
    {
        Assert.Equal(expected, Invoke("ResolveFirebaseNativeReleaseVersion", pod, "12.19.3"));
        // A normal minor release retains uniform native version selection.
        Assert.Equal("12.18.0", Invoke("ResolveFirebaseNativeReleaseVersion", pod, "12.18.0"));
    }

    [Fact]
    public void BindingRevisionStaysWhileTheNativeVersionIsUnchanged()
    {
        const string cake = "Artifact FIREBASE_CORE_ARTIFACT = new Artifact (\"Firebase.Core\", \"12.19.3.2\", \"15.0\");";
        const string project = "<Project><PropertyGroup><AssemblyVersion>12.19.3.2</AssemblyVersion><PackageVersion>12.19.3.2</PackageVersion></PropertyGroup>"
            + "<ItemGroup><PackageReference Include=\"AdamE.Google.iOS.GoogleAppMeasurement\" Version=\"[12.19.3.2]\"/></ItemGroup></Project>";
        const string manifest = "{ \"id\": \"AdamE.Firebase.iOS.Core\",\n  \"version\": \"12.19.3.2\" }";

        string Cake(string version) => (string)Invoke("ReplaceFirebaseReleaseArtifactVersion", cake, "FIREBASE_CORE_ARTIFACT", version)!;
        string Project(string version)
        {
            var text = (string)Invoke("ReplaceFirebaseReleaseXmlElement", project, "AssemblyVersion", version)!;
            text = (string)Invoke("ReplaceFirebaseReleasePackageVersion", text, version)!;
            return (string)Invoke("ReplaceFirebaseReleasePackageReferenceVersion", text, "AdamE.Google.iOS.GoogleAppMeasurement", version)!;
        }
        string Manifest(string version) => (string)Invoke("UpdateFirebaseReleaseBindingSurfaceCoverageManifest", manifest, version)!;

        // The same native version: nothing is drift, and the revision is not stripped.
        Assert.Equal(cake, Cake("12.19.3"));
        Assert.Equal(project, Project("12.19.3"));
        Assert.Equal(manifest, Manifest("12.19.3"));

        // A new native version starts again without a revision. 12.19.30 is not 12.19.3.
        foreach (var version in new[] { "12.20.0", "12.19.30" })
        {
            Assert.Equal(cake.Replace("12.19.3.2", version), Cake(version));
            Assert.Equal(project.Replace("12.19.3.2", version), Project(version));
            Assert.Equal(manifest.Replace("12.19.3.2", version), Manifest(version));
        }

        Assert.Equal("12.19.3", Invoke("KeepFirebaseReleaseBindingRevision", "12.19.3", "12.19.3"));
        Assert.Equal("12.19.4", Invoke("KeepFirebaseReleaseBindingRevision", "12.19.3.2", "12.19.4"));
    }

    const string MacOSCondition = "Condition=\"$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'macos'\"";

    static string Reference(string metadata, string attributes = "") =>
        $"<ItemGroup>\n  <NativeReference Include=\"..\\externals\\Fixture.xcframework\"{attributes}>\n    <Kind>Framework</Kind>\n{metadata}  </NativeReference>\n</ItemGroup>";

    static string UpdateFrameworks(string text, string[] from, string[] target, string[]? fromMacOS, string[]? targetMacOS) =>
        (string)Invoke("UpdateFrameworks", text, "Fixture", from, target, fromMacOS, targetMacOS)!;

    [Fact]
    public void MacOSMetadataFollowsThePodspecsMacOSSection()
    {
        var text = Reference($"    <Frameworks>Security SafariServices</Frameworks>\n    <Frameworks {MacOSCondition}>Security</Frameworks>\n");

        // Each platform gains and loses only what its own section of the podspec did.
        var updated = UpdateFrameworks(text,
            from: ["Security", "SafariServices"], target: ["SafariServices", "CoreHaptics"],
            fromMacOS: ["Security"], targetMacOS: ["Security", "LocalAuthentication"]);
        Assert.Equal(
            Reference($"    <Frameworks>SafariServices CoreHaptics</Frameworks>\n    <Frameworks {MacOSCondition}>Security LocalAuthentication</Frameworks>\n"),
            updated);

        // Unchanged metadata is not drift, and an emptied macOS element stays to override the shared one.
        Assert.Equal(text, UpdateFrameworks(text, ["Security", "SafariServices"], ["Security", "SafariServices"], ["Security"], ["Security"]));
        Assert.Contains($"<Frameworks {MacOSCondition}></Frameworks>",
            UpdateFrameworks(text, ["Security", "SafariServices"], ["Security", "SafariServices"], ["Security"], []));

        // iOS drops its last framework in one upgrade and gains one in the next. The shared element
        // has to come back above the macOS one, or macOS builds would take the shared value.
        string[] macOS = ["Security"];
        var emptied = UpdateFrameworks(text, ["Security", "SafariServices"], [], macOS, macOS);
        Assert.Equal(Reference($"    <Frameworks {MacOSCondition}>Security</Frameworks>\n"), emptied);
        Assert.Equal(
            Reference($"    <Frameworks>UIKit</Frameworks>\n    <Frameworks {MacOSCondition}>Security</Frameworks>\n"),
            UpdateFrameworks(emptied, [], ["UIKit"], macOS, macOS));
        var reversed = Reference($"    <Frameworks {MacOSCondition}>Security</Frameworks>\n    <Frameworks>UIKit</Frameworks>\n");
        Assert.Contains("before the shared one", Assert.Throws<Exception>(() => UpdateFrameworks(reversed, ["UIKit"], ["UIKit"], macOS, macOS)).Message);

        // A macOS element that fell behind the podspec is drift even when nothing changed between versions.
        Assert.Contains($"<Frameworks {MacOSCondition}>Security Network</Frameworks>",
            UpdateFrameworks(text, ["Security", "SafariServices"], ["Security", "SafariServices"], ["Security", "Network"], ["Security", "Network"]));
    }

    [Fact]
    public void MacOSChangeWithNoMacOSElementStopsForAHandEdit()
    {
        var text = Reference("    <Frameworks>Security UIKit</Frameworks>\n");
        string[] ios = ["Security", "UIKit"];

        // The shared element already covers macOS.
        Assert.Equal(text, UpdateFrameworks(text, ios, ios, ["Security"], ["Security"]));

        // macOS gains a framework iOS does not link, or drops one iOS still links.
        var gained = Assert.Throws<Exception>(() => UpdateFrameworks(text, ios, ios, ["Security"], ["Security", "AppKit"]));
        Assert.Contains("Fixture <Frameworks> differs on macOS (macOS needs AppKit)", gained.Message);
        var dropped = Assert.Throws<Exception>(() => UpdateFrameworks(text, ios, ios, ["Security", "UIKit"], ["Security"]));
        Assert.Contains("macOS no longer uses UIKit", dropped.Message);

        // iOS gains a framework macOS does not have, which the shared element would hand to macOS too.
        var leaked = Assert.Throws<Exception>(() => UpdateFrameworks(text, ios, ["Security", "UIKit", "CoreTelephony"], ["Security"], ["Security"]));
        Assert.Contains("iOS gains CoreTelephony, which macOS does not use", leaked.Message);
        Assert.Contains("<Frameworks>Security UIKit Network</Frameworks>",
            UpdateFrameworks(text, ios, ["Security", "UIKit", "Network"], ["Security"], ["Security", "Network"]));

        // Neither matters for a project or a reference that is not built for macOS.
        Assert.Equal(text, UpdateFrameworks(text, ios, ios, null, null));
        var iosOnly = Reference("    <Frameworks>Security UIKit</Frameworks>\n",
            " Condition=\"$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) != 'macos'\"");
        Assert.Equal(iosOnly, UpdateFrameworks(iosOnly, ios, ios, ["Security"], ["Security", "AppKit"]));

        // A longer condition that contains the exclusion can still hold on macOS, so it is checked.
        var sometimes = Reference("    <Frameworks>Security UIKit</Frameworks>\n",
            " Condition=\"$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) != 'macos' Or '$(Configuration)' == 'Release'\"");
        Assert.Contains("macOS needs AppKit", Assert.Throws<Exception>(() => UpdateFrameworks(sometimes, ios, ios, ["Security"], ["Security", "AppKit"])).Message);

        // A condition the tooling cannot place is never guessed at.
        foreach (var element in new[]
                 {
                     "<Frameworks Condition=\"'$(Configuration)' == 'Debug'\">Security</Frameworks>",
                     // Ends like the macOS condition, but holds in Debug builds only.
                     "<Frameworks Condition=\"'$(Configuration)' == 'Debug' And $([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'macos'\">Security</Frameworks>",
                     // Clears the shared value on macOS without a closing tag to merge into.
                     $"<Frameworks {MacOSCondition} />",
                 })
        {
            var other = Reference($"    <Frameworks>Security UIKit</Frameworks>\n    {element}\n");
            Assert.Contains("does not understand", Assert.Throws<Exception>(() => UpdateFrameworks(other, ios, ios, ["Security"], ["Security"])).Message);
        }
    }

    [Fact]
    public void PodspecMetadataIsReadForOnePlatformAtATime()
    {
        const string podspec = """
            {
              "frameworks": "Security",
              "ios": { "frameworks": ["UIKit", "FirebaseCore"], "weak_frameworks": "DeviceCheck" },
              "osx": { "frameworks": "AppKit", "libraries": "z" },
              "subspecs": [
                { "name": "Chosen", "osx": { "frameworks": "IOKit" }, "ios": { "libraries": "sqlite3" } },
                { "name": "Other", "frameworks": "CoreTelephony" }
              ]
            }
            """;
        Assert.Equal("Security UIKit | DeviceCheck | -lsqlite3", Invoke("PodSpecMetadata", podspec, "ios"));
        Assert.Equal("Security AppKit IOKit |  | -lz", Invoke("PodSpecMetadata", podspec, "osx"));
    }

    [Theory]
    [InlineData("12.12.0")]
    [InlineData("[12.12.0]")]
    [InlineData("[12.12.0,12.13.0)")]
    public void MeasurementVersionUpdatesKeepTheNativePairExact(string previous)
    {
        var text = $"<Project><ItemGroup><PackageReference Include=\"AdamE.Google.iOS.GoogleAppMeasurement\" Version=\"{previous}\"/>"
            + "<PackageReference Include=\"Other\" Version=\"1.0.0\"/></ItemGroup></Project>";
        foreach (var version in new[] { "12.13.0", "12.14.0" })
        {
            text = (string)Invoke("ReplaceFirebaseReleasePackageReferenceVersion", text, "AdamE.Google.iOS.GoogleAppMeasurement", version)!;
            var refs = XDocument.Parse(text).Descendants("PackageReference").ToArray();
            Assert.Equal($"[{version}]", refs[0].Attribute("Version")!.Value);
            Assert.Equal("1.0.0", refs[1].Attribute("Version")!.Value);
        }
    }

    [Fact]
    public void UnrelatedPackageUpdatesRetainTheirMinimumVersionSemantics()
    {
        var text = "<PackageReference Include=\"Other\" Version=\"1.0.0\"/>";
        var updated = (string)Invoke("ReplaceFirebaseReleasePackageReferenceVersion", text, "Other", "2.0.0")!;
        Assert.Equal("2.0.0", XElement.Parse(updated).Attribute("Version")!.Value);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void ArchiveUpdatesMigrateOrReplaceTheHashTogetherWithCoordinates(bool alreadyPinned)
    {
        var oldHash = new string('a', 64); var newHash = new string('b', 64);
        var text = "{ \"FirebaseAnalytics\", new ExternalDownloadSource (\"FirebaseAnalytics\", \"12.12.0\", \"old-key\""
            + (alreadyPinned ? $", expectedSha256: \"{oldHash}\"" : "") + ") },\n"
            + "{ \"GooglePlaces\", new ExternalDownloadSource (\"GooglePlaces\", \"7.4.0\", \"places-key\") },";
        var updated = (string)Invoke("UpdateDownload", text, "12.13.0", "new-key", newHash)!;
        Assert.Contains($"\"12.13.0\", \"new-key\", expectedSha256: \"{newHash}\"", updated);
        Assert.DoesNotContain(oldHash, updated);
        Assert.DoesNotContain("old-key", updated);
        Assert.Contains("\"GooglePlaces\", \"7.4.0\", \"places-key\"", updated);
        Assert.Equal(updated, Invoke("UpdateDownload", updated, "12.13.0", "new-key", newHash));
    }

    [Fact]
    public void ArchiveUpdaterRejectsMissingHashesAndMissingDeclarations()
    {
        Assert.Contains("invalid archive SHA-256", Assert.Throws<Exception>(() => Invoke("UpdateDownload", "", "12.13.0", "key", "")).Message);
        Assert.Contains("Expected one", Assert.Throws<Exception>(() => Invoke("UpdateDownload", "", "12.13.0", "key", new string('a', 64))).Message);
    }

    [Fact]
    public void ArchiveVerifierAcceptsMatchingBytesAndRejectsCorruption()
    {
        var path = Path.GetTempFileName();
        try
        {
            File.WriteAllText(path, "reviewed archive fixture");
            var hash = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path)));
            Invoke("VerifyFile", path, hash); // Uppercase pins are supported.
            File.AppendAllText(path, "corrupt response");
            Assert.Contains("SHA-256 mismatch", Assert.Throws<Exception>(() => Invoke("VerifyFile", path, hash)).Message);
        }
        finally { File.Delete(path); }
    }
}
