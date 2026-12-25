#load "poco.cake"
#load "components.cake"
#load "common.cake"
#load "custom_externals_download.cake"
using System.Text.Json;
var SOLUTION_PATH = "./Xamarin.Google.sln";

// Exports one component's dependency closure for a release channel:
//   dotnet cake component_publish.cake --component=Google.Maps --metadata-output=output/maps-metadata.json
// An independent metadata entry point leaves the existing package build fingerprint unchanged.
Task ("component-publish-metadata").Does (() => {
    SetArtifactsDependencies ();
    SetArtifactsPodSpecs ();
    SetArtifactsExtraPodfileLines ();
    var artifacts = new List<Artifact> ();
    var visiting = new HashSet<Artifact> ();
    Action<Artifact> visit = null;
    visit = artifact => {
        if (artifacts.Contains (artifact)) return;
        if (!visiting.Add (artifact)) throw new Exception ("Cyclic dependency closure.");
        foreach (var dependency in artifact.Dependencies ?? new Artifact [0]) visit (dependency);
        visiting.Remove (artifact);
        artifacts.Add (artifact);
    };
    var component = Argument<string> ("component");
    if (!ARTIFACTS.TryGetValue (component, out var root)) throw new Exception ($"Unknown component: {component}");
    visit (root);
    var records = artifacts.Select (a => {
        var project = $"source/{a.ComponentGroup}/{a.CsprojName}/{a.CsprojName}.csproj";
        return new {
            key = ARTIFACTS.First (pair => Object.ReferenceEquals (pair.Value, a)).Key,
            id = XmlPeek (project, "/Project/PropertyGroup/PackageId"), version = a.NugetVersion,
            project, firebase = false, minimumOS = a.MinimunSupportedVersion,
            macOSMinimumSupportedVersion = a.MacOSMinimumSupportedVersion,
            dependencies = (a.Dependencies ?? new Artifact [0]).Select (d => XmlPeek ($"source/{d.ComponentGroup}/{d.CsprojName}/{d.CsprojName}.csproj", "/Project/PropertyGroup/PackageId")).ToArray (),
            pods = a.PodSpecs, extraPodfileLines = a.ExtraPodfileLines,
            downloads = ExternalDownloads.Where (pair => (a.PodSpecs ?? new PodSpec [0]).Any (p => p.Name == pair.Key)).ToDictionary (pair => pair.Key, pair => pair.Value)
        };
    }).ToArray ();
    var destination = Argument<string> ("metadata-output");
    EnsureDirectoryExists (System.IO.Path.GetDirectoryName (destination));
    System.IO.File.WriteAllText (destination, JsonSerializer.Serialize (records, new JsonSerializerOptions { WriteIndented = true }));
});
RunTarget ("component-publish-metadata");
