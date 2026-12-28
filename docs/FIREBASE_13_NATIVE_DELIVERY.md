# Firebase 13 native delivery

This describes how the Firebase packages are delivered from Firebase 13. The current source
is Firebase 13.3.0. Firebase 13.1.1 was the first release delivered this way; versions 13.1.0 and earlier do not contain the
Firestore eMudhra certificate-trust-store security fix. The preserved earlier Firebase 13
migration is reference material, not the build provider.

## Scope and delivery

The 16 existing Firebase products and their seven existing Google support packages
carry Google's official prebuilt frameworks inside the NuGets. Package IDs,
namespaces and managed type names remain stable. Every package targets .NET 10 and
.NET 11: iOS and Mac Catalyst for all of them, and native macOS for the 20 that have
it today.
No AI Logic binding product is introduced. No Sign-In, Maps, Places, Tag Manager,
Cast, UMP, or ML Kit product is migrated here. Maps and Places take a new package
revision only because `build.cake`, which is one of their release inputs, now
sends each build to its producer; their bindings and SDK pins are unchanged.

Firebase 13 was not published to CocoaPods, so the frameworks come from the
`Firebase.zip` asset of the official GitHub release rather than from a pod build.
The producer verifies that archive, copies each package's frameworks, resource
bundles and tools out of it unchanged, and packs them. It never builds Firebase's
native SDKs from source.

Restore is the only step that needs the network. An application build downloads
nothing: it links the frameworks from the restored packages and copies their
resources. A restored consumer builds offline with `--no-restore`.

`source/Firebase/native-assets.json` owns the source, package versions, dependency
closure, native framework paths, linker metadata, actual binary versions, resource
slices, and tool digests. `tools/firebase13/generate.py` produces the checked-in
files in `source/Firebase/native/`; schema validation rejects stale generated files.
Repository-owned NuGet dependencies use exact bounded versions for the verified
archive closure. Schema validation checks Cake, project references and the ownership
manifest together, including duplicate dependencies; package inspection checks the
actual nuspec ranges for every target framework.
RecaptchaInterop retains its AppCheckCore NuGet owner. Firestore native bridge
registrations use the actual `__FIR…` names while retaining managed class names.

## What a package contains

| Location | Contents | Used by |
| --- | --- | --- |
| `lib/<tfm>/` | The binding assembly, for each .NET version and platform | The compiler and the app |
| `build/frameworks/<platform>/*.xcframework.zip` | The package's static XCFrameworks, trimmed to that platform's slices | `build/<PackageId>.targets`, which adds them to the application build as `NativeReference` items |
| `build/bundles/<device, simulator, catalyst or macos>/` | Privacy manifests and other resource bundles | `build/<PackageId>.targets`, which adds them as `BundleResource` items |
| `build/tools/` | Crashlytics `upload-symbols`, and Google's `run` wrapper script for it | The Crashlytics upload targets, which run `upload-symbols` directly |
| `buildTransitive/<PackageId>.targets` | An import of the `build/` copy | Projects that reference the package transitively |
| `UPSTREAM-NOTICES.txt` | The archive's `NOTICES`, verbatim | |

A package holds each framework once per platform, and its .NET 10 and .NET 11
assemblies share that copy. The iOS copy has the device and simulator slices, the Mac
Catalyst copy the Catalyst slice, and the macOS copy the macOS slice. The usual place
for a binding's frameworks, a `.resources.zip` beside the assembly, would repeat them
for every target framework: Firestore would then be about 316 MB, past nuget.org's
250 MB limit.

The frameworks therefore reach an application through the package's build targets, not
through the assembly. An application that excludes a package's `build` or
`buildTransitive` assets does not link its frameworks. NuGet also takes a file in
`build/` as support for every target framework, so a project the package has no assembly
for, such as an Android target beside an iOS one, restores the package and gets nothing
from it.

The Apple SDK unpacks each framework into the application's `obj` folder, under the
zip's file name, and keeps it while it is newer than the zip. Two versions of a package
use the same names, so an application updated in place could link the old frameworks
under the new assemblies. The targets prevent that: they record the package version
beside the unpacked frameworks, remove those another version left, and link again.
In a build from Windows the frameworks are unpacked on the paired Mac, so the removal
passes the build session to the SDK's `RemoveDir`, which then deletes there too. While no
Mac is connected nothing is removed or recorded, and the next connected build does both.

Static frameworks do not carry their resource bundles into an application, so the
bundles ship separately and the package's targets add the ones that match the
build: device, simulator, Mac Catalyst or macOS. Outer, design-time, library and
binding-project builds skip those targets, for frameworks and bundles alike.

Trimming a framework to one platform invalidates Google's outer XCFramework
signature, which covers every slice, so packed frameworks carry none. The files
inside each slice are byte-identical to the archive. Package inspection compares
every file and link under `build/` against it, and rejects a package with native files
anywhere else. The packed build targets have to be the generated ones, which name every
framework with the ownership manifest's link settings: a framework they left out would
be packed and never linked.

## Source

- URL: `https://github.com/firebase/firebase-ios-sdk/releases/download/13.3.0/Firebase.zip`
- SHA-256: `b55d1263c8481136706eb17d447e791e5b3cc7cced99c3b4c1d55a7df4fed059`
- Archive bytes: 386,831,441; expanded archive bytes: 1,681,786,424.

The producer downloads the archive once into `externals/firebase13-archive/`
(`--cache` relocates it; `--archive` supplies a copy already on disk). The complete
digest is checked on every run, before anything is extracted, together with path
and link safety. A digest mismatch, or an absent official archive, is a release
blocker; there is no CocoaPods or source-build fallback.

Consumers never see the archive. Integrity for them is NuGet's: the package they
restore is the package that was inspected.

## Native details and compatibility

The archive supplies static frameworks. Each `NativeReference` preserves the
per-project Apple framework and linker settings, adds `-ObjC`/`-lc++`, and requests
SDK Swift runtime linking. Privacy bundles use the actual
device/simulator/Catalyst/macOS bundle layout. Their payloads are compared after normalizing Apple's
`Contents/Resources` container; SDK-specific bundle Info.plists are retained per
slice. Compiled In-App Messaging UI resources are selected per platform instead of
requiring byte equality across platforms. Duplicate product-framework payloads in
the archive must match except detached outer XCFramework signatures.

A framework's own version can differ from the Firebase release it ships in: the
Analytics and App Measurement binaries in the 13.3.0 archive report 13.2.0. The
ownership manifest records the version each binary reports.

### Native macOS

A package targets native macOS when the archive has a macOS slice for its
frameworks. In-App Messaging, Performance Monitoring and App Distribution have
none and stay on iOS and Mac Catalyst. `RecaptchaInterop` has none either, so the
macOS build of App Check Core ships without it. The ownership manifest records these
exceptions as a framework's `platforms`; a package's target frameworks follow
from them, and schema validation holds the project files and the Cake
declarations to the same list.

Five frameworks link a different set of system frameworks on macOS, the same set
the Firebase 12 packages link there: for example FirebaseCore links AppKit in
place of UIKit. The manifest records each as `platformMetadata`. The minimum
macOS version is 14.0.

### Symbols looked up by name

`Firebase.Auth.Auth.CurrentVersion` and
`Firebase.CloudFunctions.CloudFunctions.CurrentVersion` read a native version
string that they find by name in the running app. An app that links a static
framework exports only the native symbols its build is told to keep, so a symbol
found this way has to be named for the app build. The ownership manifest lists
such names as a framework's `symbols`, and the package's build targets pass each
one to the application build as a `ReferenceNativeSymbol` item. The symbol check
fails when a binding looks up a name that no framework of its package declares,
or when a declared name is not exported on a platform.

### Advertising-ID support

`GoogleAppMeasurementIdentitySupport` and, on iOS only, `GoogleAdsOnDeviceConversion`
are linked by default. Set `FirebaseWithoutAdIdSupport=True` in the application
project to leave both out:

```xml
<PropertyGroup>
  <FirebaseWithoutAdIdSupport>True</FirebaseWithoutAdIdSupport>
</PropertyGroup>
```

Their packed files are the same whichever way the property is set; the build targets
reference them only when it allows. Mac Catalyst and macOS never link
`GoogleAdsOnDeviceConversion`; the archive has a slice for iOS only.

### Crashlytics symbol upload

`upload-symbols` ships in the Crashlytics package. Its SHA-256 is checked before
every execution, including after it is copied to a paired Mac, and a missing or
altered tool is never run. To replace one, remove the package's folder from the
NuGet global packages folder and restore again.

### Shared dependencies

The shared native baseline includes AppCheckCore 12.1.0, GTMSessionFetcher 5.3.1,
PromisesObjC 2.4.1, GoogleUtilities 8.1.6, GoogleDataTransport 10.1.1 and Nanopb
3.30910.0. All seven support packages get a new package version with every archive,
including a binding revision when the native version did not change, because the archive
is one of their release inputs. Previously published versions are not
replaced. Sign-In 10.1.0.2 and earlier require AppCheckCore `<12` and GTMSessionFetcher `<4`, so
they cannot be used with this Firebase closure. Sign-In 10.1.0.3 is built for Firebase 13
and its ranges accept the support packages of 13.1.1, 13.2.0 and 13.3.0; see
[SIGNIN_RELEASES.md](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/SIGNIN_RELEASES.md).

## Commands

Run from the repository root on a Mac with the pinned .NET workload and Xcode:

```sh
dotnet tool restore
dotnet tool run dotnet-cake firebase13.cake --target=native-assets-validate
dotnet tool run dotnet-cake firebase13.cake --target=externals
dotnet tool run dotnet-cake firebase13.cake --target=nuget
python3 tools/firebase13/native.py packages-validate
dotnet tool install Sharpie.Bind.Tool --version 26.3.0.11 --tool-path /tmp/firebase13-sharpie
python3 tools/firebase13/audit.py --sharpie-path /tmp/firebase13-sharpie/sharpie
python3 tools/firebase13/check_symbols.py
python3 tools/firebase13/consumers.py --scope core
python3 tools/firebase13/consumers.py --scope combined
python3 tools/firebase13/consumers.py --scope combined --without-ad-id --quick
python3 tools/firebase13/consumers.py --scope combined --without-ad-id --platform macos
python3 tools/firebase13/consumers.py --scope all
```

`externals` verifies the archive and stages each package's payload under
`externals/firebase13/<PackageId>/`. `nuget` does that, packs, and inspects every
package with the checks in `tools/firebase13/package_inspection.py`; `packages-validate`
runs those checks alone. `--names=Firebase.Core` selects its dependency closure; an omitted name
packs all 23 packages. Packages go to `output/firebase13`, separate from legacy
outputs. The audit and symbol checks read the staged frameworks, so run them after
`externals` or `nuget`.

Firebase 13 production uses `firebase13.cake` or a Firebase selection through
`build.cake`. A non-Firebase product that depends on a migrated package uses the
isolated, locked legacy producer, except Sign-In, which has its own; the others build
from the checkout as before.
Default/mixed requests are partitioned so a Firebase 13 failure never falls back
to CocoaPods. Scoped projects reject unverified packing. See
[LEGACY_PRODUCTION.md](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/LEGACY_PRODUCTION.md) for commands and source isolation.

## Managed API updates

Firestore retains its existing managed names while correcting Objective-C class
names for its pipeline bridge types to the actual `__FIR…Bridge` exports. New 13.x
bindings cover BSON ObjectId/Timestamp, Decimal128, explicit Int32, binary subtypes,
MinKey/MaxKey/Regex values, literal-source and write pipeline stages, and the atomic
pipeline constructor. The literals, update and upsert stages expose expression-valued
`NSDictionary<NSString, ExprBridge>` constructors (including the literals array).
Their untyped native interop initializers are internal. Simulator probes exercise
these typed stage constructors, BSON round-trips, inherited
NSObject equality and pipeline construction without contacting a Firebase service.

Firebase 13.2.0 adds Firestore window functions. `WindowSpecBridge`,
`AddWindowFieldsStageBridge` and an `AggregateFunctionBridge` constructor that takes a
window bind them; the stage takes `NSDictionary<NSString, AggregateFunctionBridge>` fields.
Google describes window functions as generally available from Firebase 13.3.0. The
other public header changes in 13.2.0 are comments, a gRPC version constant, and App Check
Core members, which these packages do not bind.

Firebase 13.3.0 adds only four public properties, all on Auth's `TOTPSecret`. Auth's TOTP
multi-factor API was not bound before, so it is added whole: `TotpMultiFactorGenerator`,
`TotpSecret`, `TotpMultiFactorAssertion` and `MultiFactor.TotpMultiFactorId`. Two other older
Auth members are added with it: `ActionCodeSettings.LinkDomain`, the replacement for the
`dynamicLinkDomain` property that Firebase 12 removed, and `EmailAuthProvider.LinkSignInMethod`.
Firestore now verifies server certificates with `Security.framework`, which its package
declares.

The existing binding audit runs against all 16 Firebase products using the staged
frameworks. Audit-only copies adapt Google's standard framework headers and Swift
compatibility headers; the staged frameworks are never modified. Explicitly scoped
audit dispositions document inherited NSObject/NSCopying methods and the Storage
task protocol methods already generated by bgen. They do not remove those public
managed APIs or waive the required fallback comparison. For Auth, the primary generator emits
only part of the API, so a member missing from both its output and the binding is not reported;
compare Auth's public header with the binding when the archive changes.

## Validation and publication limits

The `Firebase 13 packed delivery` workflow runs schema/hostile-archive/unit checks
on PRs, in its hosted `schema` job. A green check on a pull request therefore says
nothing about the native packages or the consumers. The Mac producer and consumer
matrix (`native`) run only when a maintainer runs the workflow manually on the branch, so no pull request queues
the self-hosted runner. Manual dispatch is available once the workflow exists on the
default branch. The workflow has read-only repository permissions and no publication job. A failing `pod` is placed first on PATH.
Consumer tests isolate NuGet caches, restore online, then block HTTP(S) for every
build. They test direct and transitive references and the supported platforms,
check that no framework is embedded, that every bundle of every restored package
reaches the app exactly once, and that privacy manifests match the packaged ones.
Builds with Analytics confirm at link level that the advertising-ID classes are
present, and the run with the switch set confirms they are absent. One simulator
build per scope executes a secret-free load probe, and every macOS app is started
and has to report the Firebase runtime version. Products without a macOS slice are
left out of the macOS apps.

Publication is controlled in two places: `publicationEnabled` in the manifest and
`releaseVersion` in the Firebase release configuration. Both are set for 13.3.0, and
pushing to the package feeds still needs the protected deployment's approval; see
[FIREBASE_RELEASES.md](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/FIREBASE_RELEASES.md).
The packages become public as a workflow artifact once an eligible run passes validation,
before that approval; see Licensing below.
Locally packed candidates are not sealed publication artifacts. Do not bypass the
release checks or represent a local candidate as released. The current pinned .NET Catalyst SDK requires a 17.0 deployment floor for
test applications; binding TFMs and declared package minimums are preserved.
Validation evidence is summarized in
[FIREBASE_13_VALIDATION.md](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/FIREBASE_13_VALIDATION.md).
Non-Firebase package production uses the isolated baseline described in
[LEGACY_PRODUCTION.md](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/LEGACY_PRODUCTION.md).
Real Pair-to-Mac execution and credentialed Firebase service flows are not proved
by the simulator load probe. Windows path/remote-task behavior still needs review.

## Licensing

Packing the frameworks means these NuGets redistribute Google's binaries. That is
a different position from downloading them on the consumer's machine.

Redistribution starts before any deployment is approved. Once an eligible release passes
validation, the release workflow uploads the packages as the `firebase-candidate` artifact,
and an artifact on a public repository can be downloaded by anyone signed in. That happens
on the push to `main` that makes a release eligible, and on a manual run of the release
workflow on any branch, `main` included, whose `eng/firebase-release.json` holds a release
version that has not been published yet. A branch cut from `main` while a release is
pending is such a branch. The artifact is kept for 90 days whether the deployment is
approved, rejected or never reviewed, unless it is deleted from the run. So decide that
redistribution is permitted before merging such a change or starting such a run. Approving
the deployment covers only the push to the package feeds, the tag and the GitHub Release.

An eligible Sign-In release does the same with its `signin-candidate` artifact, which holds four
of these packages: AppCheckCore, GTMSessionFetcher, GoogleUtilities and PromisesObjC. They are
the published ones when this commit would build identical ones. Otherwise they are packed from
the archive in that run. While `publicationEnabled` is `false`, no Sign-In release is eligible.

No other workflow uploads the packages as an artifact. The manually run validation job
keeps its results and audit output. A release validation that is not eligible keeps the
candidate's manifest and checksums. The manual pack job uploads the other products'
packages and leaves these out.

The archive's `NOTICES` file is retained verbatim as `UPSTREAM-NOTICES.txt` in every
package. In the 13.3.0 archive, whose notices are identical to those of 13.1.1 and 13.2.0, it places every framework these packages carry under the
Apache License 2.0 or another open-source licence whose text it includes, and it names
`FirebaseAnalytics`, `GoogleAppMeasurement` and `GoogleAdsOnDeviceConversion`, the prebuilt
Analytics frameworks, under Apache 2.0. `GoogleAppMeasurementIdentitySupport` is not named
separately; it ships in the `GoogleAppMeasurement` distribution. Some frameworks appear
under their distribution's name: `FBLPromises` as `PromisesObjC`, `absl` as `abseil`,
`grpc` and `grpcpp` as `gRPC-Core` and `gRPC-C++`, `openssl_grpc` as `BoringSSL-GRPC`.
Repeat this comparison when the archive changes. `GoogleAdsOnDeviceConversion` had not
shipped in an earlier package from this repository. Use of Analytics remains subject to
Google's terms of service for it, which each Analytics package's `License.md` links. This
document does not establish legal clearance.

References:
- [Firebase 13.3.0 release](https://github.com/firebase/firebase-ios-sdk/releases/tag/13.3.0)
- [Google eMudhra remediation guidance](https://firebase.google.com/support/guides/compromised-emudhra-intermediate-ca)
- [Tagged upstream package manifest](https://github.com/firebase/firebase-ios-sdk/blob/13.3.0/Package.swift)
