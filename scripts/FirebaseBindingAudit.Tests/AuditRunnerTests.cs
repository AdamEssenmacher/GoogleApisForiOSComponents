using System.Xml.Linq;
using Xunit;

namespace FirebaseBindingAudit.Tests;

public sealed class AuditRunnerTests
{
    [Fact]
    public void ObjectiveCAuditProjectEnablesBindingAtProjectEvaluation()
    {
        var directory = Directory.CreateTempSubdirectory("audit-project-");
        try
        {
            var path = AuditRunner.CreateSwiftBindingProject(directory.FullName, "Fixture", "Fixture.xcframework", "1.2.3");
            var project = XDocument.Load(path).Root!;
            Assert.Equal("SwiftBindings.Sdk/1.2.3", project.Attribute("Sdk")?.Value);
            var properties = project.Element("PropertyGroup")!;
            Assert.Equal("ObjC", properties.Element("SwiftFrameworkType")?.Value);
            Assert.Equal("true", properties.Element("IsBindingProject")?.Value);
        }
        finally
        {
            directory.Delete(recursive: true);
        }
    }

    [Fact]
    public void SwiftCompatibilityHeaderRetryUsesExplicitHeaderScopeAndInstalledSdk()
    {
        var args = AuditRunner.BuildSharpieHeaderArguments("/cache/Storage.framework/Headers/Storage-Swift.h", "/audit/output", "iphoneos27.1", "/audit/frameworks");
        Assert.Equal(new[] { "bind", "--header", "/cache/Storage.framework/Headers/Storage-Swift.h", "--scope", "/cache/Storage.framework/Headers",
            "--namespace", "Storage", "--sdk", "iphoneos27.1", "--output", "/audit/output", "-c", "-x", "objective-c", "-F", "/audit/frameworks" }, args);
        Assert.DoesNotContain("--framework", args);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void RequiredFallbackCannotBeBypassedByDisablingSharpie(bool disabled)
    {
        var target = new AuditTargetDefinition { UseSharpieComparisonFallback = true, PackageId = "Fixture" };
        var finding = AuditRunner.RequiredFallbackFailure(target, "forceFallback", disabled);
        Assert.NotNull(finding);
        Assert.Equal("failure", finding.Severity);
        Assert.Equal(disabled, finding.Message.Contains("explicitly disabled via --disable-sharpie"));
        Assert.Null(AuditRunner.RequiredFallbackFailure(target, "auto", disabled));
        Assert.Null(AuditRunner.RequiredFallbackFailure(target, "off", disabled));
    }

    [Theory]
    [InlineData("forceFallback", true)]
    [InlineData("auto", false)]
    [InlineData("off", false)]
    public void MissingRequiredFallbackIsFailureEvenWithSuccessfulPrimary(string mode, bool required)
    {
        var target = new AuditTargetDefinition { UseSharpieComparisonFallback = true, PackageId = "Fixture" };
        foreach (var run in new SharpieRunResult?[] { null,
            new("failed", null, null, null, null, [], [], "failed"),
            new("inconclusive", null, null, new TargetComparisonResult([], []), null, [], [], null),
            new("succeeded", null, null, null, null, [], [], null) }) {
            Assert.False(AuditRunner.ShouldUseSharpieComparisonFallback(target, mode, false, false, run));
            var finding = AuditRunner.RequiredFallbackFailure(target, mode);
            Assert.Equal(required, finding is not null);
            if (required) Assert.Equal("failure", finding!.Severity);
        }
        var success = new SharpieRunResult("succeeded", null, null, new TargetComparisonResult([], []), null, [], [], null);
        Assert.Equal(required, AuditRunner.ShouldUseSharpieComparisonFallback(target, mode, false, false, success));
        Assert.Null(AuditRunner.RequiredFallbackFailure(new AuditTargetDefinition(), mode));
    }

    [Theory]
    [InlineData("sharpie-fallback", "succeeded", "confirmed", "sharpie-fallback-comparison-source")]
    [InlineData("primary", "succeeded", "confirmed", "sharpie-exact-match")]
    [InlineData("primary", "failed", "low-confidence", "sharpie-failed")]
    public void EnumValueFindingsReceiveComparisonConfidence(string source, string status, string confidence, string confidenceSource)
    {
        var finding = new AuditFinding("enum-value-drift", "failure", "Value changed", "State", "Ready", null,
            "baseline.cs", "generated.cs", ComparisonTypeKey: "State", ComparisonMemberKey: "Ready");
        var comparison = new TargetComparisonResult([finding], []);
        var result = Assert.Single(AuditRunner.AnnotateFindings([finding], true, status, comparison, source));
        Assert.Equal(confidence, result.Confidence);
        Assert.Equal(confidenceSource, result.ConfidenceSource);
    }

    [Theory]
    [InlineData("failed", true, false)]
    [InlineData("inconclusive", false, false)]
    [InlineData("succeeded", false, false)]
    [InlineData("succeeded", true, true)]
    public void ShouldUseSharpieComparisonFallback_EmptyPrimaryRequiresSuccessfulComparison(
        string status, bool hasComparison, bool expected)
    {
        var target = new AuditTargetDefinition { UseSharpieComparisonFallback = true };
        var sharpieRun = new SharpieRunResult(
            Status: status,
            FrameworkPath: null,
            ProcessResult: null,
            Comparison: hasComparison ? new TargetComparisonResult([], []) : null,
            Snapshot: null,
            GeneratedFiles: [],
            WarningFindings: [],
            Message: null);

        Assert.Equal(expected, AuditRunner.ShouldUseSharpieComparisonFallback(
            target, "auto", primaryFailed: false, primaryComparableSurfaceEmpty: true, sharpieRun));
    }

    [Fact]
    public void ShouldUseSharpieComparisonFallback_EmptyPrimaryCannotUseUnavailableFallback()
    {
        var target = new AuditTargetDefinition { UseSharpieComparisonFallback = true };

        Assert.False(AuditRunner.ShouldUseSharpieComparisonFallback(
            target, "forceFallback", primaryFailed: false, primaryComparableSurfaceEmpty: true, sharpieRun: null));
    }

    [Fact]
    public void ShouldUseSharpieComparisonFallback_UsesForceFallbackWhenPrimaryComparisonSucceeded()
    {
        var target = new AuditTargetDefinition
        {
            UseSharpieComparisonFallback = true
        };

        var sharpieRun = new SharpieRunResult(
            Status: "succeeded",
            FrameworkPath: null,
            ProcessResult: null,
            Comparison: new TargetComparisonResult([], []),
            Snapshot: null,
            GeneratedFiles: [],
            WarningFindings: [],
            Message: null);

        var shouldFallback = AuditRunner.ShouldUseSharpieComparisonFallback(
            target,
            sharpieMode: "forceFallback",
            primaryFailed: false,
            primaryComparableSurfaceEmpty: false,
            sharpieRun);

        Assert.True(shouldFallback);
    }

    [Fact]
    public void ShouldUseSharpieComparisonFallback_DoesNotUseAutoWhenPrimaryComparisonSucceeded()
    {
        var target = new AuditTargetDefinition
        {
            UseSharpieComparisonFallback = true
        };

        var sharpieRun = new SharpieRunResult(
            Status: "succeeded",
            FrameworkPath: null,
            ProcessResult: null,
            Comparison: new TargetComparisonResult([], []),
            Snapshot: null,
            GeneratedFiles: [],
            WarningFindings: [],
            Message: null);

        var shouldFallback = AuditRunner.ShouldUseSharpieComparisonFallback(
            target,
            sharpieMode: "auto",
            primaryFailed: false,
            primaryComparableSurfaceEmpty: false,
            sharpieRun);

        Assert.False(shouldFallback);
    }

    [Fact]
    public void StageSharpieFrameworkSlices_LeavesOutAFrameworkWhoseManifestCannotBeRead()
    {
        var root = Directory.CreateTempSubdirectory("sharpie-staging-").FullName;
        try
        {
            var staged = Path.Combine(root, "frameworks");
            var destination = Path.Combine(root, "search");
            const string manifest = """
                <?xml version="1.0" encoding="UTF-8"?>
                <plist version="1.0"><dict><key>AvailableLibraries</key><array><dict>
                <key>LibraryIdentifier</key><string>ios-arm64</string>
                <key>LibraryPath</key><string>{0}.framework</string>
                <key>SupportedPlatform</key><string>ios</string>
                </dict></array></dict></plist>
                """;
            foreach (var name in new[] { "Broken", "Sound" })
            {
                Directory.CreateDirectory(Path.Combine(staged, $"{name}.xcframework", "ios-arm64", $"{name}.framework"));
                File.WriteAllText(Path.Combine(staged, $"{name}.xcframework", "Info.plist"), string.Format(manifest, name));
            }

            // Cut the first manifest off partway, as an interrupted download or build would.
            File.WriteAllText(Path.Combine(staged, "Broken.xcframework", "Info.plist"), manifest[..(manifest.Length / 2)]);

            var unreadable = AuditRunner.StageSharpieFrameworkSlices(staged, destination, ["Broken", "Missing", "Sound"]);

            Assert.Equal(["Sound.framework"], Directory.EnumerateFileSystemEntries(destination).Select(Path.GetFileName));
            Assert.Equal(["Broken"], unreadable.Keys);

            // A target that depends on the broken framework names it. One that does not says nothing.
            var dependant = new AuditTargetDefinition
            {
                Id = "Dependant", PackageId = "Fixture.Dependant", Xcframework = "Sound", SharpieFrameworkDependencies = ["Broken"]
            };
            var finding = Assert.Single(AuditRunner.UnreadableSharpieFrameworkFindings(dependant, unreadable));
            Assert.StartsWith("Broken.xcframework could not be read, so it was left out of the Sharpie search path for Dependant: ", finding.Message);
            Assert.Equal("Fixture.Dependant", finding.TypeName);
            Assert.Empty(AuditRunner.UnreadableSharpieFrameworkFindings(
                new AuditTargetDefinition { Id = "Other", PackageId = "Fixture.Other", Xcframework = "Sound" }, unreadable));
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public void ShouldStageSharpieFrameworkSlices_SkipsWhenSharpieIsDisabled()
    {
        var selectedTargets = new[] { CreateTarget("Auth", "FirebaseAuth") };

        Assert.False(AuditRunner.ShouldStageSharpieFrameworkSlices(
            CreateAuditOptions(disableSharpie: true),
            selectedTargets,
            CreateSharpieConfiguration()));
        Assert.True(AuditRunner.ShouldStageSharpieFrameworkSlices(
            CreateAuditOptions(disableSharpie: false),
            selectedTargets,
            CreateSharpieConfiguration()));
    }

    [Fact]
    public void ShouldStageSharpieFrameworkSlices_SkipsTargetsWithSharpieOff()
    {
        var selectedTargets = new[] { CreateTarget("Auth", "FirebaseAuth", sharpieMode: "off") };

        var shouldStage = AuditRunner.ShouldStageSharpieFrameworkSlices(
            CreateAuditOptions(disableSharpie: false),
            selectedTargets,
            CreateSharpieConfiguration());

        Assert.False(shouldStage);
    }

    [Fact]
    public void ShouldStageSharpieFrameworkSlices_IncludesAutoAndForceFallbackTargets()
    {
        var selectedTargets = new[]
        {
            CreateTarget("Auth", "FirebaseAuth", sharpieMode: "auto"),
            CreateTarget("CloudFirestore", "FirebaseFirestore", sharpieMode: "forceFallback")
        };

        var stagedXcframeworks = AuditRunner.GetSharpieFrameworkSliceStageXcframeworks(
            CreateAuditOptions(disableSharpie: false),
            selectedTargets,
            CreateSharpieConfiguration());

        Assert.Equal(["FirebaseAuth", "FirebaseFirestore"], stagedXcframeworks);
    }

    [Fact]
    public void GetSharpieFrameworkSliceStageXcframeworks_ExcludesUnselectedTargets()
    {
        var selectedTargets = new[] { CreateTarget("Auth", "FirebaseAuth") };

        var stagedXcframeworks = AuditRunner.GetSharpieFrameworkSliceStageXcframeworks(
            CreateAuditOptions(disableSharpie: false),
            selectedTargets,
            CreateSharpieConfiguration());

        Assert.Equal(["FirebaseAuth"], stagedXcframeworks);
        Assert.DoesNotContain("UnsupportedUnselectedFramework", stagedXcframeworks);
    }

    [Fact]
    public void GetSharpieFrameworkSliceStageXcframeworks_IncludesCompanionDependenciesOnce()
    {
        var firestore = CreateTarget("CloudFirestore", "FirebaseFirestore", sharpieMode: "forceFallback");
        firestore.SharpieFrameworkDependencies = ["FirebaseFirestoreInternal", "FirebaseCore"];
        var selectedTargets = new[] { firestore, CreateTarget("Core", "FirebaseCore") };

        var stagedXcframeworks = AuditRunner.GetSharpieFrameworkSliceStageXcframeworks(
            CreateAuditOptions(disableSharpie: false), selectedTargets, CreateSharpieConfiguration());

        Assert.Equal(["FirebaseFirestore", "FirebaseFirestoreInternal", "FirebaseCore"], stagedXcframeworks);
    }

    [Fact]
    public void CreateTempRootPath_ReturnsUniqueAuditWorkspacePaths()
    {
        var firstPath = AuditRunner.CreateTempRootPath();
        var secondPath = AuditRunner.CreateTempRootPath();

        Assert.NotEqual(firstPath, secondPath);
        Assert.EndsWith("firebase-binding-audit", Directory.GetParent(firstPath)!.Name);
        Assert.Contains("-", Path.GetFileName(firstPath), StringComparison.Ordinal);
    }

    [Fact]
    public void TryResolveSharpieCompanionFrameworkPath_UsesLaterExistingImport()
    {
        var tempRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-audit-companion-{Guid.NewGuid():N}");

        try
        {
            var stagedFrameworksDirectory = Path.Combine(tempRoot, "frameworks");
            var primaryFrameworkPath = Path.Combine(stagedFrameworksDirectory, "FirebaseCore.xcframework", "ios-arm64", "FirebaseCore.framework");
            var primaryHeadersDirectory = Path.Combine(primaryFrameworkPath, "Headers");
            var companionFrameworkPath = Path.Combine(stagedFrameworksDirectory, "FirebaseSessions.xcframework", "ios-arm64", "FirebaseSessions.framework");

            Directory.CreateDirectory(primaryHeadersDirectory);
            Directory.CreateDirectory(companionFrameworkPath);
            File.WriteAllText(
                Path.Combine(primaryHeadersDirectory, "FirebaseCore.h"),
                """
                #import <Foundation/Foundation.h>
                #import <FirebaseCore/FirebaseCore.h>
                #import <FirebaseSessions/FirebaseSessions.h>
                """);

            var resolved = AuditRunner.TryResolveSharpieCompanionFrameworkPath(
                primaryFrameworkPath,
                stagedFrameworksDirectory,
                out var resolvedCompanionFrameworkPath);

            Assert.True(resolved);
            Assert.Equal(companionFrameworkPath, resolvedCompanionFrameworkPath);
        }
        finally
        {
            if (Directory.Exists(tempRoot))
            {
                Directory.Delete(tempRoot, recursive: true);
            }
        }
    }

    [Fact]
    public void SwiftSubmoduleRemovalBalancesNestedBlocksAndIgnoresCommentAndStringBraces()
    {
        const string root = "framework module Root { header \"Root.h\" }";
        var map = root + "\nmodule Root.Swift { module Nested { header \"Brace}.h\" } /* } */ requires objc }\nmodule Sibling { export * }";
        var result = AuditRunner.FlattenSwiftSubmodules(map);
        Assert.Contains(root, result);
        Assert.Contains("module Sibling { export * }", result);
        Assert.DoesNotContain("module Root.Swift", result);
        Assert.Throws<InvalidOperationException>(() => AuditRunner.FlattenSwiftSubmodules("module Root.Swift { module Nested { }"));
    }

    [Theory]
    [InlineData("FirebaseFunctions-umbrella.h", true, false)]
    [InlineData("FirebaseFunctions.h", true, true)]
    [InlineData("FirebaseFunctions.h", false, false)]
    public void PrepareStagedXcframeworkForTarget_MaterializesSymlinkBeforeAddingUmbrellaImports(string umbrellaName, bool optIn, bool normalize)
    {
        var tempRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-audit-umbrella-{Guid.NewGuid():N}");

        try
        {
            var sourceXcframeworkPath = Path.Combine(tempRoot, "externals", "FirebaseFunctions.xcframework");
            var sourceHeaderPath = Path.Combine(sourceXcframeworkPath, "ios-arm64", "FirebaseFunctions.framework", "Headers", umbrellaName);
            Directory.CreateDirectory(Path.GetDirectoryName(sourceHeaderPath)!);
            File.WriteAllText(sourceHeaderPath, "FOUNDATION_EXPORT double FirebaseFunctionsVersionNumber;\n");

            var sourceModuleMap = Path.Combine(sourceXcframeworkPath, "ios-arm64", "FirebaseFunctions.framework", "Modules", "module.modulemap");
            Directory.CreateDirectory(Path.GetDirectoryName(sourceModuleMap)!);
            File.WriteAllText(sourceModuleMap, "framework module FirebaseFunctions { umbrella \".\" }\nmodule FirebaseFunctions.Swift { header \"FirebaseFunctions-Swift.h\" requires objc }");
            var stagedXcframeworkPath = Path.Combine(tempRoot, "frameworks", "FirebaseFunctions.xcframework");
            Directory.CreateDirectory(Path.GetDirectoryName(stagedXcframeworkPath)!);
            Directory.CreateSymbolicLink(stagedXcframeworkPath, sourceXcframeworkPath);

            AuditRunner.PrepareStagedXcframeworkForTarget(
                new AuditTargetDefinition
                {
                    Id = "CloudFunctions",
                    Xcframework = "FirebaseFunctions",
                    ObjcUmbrellaHeaderImports = ["FirebaseFunctions/FirebaseFunctions-Swift.h"],
                    UsePrebuiltFrameworkLayout = optIn
                },
                stagedXcframeworkPath);

            var stagedHeaderPath = Path.Combine(stagedXcframeworkPath, "ios-arm64", "FirebaseFunctions.framework", "Headers", umbrellaName);
            Assert.Equal(normalize || umbrellaName.EndsWith("-umbrella.h"), File.ReadAllText(stagedHeaderPath).Contains("#import <FirebaseFunctions/FirebaseFunctions-Swift.h>"));
            Assert.DoesNotContain("#import <FirebaseFunctions/FirebaseFunctions-Swift.h>", File.ReadAllText(sourceHeaderPath));
            var stagedModuleMap = Path.Combine(stagedXcframeworkPath, "ios-arm64", "FirebaseFunctions.framework", "Modules", "module.modulemap");
            Assert.Equal(!normalize, File.ReadAllText(stagedModuleMap).Contains("module FirebaseFunctions.Swift"));
            Assert.Contains("module FirebaseFunctions.Swift", File.ReadAllText(sourceModuleMap));
            Assert.False((new DirectoryInfo(stagedXcframeworkPath).Attributes & FileAttributes.ReparsePoint) != 0);
        }
        finally
        {
            if (Directory.Exists(tempRoot))
            {
                Directory.Delete(tempRoot, recursive: true);
            }
        }
    }

    private static AuditOptions CreateAuditOptions(bool disableSharpie) =>
        new(
            RepoRoot: string.Empty,
            OutputDirectory: string.Empty,
            GeneratorVersion: ProgramEntry.DefaultGeneratorVersion,
            SelectedTargets: null,
            KeepTemp: false,
            SharpiePath: null,
            SharpieVersion: "26.3.0.11",
            DisableSharpie: disableSharpie,
            DisableSuppressions: false);

    private static SharpieConfiguration CreateSharpieConfiguration() =>
        new()
        {
            DefaultMode = "auto"
        };

    private static AuditTargetDefinition CreateTarget(string id, string xcframework, string? sharpieMode = null) =>
        new()
        {
            Id = id,
            Xcframework = xcframework,
            SharpieMode = sharpieMode
        };
}
