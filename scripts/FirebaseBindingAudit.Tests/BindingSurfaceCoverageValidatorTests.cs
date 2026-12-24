using Xunit;

namespace FirebaseBindingAudit.Tests;

public sealed class BindingSurfaceCoverageValidatorTests
{
    [Fact]
    public void Validate_DetectsUnclaimedSurfaces()
    {
        var document = CreateDocument(CreateSurface("Core:type:FIRApp"));

        var result = BindingSurfaceCoverageValidator.Validate(document, []);

        Assert.Equal(["Core:type:FIRApp"], result.UnclaimedSurfaceIds);
        Assert.False(result.IsValid);
    }

    [Fact]
    public void Validate_DetectsStaleWaivers()
    {
        var document = CreateDocument(
            CreateSurface("Core:type:FIRApp"),
            waivers: [CreateWaiver("Core:type:Missing")]);

        var result = BindingSurfaceCoverageValidator.Validate(document);

        Assert.Equal(["Core:type:Missing"], result.StaleWaiverSurfaceIds);
        Assert.False(result.IsValid);
    }

    [Fact]
    public void Validate_DetectsStaleExerciserSurfaceIds()
    {
        var document = CreateDocument(CreateSurface("Core:type:FIRApp"));

        var result = BindingSurfaceCoverageValidator.Validate(
            document,
            [new BindingSurfaceExerciseRecord("Core", "Core:type:Missing")]);

        Assert.Equal(["Core:type:Missing"], result.StaleExerciseSurfaceIds);
        Assert.False(result.IsValid);
    }

    [Fact]
    public void Validate_AcceptsExactManifestCoverage()
    {
        var document = CreateDocument(CreateSurface("Core:type:FIRApp"));

        var result = BindingSurfaceCoverageValidator.Validate(
            document,
            [new BindingSurfaceExerciseRecord("Core", "Core:type:FIRApp")]);

        Assert.True(result.IsValid);
    }

    [Fact]
    public void Validate_TreatsWaivedSurfacesAsReportedButNotFailed()
    {
        var document = CreateDocument(
            CreateSurface("Core:type:FIRApp"),
            waivers: [CreateWaiver("Core:type:FIRApp")]);

        var result = BindingSurfaceCoverageValidator.Validate(document, []);

        Assert.True(result.IsValid);
    }

    [Fact]
    public void BuildProps_HandsHostReferencedPackagesOverSeparatelyFromAddedOnes()
    {
        BindingSurfaceCoverageTargetDocument Target(string id, params (string Id, string Version)[] packages) =>
            new(
                id,
                "AdamE.Firebase.iOS." + id,
                $"Verify{id}BindingSurfaceAsync",
                [],
                packages.Select(static package => new BindingSurfacePackageReference { Id = package.Id, Version = package.Version }).ToList(),
                []);
        var document = new BindingSurfaceCoverageDocument(
            [
                Target("Core", ("AdamE.Firebase.iOS.Core", "12.19.3.7")),
                Target("Auth", ("AdamE.Firebase.iOS.Auth", "12.19.3.4"), ("AdamE.Google.iOS.GoogleUtilities", "8.1.5.2"))
            ],
            []);

        var props = BindingSurfaceCoverageBuilder.BuildProps(
            document,
            "coverage.json",
            "all",
            [new BindingSurfacePackageReference { Id = "AdamE.Google.iOS.GoogleAppMeasurement", Version = "12.19.3.2" }]);

        string[] Items(string name) => props.Descendants(name)
            .Select(static item => $"{item.Attribute("Include")!.Value} {item.Attribute("Version")!.Value}")
            .ToArray();
        // The packages the hosts reference themselves go in the item the hosts swap in, whatever the
        // selected targets require. A PackageReference for one here would be overridden by the host's own.
        Assert.Equal(["AdamE.Google.iOS.GoogleAppMeasurement 12.19.3.2"], Items("BindingSurfaceBasePackage"));
        // A support package the host only gets transitively is left to its dependants.
        Assert.Equal(["AdamE.Firebase.iOS.Auth 12.19.3.4"], Items("PackageReference"));
    }

    private static BindingSurfaceCoverageDocument CreateDocument(
        BindingSurfaceDescriptor surface,
        IReadOnlyList<BindingSurfaceWaiver>? waivers = null) =>
        new(
            [
                new BindingSurfaceCoverageTargetDocument(
                    "Core",
                    "AdamE.Firebase.iOS.Core",
                    "VerifyCoreBindingSurfaceAsync",
                    ["source/Firebase/Core/ApiDefinition.cs"],
                    [new BindingSurfacePackageReference { Id = "AdamE.Firebase.iOS.Core", Version = FirebasePackageVersions.DefaultFirebasePackageVersion }],
                    [surface])
            ],
            waivers ?? []);

    private static BindingSurfaceDescriptor CreateSurface(string surfaceId) =>
        new(
            Target: "Core",
            SurfaceId: surfaceId,
            Kind: "bound-type",
            TypeName: "Firebase.Core.App",
            RuntimeTypeName: "Firebase.Core.App",
            AssemblyName: "Firebase.Core",
            ObjectiveCName: "FIRApp",
            ContainerKind: "interface",
            IsProtocol: false,
            IsStatic: false,
            MemberName: null,
            BindingAttribute: null,
            BindingValue: null,
            HasGetter: false,
            HasSetter: false,
            ParameterCount: 0,
            ParameterTypes: [],
            ReturnType: null,
            UnderlyingType: null,
            NativeSelectors: [],
            SourceFile: "source/Firebase/Core/ApiDefinition.cs",
            Signature: "interface App");

    private static BindingSurfaceWaiver CreateWaiver(string surfaceId) =>
        new()
        {
            Target = "Core",
            SurfaceId = surfaceId,
            Kind = "native-owned-callback-type",
            Reason = "unit test",
            Evidence = "unit test",
        };
}
