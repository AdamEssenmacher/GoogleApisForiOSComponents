# Firebase releases

Google Sign-In has an independent channel in the same workflow. See
[Google Sign-In incremental releases](SIGNIN_RELEASES.md) for its scope and sequence.

Firebase packages and their repository-owned Google dependencies are validated and
published by `firebase-release.yml`. Package IDs and versions remain defined by the
existing projects and Cake metadata. Third-party packages are consumed, not republished.

## CI lane ownership and scheduling

The `CI` workflow's `build` check runs managed unit tests on Linux without Apple
workloads. Automatic Sign-In native builds belong to **Google Sign-In validation**;
Firebase native builds belong to **Firebase validation**. Both retain their complete
consumer suites. Maps and Places retain their separate Foundation validation workflow.

Both release planners run on every PR. Each planner reports `reasons` in its plan JSON
and log: matching changed paths, manual validation, missing comparison history, or an
eligible release. On pull requests the required checks only plan: native validation runs
after merge on `main`, or for any branch through a manual run of the workflow. Unrelated
changes produce a successful no-op required check. Native validation follows each channel's
package closure, linked/packed inputs, configuration, and validation tooling. Shared SDK/build inputs and common release tooling activate both
channels. Shared Cake scripts, including `components.cake`, are conservative inputs;
channel-specific Cake entrypoints activate only their own channel. Documentation and
unrelated scripts or Maps/Places inputs do not activate these release lanes.

Workflows that run on pull requests cancel superseded runs for the same PR. On `main`, a push
that needs Firebase native validation replaces an older push's Firebase validation that is
still waiting behind another one. The one at the front, running or next for the Mac, is kept. The replaced commit's **Firebase
validation** check fails and that commit cannot publish. Its changes, including a pending
release, stay in range for the newer run. Re-runs, manual runs and Google Sign-In validation
neither replace a waiting validation nor get replaced, and publication remains serialized
behind environment approval.

The last validation to join the queue wins, not the newest commit. When two pushes land close
together and the older one finishes planning last, it replaces the newer one, and the older
run does not cover the newer commit. If the latest `main` commit's **Firebase validation**
failed because its `validate` job was cancelled, choose **Re-run failed jobs** on that run or
manually run the workflow on `main`. Do this before expecting a pending release to publish.

Native validation runs on a maintainer's self-hosted Mac, and pull requests never reach it;
see [SELF_HOSTED_MACOS_RUNNER.md](SELF_HOSTED_MACOS_RUNNER.md).

For an ad hoc component build, manually dispatch `CI` with the existing `names` input.
Its macOS `pack` job uses the normal Cake build and uploads the `nuget` artifact, without the
packed Firebase packages (see the Licensing section of
[FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md)). Automatic
CI no longer uploads that artifact: consumers should use the dedicated `firebase-candidate`
or `signin-candidate` release-workflow artifacts, or request a manual pack run. A validation
that is not an eligible release uploads `firebase-candidate-record` or `signin-candidate-record`,
the candidate's manifest and checksums, in place of the packages.

## Preparing a release

1. Open a version-update PR. Update affected package versions and native metadata,
   plus the consumer harness fixtures. From Firebase 13 the native SDK comes from the
   pinned official archive, and `source/Firebase/native-assets.json` records its URL,
   digest and what each package takes from it. An SDK upgrade is a change to that
   manifest, made by hand: see
   [FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md). The
   `firebase-release-update` target, which rewrote podspec pins and linker metadata
   for the CocoaPods builds up to Firebase 12, now stops with an error.
   `firebase-release-check` verifies the pinned archive and accepts only its version.
2. Set `releaseVersion` in `eng/firebase-release.json` to a new stable release version.
   The first supported release is `12.12.0`. The initial null value disables publication.
   A binding-only release can use a revision such as `12.12.0.1`; individual package
   versions may differ from the release version. `publicationEnabled` in
   `source/Firebase/native-assets.json` has been `true` since 13.1.1. If it is set back to
   `false`, the plan fails when a release version is set for the packages packed from
   that manifest, and the publish step refuses them.
3. Optionally, manually run `firebase-release.yml` on the PR branch to validate it before
   merging. The PR's **Firebase validation** check only plans. On any branch whose
   `releaseVersion` has not been published yet, a manual run is an eligible release and
   uploads the packages as `firebase-candidate` once validation passes.
4. After merge, CI validates the exact main commit. Relevant changes run full build/pack,
   unit tests, package inspection, simulator smoke/surface/nullability checks, native macOS smoke and binding surface checks, the Firestore
   pipeline constructor regression, and two local Firestore emulator checks.
5. Review the workflow summary's package versions, reused dependencies, upload destinations,
   and commit. Select **Review deployments**, approve `firebase-release`, and the protected
   publish job continues.
6. After both feeds are verified, automation publishes `firebase-v<releaseVersion>` and
   a GitHub Release with package assets, manifest, checksums, and generated notes.

Merging alone does not authorize a deployment. PRs cannot publish. Merging a release change does make the
packages public: an eligible run uploads `firebase-candidate` when validation passes, before
the approval, and anyone signed in to GitHub can download it for 90 days. From Firebase 13
those packages carry Google's frameworks (see the Licensing section of
[FIREBASE_13_NATIVE_DELIVERY.md](FIREBASE_13_NATIVE_DELIVERY.md)). A main-branch run
compares against the last `main` commit whose validation check passed, and is
release-eligible when the release version changed since then; unrelated merges do not recreate
a rejected or expired deployment candidate. A merge that lands while an earlier candidate is still
validating also becomes a candidate. Approve one: publication refuses a second commit for the same
release version. Re-run the original failed jobs while artifacts
remain available, or deliberately request a new candidate with a manual run on main,
which rebuilds and revalidates the incomplete release. No ordinary tag push publishes packages.

## What needs publishing

The metadata-only command exports the Firebase dependency closure without downloading
SDKs or editing project files:

```sh
dotnet tool restore
dotnet tool run dotnet-cake -- --target=firebase-publish-metadata
python3 scripts/firebase-release/release.py plan
```

The initial `eng/firebase-release-baseline.json` records input fingerprints, not a
previous publication. It is immutable after setup. Successful releases supply future
baselines through their `manifest.json` asset. Use `plan --online` to include that baseline.

Package inputs include tracked binding/project files, explicitly packed assets, linked
source, dependency requirements, per-component native definitions and download sources,
and shared build/toolchain files. Cake scripts are parsed as C# tokens, so comments and
formatting do not change package fingerprints. The fingerprint excludes branches guarded
by `ARTIFACTS_TO_BUILD.Contains(component)` when that component is outside the Cake-exported
Firebase dependency closure. It also excludes helpers reachable only from those branches,
including helpers in other shared Cake files. Helpers used by retained code still count.
For example, edits inside the guarded Maps/SignIn branch do not require Firebase bumps;
changes to the shared `DotNetPack` configuration do. Unknown guards and ambiguous code
remain conservative inputs; component names in comments or task names are not exemptions.
Shared packaging changes that remain in this effective script require bumps across the closure. Changing a single Cake component value does not change unrelated
components' fingerprints. Project-reference version changes affect consumers' fingerprints.
Development-only documentation and test edits do not require package version bumps.

A package packed from the official archive has three more inputs: its record in
`source/Firebase/native-assets.json`, the archive pin in that manifest, and the producer
scripts `tools/firebase13/native.py` and `tools/firebase13/generate.py`, which stage the
frameworks and choose the pack command. Those two scripts are compared byte for byte, so
any edit to either requires version bumps for every packed package. The checks run on a
finished package are in `tools/firebase13/package_inspection.py`, which is not an input:
a check can change without a bump. Packages built another way are unaffected.

The native runner label and Xcode pins live in `nativeBuild` in `eng/firebase-release.json`;
the workflow reads those pins, and they are part of every package's fingerprint. They are
read from the checkout, also for a package whose sources come from the commit pinned in
`eng/legacy-producer.json`: the checkout's workflow is what runs that build.
The .NET SDK and tool pins remain in the existing repository configuration. Advancing
a shared build/toolchain pin requires explicit package-version bumps across the closure.

An unchanged dependency keeps its version. Existing packages are downloaded and reused
when a feed needs that version; the consumer tests restore the staged effective package
set. A feed disagreement fails validation. NuGet repository signatures and ZIP timestamps
are excluded from payload comparison; all actual payload entries must match.

The setup does not backfill Firebase 12.11 or older. An approved release can copy older
support-library versions to a missing feed when they are required by its dependency closure.

## Account setup

Create a `firebase-release` GitHub environment restricted to the `main` branch. Require
the maintainer's approval, permit self-review for a solo-maintainer workflow, and disable
administrator bypass. Set the environment variable `NUGET_USER` to the NuGet profile name.

On NuGet.org, configure Trusted Publishing for the repository owner/name, workflow filename
`firebase-release.yml`, and environment `firebase-release`. Scope it to the exact IDs
exported by the metadata target. Enable pushing packages/versions, with no unlist permission.
If the dependency closure expands, review and update this scope before releasing it.

The protected publish job requests a short-lived NuGet key with `NuGet/login`. GitHub
Packages and release creation use `GITHUB_TOKEN`. No long-lived publishing key or application
secret is needed. Protect main with the required **Firebase validation** check, require an
up-to-date PR, and retain force-push/deletion protections. A solo maintainer can use zero
required PR reviewers while keeping the separate deployment approval.

## Failed or interrupted releases

Two package registries cannot be updated atomically. If one upload fails, the workflow fails
and reports the package/feed. Choose **Re-run failed jobs** to reuse the retained, validated
candidate. The environment requires approval again; existing matching versions are skipped.
An existing version with different contents is an error, never an overwrite. Missing packages
are submitted in dependency order before waiting up to 30 minutes for the full set to become
downloadable. Existing verified versions are downloaded once per job. A successful upload
alone is insufficient: matching payloads must be available from both feeds before release creation.

Candidates and diagnostics are retained for 90 days. Once artifacts expire, manually run
the workflow on main to rebuild and revalidate, then review the new candidate. If rebuilding
produces different payloads from a partially published version, create a new version PR.
Do not overwrite the published version or reset the baseline.

Publication is serialized. A newer completed release prevents an older candidate from
publishing afterward. Existing tags must match the tested commit. Release assets are first
uploaded to a draft, allowing interrupted uploads to resume before the release becomes
public. No Firebase version update or package publication is part of the initial setup PR.

## Local tooling tests

```sh
python3 -m unittest discover -s tests/firebase-release -v
```

The tests cover version impact, dependency constraints, package scope, signed payloads,
feed states/errors, artifact tampering, incomplete validation, and retry behavior.
