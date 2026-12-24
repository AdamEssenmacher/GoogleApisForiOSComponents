using Xunit;

namespace FirebaseBindingAudit.Tests;

public sealed class BindingSurfaceCoverageBuilderTests
{
    [Fact]
    public void Build_RecordsManualMethodParameterTypes()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                public partial class AuthManualSurface
                {
                    [Wrap("SignInWithEmail")]
                    public string SignIn(string email, bool createUser) => email;
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.MemberName == "SignIn");

            Assert.Equal(2, surface.ParameterCount);
            Assert.Equal(["string", "bool"], surface.ParameterTypes);
            Assert.Equal("string", surface.ReturnType);
            Assert.Equal("SignIn(string, bool) -> string", surface.Signature);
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
    public void Build_RecordsBoundMethodParameterModifiers()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [BaseType(typeof(NSObject), Name = "FIRAuth")]
                public interface Auth
                {
                    [Export("signOut:")]
                    bool SignOut([NullAllowed] out NSError error);
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.MemberName == "SignOut");

            Assert.Equal("method", surface.Kind);
            Assert.Equal(1, surface.ParameterCount);
            Assert.Equal(["out NSError"], surface.ParameterTypes);
            Assert.Equal("SignOut(out NSError) -> bool", surface.Signature);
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
    public void Build_PreservesManualExportStaticness()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [BaseType(typeof(NSObject), Name = "FIRAuth")]
                public interface Auth
                {
                    [Static]
                    [Async]
                    [Export("fetchSignInMethodsForEmail:completion:")]
                    void FetchSignInMethods(string email, Action completion);
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.MemberName == "FetchSignInMethods");

            Assert.Equal("manual-method", surface.Kind);
            Assert.Equal("FIRAuth", surface.ObjectiveCName);
            Assert.True(surface.IsStatic);
            var nativeSelector = Assert.Single(surface.NativeSelectors);
            Assert.Equal("fetchSignInMethodsForEmail:completion:", nativeSelector.Selector);
            Assert.True(nativeSelector.IsStatic);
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
    public void Build_IncludesDelegatesReferencedByManualMembers()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                public delegate void SignInMethodQueryHandler(string[] methods, NSError error);

                [BaseType(typeof(NSObject), Name = "FIRAuth")]
                public interface Auth
                {
                    [Async]
                    [Export("fetchSignInMethodsForEmail:completion:")]
                    void FetchSignInMethods(string email, SignInMethodQueryHandler completion);
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surfaces = document.Targets.Single().Surfaces;
            Assert.Contains(
                surfaces,
                static surface => surface.Kind == "delegate" &&
                                  surface.TypeName == "Firebase.Auth.SignInMethodQueryHandler" &&
                                  surface.ParameterTypes.SequenceEqual(["string[]", "NSError"]));
            Assert.Contains(
                surfaces,
                static surface => surface.Kind == "manual-method" &&
                                  surface.MemberName == "FetchSignInMethods" &&
                                  surface.ParameterTypes.SequenceEqual(["string", "SignInMethodQueryHandler"]));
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
    public void Build_PreservesManualExportPropertyKind()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [BaseType(typeof(NSObject), Name = "FIRLifecycleEvents")]
                public interface LifecycleEvents
                {
                    [Advice("Prefer the default event name.")]
                    [Export("setExperimentEventName", ArgumentSemantic = ArgumentSemantic.Copy)]
                    NSString SetExperimentEventName { get; set; }
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.MemberName == "SetExperimentEventName");

            Assert.Equal("manual-property", surface.Kind);
            Assert.Equal("FIRLifecycleEvents", surface.ObjectiveCName);
            Assert.Equal("Export", surface.BindingAttribute);
            Assert.Equal("setExperimentEventName", surface.BindingValue);
            Assert.True(surface.HasGetter);
            Assert.True(surface.HasSetter);
            Assert.Equal("NSString", surface.ReturnType);
            Assert.Equal(
                ["setExperimentEventName", "setSetExperimentEventName:"],
                surface.NativeSelectors.Select(static selector => selector.Selector).ToArray());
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
    public void Build_SynthesizesNamedIsPropertySetterSelector()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [BaseType(typeof(NSObject), Name = "FIRAuth")]
                public interface Auth
                {
                    [Export("isTokenAutoRefreshEnabled")]
                    bool IsTokenAutoRefreshEnabled { get; set; }
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.MemberName == "IsTokenAutoRefreshEnabled");

            Assert.Equal(
                ["isTokenAutoRefreshEnabled", "setIsTokenAutoRefreshEnabled:"],
                surface.NativeSelectors.Select(static selector => selector.Selector).ToArray());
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
    public void Build_UsesGetterBindForBooleanGetterSelector()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [BaseType(typeof(NSObject), Name = "FIRAuth")]
                public interface Auth
                {
                    [Export("tokenAutoRefreshEnabled")]
                    bool TokenAutoRefreshEnabled { [Bind("isTokenAutoRefreshEnabled")] get; set; }
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.MemberName == "TokenAutoRefreshEnabled");

            Assert.Equal(
                ["isTokenAutoRefreshEnabled", "setTokenAutoRefreshEnabled:"],
                surface.NativeSelectors.Select(static selector => selector.Selector).ToArray());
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
    public void Build_RecordsEnumUnderlyingType()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [Native]
                public enum AuthErrorCode : long
                {
                    Unknown = 0
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.Kind == "enum");

            Assert.Equal("Firebase.Auth.AuthErrorCode", surface.RuntimeTypeName);
            Assert.Equal("long", surface.UnderlyingType);
            Assert.Equal("enum", surface.ContainerKind);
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
    public void Build_PreservesPublicHelperTypeShape()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;
                """);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "Extension.cs"),
                """
                namespace Firebase.Auth;

                public static class AuthHelpers
                {
                    public static string Normalize(string value) => value;
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration(["Extension.cs"])).Build(
                repoRoot,
                CreateManifest("Extension.cs"),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.Kind == "manual-type");

            Assert.Equal("Firebase.Auth.AuthHelpers", surface.RuntimeTypeName);
            Assert.Equal("static class", surface.ContainerKind);
            Assert.True(surface.IsStatic);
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
    public void Build_PreservesApiDefinitionManualTypeShape()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                public interface AuthMarker
                {
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.Kind == "manual-type");

            Assert.Equal("Firebase.Auth.AuthMarker", surface.RuntimeTypeName);
            Assert.Equal("interface", surface.ContainerKind);
            Assert.False(surface.IsStatic);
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
    public void Build_DoesNotTreatApiDefinitionHelperExportsAsNativeClasses()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                public interface InstallationIdChangedEventArgs
                {
                    [Export("kFIRInstallationIDDidChangeNotificationAppNameKey")]
                    string AppName { get; set; }
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration()).Build(
                repoRoot,
                CreateManifest(),
                "Auth");

            var surface = Assert.Single(
                document.Targets.Single().Surfaces,
                static surface => surface.MemberName == "AppName");

            Assert.Equal("manual-property", surface.Kind);
            Assert.Null(surface.ObjectiveCName);
            Assert.Empty(surface.NativeSelectors);
            Assert.Equal("Export", surface.BindingAttribute);
            Assert.Equal("kFIRInstallationIDDidChangeNotificationAppNameKey", surface.BindingValue);
            Assert.True(surface.HasGetter);
            Assert.False(surface.HasSetter);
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
    public void Build_IncludesImplicitlyPublicInterfaceHelperMembers()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;
                """);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "Extension.cs"),
                """
                namespace Firebase.Auth;

                public interface IAuthTokenSource
                {
                    string Token { get; }

                    string this[int index] { get; }

                    bool TryGetToken(out NSError error);

                    private string HiddenToken() => "";
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration(["Extension.cs"])).Build(
                repoRoot,
                CreateManifest("Extension.cs"),
                "Auth");

            var surfaces = document.Targets.Single().Surfaces;
            var helperType = Assert.Single(surfaces, static surface => surface.Kind == "manual-type");
            Assert.Equal("Firebase.Auth.IAuthTokenSource", helperType.RuntimeTypeName);
            Assert.Equal("interface", helperType.ContainerKind);

            var helperProperty = Assert.Single(surfaces, static surface => surface.Kind == "manual-property");
            Assert.Equal("Token", helperProperty.MemberName);
            Assert.Equal("string", helperProperty.ReturnType);

            var helperMethod = Assert.Single(surfaces, static surface => surface.Kind == "manual-method");
            Assert.Equal("TryGetToken", helperMethod.MemberName);
            Assert.Equal(["out NSError"], helperMethod.ParameterTypes);
            Assert.Equal("bool", helperMethod.ReturnType);

            var helperIndexer = Assert.Single(surfaces, static surface => surface.Kind == "manual-indexer");
            Assert.Equal("Item", helperIndexer.MemberName);
            Assert.Equal(["int"], helperIndexer.ParameterTypes);
            Assert.Equal("string", helperIndexer.ReturnType);

            Assert.DoesNotContain(surfaces, static surface => surface.MemberName == "HiddenToken");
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
    public void Build_RecordsPublicHelperDelegatesConstructorsAndIndexers()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "ApiDefinition.cs"),
                """
                namespace Firebase.Auth;

                [BaseType(typeof(NSObject), Name = "FIRAuth")]
                public interface Auth
                {
                    [Field("FIRAuthErrorDomain", "__Internal")]
                    NSString ErrorDomain { get; }
                }
                """);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "Extension.cs"),
                """
                namespace Firebase.Auth;

                public partial class Auth
                {
                    public delegate string TokenFactory(int index, ref NSError error);

                    public Auth(string name)
                    {
                    }

                    public string this[int index] => "";

                    public bool TryGetToken(out NSError error)
                    {
                        error = null;
                        return false;
                    }
                }
                """);

            var document = new BindingSurfaceCoverageBuilder(CreateConfiguration(["Extension.cs"])).Build(
                repoRoot,
                CreateManifest("Extension.cs"),
                "Auth");

            var surfaces = document.Targets.Single().Surfaces;
            var fieldConstant = Assert.Single(surfaces, static surface => surface.BindingValue == "FIRAuthErrorDomain");
            Assert.True(fieldConstant.IsStatic);

            var helperType = Assert.Single(surfaces, static surface => surface.Kind == "manual-type");
            Assert.Equal("class", helperType.ContainerKind);
            Assert.False(helperType.IsStatic);

            var helperDelegate = Assert.Single(surfaces, static surface => surface.Kind == "manual-delegate");
            Assert.Equal("Firebase.Auth.Auth+TokenFactory", helperDelegate.RuntimeTypeName);
            Assert.Equal("delegate", helperDelegate.ContainerKind);
            Assert.Equal(["int", "ref NSError"], helperDelegate.ParameterTypes);
            Assert.Equal("string", helperDelegate.ReturnType);

            var helperMethod = Assert.Single(surfaces, static surface => surface.MemberName == "TryGetToken");
            Assert.Equal(["out NSError"], helperMethod.ParameterTypes);
            Assert.Equal("bool", helperMethod.ReturnType);

            var helperConstructor = Assert.Single(surfaces, static surface => surface.Kind == "manual-constructor");
            Assert.Equal("Firebase.Auth.Auth", helperConstructor.RuntimeTypeName);
            Assert.Equal(["string"], helperConstructor.ParameterTypes);

            var helperIndexer = Assert.Single(surfaces, static surface => surface.Kind == "manual-indexer");
            Assert.Equal("Item", helperIndexer.MemberName);
            Assert.Equal(["int"], helperIndexer.ParameterTypes);
            Assert.Equal("string", helperIndexer.ReturnType);
            Assert.True(helperIndexer.HasGetter);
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
    public void Build_MacOSViewDropsUnavailableDeclarationsAndHonorsPlatformSymbols()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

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

                    [NoMac]
                    [Export("presentFrom:")]
                    void Present(NSObject controller);

                #if !__MACOS__
                    [Export("phoneOnly")]
                    void PhoneOnly();
                #endif

                    [Unavailable (PlatformName.MacOSX)]
                    [Export("legacy")]
                    void Legacy();

                    [Unavailable (PlatformName.iOS, message: "Desktop only.")]
                    [Export("desktopOnly")]
                    void DesktopOnly();

                #if IOS
                    [Export("iosOnly")]
                    void IosOnly();
                #endif

                    [Export("token")]
                    string Token { get; [NoMac] set; }

                #if __IOS__
                    [Export("touchOnly")]
                    void TouchOnly();
                #endif

                    [NoiOS]
                    [Export("notOnIos")]
                    void NotOnIos();

                    [NoiOS]
                    [MacCatalyst (13, 1)]
                    [Export("catalystNotIos")]
                    void CatalystNotIos();
                }

                [NoMac]
                [BaseType(typeof(NSObject), Name = "FIRPhoneAuthProvider")]
                public interface PhoneAuthProvider
                {
                    [Export("verify")]
                    void Verify();
                }
                """);

            IReadOnlyList<string> Members(BindingSourcePlatform? platform) =>
                new BindingSurfaceCoverageBuilder(CreateConfiguration(), platform)
                    .Build(repoRoot, CreateManifest(), "Auth")
                    .Targets.Single().Surfaces
                    .Select(static surface => surface.MemberName)
                    .OfType<string>()
                    .Order(StringComparer.Ordinal)
                    .ToList();

            bool TokenHasSetter(BindingSourcePlatform? platform) =>
                new BindingSurfaceCoverageBuilder(CreateConfiguration(), platform)
                    .Build(repoRoot, CreateManifest(), "Auth")
                    .Targets.Single().Surfaces
                    .Single(static surface => surface.MemberName == "Token").HasSetter;

            // The default view reads the source as written, exactly as before.
            Assert.Equal(["CatalystNotIos", "DesktopOnly", "Legacy", "NotOnIos", "PhoneOnly", "Present", "SignOut", "Token", "Verify"], Members(null));
            Assert.True(TokenHasSetter(null));
            // Both unavailability spellings drop a member, and one on an accessor drops only that accessor.
            Assert.Equal(["CatalystNotIos", "DesktopOnly", "NotOnIos", "SignOut", "Token"], Members(BindingSourcePlatform.MacOS));
            Assert.False(TokenHasSetter(BindingSourcePlatform.MacOS));
            // The iOS view sees what an iOS build compiles, including code guarded by its symbols.
            Assert.Equal(["IosOnly", "Legacy", "PhoneOnly", "Present", "SignOut", "Token", "TouchOnly", "Verify"], Members(BindingSourcePlatform.IOS));
            // Mac Catalyst defines __IOS__ but not IOS, and takes iOS unavailability unless the member
            // states Mac Catalyst availability of its own.
            Assert.Equal(
                ["CatalystNotIos", "Legacy", "PhoneOnly", "Present", "SignOut", "Token", "TouchOnly", "Verify"],
                Members(BindingSourcePlatform.MacCatalyst));
            Assert.True(TokenHasSetter(BindingSourcePlatform.IOS));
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
    public void Build_MacOSViewRejectsNamedPackageThatDoesNotTargetMacOS()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            var sourceDirectory = Path.Combine(repoRoot, "source", "Firebase", "Auth");
            Directory.CreateDirectory(sourceDirectory);
            File.WriteAllText(
                Path.Combine(sourceDirectory, "Auth.csproj"),
                "<Project><PropertyGroup><TargetFrameworks>net10.0-ios;net10.0-maccatalyst</TargetFrameworks></PropertyGroup></Project>");
            File.WriteAllText(Path.Combine(sourceDirectory, "ApiDefinition.cs"), "namespace Firebase.Auth;");

            var builder = new BindingSurfaceCoverageBuilder(CreateConfiguration(), BindingSourcePlatform.MacOS);
            var exception = Assert.Throws<InvalidOperationException>(() => builder.Build(repoRoot, CreateManifest(), "Auth"));
            Assert.Contains("does not build for macos", exception.Message);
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
    public void Build_MacOSViewOfAllKeepsOnlyPackagesThatTargetMacOS()
    {
        var repoRoot = Path.Combine(Path.GetTempPath(), $"firebase-binding-surface-builder-{Guid.NewGuid():N}");

        try
        {
            void WritePackage(string name, string targetFrameworks, string packageVersion, string versionProperty = "PackageVersion")
            {
                var directory = Path.Combine(repoRoot, "source", "Firebase", name);
                Directory.CreateDirectory(directory);
                File.WriteAllText(
                    Path.Combine(directory, name + ".csproj"),
                    $"<Project><PropertyGroup><TargetFrameworks>{targetFrameworks}</TargetFrameworks><PackageId>AdamE.Firebase.iOS.{name}</PackageId>{(versionProperty.Length == 0 ? string.Empty : $"<{versionProperty}>{packageVersion}</{versionProperty}>")}</PropertyGroup>" +
                    // A dependency's own version must never be read as the package's.
                    "<ItemGroup><PackageReference Include=\"Some.Dependency\"><Version>1.2.3</Version></PackageReference></ItemGroup></Project>");
                File.WriteAllText(
                    Path.Combine(directory, "ApiDefinition.cs"),
                    $$"""
                    namespace Firebase.{{name}};

                    [BaseType(typeof(NSObject), Name = "FIR{{name}}")]
                    public interface {{name}}Client
                    {
                        [Export("run")]
                        void Run();
                    }
                    """);
            }

            // Two packages on different revisions, as after a release that revised only one of them.
            WritePackage("Auth", "net10.0-ios;net10.0-maccatalyst;net10.0-macos", "12.19.3.7");
            WritePackage("Storage", "net10.0-ios;net10.0-maccatalyst", "12.19.3.4");

            AuditTargetDefinition AuditTarget(string name) => new()
            {
                Id = name,
                PackageId = "AdamE.Firebase.iOS." + name,
                BaselineDirectory = Path.Combine("source", "Firebase", name),
                BaselineFiles = ["ApiDefinition.cs"]
            };
            BindingSurfaceCoverageTargetManifest ManifestTarget(string name) => new()
            {
                Id = name,
                PackageId = "AdamE.Firebase.iOS." + name,
                CoverageCaseMethod = $"Verify{name}BindingSurfaceAsync",
                SourceFiles = [Path.Combine("source", "Firebase", name, "ApiDefinition.cs")],
                RequiredExtraPackages =
                [
                    new() { Id = "AdamE.Firebase.iOS.ABTesting", Version = "12.19.3" },
                    // Built here, so the manifest need not repeat its version.
                    new() { Id = "AdamE.Firebase.iOS.Storage" }
                ]
            };
            var configuration = new AuditConfiguration
            {
                ManualAttributes = ["Wrap"],
                BindingAttributes = ["Export"],
                Targets = [AuditTarget("Auth"), AuditTarget("Storage")]
            };
            BindingSurfaceCoverageManifest Manifest(params string[] names) => new()
            {
                Targets = names.Select(ManifestTarget).ToList(),
                Waivers = names.Select(static name => new BindingSurfaceWaiver { Target = name, SurfaceId = name + ":waived" }).ToList()
            };

            var builder = new BindingSurfaceCoverageBuilder(configuration, BindingSourcePlatform.MacOS);
            var document = builder.Build(repoRoot, Manifest("Auth", "Storage"), "all");

            Assert.Equal(["Auth"], document.Targets.Select(static target => target.Id));
            var packages = document.Targets.Single().RequiredPackages.ToDictionary(package => package.Id, package => package.Version);
            // The target and an extra package built here each take the version their own project packs.
            Assert.Equal("12.19.3.7", packages["AdamE.Firebase.iOS.Auth"]);
            Assert.Equal("12.19.3.4", packages["AdamE.Firebase.iOS.Storage"]);
            // No project here packs ABTesting, so the manifest's version stands on every platform.
            Assert.Equal("12.19.3", packages["AdamE.Firebase.iOS.ABTesting"]);
            Assert.Equal(["Storage"], builder.SkippedTargets);
            // Waivers follow the surviving targets, so a skipped package cannot leave a stale one behind.
            Assert.Equal(["Auth"], document.Waivers.Select(static waiver => waiver.Target));

            // The default view keeps both packages, each at its own version.
            var defaultTargets = new BindingSurfaceCoverageBuilder(configuration).Build(repoRoot, Manifest("Auth", "Storage"), "all").Targets;
            Assert.Equal(["Auth", "Storage"], defaultTargets.Select(static target => target.Id));
            Assert.Equal(
                ["12.19.3.7", "12.19.3.4"],
                defaultTargets.Select(static target => target.RequiredPackages.Single(package => package.Id == target.PackageId).Version));

            // A package no project here packs has nowhere to inherit a version from.
            var extra = Manifest("Auth");
            extra.Targets[0].RequiredExtraPackages.Add(new() { Id = "Some.Other.Package" });
            var unversioned = Assert.Throws<InvalidOperationException>(
                () => new BindingSurfaceCoverageBuilder(configuration).Build(repoRoot, extra, "all"));
            Assert.Contains("Some.Other.Package has no version", unversioned.Message);

            // A version that cannot be read is an error, not a silent fall back to the shared default.
            WritePackage("Auth", "net10.0-ios;net10.0-maccatalyst;net10.0-macos", "$(SharedVersion)");
            var unreadable = Assert.Throws<InvalidOperationException>(
                () => new BindingSurfaceCoverageBuilder(configuration).Build(repoRoot, Manifest("Auth"), "all"));
            Assert.Contains("AdamE.Firebase.iOS.Auth", unreadable.Message);

            // Version stands in for a missing PackageVersion, as it does when the project is packed.
            WritePackage("Auth", "net10.0-ios;net10.0-maccatalyst;net10.0-macos", "12.19.3.9", "Version");
            Assert.Equal(
                "12.19.3.9",
                new BindingSurfaceCoverageBuilder(configuration).Build(repoRoot, Manifest("Auth"), "all")
                    .Targets.Single().RequiredPackages.Single(static package => package.Id == "AdamE.Firebase.iOS.Auth").Version);

            // A project that states neither is an error too.
            WritePackage("Auth", "net10.0-ios;net10.0-maccatalyst;net10.0-macos", string.Empty, string.Empty);
            var missing = Assert.Throws<InvalidOperationException>(
                () => new BindingSurfaceCoverageBuilder(configuration).Build(repoRoot, Manifest("Auth"), "all"));
            Assert.Contains("AdamE.Firebase.iOS.Auth", missing.Message);

            // "all" that selects nothing must fail instead of producing an inventory that passes vacuously,
            // even when the manifest holds a single package.
            var exception = Assert.Throws<InvalidOperationException>(() => builder.Build(repoRoot, Manifest("Storage"), "all"));
            Assert.Contains("No coverage target builds for macos", exception.Message);
            Assert.Contains("Storage", exception.Message);
        }
        finally
        {
            if (Directory.Exists(repoRoot))
            {
                Directory.Delete(repoRoot, recursive: true);
            }
        }
    }

    [Theory]
    [InlineData("<TargetFramework>net10.0-macos</TargetFramework>", true)]
    [InlineData("<TargetFramework>net10.0-ios</TargetFramework>", false)]
    [InlineData("<TargetFrameworks>net10.0-ios;net10.0-maccatalyst</TargetFrameworks>", false)]
    [InlineData("<TargetFrameworks>net10.0-ios;net10.0-macos15.0</TargetFrameworks>", true)]
    [InlineData("<TargetFrameworks>net11.0-ios;net11.0-macos</TargetFrameworks>", true)]
    [InlineData("<TargetFrameworks>net10.0;netstandard2.0</TargetFrameworks>", false)]
    [InlineData("<TargetFrameworks>net10.0-ios; NET10.0-MACOS</TargetFrameworks>", true)]
    [InlineData("<TargetFrameworks xmlns=\"http://schemas.microsoft.com/developer/msbuild/2003\">net10.0-macos</TargetFrameworks>", true)]
    public void MacOSView_ReadsLiteralFrameworkLists(string frameworks, bool expected)
    {
        var directory = Path.Combine(Path.GetTempPath(), $"firebase-binding-platform-{Guid.NewGuid():N}");

        try
        {
            Directory.CreateDirectory(directory);
            File.WriteAllText(Path.Combine(directory, "Package.csproj"), $"<Project><PropertyGroup>{frameworks}</PropertyGroup></Project>");

            Assert.Equal(expected, BindingSourcePlatform.MacOS.IsTargetedBy(directory));
            Assert.True(BindingSourcePlatform.Default.IsTargetedBy(directory));
        }
        finally
        {
            Directory.Delete(directory, recursive: true);
        }
    }

    [Theory]
    [InlineData("<TargetFrameworks>net10.0-ios;$(MacTargetFramework)</TargetFrameworks>", "not a literal")]
    [InlineData("<AssemblyName>Package</AssemblyName>", "No project with a target framework list")]
    public void MacOSView_RefusesToGuessFromUnreadableFrameworkLists(string properties, string expectedMessage)
    {
        var directory = Path.Combine(Path.GetTempPath(), $"firebase-binding-platform-{Guid.NewGuid():N}");

        try
        {
            Directory.CreateDirectory(directory);
            File.WriteAllText(Path.Combine(directory, "Package.csproj"), $"<Project><PropertyGroup>{properties}</PropertyGroup></Project>");

            var exception = Assert.Throws<InvalidOperationException>(() => BindingSourcePlatform.MacOS.IsTargetedBy(directory));
            Assert.Contains(expectedMessage, exception.Message);
        }
        finally
        {
            Directory.Delete(directory, recursive: true);
        }
    }

    private static AuditConfiguration CreateConfiguration(string[]? helperFiles = null) =>
        new()
        {
            ManualAttributes = ["Wrap", "Advice", "Async"],
            BindingAttributes = ["Export", "Field", "Notification"],
            Targets =
            [
                new AuditTargetDefinition
                {
                    Id = "Auth",
                    PackageId = "AdamE.Firebase.iOS.Auth",
                    BaselineDirectory = Path.Combine("source", "Firebase", "Auth"),
                    BaselineFiles = ["ApiDefinition.cs"],
                    HelperFiles = helperFiles ?? []
                }
            ]
        };

    private static BindingSurfaceCoverageManifest CreateManifest(params string[] helperFiles) =>
        new()
        {
            Targets =
            [
                new BindingSurfaceCoverageTargetManifest
                {
                    Id = "Auth",
                    PackageId = "AdamE.Firebase.iOS.Auth",
                    CoverageCaseMethod = "VerifyAuthBindingSurfaceAsync",
                    SourceFiles = [Path.Combine("source", "Firebase", "Auth", "ApiDefinition.cs"), .. helperFiles.Select(static file => Path.Combine("source", "Firebase", "Auth", file))]
                }
            ]
        };
}
