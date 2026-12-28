# Firebase 13 packed delivery: local validation

This records local validation passes on a development Mac, newest first. A pass is
not a sealed release manifest or a claim of GitHub CI completion; the release workflow
repeats the checks on the exact release commit.

## One framework copy for .NET 10 and .NET 11

Firebase 13.3.0 with the packages' frameworks moved to `build/frameworks/` and a .NET 11
target added. No package was published from this pass.

- **Size.** The 23 packages total 213.9 MB, against 211.3 MB for .NET 10 alone.
  CloudFirestore is 159.7 MB, against 158.2 MB.
- **Package inspection.** All 23 packages pass: every framework file is byte-identical to the
  archive, and no assembly carries a copy.
- **Offline consumers.** The Core, combined, no-advertising-ID and all-product matrices pass on
  both .NET versions. Every framework in the restored packages reached each application build.
  The iOS simulator and native macOS apps launched; device and Mac Catalyst apps were built only.
- **End-to-end lanes.** The binding-surface lanes pass on both .NET versions: 1,811 members on iOS
  and 1,631 on macOS. The smoke, nullability and Firestore lanes pass on .NET 10. On .NET 11 the
  iOS host needs the static registrar, which it sets for that version only.
- **Updating in place.** An application built against a stand-in for an earlier release, with
  Firebase 13.1.1's FirebaseCore, links 13.3.0 after the package is updated and its `obj` folder
  kept. Rebuilds without a change still skip linking. The published 13.1.1 and 13.3.0 packages keep
  the old framework in that case, so an update between them needs a clean build.
- **Mixed and indirect use.** On both .NET versions, an app with the published Sign-In 10.1.0.3
  and an app that gets Firestore only through a third-party package link and launch. Release
  device builds link.

Not covered: a physical device, a build from Windows, and hosted Firebase services. The removal
of old frameworks on a paired Mac is checked only against a stand-in for the SDK's task.

## Firebase 13.3.0

The toolchain is the one listed under [Environment](#environment) below.

- **Archive.** The producer's checks pass against the committed 13.3.0 pin. The archive has
  the same file list, notices and Crashlytics tools as 13.2.0.
- **Packages.** All 23 packages pack with no warnings and pass inspection. They total
  211.3 MB; CloudFirestore is the largest at 158.2 MB.
- **Symbols.** All 182 explicit Objective-C class registrations match exports on every
  platform their package targets, across 154 slices.
- **Binding audit.** All 16 Firebase products pass with no failures: 231 dispositions matched,
  and 115 matched nothing, as for 13.2.0. Five are new and cover Auth members that the
  public header declares and the primary generator omits.
- **Consumers.** Every scope and shape in the 13.1.1 table below built offline. The iOS
  simulator and macOS apps launched and reported Firebase 13.3.0. The probe now also covers
  Auth's sign-in TOTP assertion, its factor ID, `LinkDomain` and `LinkSignInMethod`.
- **TOTP.** An iOS simulator app enrolled a TOTP factor, signed out, was asked for the second
  factor and signed in with a code, using a local stand-in for the Auth REST API. The stand-in
  received the expected codes, session and `LinkDomain`, and the app read every `TotpSecret`
  property. The same app created OAuth credentials with a null nonce and access token.
- **Release lanes.** All eight lanes of the release workflow pass against these packages.
  The binding-surface lanes call every bound member: 1,811 on iOS and 1,631 on macOS, none
  failed or waived.
- **Google Sign-In.** An iOS simulator app with Auth, App Check and Storage 13.3.0 and the
  published Sign-In 10.1.0.3 restored without version warnings, linked and launched with
  the new support packages. It did not sign in to an account.
- **Unit tests.** 20 manifest/delivery/archive tests, 15 Crashlytics upload tests, 107
  release-tool tests, 6 CI-plan tests, 17 legacy-producer tests, 12 emulator-runner tests and
  149 binding-audit tests pass.

Not covered: TOTP against the hosted Auth service, and `OpenInOtpApp` with an authenticator
app installed. The other limits listed for 13.1.1 under
[Not run, and limits](#not-run-and-limits) apply here too, apart from those about publication
and the self-hosted workflow.

## Firebase 13.2.0

The toolchain is the one listed under [Environment](#environment) below.

- **Archive.** The producer's checks pass against the committed 13.2.0 pin. The archive
  has the same file list, notices and Crashlytics tools as 13.1.1.
- **Packages.** All 23 packages pack with no warnings and pass inspection. They total
  212.6 MB; CloudFirestore is the largest at 159.5 MB.
- **Symbols.** All 179 explicit Objective-C class registrations match exports on every
  platform their package targets, across 154 slices.
- **Binding audit.** All 16 Firebase products pass with no failures and no new
  dispositions: 226 matched, and 115 matched nothing, as for 13.1.1.
- **Consumers.** Every scope and shape in the 13.1.1 table below built offline. The iOS
  simulator and macOS apps launched and reported Firebase 13.2.0. The Firestore probe
  now also constructs the window function types.
- **Release lanes.** All eight lanes of the release workflow pass against these packages.
  The binding-surface lanes call every bound member: 1,794 on iOS and 1,614 on macOS, none
  failed or waived.
- **Google Sign-In.** An iOS simulator app with Auth, App Check and Storage 13.2.0 and the
  published Sign-In 10.1.0.3 restored without version warnings, linked and launched with
  the new support packages. It did not sign in to an account.
- **Unit tests.** 20 manifest/delivery/archive tests, 15 Crashlytics upload tests, 107
  release-tool tests, 6 CI-plan tests, 17 legacy-producer tests and 149 binding-audit
  tests pass.

Not covered: window functions were constructed, not run in a query against a backend.
Local staging did not compare the packages with the feeds, which had none of these versions.
The other limits listed for 13.1.1 under [Not run, and limits](#not-run-and-limits) apply
here too, apart from those about publication and the self-hosted workflow.

The rest of this page is the record for Firebase 13.1.1, written before that release.

## Environment

- macOS on Apple silicon, Xcode 27.3, .NET SDK 11.0.101 with workload set
  11.0.101.2: the toolchain `global.json` and `nativeBuild` in
  `eng/firebase-release.json` pin.
- The pass ran on a branch with the default branch merged in. The checks below
  ran at different commits of that branch as it was reviewed; only the release
  validation path and the evidence and sealing steps are from its final packages,
  which were built from a clean checkout.
- The frameworks came from a local copy of the official archive, supplied with
  `--archive`. The producer's own download path was not exercised.

## Completed checks

- **Archive.** The ZIP matches the committed SHA-256. Producer validation checked
  archive paths and links, METADATA, the tagged Package.swift, native versions,
  supported slices, complete framework ownership, duplicate framework payloads,
  privacy/UI resources, notices and Crashlytics tool hashes.
- **Packages.** All 23 packages pack with no warnings: every one for iOS and Mac
  Catalyst, and 20 also for native macOS. They total 212.4 MB. The largest are
  CloudFirestore (159.2 MB), GoogleAppMeasurement (12.2 MB) and Auth (9.2 MB);
  every package is under nuget.org's 250 MB limit.
- **Package inspection.** For every package: no download dependency; exact bounded
  dependency ranges, declared for every target framework; one sidecar per
  platform, beside that platform's assembly, holding exactly the manifest's
  frameworks, trimmed to that platform's slices; every file and link in the
  sidecars and under `build/` byte-identical to the archive; XCFramework metadata
  equal to the archive's for the kept slices; no native file anywhere else.
- **Symbols.** All 177 explicit Objective-C class registrations match exports in
  the libraries of every platform their package targets. Mach-O architectures
  match metadata for all 154 device, simulator, Catalyst and macOS slices. The
  two native symbols that bindings look up by name are declared in the manifest
  and exported by their frameworks on all three platforms.
- **Binding audit.** All 16 Firebase product audits pass against the staged
  frameworks with Sharpie 26.3.0.11: no failures, 226 documented dispositions
  matched. The audit checks every slice a project builds for, so its wrapper
  presents each framework with all of its platforms' slices together.
  CloudFirestore and Storage use the Sharpie fallback comparison, as configured.
  The audit also lists 115 suppression rules that matched nothing in this pass; it
  reports them without failing, and they were not reviewed here. The audit ran
  before the last tooling fixes, which changed no binding source or framework.
- **Consumers.** Each run restores online into an isolated NuGet cache and then
  builds with HTTP(S) proxied to a closed local port, in build processes of its
  own. All of the following built offline:

  | Scope | Shapes |
  | --- | --- |
  | Core | iOS simulator, direct reference; macOS, direct and library-transitive |
  | Analytics + Auth + Firestore | iOS simulator and unsigned iOS device, Mac Catalyst and macOS, each direct and library-transitive |
  | Analytics + Auth + Firestore, `FirebaseWithoutAdIdSupport=True` | iOS simulator, direct; macOS, direct and library-transitive |
  | All 16 Firebase products | iOS simulator, direct; Mac Catalyst, direct and library-transitive |
  | The 13 Firebase products with a macOS slice | macOS, direct and library-transitive |

  Every build confirmed that no Firebase or Google framework is embedded in the
  app, that every resource bundle of every restored package reached the app
  exactly once, that privacy manifests match the packaged ones, that the restored
  packages are the inspected candidates and were not modified, and that nothing
  was downloaded and CocoaPods was never invoked.
- **Advertising-ID switch.** Builds with Analytics contain the Objective-C classes
  of `GoogleAppMeasurementIdentitySupport` and, on iOS,
  `GoogleAdsOnDeviceConversion`. The iOS and macOS builds with the switch set
  contain neither. This is read from the linked executable, not from MSBuild items.
- **Runtime probes.** One iOS simulator app per scope, and every macOS app, was
  launched and reported Firebase 13.1.1, representative native class availability,
  and, where Firestore is referenced, BSON value round-trips and pipeline
  construction. No Firebase service was contacted.
- **Crashlytics upload tool.** In a restored package, the shipped verification
  target accepts the packed `upload-symbols`, its digest equals the manifest's,
  and a copy of it runs and prints its usage.
- **Release validation path.** With every change above in place and the default
  branch merged in, all 23 packages were packed from a clean checkout of the
  commit before this record, and the release tool's inspect-and-stage step
  accepted them from `output/firebase13`. The default branch's end-to-end test
  hosts, unchanged, restored that staged candidate and reported Firebase 13.1.1.
  All eight of the release workflow's lanes then passed in one run, in the
  workflow's order: the iOS and macOS smoke lanes, the nullability lane, the
  Firestore pipeline lane, both Firestore emulator lanes and both binding-surface
  lanes, which call every bound member (1,788 surfaces on iOS and 1,608 on macOS,
  none failed or waived). An earlier run of the surface lanes had failed on two
  version properties whose native symbol the app did not export, before the
  packages began naming that symbol for the app build.
- **Evidence and sealing.** The release tool's next two steps were run by hand on
  those results. Evidence collection accepted all eight result files, with the
  unit-test and package-inspection outcomes it takes from the workflow supplied
  as passed. Sealing wrote the checksum list and the summary for the staged
  candidate, and the 23 staged packages match that list.
- **GoogleAppMeasurement on its own.** A macOS app that references only
  GoogleAppMeasurement failed to link before the package declared its
  dependencies on GoogleUtilities and Nanopb, and builds with them declared.
- **Unit tests.** 18 manifest/delivery/archive tests, 15 Crashlytics upload
  tests, 92 release-tool tests, 6 CI-plan tests, 14 legacy-producer tests and 149
  binding-audit tests pass. The delivery tests stage a fixture archive with the
  real producer and confirm that inspection accepts the result and rejects an
  altered binary, link, resource, slice list or XCFramework metadata, stray files
  in the sidecar, under `build/`, or elsewhere in the package, and an assembly for
  a platform the package does not target.
- **Legacy baseline.** The locked source is a default-branch commit from before
  the migration. Fingerprints computed from it equal those in the manifest of the
  published Sign-In 10.1.0.2 release.
- **A product built from the checkout.** The standard command built and packed
  Maps from this tree, which holds the Firebase 13 packages. With the lock pointed
  at a commit older than a later Maps change, the Sign-In metadata step, which
  that change had stopped, passed.

## Not run, and limits

- **GitHub CI.** The hosted jobs of the renamed workflow pass. Its two jobs on
  the self-hosted Mac have not run.
- **Legacy Sign-In job.** The lock, its unit tests and the fingerprint comparison
  pass locally. The job's native production and consumer builds were not run.
- **Other non-Firebase products.** Places, User Messaging Platform and Analytics
  take the same path as Maps but were not built. No product built from the lock
  has been changed through the branch route in
  [LEGACY_PRODUCTION.md](LEGACY_PRODUCTION.md).
- **Release builds.** Consumers were Debug builds with managed linking disabled.
  Linked or Release builds, and a real dSYM upload on any platform, were not
  exercised.
- **Device and Catalyst execution.** Device and Mac Catalyst apps were built but
  not launched; only iOS simulator and macOS apps were run.
- **Partial shapes.** The all-product closure was not built for an iOS device,
  and the advertising-ID switch was not exercised on Mac Catalyst. Only arm64
  macOS apps were built.
- **Windows and Pair to Mac.** Not exercised. Package paths were kept short
  enough to pack without long-path warnings, but restore and remote build on
  Windows are unproven.
- **Authenticated service flows** and the compatibility of existing non-Firebase
  packages with the new shared native baseline are not established. Sign-In
  10.1.0.2 is incompatible; 10.1.0.3 is built for this baseline, see
  [SIGNIN_RELEASES.md](SIGNIN_RELEASES.md).
- **Publication.** The release version and the manifest's publication switch are set
  for 13.1.1; nothing has been published from this delivery before. The release tool's
  candidate inspection
  and staging accept these packages, and the release lanes pass against the staged
  candidate, as do evidence collection and sealing, as recorded above. All of it
  ran on a development Mac, not in the workflow, so the workflow's own run, the
  upload of the sealed candidate and its handoff to the publish job are untested.
  The complete matrix must be repeated for the exact release commit.
- **Licensing.** Packing the frameworks means the NuGets redistribute Google's
  binaries. The comparison against the archive's notices, and when the packages become
  public, are in the Licensing section of
  [FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md). It is not legal clearance.
