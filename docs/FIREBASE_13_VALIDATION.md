# Firebase 13.1.1 packed delivery: local validation

This records one local validation pass of the packed-delivery candidates. It is
not a sealed release manifest or a claim of GitHub CI completion. No packages have
been published by this work.

## Environment

- macOS on Apple silicon, Xcode 27.3, .NET SDK 11.0.101 with workload set
  11.0.101.2: the toolchain `global.json` and `nativeBuild` in
  `eng/firebase-release.json` pin.
- The pass ran on a local branch based on the default branch, after the packed
  delivery work was rebased onto it. Nothing was pushed, and the audit-wrapper
  fix and this record were written after the packages were built.
- The frameworks came from a local copy of the official archive, supplied with
  `--archive`. The producer's own download path was not exercised.

## Completed checks

- **Archive.** The ZIP matches the committed SHA-256. Producer validation checked
  archive paths and links, METADATA, the tagged Package.swift, native versions,
  supported slices, complete framework ownership, duplicate framework payloads,
  privacy/UI resources, notices and Crashlytics tool hashes.
- **Packages.** All 23 packages pack for iOS and Mac Catalyst with no warnings,
  155.6 MB in total. The largest are CloudFirestore (114.6 MB), GoogleAppMeasurement
  (10.1 MB) and Auth (7.0 MB); every package is under nuget.org's 250 MB limit.
- **Package inspection.** For every package: no download dependency; exact bounded
  dependency ranges; one sidecar per platform holding exactly the manifest's
  frameworks, trimmed to that platform's slices; every file and link in the
  sidecars and under `build/` byte-identical to the archive; XCFramework metadata
  equal to the archive's for the kept slices; no native file anywhere else.
- **Symbols.** All 177 explicit Objective-C class registrations match exports in
  the 40 staged iOS libraries. Mach-O architectures match metadata for all 119
  device, simulator and Catalyst slices.
- **Binding audit.** All 16 Firebase product audits pass against the staged
  frameworks with Sharpie 26.3.0.11: no failures, 226 documented dispositions
  matched. The audit checks every slice a project builds for, so its wrapper
  presents each framework with its iOS and Mac Catalyst slices together. CloudFirestore and Storage use the Sharpie fallback comparison, as
  configured. The audit also lists 115 suppression rules that matched nothing in
  this pass; it reports them without failing, and they were not reviewed here.
- **Consumers.** Each run restores online into an isolated NuGet cache and then
  builds with HTTP(S) proxied to a closed local port, in build processes of its
  own. All of the following built offline:

  | Scope | Shapes |
  | --- | --- |
  | Core | iOS simulator, direct reference |
  | Analytics + Auth + Firestore | iOS simulator and unsigned iOS device, direct and library-transitive; Mac Catalyst, direct and library-transitive |
  | Analytics + Auth + Firestore, `FirebaseWithoutAdIdSupport=True` | iOS simulator, direct |
  | All 16 Firebase products | iOS simulator, direct; Mac Catalyst, direct and library-transitive |

  Every build confirmed that no Firebase or Google framework is embedded in the
  app, that every resource bundle of every restored package reached the app
  exactly once, that privacy manifests match the packaged ones, that the restored
  packages are the inspected candidates and were not modified, and that nothing
  was downloaded and CocoaPods was never invoked.
- **Advertising-ID switch.** Builds with Analytics contain the Objective-C classes
  of `GoogleAppMeasurementIdentitySupport` and, on iOS,
  `GoogleAdsOnDeviceConversion`. The build with the switch set contains neither.
  This is read from the linked executable, not from MSBuild items.
- **Simulator probes.** One iOS simulator app per scope launched and reported
  Firebase 13.1.1, representative native class availability, and, where Firestore
  is referenced, BSON value round-trips and pipeline construction. No Firebase
  service was contacted.
- **Crashlytics upload tool.** In a restored package, the shipped verification
  target accepts the packed `upload-symbols`, its digest equals the manifest's,
  and a copy of it runs and prints its usage.
- **Unit tests.** 14 manifest/delivery/archive tests, 15 Crashlytics upload
  tests, 76 release-tool tests, 6 CI-plan tests and 10 legacy-producer tests pass.
  143 of 144 binding-audit tests pass; the exception is described under native
  macOS below. The delivery tests stage a fixture archive with the real producer
  and confirm that inspection accepts the result and rejects an altered binary,
  link, resource, slice list or XCFramework metadata, and stray files in the
  sidecar, under `build/`, or elsewhere in the package.
- **Legacy baseline.** The locked non-Firebase source is the default branch's
  head at the time of the rebase. Fingerprints computed from it equal those in the
  manifest of the published Sign-In 10.1.0.2 release.

## Not run, and limits

- **Native macOS.** The default branch's Firebase 12 packages also target
  `net10.0-macos`. The Firebase 13 projects here target iOS and Mac Catalyst only,
  so 20 packages lose a target they have at 12.19.3.2. One binding-audit unit test
  that expects macOS coverage fails for that reason, and the package readmes
  inherited from the default branch still describe a macOS target. The official
  archive carries a macOS slice for every framework those 20 packages own except
  RecaptchaInterop and GoogleAdsOnDeviceConversion, matching what the default
  branch supports. This has to be resolved before a release.
- **GitHub CI.** The renamed workflow has not run.
- **Legacy Sign-In job.** The lock, its unit tests and the fingerprint comparison
  pass locally. The job's native production and consumer builds were not run.
- **Release builds.** Consumers were Debug builds with managed linking disabled.
  Linked or Release builds, and a real dSYM upload, were not exercised.
- **Device and Catalyst execution.** Device and Mac Catalyst apps were built but
  not launched; only iOS simulator apps were run.
- **Partial shapes.** The all-product closure was not built for an iOS device,
  and the advertising-ID switch was exercised on the iOS simulator only.
- **Windows and Pair to Mac.** Not exercised. Package paths were kept short
  enough to pack without long-path warnings, but restore and remote build on
  Windows are unproven.
- **Authenticated service flows** and the compatibility of existing non-Firebase
  packages with the new shared native baseline are not established. Current
  Sign-In dependency bounds are incompatible; see
  [FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md).
- **Publication.** It remains disabled. The older Firebase publisher's candidate
  inspection expects every platform's slices in one sidecar and native references
  declared in the project file, so it does not yet accept these packages; its
  artifact handoff and evidence sealing have not been rerun either. The complete
  matrix must be repeated for the exact release commit.
- **Licensing.** Packing the frameworks means the NuGets redistribute Google's
  binaries. That review is open; see the Licensing section of
  [FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md).
