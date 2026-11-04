using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

var FIREBASE_RELEASE_VERSION = Argument ("firebase-version", "");
var FIREBASE_RELEASE_FROM_VERSION = Argument ("from-version", "");
var FIREBASE_RELEASE_TAG_COMMIT = Argument ("firebase-tag-commit", "");

var FIREBASE_RELEASE_ARTIFACT_KEYS = new [] {
	"Firebase.ABTesting",
	"Firebase.Analytics",
	"Firebase.AppCheck",
	"Firebase.AppDistribution",
	"Firebase.Auth",
	"Firebase.CloudFirestore",
	"Firebase.CloudFunctions",
	"Firebase.CloudMessaging",
	"Firebase.Core",
	"Firebase.Crashlytics",
	"Firebase.Database",
	"Firebase.InAppMessaging",
	"Firebase.Installations",
	"Firebase.PerformanceMonitoring",
	"Firebase.RemoteConfig",
	"Firebase.Storage",
	"Google.GoogleAppMeasurement",
};

var FIREBASE_RELEASE_ARTIFACT_VARIABLES = new [] {
	"FIREBASE_AB_TESTING_ARTIFACT",
	"FIREBASE_ANALYTICS_ARTIFACT",
	"FIREBASE_APP_CHECK_ARTIFACT",
	"FIREBASE_APP_DISTRIBUTION_ARTIFACT",
	"FIREBASE_AUTH_ARTIFACT",
	"FIREBASE_CLOUD_FIRESTORE_ARTIFACT",
	"FIREBASE_CLOUD_FUNCTIONS_ARTIFACT",
	"FIREBASE_CLOUD_MESSAGING_ARTIFACT",
	"FIREBASE_CORE_ARTIFACT",
	"FIREBASE_CRASHLYTICS_ARTIFACT",
	"FIREBASE_DATABASE_ARTIFACT",
	"FIREBASE_IN_APP_MESSAGING_ARTIFACT",
	"FIREBASE_INSTALLATIONS_ARTIFACT",
	"FIREBASE_PERFORMANCE_MONITORING_ARTIFACT",
	"FIREBASE_REMOTE_CONFIG_ARTIFACT",
	"FIREBASE_STORAGE_ARTIFACT",
	"GOOGLE_GOOGLE_APP_MEASUREMENT_ARTIFACT",
};

var FIREBASE_RELEASE_PODSPEC_NAMES = new [] {
	"Firebase",
	"FirebaseABTesting",
	"FirebaseAnalytics",
	"FirebaseAppCheck",
	"FirebaseAppCheckInterop",
	"FirebaseAuth",
	"FirebaseAuthInterop",
	"FirebaseCore",
	"FirebaseCoreExtension",
	"FirebaseCoreInternal",
	"FirebaseCrashlytics",
	"FirebaseDatabase",
	"FirebaseFirestore",
	"FirebaseFirestoreInternal",
	"FirebaseFunctions",
	"FirebaseInstallations",
	"FirebaseMessaging",
	"FirebaseMessagingInterop",
	"FirebasePerformance",
	"FirebaseRemoteConfig",
	"FirebaseRemoteConfigInterop",
	"FirebaseSessions",
	"FirebaseSharedSwift",
	"FirebaseStorage",
	"GoogleAppMeasurement",
};

var FIREBASE_RELEASE_RESOLUTION_PODS = new [] {
	"FirebaseABTesting",
	"FirebaseAnalytics",
	"FirebaseAppCheck",
	"FirebaseAuth",
	"FirebaseCrashlytics",
	"FirebaseDatabase",
	"FirebaseFirestore",
	"FirebaseFunctions",
	"FirebaseInstallations",
	"FirebaseMessaging",
	"FirebasePerformance",
	"FirebaseRemoteConfig",
	"FirebaseStorage",
	"GoogleAppMeasurement",
	"Firebase/AppDistribution",
	"Firebase/InAppMessaging",
};

var FIREBASE_RELEASE_MANUAL_POD_PINS = new Dictionary<string, string> {
	{ "AppCheckCore", "11.3.2" },
	{ "GTMSessionFetcher", "3.5.0" },
	{ "PromisesObjC", "2.4.0" },
	{ "RecaptchaInterop", "101.0.0" },
	{ "BoringSSL-GRPC", "0.0.37" },
	{ "gRPC-Core", "1.69.0" },
	{ "gRPC-C++", "1.69.0" },
	{ "abseil", "1.20240722.0" },
	{ "PromisesSwift", "2.4.0" },
	{ "leveldb-library", "1.22.6" },
	{ "GoogleUtilities", "8.1.5" },
	{ "GoogleDataTransport", "10.1.0" },
	{ "nanopb", "3.30910.0" },
};

var FIREBASE_RELEASE_EXPECTED_RESOLVED_PODS = new [] {
	"AppCheckCore",
	"BoringSSL-GRPC",
	"Firebase",
	"FirebaseABTesting",
	"FirebaseAnalytics",
	"FirebaseAppCheck",
	"FirebaseAppCheckInterop",
	"FirebaseAppDistribution",
	"FirebaseAuth",
	"FirebaseAuthInterop",
	"FirebaseCore",
	"FirebaseCoreExtension",
	"FirebaseCoreInternal",
	"FirebaseCrashlytics",
	"FirebaseDatabase",
	"FirebaseFirestore",
	"FirebaseFirestoreInternal",
	"FirebaseFunctions",
	"FirebaseInAppMessaging",
	"FirebaseInstallations",
	"FirebaseMessaging",
	"FirebaseMessagingInterop",
	"FirebasePerformance",
	"FirebaseRemoteConfig",
	"FirebaseRemoteConfigInterop",
	"FirebaseSessions",
	"FirebaseSharedSwift",
	"FirebaseStorage",
	"GTMSessionFetcher",
	"GoogleAdsOnDeviceConversion",
	"GoogleAppMeasurement",
	"GoogleDataTransport",
	"GoogleUtilities",
	"PromisesObjC",
	"PromisesSwift",
	"RecaptchaInterop",
	"abseil",
	"gRPC-C++",
	"gRPC-Core",
	"leveldb-library",
	"nanopb",
};

var FIREBASE_RELEASE_NATIVE_FRAMEWORK_ALIASES = new Dictionary<string, string []> {
	{ "GoogleAppMeasurement", new [] { "GoogleAppMeasurementIdentitySupport" } },
};

class FirebaseReleaseContext
{
	public string TargetVersion { get; set; }
	public string FromVersion { get; set; }
	public string TagCommit { get; set; }
	public string UploadSymbolsSha256 { get; set; }
	public Dictionary<string, FirebaseReleaseDownloadInfo> ExternalDownloads { get; set; }
	public Dictionary<string, FirebaseReleaseNativeMetadata> FromNativeMetadata { get; set; }
	public Dictionary<string, FirebaseReleaseNativeMetadata> TargetNativeMetadata { get; set; }
	public Dictionary<string, FirebaseReleaseNativeMetadata> FromMacOSNativeMetadata { get; set; }
	public Dictionary<string, FirebaseReleaseNativeMetadata> TargetMacOSNativeMetadata { get; set; }
}

class FirebaseReleaseDownloadInfo
{
	public string Id { get; set; }
	public string Version { get; set; }
	public string ArchiveKey { get; set; }
	public string ExpectedSha256 { get; set; }
}

class FirebaseReleaseNativeMetadata
{
	public string FrameworkName { get; set; }
	public List<string> Frameworks { get; set; } = new List<string> ();
	public List<string> WeakFrameworks { get; set; } = new List<string> ();
	public List<string> LinkerFlags { get; set; } = new List<string> ();
}

class FirebaseReleasePodResolution
{
	public Dictionary<string, string> Versions { get; set; }
	public HashSet<string> Names { get; set; }
}

class FirebaseReleaseTextFile
{
	public string Text { get; set; }
	public bool HasUtf8Bom { get; set; }
}

class FirebaseReleaseFileUpdate
{
	public FilePath Path { get; set; }
	public string OriginalText { get; set; }
	public string UpdatedText { get; set; }
	public bool HasUtf8Bom { get; set; }
	public bool Changed => !string.Equals (OriginalText, UpdatedText, StringComparison.Ordinal);
}

Task ("firebase-release-check")
	.Does (() => RunFirebaseReleaseTooling (applyChanges: false));

Task ("firebase-release-update")
	.Does (() => RunFirebaseReleaseTooling (applyChanges: true));

void RunFirebaseReleaseTooling (bool applyChanges)
{
    if (FileExists("source/Firebase/native-assets.json")) {
        if (applyChanges)
            throw new Exception("Firebase 13 uses the pinned official archive and native-assets.json. Automated updates and publication are disabled for this experiment; verify a new official archive/digest before updating its manifest and fixtures.");
        var manifest = JsonDocument.Parse(System.IO.File.ReadAllText("source/Firebase/native-assets.json"));
        var pinnedVersion = manifest.RootElement.GetProperty("releaseVersion").GetString();
        if (!string.IsNullOrWhiteSpace(FIREBASE_RELEASE_VERSION) && FIREBASE_RELEASE_VERSION != pinnedVersion)
            throw new Exception($"This experiment validates only Firebase {pinnedVersion}; no CocoaPods or source-build fallback is available.");
        var args = new ProcessArgumentBuilder();
        args.AppendQuoted("tools/firebase13/native.py").Append("release-check");
        var archive = Argument("archive", "");
        var cache = Argument("cache", "");
        if (!string.IsNullOrWhiteSpace(archive)) args.Append("--archive").AppendQuoted(archive);
        if (!string.IsNullOrWhiteSpace(cache)) args.Append("--cache").AppendQuoted(cache);
        if (StartProcess("python3", new ProcessSettings { Arguments = args }) != 0)
            throw new Exception("Firebase 13 archive release check failed.");
        return;
    }

	var context = CreateFirebaseReleaseContext ();
	var updates = GetFirebaseReleaseFileUpdates (context);
	var changedUpdates = updates.Where (u => u.Changed).ToList ();

	if (changedUpdates.Count == 0) {
		Information ($"Firebase release metadata is already aligned to {context.TargetVersion}.");
		return;
	}

	foreach (var update in changedUpdates)
		Information ($"{(applyChanges ? "Updating" : "Drift")}: {update.Path}");

	if (!applyChanges)
		throw new Exception ($"Firebase release metadata drift found in {changedUpdates.Count} file(s). Run --target=firebase-release-update --firebase-version={context.TargetVersion} to apply.");

	foreach (var update in changedUpdates)
		WriteFirebaseReleaseTextFile (update.Path, update.UpdatedText, update.HasUtf8Bom);

	Information ($"Updated {changedUpdates.Count} Firebase release metadata file(s) to {context.TargetVersion}.");
}

FirebaseReleaseContext CreateFirebaseReleaseContext ()
{
	if (string.IsNullOrWhiteSpace (FIREBASE_RELEASE_VERSION))
		throw new Exception ("Missing --firebase-version=<version>.");

	SetArtifactsDependencies ();
	SetArtifactsPodSpecs ();

	var fromVersion = string.IsNullOrWhiteSpace (FIREBASE_RELEASE_FROM_VERSION)
		? InferFirebaseReleaseFromVersion ()
		: FIREBASE_RELEASE_FROM_VERSION;

	var tagCommit = string.IsNullOrWhiteSpace (FIREBASE_RELEASE_TAG_COMMIT)
		? ResolveFirebaseReleaseTagCommit (FIREBASE_RELEASE_VERSION)
		: FIREBASE_RELEASE_TAG_COMMIT;

	var externalDownloads = ResolveFirebaseReleaseExternalDownloads (FIREBASE_RELEASE_VERSION);
	var podResolution = ResolveFirebaseReleasePodfile (FIREBASE_RELEASE_VERSION);
	ValidateFirebaseReleaseResolvedPodSet (podResolution);
	// Check upstream membership before adding pins, so pins cannot hide removed dependencies.
	var pinnedPodResolution = ResolveFirebaseReleasePodfile (FIREBASE_RELEASE_VERSION, useRepositoryPins: true);
	ValidateFirebaseReleaseResolvedPods (pinnedPodResolution);
	ValidateFirebaseReleaseResolvedPodSet (pinnedPodResolution);
	var targetNativeMetadata = ResolveFirebaseReleaseNativeMetadata (FIREBASE_RELEASE_VERSION);
	var fromNativeMetadata = string.Equals (fromVersion, FIREBASE_RELEASE_VERSION, StringComparison.Ordinal)
		? targetNativeMetadata
		: ResolveFirebaseReleaseNativeMetadata (fromVersion);
	var targetMacOSNativeMetadata = ResolveFirebaseReleaseNativeMetadata (FIREBASE_RELEASE_VERSION, "osx");
	var fromMacOSNativeMetadata = string.Equals (fromVersion, FIREBASE_RELEASE_VERSION, StringComparison.Ordinal)
		? targetMacOSNativeMetadata
		: ResolveFirebaseReleaseNativeMetadata (fromVersion, "osx");

	return new FirebaseReleaseContext {
		TargetVersion = FIREBASE_RELEASE_VERSION,
		FromVersion = fromVersion,
		TagCommit = tagCommit,
		UploadSymbolsSha256 = ResolveFirebaseUploadSymbolsSha256 (tagCommit),
		ExternalDownloads = externalDownloads,
		FromNativeMetadata = fromNativeMetadata,
		TargetNativeMetadata = targetNativeMetadata,
		FromMacOSNativeMetadata = fromMacOSNativeMetadata,
		TargetMacOSNativeMetadata = targetMacOSNativeMetadata
	};
}

string InferFirebaseReleaseFromVersion ()
{
	// A fourth component is a binding revision of the same native SDK; pods only exist for the first three.
	var versions = FIREBASE_RELEASE_ARTIFACT_KEYS
		.Select (key => string.Join (".", ARTIFACTS [key].NugetVersion.Split ('.').Take (3)))
		.Distinct ()
		.OrderBy (version => version)
		.ToArray ();

	if (versions.Length != 1)
		throw new Exception ($"Cannot infer --from-version because Firebase release artifacts have multiple versions: {string.Join (", ", versions)}.");

	return versions [0];
}

List<FirebaseReleaseFileUpdate> GetFirebaseReleaseFileUpdates (FirebaseReleaseContext context)
{
	var updates = new List<FirebaseReleaseFileUpdate> ();

	updates.Add (CreateFirebaseReleaseFileUpdate ("components.cake", text => UpdateFirebaseReleaseComponentsCake (text, context.TargetVersion)));
	updates.Add (CreateFirebaseReleaseFileUpdate ("custom_externals_download.cake", text => UpdateFirebaseReleaseExternalDownloadsCake (text, context.ExternalDownloads)));
	updates.Add (CreateFirebaseReleaseFileUpdate ("scripts/FirebaseBindingAudit/BindingSurfaceCoverage.cs", text => UpdateFirebaseReleaseBindingSurfaceCoverage (text, context.TargetVersion)));
	updates.Add (CreateFirebaseReleaseFileUpdate ("scripts/FirebaseBindingAudit.Tests/BindingSurfaceCoverageValidatorTests.cs", text => UpdateFirebaseReleaseBindingSurfaceCoverageTests (text)));
	updates.Add (CreateFirebaseReleaseFileUpdate ("tests/E2E/Firebase.Foundation/binding-surface-coverage.json", text => UpdateFirebaseReleaseBindingSurfaceCoverageManifest (text, context.TargetVersion)));
	updates.Add (CreateFirebaseReleaseFileUpdate ("tests/E2E/Firebase.Foundation/runtime-drift-cases.json", text => UpdateFirebaseReleaseBindingSurfaceCoverageManifest (text, context.TargetVersion)));
	updates.Add (CreateFirebaseReleaseFileUpdate ("tests/E2E/Firebase.Foundation/FirebaseFoundationE2E/FirebaseFoundationE2E.csproj", text => UpdateFirebaseReleaseE2EProject (text, context.TargetVersion)));
	updates.Add (CreateFirebaseReleaseFileUpdate ("tests/E2E/Firebase.Foundation/FirebaseFoundationE2E.Mac/FirebaseFoundationE2E.Mac.csproj", text => UpdateFirebaseReleaseE2EProject (text, context.TargetVersion)));

	foreach (var artifact in FIREBASE_RELEASE_ARTIFACT_KEYS.Select (key => ARTIFACTS [key]))
		updates.Add (CreateFirebaseReleaseFileUpdate (GetArtifactProjectPath (artifact), text => UpdateFirebaseReleaseProjectFile (text, artifact, context)));

	foreach (var targetPath in GetFirebaseReleaseTargetsFiles ())
		updates.Add (CreateFirebaseReleaseFileUpdate (targetPath, text => UpdateFirebaseReleaseTargetsFile (text, context.TargetVersion, context.TagCommit, context.UploadSymbolsSha256)));

	return updates;
}

FilePath GetArtifactProjectPath (Artifact artifact)
	=> new FilePath ($"source/{artifact.ComponentGroup}/{artifact.CsprojName}/{artifact.CsprojName}.csproj");

IEnumerable<FilePath> GetFirebaseReleaseTargetsFiles ()
{
	yield return new FilePath ("source/Firebase/Crashlytics/Crashlytics.targets");
}

FirebaseReleaseFileUpdate CreateFirebaseReleaseFileUpdate (string relativePath, Func<string, string> update)
	=> CreateFirebaseReleaseFileUpdate (new FilePath (relativePath), update);

FirebaseReleaseFileUpdate CreateFirebaseReleaseFileUpdate (FilePath relativePath, Func<string, string> update)
{
	var textFile = ReadFirebaseReleaseTextFile (relativePath);
	var updatedText = update (textFile.Text);
	if (!string.Equals (textFile.Text, updatedText, StringComparison.Ordinal))
		updatedText = NormalizeFirebaseReleaseUpdatedText (textFile.Text, updatedText);

	return new FirebaseReleaseFileUpdate {
		Path = relativePath,
		OriginalText = textFile.Text,
		UpdatedText = updatedText,
		HasUtf8Bom = textFile.HasUtf8Bom
	};
}

string NormalizeFirebaseReleaseUpdatedText (string originalText, string updatedText)
{
	var originalLines = originalText.Split ('\n');
	var updatedLines = updatedText.Split ('\n');

	for (var i = 0; i < updatedLines.Length; i++)
		if (i >= originalLines.Length || !string.Equals (originalLines [i], updatedLines [i], StringComparison.Ordinal))
			updatedLines [i] = TrimFirebaseReleaseLineTrailingWhitespace (updatedLines [i]);

	updatedText = string.Join ("\n", updatedLines);
	return updatedText.EndsWith ("\n", StringComparison.Ordinal)
		? updatedText
		: updatedText + "\n";
}

string TrimFirebaseReleaseLineTrailingWhitespace (string line)
{
	var hasCarriageReturn = line.EndsWith ("\r", StringComparison.Ordinal);
	var content = hasCarriageReturn ? line.Substring (0, line.Length - 1) : line;
	content = Regex.Replace (content, "[\\t ]+$", "");
	return hasCarriageReturn ? content + "\r" : content;
}

FirebaseReleaseTextFile ReadFirebaseReleaseTextFile (FilePath relativePath)
{
	var absolutePath = MakeAbsolute (relativePath);
	var bytes = System.IO.File.ReadAllBytes (absolutePath.FullPath);
	var hasUtf8Bom = bytes.Length >= 3 && bytes [0] == 0xEF && bytes [1] == 0xBB && bytes [2] == 0xBF;

	return new FirebaseReleaseTextFile {
		Text = System.IO.File.ReadAllText (absolutePath.FullPath, Encoding.UTF8),
		HasUtf8Bom = hasUtf8Bom
	};
}

void WriteFirebaseReleaseTextFile (FilePath relativePath, string text, bool hasUtf8Bom)
{
	var absolutePath = MakeAbsolute (relativePath);
	System.IO.File.WriteAllText (absolutePath.FullPath, text, new UTF8Encoding (hasUtf8Bom));
}

string UpdateFirebaseReleaseComponentsCake (string text, string targetVersion)
{
	foreach (var variableName in FIREBASE_RELEASE_ARTIFACT_VARIABLES)
		text = ReplaceFirebaseReleaseArtifactVersion (text, variableName, targetVersion);

	foreach (var podSpecName in FIREBASE_RELEASE_PODSPEC_NAMES)
		text = ReplaceFirebaseReleasePodSpecVersion (text, podSpecName, ResolveFirebaseNativeReleaseVersion (podSpecName, targetVersion));

	return text;
}

// A fourth version component is a binding revision of the same native SDK. Tags and pods exist only
// for the first three, so the revision stays for as long as those are unchanged.
string KeepFirebaseReleaseBindingRevision (string existingVersion, string targetVersion)
{
	var parts = existingVersion.Trim ().Split ('.');
	return parts.Length == 4 && string.Join (".", parts.Take (3)) == targetVersion ? existingVersion.Trim () : targetVersion;
}

string ReplaceFirebaseReleaseVersion (string text, string pattern, string targetVersion)
	=> Regex.Replace (text, pattern, match =>
		match.Groups [1].Value + KeepFirebaseReleaseBindingRevision (match.Groups [2].Value, targetVersion) + match.Groups [3].Value);

string ReplaceFirebaseReleaseArtifactVersion (string text, string variableName, string targetVersion)
{
	var pattern = "(" + Regex.Escape (variableName) + "\\s*=\\s*new Artifact\\s*\\(\\s*\"[^\"]+\"\\s*,\\s*\")([^\"]+)(\")";
	return ReplaceFirebaseReleaseVersion (text, pattern, targetVersion);
}

string ReplaceFirebaseReleasePodSpecVersion (string text, string podSpecName, string targetVersion)
{
	var pattern = "(PodSpec\\.Create\\s*\\(\\s*\"" + Regex.Escape (podSpecName) + "\"\\s*,\\s*\")([^\"]+)(\")";
	return Regex.Replace (text, pattern, "${1}" + targetVersion + "${3}");
}

string UpdateFirebaseReleaseExternalDownloadsCake (string text, Dictionary<string, FirebaseReleaseDownloadInfo> externalDownloads)
{
	foreach (var pair in externalDownloads) {
		var source = pair.Value;
		if (!Regex.IsMatch (source.ExpectedSha256 ?? "", "^[a-fA-F0-9]{64}$"))
			throw new Exception ($"Missing or invalid archive SHA-256 for {source.Id}.");
		var pattern = "(\\{\\s*\"" + Regex.Escape (source.Id) + "\"\\s*,\\s*new ExternalDownloadSource\\s*\\(\\s*\"" + Regex.Escape (source.Id) + "\"\\s*,\\s*)\"[^\"]+\"\\s*,\\s*\"[^\"]+\"(?:\\s*,\\s*expectedSha256:\\s*\"[^\"]+\")?(\\s*\\)\\s*\\},)";
		if (Regex.Matches (text, pattern).Count != 1)
			throw new Exception ($"Expected one supported download declaration for {source.Id}.");
		text = Regex.Replace (text, pattern, "${1}\"" + source.Version + "\", \"" + source.ArchiveKey + "\", expectedSha256: \"" + source.ExpectedSha256 + "\"${2}");
	}

	return text;
}

string UpdateFirebaseReleaseProjectFile (string text, Artifact artifact, FirebaseReleaseContext context)
{
	text = ReplaceFirebaseReleaseXmlElement (text, "AssemblyVersion", context.TargetVersion);
	text = ReplaceFirebaseReleaseXmlElement (text, "FileVersion", context.TargetVersion);
	text = ReplaceFirebaseReleasePackageVersion (text, context.TargetVersion);

	if (artifact.Id == "Firebase.Analytics")
		text = ReplaceFirebaseReleasePackageReferenceVersion (text, "AdamE.Google.iOS.GoogleAppMeasurement", context.TargetVersion);

	// A project that does not build for macOS has no macOS linker metadata to keep in step.
	var targetsMacOS = Regex.IsMatch (text, "<TargetFrameworks?>[^<]*-macos");
	text = UpdateFirebaseReleaseNativeReferences (
		text,
		context.FromNativeMetadata,
		context.TargetNativeMetadata,
		targetsMacOS ? context.FromMacOSNativeMetadata : null,
		targetsMacOS ? context.TargetMacOSNativeMetadata : null);
	return text;
}

string ReplaceFirebaseReleaseXmlElement (string text, string elementName, string targetVersion)
{
	var pattern = "(<" + Regex.Escape (elementName) + ">)([^<]+)(</" + Regex.Escape (elementName) + ">)";
	return ReplaceFirebaseReleaseVersion (text, pattern, targetVersion);
}

string ReplaceFirebaseReleasePackageVersion (string text, string targetVersion)
{
	return Regex.Replace (
		text,
		"(<PackageVersion>)([^<]+)(</PackageVersion>)",
		match => match.Groups [2].Value.Contains ("-")
			? match.Value
			: match.Groups [1].Value + KeepFirebaseReleaseBindingRevision (match.Groups [2].Value, targetVersion) + match.Groups [3].Value);
}

string ReplaceFirebaseReleasePackageReferenceVersion (string text, string packageId, string targetVersion)
{
	var pattern = "(<PackageReference\\s+Include=\"" + Regex.Escape (packageId) + "\"\\s+Version=\")([^\"]+)(\")";
	return Regex.Replace (text, pattern, match => {
		var version = KeepFirebaseReleaseBindingRevision (match.Groups [2].Value.Trim ('[', ']'), targetVersion);
		var dependencyVersion = packageId == "AdamE.Google.iOS.GoogleAppMeasurement" ? $"[{version}]" : version;
		return match.Groups [1].Value + dependencyVersion + match.Groups [3].Value;
	});
}

string UpdateFirebaseReleaseNativeReferences (
	string text,
	Dictionary<string, FirebaseReleaseNativeMetadata> fromMetadata,
	Dictionary<string, FirebaseReleaseNativeMetadata> targetMetadata,
	Dictionary<string, FirebaseReleaseNativeMetadata> fromMacOSMetadata = null,
	Dictionary<string, FirebaseReleaseNativeMetadata> targetMacOSMetadata = null)
{
	var pattern = "(<_?NativeReference\\b[^>]*Include=\"([^\"]+\\.xcframework)\"[^>]*>)([\\s\\S]*?)(</_?NativeReference>)";
	return Regex.Replace (text, pattern, match => {
		var frameworkName = GetFirebaseReleaseFrameworkNameFromInclude (match.Groups [2].Value);
		if (string.IsNullOrWhiteSpace (frameworkName))
			return match.Value;

		var from = fromMetadata.ContainsKey (frameworkName)
			? fromMetadata [frameworkName]
			: new FirebaseReleaseNativeMetadata { FrameworkName = frameworkName };
		var target = targetMetadata.ContainsKey (frameworkName)
			? targetMetadata [frameworkName]
			: new FirebaseReleaseNativeMetadata { FrameworkName = frameworkName };

		if (!fromMetadata.ContainsKey (frameworkName) && !targetMetadata.ContainsKey (frameworkName))
			return match.Value;

		var block = match.Value;
		block = UpdateFirebaseReleaseNativeReferenceElement (block, "Frameworks", from.Frameworks, target.Frameworks);
		block = UpdateFirebaseReleaseNativeReferenceElement (block, "WeakFrameworks", from.WeakFrameworks, target.WeakFrameworks);
		block = UpdateFirebaseReleaseNativeReferenceElement (block, "LinkerFlags", from.LinkerFlags, target.LinkerFlags);

		// The reference is not built into the macOS package at all. Only the whole exclusion counts:
		// a longer condition that contains it can still hold on macOS.
		if (fromMacOSMetadata == null || targetMacOSMetadata == null || Regex.IsMatch (match.Groups [1].Value, "\\sCondition=\"\\$\\(\\[MSBuild\\]::GetTargetPlatformIdentifier\\('\\$\\(TargetFramework\\)'\\)\\)\\s*!=\\s*'macos'\""))
			return block;

		var fromMacOS = fromMacOSMetadata.ContainsKey (frameworkName)
			? fromMacOSMetadata [frameworkName]
			: new FirebaseReleaseNativeMetadata { FrameworkName = frameworkName };
		var targetMacOS = targetMacOSMetadata.ContainsKey (frameworkName)
			? targetMacOSMetadata [frameworkName]
			: new FirebaseReleaseNativeMetadata { FrameworkName = frameworkName };

		block = UpdateFirebaseReleaseMacOSNativeReferenceElement (block, match.Value, frameworkName, "Frameworks", fromMacOS.Frameworks, targetMacOS.Frameworks);
		block = UpdateFirebaseReleaseMacOSNativeReferenceElement (block, match.Value, frameworkName, "WeakFrameworks", fromMacOS.WeakFrameworks, targetMacOS.WeakFrameworks);
		block = UpdateFirebaseReleaseMacOSNativeReferenceElement (block, match.Value, frameworkName, "LinkerFlags", fromMacOS.LinkerFlags, targetMacOS.LinkerFlags);
		return block;
	});
}

// A macOS build takes an element conditioned on the macOS platform over the shared one. Where a
// reference has such an element, it follows the podspec's macOS metadata. Where it has none, macOS
// links what the shared element says, and that has to cover what the podspec asks for on macOS.
// originalBlock is the reference before this run changed its shared elements.
string UpdateFirebaseReleaseMacOSNativeReferenceElement (string block, string originalBlock, string frameworkName, string elementName, List<string> fromTokens, List<string> targetTokens)
{
	var name = Regex.Escape (elementName);
	// Only the one condition the projects use is understood, written out in full: a longer condition
	// that merely ends the same way would apply to fewer builds than the metadata is needed in.
	var macOSOpenTag = "^<" + name + "\\s+Condition=\"\\$\\(\\[MSBuild\\]::GetTargetPlatformIdentifier\\('\\$\\(TargetFramework\\)'\\)\\)\\s*==\\s*'macos'\"\\s*>$";
	var conditioned = Regex.Matches (block, "(<" + name + "\\s[^>]*>)([^<]*)(</" + name + ">)");
	if (Regex.IsMatch (block, "<" + name + "\\b[^>]*/>") || conditioned.Count > 1 || (conditioned.Count == 1 && !Regex.IsMatch (conditioned [0].Groups [1].Value, macOSOpenTag)))
		throw new Exception ($"{frameworkName} has a <{elementName}> the release tooling does not understand: a condition other than the macOS one, or an element with no closing tag. Update its native metadata by hand.");

	if (conditioned.Count == 1) {
		// MSBuild takes the last value, so the macOS element only wins when it comes second.
		var shared = Regex.Match (block, "<" + name + ">");
		if (shared.Success && shared.Index > conditioned [0].Index)
			throw new Exception ($"{frameworkName} has its macOS <{elementName}> before the shared one, so macOS builds ignore it. Move the macOS element below the shared one.");

		var existingTokens = SplitFirebaseReleaseNativeMetadataTokens (conditioned [0].Groups [2].Value);
		// An empty macOS element still replaces the shared one, so it stays.
		var updatedValue = string.Join (" ", MergeFirebaseReleaseNativeMetadataTokens (existingTokens, fromTokens, targetTokens));
		return block.Substring (0, conditioned [0].Groups [2].Index) + updatedValue + block.Substring (conditioned [0].Groups [2].Index + conditioned [0].Groups [2].Length);
	}

	var sharedTokens = ReadFirebaseReleaseNativeReferenceTokens (block, elementName);
	var originalSharedTokens = ReadFirebaseReleaseNativeReferenceTokens (originalBlock, elementName);
	var missing = targetTokens.Where (token => !sharedTokens.Contains (token)).ToList ();
	var removed = fromTokens.Where (token => !targetTokens.Contains (token) && sharedTokens.Contains (token)).ToList ();
	// What this run adds for iOS would reach macOS as well.
	var added = sharedTokens.Where (token => !originalSharedTokens.Contains (token) && !targetTokens.Contains (token)).ToList ();
	if (missing.Count == 0 && removed.Count == 0 && added.Count == 0)
		return block;

	var details = new List<string> ();
	if (missing.Count > 0)
		details.Add ("macOS needs " + string.Join (" ", missing));
	if (removed.Count > 0)
		details.Add ("macOS no longer uses " + string.Join (" ", removed));
	if (added.Count > 0)
		details.Add ("iOS gains " + string.Join (" ", added) + ", which macOS does not use");
	throw new Exception ($"{frameworkName} <{elementName}> differs on macOS ({string.Join ("; ", details)}), and the reference has no macOS element. Add a <{elementName}> with the macOS condition to its NativeReference, then run this again.");
}

string GetFirebaseReleaseFrameworkNameFromInclude (string include)
{
	var normalized = include.Replace ('\\', '/');
	var match = Regex.Match (normalized, "(^|/)([^/]+)\\.xcframework$");
	return match.Success ? match.Groups [2].Value : null;
}

string UpdateFirebaseReleaseNativeReferenceElement (string block, string elementName, List<string> fromTokens, List<string> targetTokens)
{
	var existingTokens = ReadFirebaseReleaseNativeReferenceTokens (block, elementName);
	var updatedTokens = MergeFirebaseReleaseNativeMetadataTokens (existingTokens, fromTokens, targetTokens);
	var updatedValue = string.Join (" ", updatedTokens);
	return SetFirebaseReleaseNativeReferenceElementValue (block, elementName, updatedValue);
}

List<string> ReadFirebaseReleaseNativeReferenceTokens (string block, string elementName)
{
	var match = Regex.Match (block, "<" + Regex.Escape (elementName) + ">([^<]*)</" + Regex.Escape (elementName) + ">");
	if (!match.Success || string.IsNullOrWhiteSpace (match.Groups [1].Value))
		return new List<string> ();

	return match.Groups [1].Value
		.Split (new [] { ' ', '\t', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)
		.ToList ();
}

List<string> MergeFirebaseReleaseNativeMetadataTokens (List<string> existingTokens, List<string> fromTokens, List<string> targetTokens)
{
	var fromSet = new HashSet<string> (fromTokens, StringComparer.Ordinal);
	var targetSet = new HashSet<string> (targetTokens, StringComparer.Ordinal);
	var result = new List<string> ();

	foreach (var token in existingTokens) {
		if (fromSet.Contains (token) && !targetSet.Contains (token))
			continue;

		AddFirebaseReleaseUniqueToken (result, token);
	}

	foreach (var token in targetTokens)
		AddFirebaseReleaseUniqueToken (result, token);

	return result;
}

string SetFirebaseReleaseNativeReferenceElementValue (string block, string elementName, string value)
{
	var elementPattern = "(<" + Regex.Escape (elementName) + ">)([^<]*)(</" + Regex.Escape (elementName) + ">)";
	if (Regex.IsMatch (block, elementPattern)) {
		if (string.IsNullOrWhiteSpace (value))
			return Regex.Replace (block, "\\r?\\n\\s*<" + Regex.Escape (elementName) + ">[^<]*</" + Regex.Escape (elementName) + ">", "");

		return Regex.Replace (block, elementPattern, "${1}" + value + "${3}");
	}

	if (string.IsNullOrWhiteSpace (value))
		return block;

	// A conditioned element of the same name overrides the shared one only from below it.
	var overrideMatch = Regex.Match (block, "(\\r?\\n)([ \\t]*)<" + Regex.Escape (elementName) + "\\s");
	if (overrideMatch.Success)
		return block.Insert (overrideMatch.Index, overrideMatch.Groups [1].Value + overrideMatch.Groups [2].Value + "<" + elementName + ">" + value + "</" + elementName + ">");

	var closeMatch = Regex.Match (block, "(\\r?\\n)(\\s*)(</_?NativeReference>)");
	if (!closeMatch.Success)
		return block;

	var childIndent = closeMatch.Groups [2].Value + "  ";
	var insertion = closeMatch.Groups [1].Value + childIndent + "<" + elementName + ">" + value + "</" + elementName + ">";
	return Regex.Replace (block, "(\\r?\\n)(\\s*)(</_?NativeReference>)", insertion + "${1}${2}${3}", RegexOptions.None, TimeSpan.FromSeconds (1));
}

string UpdateFirebaseReleaseTargetsFile (string text, string targetVersion, string tagCommit, string scriptSha256)
{
	text = Regex.Replace (text, "(<_[^>]+AssemblyName>[^<]* Version=)([^,]+)(,)", "${1}" + targetVersion + "${3}");
	if (!Regex.IsMatch (scriptSha256, "^[a-fA-F0-9]{64}$"))
		throw new Exception ("Invalid Crashlytics upload tool digest.");
	if (!text.Contains ("<_FirebaseCrashlyticsScriptSha256>"))
		throw new Exception ("Crashlytics targets are missing the upload tool digest contract.");
	text = Regex.Replace (text, "(<_FirebaseCrashlyticsScriptSha256>)[^<]*(</_FirebaseCrashlyticsScriptSha256>)", "${1}" + scriptSha256.ToLowerInvariant () + "${2}");
	text = Regex.Replace (text, "(<_FirebaseCrashlyticsItemsFolder>FCrshlytcs-)([^<]+)(</_FirebaseCrashlyticsItemsFolder>)", "${1}" + targetVersion + "${3}");
	text = Regex.Replace (
		text,
		"https://raw\\.githubusercontent\\.com/firebase/firebase-ios-sdk/[^/]+/Crashlytics/upload-symbols",
		"https://raw.githubusercontent.com/firebase/firebase-ios-sdk/" + tagCommit + "/Crashlytics/upload-symbols");
	return text;
}

string UpdateFirebaseReleaseBindingSurfaceCoverage (string text, string targetVersion)
{
	if (text.Contains ("DefaultFirebasePackageVersion"))
		return ReplaceFirebaseReleaseVersion (text, "(DefaultFirebasePackageVersion\\s*=\\s*\")([^\"]+)(\")", targetVersion);

	var newLine = text.Contains ("\r\n") ? "\r\n" : "\n";
	var namespaceLine = "namespace FirebaseBindingAudit;" + newLine;
	var versionClass =
		namespaceLine + newLine +
		"internal static class FirebasePackageVersions" + newLine +
		"{" + newLine +
		"    public const string DefaultFirebasePackageVersion = \"" + targetVersion + "\";" + newLine +
		"}" + newLine;

	text = text.Replace (namespaceLine, versionClass);
	text = Regex.Replace (text, "(public\\s+string\\s+Version\\s*\\{\\s*get;\\s*set;\\s*\\}\\s*=\\s*)\"[^\"]+\";", "${1}FirebasePackageVersions.DefaultFirebasePackageVersion;");
	text = Regex.Replace (text, "(AddPackage\\s*\\(\\s*requiredPackages\\s*,\\s*targetManifest\\.PackageId\\s*,\\s*)\"[^\"]+\"(\\s*\\)\\s*;)", "${1}FirebasePackageVersions.DefaultFirebasePackageVersion${2}");
	text = Regex.Replace (text, "(string\\.IsNullOrWhiteSpace\\s*\\(\\s*version\\s*\\)\\s*\\?\\s*)\"[^\"]+\"(\\s*:\\s*version)", "${1}FirebasePackageVersions.DefaultFirebasePackageVersion${2}");
	return text;
}

string UpdateFirebaseReleaseBindingSurfaceCoverageTests (string text)
{
	return Regex.Replace (
		text,
		"(new\\s+BindingSurfacePackageReference\\s*\\{\\s*Id\\s*=\\s*\"AdamE\\.Firebase\\.iOS\\.Core\"\\s*,\\s*Version\\s*=\\s*)\"[^\"]+\"(\\s*\\})",
		"${1}FirebasePackageVersions.DefaultFirebasePackageVersion${2}");
}

string UpdateFirebaseReleaseBindingSurfaceCoverageManifest (string text, string targetVersion)
{
	return ReplaceFirebaseReleaseVersion (
		text,
		"(\"id\"\\s*:\\s*\"AdamE\\.Firebase\\.iOS\\.[^\"]+\"\\s*,\\s*\\r?\\n\\s*\"version\"\\s*:\\s*\")([^\"]+)(\")",
		targetVersion);
}

string UpdateFirebaseReleaseE2EProject (string text, string targetVersion)
{
	var newLine = text.Contains ("\r\n") ? "\r\n" : "\n";

	if (!text.Contains ("<FirebasePackageVersion>")) {
		var marker = "    <BindingSurfaceCoveragePropsPath></BindingSurfaceCoveragePropsPath>" + newLine;
		var insertion =
			"    <FirebasePackageVersion>" + targetVersion + "</FirebasePackageVersion>" + newLine +
			"    <GoogleAppMeasurementPackageVersion>" + targetVersion + "</GoogleAppMeasurementPackageVersion>" + newLine;
		text = text.Replace (marker, marker + insertion);
	} else {
		text = ReplaceFirebaseReleaseXmlElement (text, "FirebasePackageVersion", targetVersion);
		text = ReplaceFirebaseReleaseXmlElement (text, "GoogleAppMeasurementPackageVersion", targetVersion);
	}

	text = Regex.Replace (text, "(<PackageReference\\s+Include=\"AdamE\\.Firebase\\.iOS\\.[^\"]+\"\\s+Version=\")([^\"]+)(\")", "${1}$(FirebasePackageVersion)${3}");
	text = Regex.Replace (text, "(<PackageReference\\s+Include=\"AdamE\\.Google\\.iOS\\.GoogleAppMeasurement\"\\s+Version=\")([^\"]+)(\")", "${1}$(GoogleAppMeasurementPackageVersion)${3}");

	return text;
}

// platform is the podspec's own name for it: "ios", or "osx" for macOS.
Dictionary<string, FirebaseReleaseNativeMetadata> ResolveFirebaseReleaseNativeMetadata (string firebaseVersion, string platform = "ios")
{
	var podFrameworkNames = GetFirebaseReleaseKnownPodFrameworkNames ();
	var metadataByFrameworkName = new Dictionary<string, FirebaseReleaseNativeMetadata> (StringComparer.Ordinal);

	foreach (var artifact in FIREBASE_RELEASE_ARTIFACT_KEYS.Select (key => ARTIFACTS [key])) {
		if (artifact.PodSpecs == null)
			continue;

		foreach (var podSpec in artifact.PodSpecs) {
			var metadata = ResolveFirebaseReleasePodSpecNativeMetadata (podSpec, firebaseVersion, podFrameworkNames, platform);
			metadataByFrameworkName [metadata.FrameworkName] = metadata;

			if (!FIREBASE_RELEASE_NATIVE_FRAMEWORK_ALIASES.ContainsKey (metadata.FrameworkName))
				continue;

			foreach (var alias in FIREBASE_RELEASE_NATIVE_FRAMEWORK_ALIASES [metadata.FrameworkName])
				metadataByFrameworkName [alias] = new FirebaseReleaseNativeMetadata {
					FrameworkName = alias,
					Frameworks = metadata.Frameworks.ToList (),
					WeakFrameworks = metadata.WeakFrameworks.ToList (),
					LinkerFlags = metadata.LinkerFlags.ToList (),
				};
		}
	}

	return metadataByFrameworkName;
}

HashSet<string> GetFirebaseReleaseKnownPodFrameworkNames ()
{
	var result = new HashSet<string> (StringComparer.Ordinal);

	foreach (var artifact in ARTIFACTS.Values) {
		if (artifact.PodSpecs == null)
			continue;

		foreach (var podSpec in artifact.PodSpecs)
			result.Add (podSpec.FrameworkName);
	}

	foreach (var alias in FIREBASE_RELEASE_NATIVE_FRAMEWORK_ALIASES.SelectMany (pair => pair.Value))
		result.Add (alias);

	return result;
}

FirebaseReleaseNativeMetadata ResolveFirebaseReleasePodSpecNativeMetadata (PodSpec podSpec, string firebaseVersion, HashSet<string> podFrameworkNames, string platform = "ios")
{
	var podVersion = GetFirebaseReleasePodSpecVersion (podSpec, firebaseVersion);
	var specJson = RunPodSpecCatExact (podSpec.Name, podVersion);
	return ReadFirebaseReleasePodSpecNativeMetadata (specJson, podSpec.FrameworkName, podSpec.SubSpecs, podFrameworkNames, platform);
}

FirebaseReleaseNativeMetadata ReadFirebaseReleasePodSpecNativeMetadata (string specJson, string frameworkName, IEnumerable<string> selectedSubSpecs, HashSet<string> podFrameworkNames, string platform)
{
	using (var document = JsonDocument.Parse (specJson)) {
		var metadata = new FirebaseReleaseNativeMetadata { FrameworkName = frameworkName };
		AddFirebaseReleaseNativeMetadataFromElement (metadata, document.RootElement);
		AddFirebaseReleaseNativeMetadataFromPlatformElement (metadata, document.RootElement, platform);

		if (selectedSubSpecs != null && document.RootElement.TryGetProperty ("subspecs", out var subSpecs) && subSpecs.ValueKind == JsonValueKind.Array) {
			foreach (var subSpec in subSpecs.EnumerateArray ()) {
				if (!subSpec.TryGetProperty ("name", out var subSpecNameElement))
					continue;

				var subSpecName = subSpecNameElement.GetString ();
				if (!selectedSubSpecs.Contains (subSpecName))
					continue;

				AddFirebaseReleaseNativeMetadataFromElement (metadata, subSpec);
				AddFirebaseReleaseNativeMetadataFromPlatformElement (metadata, subSpec, platform);
			}
		}

		RemoveFirebaseReleasePodFrameworkReferences (metadata, podFrameworkNames);
		return metadata;
	}
}

// Firebase 12.19.3 patches Core and Firestore only; the other pods retain 12.19.0.
string ResolveFirebaseNativeReleaseVersion (string podName, string releaseVersion)
{
	if (releaseVersion != "12.19.3")
		return releaseVersion;
	return podName == "Firebase" || podName.StartsWith ("Firebase/", StringComparison.Ordinal)
		|| podName == "FirebaseCore" || podName == "FirebaseFirestore" || podName == "FirebaseFirestoreInternal"
		? "12.19.3" : "12.19.0";
}

string GetFirebaseReleasePodSpecVersion (PodSpec podSpec, string firebaseVersion)
	=> FIREBASE_RELEASE_PODSPEC_NAMES.Contains (podSpec.Name)
		? ResolveFirebaseNativeReleaseVersion (podSpec.Name, firebaseVersion)
		: podSpec.Version;

void AddFirebaseReleaseNativeMetadataFromPlatformElement (FirebaseReleaseNativeMetadata metadata, JsonElement element, string platform)
{
	if (element.TryGetProperty (platform, out var platformElement) && platformElement.ValueKind == JsonValueKind.Object)
		AddFirebaseReleaseNativeMetadataFromElement (metadata, platformElement);
}

void AddFirebaseReleaseNativeMetadataFromElement (FirebaseReleaseNativeMetadata metadata, JsonElement element)
{
	AddFirebaseReleaseJsonStringOrArray (element, "frameworks", metadata.Frameworks);
	AddFirebaseReleaseJsonStringOrArray (element, "weak_frameworks", metadata.WeakFrameworks);
	AddFirebaseReleaseLibraries (element, "libraries", metadata.LinkerFlags);
	AddFirebaseReleaseXcconfigLinkerFlags (metadata, element, "pod_target_xcconfig");
	AddFirebaseReleaseXcconfigLinkerFlags (metadata, element, "user_target_xcconfig");
}

void AddFirebaseReleaseJsonStringOrArray (JsonElement element, string propertyName, List<string> values)
{
	if (!element.TryGetProperty (propertyName, out var property))
		return;

	foreach (var value in GetFirebaseReleaseJsonStringOrArrayValues (property))
		AddFirebaseReleaseUniqueToken (values, value);
}

void AddFirebaseReleaseLibraries (JsonElement element, string propertyName, List<string> values)
{
	if (!element.TryGetProperty (propertyName, out var property))
		return;

	foreach (var value in GetFirebaseReleaseJsonStringOrArrayValues (property))
		AddFirebaseReleaseUniqueToken (values, "-l" + value);
}

IEnumerable<string> GetFirebaseReleaseJsonStringOrArrayValues (JsonElement element)
{
	if (element.ValueKind == JsonValueKind.String)
		return SplitFirebaseReleaseNativeMetadataTokens (element.GetString ());

	if (element.ValueKind == JsonValueKind.Array) {
		var values = new List<string> ();
		foreach (var item in element.EnumerateArray ())
			if (item.ValueKind == JsonValueKind.String)
				values.AddRange (SplitFirebaseReleaseNativeMetadataTokens (item.GetString ()));
		return values;
	}

	return Enumerable.Empty<string> ();
}

List<string> SplitFirebaseReleaseNativeMetadataTokens (string value)
	=> string.IsNullOrWhiteSpace (value)
		? new List<string> ()
		: value.Split (new [] { ' ', '\t', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries).ToList ();

void AddFirebaseReleaseXcconfigLinkerFlags (FirebaseReleaseNativeMetadata metadata, JsonElement element, string propertyName)
{
	if (!element.TryGetProperty (propertyName, out var xcconfig) || xcconfig.ValueKind != JsonValueKind.Object)
		return;

	if (!xcconfig.TryGetProperty ("OTHER_LDFLAGS", out var flagsElement) || flagsElement.ValueKind != JsonValueKind.String)
		return;

	var tokens = SplitFirebaseReleaseNativeMetadataTokens (flagsElement.GetString ());
	for (var i = 0; i < tokens.Count; i++) {
		var token = NormalizeFirebaseReleaseLinkerToken (tokens [i]);
		if (string.IsNullOrWhiteSpace (token) || token == "$(inherited)")
			continue;

		if (token == "-framework" && i + 1 < tokens.Count) {
			AddFirebaseReleaseUniqueToken (metadata.Frameworks, NormalizeFirebaseReleaseLinkerToken (tokens [++i]));
			continue;
		}

		if (token == "-weak_framework" && i + 1 < tokens.Count) {
			AddFirebaseReleaseUniqueToken (metadata.WeakFrameworks, NormalizeFirebaseReleaseLinkerToken (tokens [++i]));
			continue;
		}

		AddFirebaseReleaseUniqueToken (metadata.LinkerFlags, token);
	}
}

string NormalizeFirebaseReleaseLinkerToken (string value)
{
	if (string.IsNullOrWhiteSpace (value))
		return value;

	return value.Trim ().Trim ('"');
}

void RemoveFirebaseReleasePodFrameworkReferences (FirebaseReleaseNativeMetadata metadata, HashSet<string> podFrameworkNames)
{
	metadata.Frameworks = metadata.Frameworks.Where (framework => !podFrameworkNames.Contains (framework)).ToList ();
	metadata.WeakFrameworks = metadata.WeakFrameworks.Where (framework => !podFrameworkNames.Contains (framework)).ToList ();
}

void AddFirebaseReleaseUniqueToken (List<string> values, string value)
{
	if (string.IsNullOrWhiteSpace (value) || values.Contains (value))
		return;

	values.Add (value);
}

string ResolveFirebaseUploadSymbolsSha256 (string tagCommit)
{
	var path = new FilePath (System.IO.Path.GetTempFileName ());
	try {
		DownloadFile ("https://raw.githubusercontent.com/firebase/firebase-ios-sdk/" + tagCommit + "/Crashlytics/upload-symbols", path);
		using (var sha = System.Security.Cryptography.SHA256.Create ())
		using (var stream = System.IO.File.OpenRead (path.FullPath))
			return BitConverter.ToString (sha.ComputeHash (stream)).Replace ("-", "").ToLowerInvariant ();
	} finally {
		if (FileExists (path)) DeleteFile (path);
	}
}

string ResolveFirebaseReleaseTagCommit (string version)
{
	var args = new ProcessArgumentBuilder ();
	args.Append ("ls-remote");
	args.Append ("--tags");
	args.Append ("https://github.com/firebase/firebase-ios-sdk.git");
	args.Append ("refs/tags/" + version);
	args.Append ("refs/tags/" + version + "^{}");

	var output = RunFirebaseReleaseProcess ("git", args, ".");
	var expectedRef = "refs/tags/" + version;
	var expectedPeeledRef = expectedRef + "^{}";
	string tagSha = null;
	foreach (var line in output.Split (new [] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)) {
		var parts = line.Split (new [] { '\t' }, StringSplitOptions.RemoveEmptyEntries);
		if (parts.Length != 2)
			continue;

		if (parts [1] == expectedPeeledRef)
			return parts [0];

		if (parts [1] == expectedRef)
			tagSha = parts [0];
	}

	if (!string.IsNullOrWhiteSpace (tagSha))
		return tagSha;

	throw new Exception ($"Could not resolve firebase-ios-sdk tag {version}.");
}

Dictionary<string, FirebaseReleaseDownloadInfo> ResolveFirebaseReleaseExternalDownloads (string version)
{
	var result = new Dictionary<string, FirebaseReleaseDownloadInfo> ();

	foreach (var id in new [] { "FirebaseAnalytics", "GoogleAppMeasurement" }) {
		var specJson = RunPodSpecCatExact (id, ResolveFirebaseNativeReleaseVersion (id, version));
		using (var document = JsonDocument.Parse (specJson)) {
			var sourceUrl = document.RootElement.GetProperty ("source").GetProperty ("http").GetString ();
			var match = Regex.Match (sourceUrl, "/analytics/([^/]+)/" + Regex.Escape (id) + "-([^/]+)\\.tar\\.gz$");
			if (!match.Success)
				throw new Exception ($"Could not parse {id} source URL from podspec: {sourceUrl}");

			result [id] = new FirebaseReleaseDownloadInfo {
				Id = id,
				ArchiveKey = match.Groups [1].Value,
				Version = match.Groups [2].Value,
				ExpectedSha256 = ResolveFirebaseReleaseArchiveSha256 (sourceUrl)
			};
		}
	}

	return result;
}

string ResolveFirebaseReleaseArchiveSha256 (string sourceUrl)
{
	var directory = new DirectoryPath ("output/firebase-release-check/archives");
	EnsureDirectoryExists (directory);
	var archive = directory.CombineWithFilePath (Guid.NewGuid ().ToString ("N") + ".tar.gz");
	try {
		DownloadFile (sourceUrl, archive);
		using (var stream = System.IO.File.OpenRead (MakeAbsolute (archive).FullPath))
		using (var sha256 = System.Security.Cryptography.SHA256.Create ())
			return BitConverter.ToString (sha256.ComputeHash (stream)).Replace ("-", "").ToLowerInvariant ();
	} finally {
		if (FileExists (archive))
			DeleteFile (archive);
	}
}

string RunPodSpecCat (string podName, string version)
{
	var args = new ProcessArgumentBuilder ();
	args.Append ("spec");
	args.Append ("cat");
	args.Append (podName);
	args.Append ("--version=" + version);
	return RunFirebaseReleaseProcess ("pod", args, ".");
}

// Each podspec is read once per platform, so keep the text.
var FIREBASE_RELEASE_PODSPEC_TEXT = new Dictionary<string, string> (StringComparer.Ordinal);

string RunPodSpecCatExact (string podName, string version)
{
	var key = podName + "@" + version;
	if (!FIREBASE_RELEASE_PODSPEC_TEXT.ContainsKey (key))
		FIREBASE_RELEASE_PODSPEC_TEXT [key] = RunPodSpecCatExactUncached (podName, version);
	return FIREBASE_RELEASE_PODSPEC_TEXT [key];
}

string RunPodSpecCatExactUncached (string podName, string version)
{
	var args = new ProcessArgumentBuilder ();
	args.Append ("spec");
	args.Append ("cat");
	args.Append ("^" + Regex.Escape (podName) + "$");
	args.Append ("--regex");
	args.Append ("--version=" + version);
	return RunFirebaseReleaseProcess ("pod", args, ".");
}

void ValidateFirebaseReleaseResolvedPods (FirebaseReleasePodResolution podResolution)
{
	var mismatches = new List<string> ();

	foreach (var pair in FIREBASE_RELEASE_MANUAL_POD_PINS) {
		if (!podResolution.Versions.ContainsKey (pair.Key))
			continue;

		if (podResolution.Versions [pair.Key] != pair.Value)
			mismatches.Add ($"{pair.Key}: components.cake pins {pair.Value}, release graph resolves {podResolution.Versions [pair.Key]}");
	}

	if (mismatches.Count > 0)
		throw new Exception ("Firebase transitive pod pin drift detected:\n" + string.Join ("\n", mismatches));
}

void ValidateFirebaseReleaseResolvedPodSet (FirebaseReleasePodResolution podResolution)
{
	var expected = new HashSet<string> (FIREBASE_RELEASE_EXPECTED_RESOLVED_PODS, StringComparer.Ordinal);
	var added = podResolution.Names.Where (name => !expected.Contains (name)).OrderBy (name => name).ToArray ();
	var removed = expected.Where (name => !podResolution.Names.Contains (name)).OrderBy (name => name).ToArray ();

	if (added.Length == 0 && removed.Length == 0)
		return;

	var messages = new List<string> ();
	if (added.Length > 0)
		messages.Add ("Added upstream pod dependencies: " + string.Join (", ", added));
	if (removed.Length > 0)
		messages.Add ("Removed upstream pod dependencies: " + string.Join (", ", removed));

	throw new Exception ("Firebase dependency graph drift detected. Manual dependency mapping review required.\n" + string.Join ("\n", messages));
}

FirebaseReleasePodResolution ResolveFirebaseReleasePodfile (string version, bool useRepositoryPins = false)
{
	var checkDirectory = new DirectoryPath ("output/firebase-release-check").Combine (useRepositoryPins ? "pinned" : "upstream");
	if (DirectoryExists (checkDirectory))
		DeleteDirectory (checkDirectory, new DeleteDirectorySettings { Recursive = true, Force = true });

	EnsureDirectoryExists (checkDirectory);

	var podfileLines = new List<string> {
		"platform :ios, '15.0'",
		"install! 'cocoapods', :integrate_targets => false",
		"use_frameworks!",
		"target 'FirebaseReleaseCheck' do",
	};

	foreach (var pod in FIREBASE_RELEASE_RESOLUTION_PODS)
		podfileLines.Add ($"\tpod '{pod}', '{ResolveFirebaseNativeReleaseVersion (pod, version)}'");

	if (useRepositoryPins)
		foreach (var pin in FIREBASE_RELEASE_MANUAL_POD_PINS.OrderBy (pair => pair.Key, StringComparer.Ordinal))
			podfileLines.Add ($"\tpod '{pin.Key}', '{pin.Value}'");

	podfileLines.Add ("end");

	var podfilePath = checkDirectory.CombineWithFilePath ("Podfile");
	FileWriteLines (podfilePath, podfileLines.ToArray ());
	CocoaPodInstall (checkDirectory);

	var lockPath = MakeAbsolute (checkDirectory.CombineWithFilePath ("Podfile.lock"));
	if (!System.IO.File.Exists (lockPath.FullPath))
		throw new Exception ($"Expected CocoaPods lockfile at {lockPath}.");

	var versions = new Dictionary<string, string> (StringComparer.Ordinal);
	var names = new HashSet<string> (StringComparer.Ordinal);
	foreach (var line in System.IO.File.ReadAllLines (lockPath.FullPath)) {
		var match = Regex.Match (line, "^  -\\s+\"?([^/\\s(]+)(?:/[^\\s(]+)?\\s+\\(([^)]+)\\)\"?");
		if (!match.Success)
			continue;

		var podName = match.Groups [1].Value;
		names.Add (podName);
		if (!versions.ContainsKey (podName))
			versions [podName] = match.Groups [2].Value;
	}

	var podsDirectory = checkDirectory.Combine ("Pods");
	if (DirectoryExists (podsDirectory))
		DeleteDirectory (podsDirectory, new DeleteDirectorySettings { Recursive = true, Force = true });

	return new FirebaseReleasePodResolution {
		Versions = versions,
		Names = names
	};
}

string RunFirebaseReleaseProcess (string tool, ProcessArgumentBuilder args, DirectoryPath workingDirectory)
{
	var processSettings = new ProcessSettings {
		Arguments = args,
		WorkingDirectory = workingDirectory,
		RedirectStandardOutput = true,
		RedirectStandardError = true
	};

	using (var process = StartAndReturnProcess (tool, processSettings)) {
		process.WaitForExit ();

		var output = string.Join ("\n", process.GetStandardOutput ());
		var error = string.Join ("\n", process.GetStandardError ());

		if (process.GetExitCode () != 0)
			throw new Exception ($"{tool} failed with exit code {process.GetExitCode ()}.\n{error}");

		if (!string.IsNullOrWhiteSpace (error))
			Verbose (error);

		return output;
	}
}
