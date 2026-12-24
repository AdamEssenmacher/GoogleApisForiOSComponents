using System.Text;
using Xunit;

namespace FirebaseBindingAudit.Tests;

public sealed class XcframeworkSliceAuditTests
{
    [Fact]
    public void Check_ReportsSelectorsBoundForAPlatformWhoseSliceLacksThem()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-slice-audit-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "Auth.csproj"),
                "<Project><PropertyGroup><TargetFrameworks>net10.0-ios;net10.0-maccatalyst;net10.0-macos</TargetFrameworks></PropertyGroup></Project>");
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [BaseType(typeof(NSObject), Name = "FIRAuth")]
                public interface Auth
                {
                    [Export("signOut")]
                    void SignOut();

                    // Marked for the platforms whose slices lack it, so it must not be reported.
                    [NoMac]
                    [NoMacCatalyst]
                    [Export("phoneOnly")]
                    void PhoneOnly();

                    // Missing from the Mac Catalyst and macOS slices and not marked.
                    [Async]
                    [Export("configureWithCompletion:")]
                    void Configure(Action completion);

                    // The setter is missing from the macOS slice only.
                    [Export("token")]
                    string Token { get; set; }

                    // A manual property whose getter is renamed: the slices hold isEnabled, not enabled.
                    [Async]
                    [Export("enabled")]
                    bool Enabled { [Bind("isEnabled")] get; set; }

                    // Lives in the companion framework on every platform.
                    [Export("internalOnly")]
                    void InternalOnly();
                }
                """);

            var frameworks = Path.Combine(repoRoot, "externals");
            WriteXcframework(frameworks, "FirebaseAuth", new()
            {
                ["ios-arm64"] = ("ios", null, ["signOut", "phoneOnly", "configureWithCompletion:", "token", "setToken:", "isEnabled", "setEnabled:"]),
                // A longer selector that merely starts with a bound one must not count as a match.
                ["ios-arm64_x86_64-maccatalyst"] = ("ios", "maccatalyst", ["signOut", "configureWithCompletion:queue:", "token", "setToken:", "isEnabled", "setEnabled:"]),
                ["macos-arm64_x86_64"] = ("macos", null, ["signOut", "token", "isEnabled", "setEnabled:"]),
                // No binding project builds for this platform, so its slice is not read.
                ["tvos-arm64"] = ("tvos", null, [])
            });
            WriteXcframework(frameworks, "FirebaseAuthInternal", new()
            {
                ["ios-arm64"] = ("ios", null, ["internalOnly"]),
                ["ios-arm64_x86_64-maccatalyst"] = ("ios", "maccatalyst", ["internalOnly"]),
                // Same platform as the main framework's slice, under a different identifier.
                ["macos-arm64"] = ("macos", null, ["internalOnly"])
            });

            var target = new AuditTargetDefinition
            {
                Id = "Auth",
                PackageId = "AdamE.Firebase.iOS.Auth",
                Xcframework = "FirebaseAuth",
                BaselineDirectory = Path.Combine("source", "Firebase", "Auth"),
                BaselineFiles = ["ApiDefinition.cs"],
                SharpieFrameworkDependencies = ["FirebaseAuthInternal"]
            };
            var configuration = new AuditConfiguration
            {
                ManualAttributes = ["Async"],
                BindingAttributes = ["Export"],
                Targets = [target]
            };

            var findings = XcframeworkSliceAudit.Check(target, configuration, repoRoot, frameworks);

            Assert.All(findings, static finding =>
            {
                Assert.Equal(XcframeworkSliceAudit.Category, finding.Category);
                Assert.Equal("failure", finding.Severity);
            });
            Assert.Equal(
                [
                    "configureWithCompletion: / ios-arm64_x86_64-maccatalyst",
                    "configureWithCompletion: / macos-arm64_x86_64",
                    "setToken: / macos-arm64_x86_64"
                ],
                findings
                    .Select(static finding => $"{finding.Selector} / {finding.Message.Split(" but the ")[1].Split(' ')[0]}")
                    .Order(StringComparer.Ordinal));

            // A framework with no slice at all for a platform the project builds for is reported once.
            Directory.Delete(Path.Combine(frameworks, "FirebaseAuth.xcframework"), recursive: true);
            WriteXcframework(frameworks, "FirebaseAuth", new()
            {
                ["ios-arm64"] = ("ios", null, ["signOut", "phoneOnly", "configureWithCompletion:", "token", "setToken:", "isEnabled", "setEnabled:"])
            });
            Assert.Equal(
                ["maccatalyst", "macos"],
                XcframeworkSliceAudit.Check(target, configuration, repoRoot, frameworks)
                    .Select(static finding => finding.Message.Split(" has no ")[1].Split(' ')[0])
                    .Order(StringComparer.Ordinal));

            // A companion with no slice for the platform is reported once, not as every selector missing.
            Directory.Delete(Path.Combine(frameworks, "FirebaseAuthInternal.xcframework"), recursive: true);
            var withoutCompanion = XcframeworkSliceAudit.Check(target, configuration, repoRoot, frameworks);
            Assert.All(withoutCompanion, static finding => Assert.Null(finding.Selector));
            Assert.Contains("FirebaseAuthInternal.xcframework", Assert.Single(withoutCompanion, static finding => finding.Message.Contains("ios-arm64")).Message);
            WriteXcframework(frameworks, "FirebaseAuthInternal", new() { ["ios-arm64"] = ("ios", null, ["internalOnly"]) });

            // A project that does not build for a platform is not held to that platform's slice.
            File.WriteAllText(
                Path.Combine(sourceDirectory, "Auth.csproj"),
                "<Project><PropertyGroup><TargetFrameworks>net10.0-ios</TargetFrameworks></PropertyGroup></Project>");
            Assert.Empty(XcframeworkSliceAudit.Check(target, configuration, repoRoot, frameworks));

            // A framework folder without its manifest is a failure; a framework that is not there at all
            // is left to the main comparison.
            File.Delete(Path.Combine(frameworks, "FirebaseAuth.xcframework", "Info.plist"));
            Assert.Contains("has no Info.plist", Assert.Single(XcframeworkSliceAudit.Check(target, configuration, repoRoot, frameworks)).Message);
            Directory.Delete(Path.Combine(frameworks, "FirebaseAuth.xcframework"), recursive: true);
            Assert.Empty(XcframeworkSliceAudit.Check(target, configuration, repoRoot, frameworks));
            WriteXcframework(frameworks, "FirebaseAuth", new() { ["ios-arm64"] = ("ios", null, ["signOut"]) });

            // A project the check cannot read fails this target instead of stopping the audit.
            File.WriteAllText(
                Path.Combine(sourceDirectory, "Auth.csproj"),
                "<Project><PropertyGroup><TargetFrameworks>net10.0-ios;$(MacFramework)</TargetFrameworks></PropertyGroup></Project>");
            var unreadable = Assert.Single(XcframeworkSliceAudit.Check(target, configuration, repoRoot, frameworks));
            Assert.Equal("failure", unreadable.Severity);
            Assert.Contains("could not be checked", unreadable.Message);
        }
        finally
        {
            if (Directory.Exists(repoRoot))
            {
                Directory.Delete(repoRoot, recursive: true);
            }
        }
    }

    [Fact]
    public void FindStrings_MatchesTerminatedStringsAcrossReadBoundaries()
    {
        var path = Path.Combine(Path.GetTempPath(), $"firebase-binding-slice-strings-{Guid.NewGuid():N}");

        try
        {
            // The reader works in 1 MiB chunks; this puts one selector across the first boundary.
            var prefix = new byte[(1 << 20) - 4];
            Array.Fill(prefix, (byte)'x');
            // "sectionStart:" is the first name in its section: it follows other bytes with no NUL between.
            File.WriteAllBytes(path, [.. prefix, 0, .. Encoding.ASCII.GetBytes("straddles:\0first\0prefix:rest\0"), 0x3f, 0xff, .. Encoding.ASCII.GetBytes("sectionStart:\0last")]);

            var found = XcframeworkSliceAudit.FindStrings(path, ["straddles:", "first", "sectionStart:", "prefix:", "last", "absent"]);

            // "prefix:" only starts a longer string, and "last" has no terminator.
            Assert.Equal(["first", "sectionStart:", "straddles:"], found.Order(StringComparer.Ordinal));
        }
        finally
        {
            File.Delete(path);
        }
    }

    private static void WriteXcframework(
        string directory,
        string name,
        Dictionary<string, (string Platform, string? Variant, string[] Selectors)> slices)
    {
        var xcframework = Path.Combine(directory, name + ".xcframework");
        var libraries = new StringBuilder();
        foreach (var (identifier, slice) in slices)
        {
            // Mac frameworks are versioned bundles; iOS frameworks are flat.
            var framework = Path.Combine(xcframework, identifier, name + ".framework");
            var binaryDirectory = slice.Platform == "macos" || slice.Variant == "maccatalyst"
                ? Path.Combine(framework, "Versions", "A")
                : framework;
            Directory.CreateDirectory(binaryDirectory);
            File.WriteAllBytes(
                Path.Combine(binaryDirectory, name),
                Encoding.ASCII.GetBytes("\0" + string.Concat(slice.Selectors.Select(static selector => selector + "\0"))));
            libraries.Append($"<dict><key>LibraryIdentifier</key><string>{identifier}</string><key>LibraryPath</key><string>{name}.framework</string><key>SupportedPlatform</key><string>{slice.Platform}</string>");
            if (slice.Variant is not null)
            {
                libraries.Append($"<key>SupportedPlatformVariant</key><string>{slice.Variant}</string>");
            }

            libraries.Append("</dict>");
        }

        File.WriteAllText(
            Path.Combine(xcframework, "Info.plist"),
            $"<plist version=\"1.0\"><dict><key>AvailableLibraries</key><array>{libraries}</array></dict></plist>");
    }
}
