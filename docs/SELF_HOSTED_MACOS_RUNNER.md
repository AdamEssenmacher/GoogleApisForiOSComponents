# Self-hosted macOS runner

Every native (Xcode) job in this repository runs on a maintainer-controlled Mac registered as a
self-hosted GitHub Actions runner. The pinned Xcode (`nativeBuild.xcode` in
`eng/firebase-release.json` and `eng/signin-release.json`) is newer than any Xcode on GitHub's
hosted macOS images, so hosted runners cannot build these packages.

## Which jobs use it

All of these run on a runner labelled `self-hosted`, `macOS`, `ARM64`, and
`xcode-<version>` (the `nativeBuild.runner` value, for example `xcode-27.3`):

- Firebase CI and release: `validate` and `signin-validate`
- Google Foundation Validation: `places` and `maps`
- CI: the manual `pack` job

Planning, the required aggregate checks, and publication stay on GitHub-hosted Ubuntu. Release
candidates for `main` are therefore built on the self-hosted Mac and published from hosted
Ubuntu after environment approval.

## When native jobs run

Pull requests never run on the self-hosted Mac. Native validation runs after merge, on each push
to `main`, and when a maintainer manually runs **Firebase CI and release** or **Google Foundation
Validation** on a branch. **Firebase 13 packed delivery** runs its Mac job only when run
manually; on pull requests it runs its hosted `schema` job alone. On pull requests the **Firebase validation** and **Google Sign-In
validation** checks only run the hosted planners. When native validation would be required, they
pass with a notice instead of waiting on the Mac. Updating a PR branch after another merge
therefore costs only the hosted checks.

Merged changes can break the native build on `main`. Publication still requires a passing
validation of the exact `main` commit, so a broken release candidate never publishes. Each main
run compares against the last `main` commit whose check passed, not the previous push. A failure
therefore stays in range: later merges keep validating it until a fix passes, and a release
whose validation failed becomes eligible again with that fix. Run the workflow manually on a
risky branch to validate it before merging.

A fork pull request can edit workflow files, so the job conditions alone are not a security
boundary. Under the repository's Actions settings, require approval for workflow runs from **all
outside collaborators**, and only approve fork runs after reading their workflow changes.

## Machine requirements

- Apple Silicon Mac, logged in to a GUI session. Simulator tests need one.
- The pinned Xcode installed directly in `/Applications`, in a bundle whose name starts with
  `Xcode` and ends in `.app` (for example `Xcode.app`, or `Xcode-27.3.0.app` from Xcodes). A
  bundle with another name, or in a subfolder, is not found. Jobs select it with
  `tools/ci/select-xcode.sh`, which sets
  `DEVELOPER_DIR` for that job only. It does not run `sudo` and does not change the machine's
  `xcode-select` setting.
- An iOS simulator runtime for that Xcode, and a simulator named `GoogleApisCI-iPhone` that only
  these jobs use (see [Dedicated simulator](#dedicated-simulator)).
- A Ruby on `PATH` that can install gems (for example Homebrew Ruby), and CocoaPods (`pod`). Manual
  component builds install the version pinned in `eng/legacy-producer.json` into a job-local `GEM_HOME`.
- Python 3 and Git. .NET, Node.js, and Java are installed per job by their setup actions.

The runner keeps the job's `.env` and `.path` from registration. Set `DOTNET_INSTALL_DIR` in the
runner's `.env` to a directory inside the runner folder, so `actions/setup-dotnet` and
`dotnet workload install` never touch a machine-wide .NET install.

The Firebase `validate` job also runs native macOS test apps directly on the runner, with no
simulator, in its `macos-smoke`, `macos-surface` and `macos-net11-surface` lanes. It needs nothing beyond the pinned Xcode,
and the test app is ad-hoc signed. `validate` and `signin-validate` both install the `macos` workload
alongside `ios` and `maccatalyst`, but `signin-validate` runs no macOS lane: the Sign-In consumers
cover iOS and Mac Catalyst only.

## Register a runner

1. Download and extract the macOS ARM64 runner into its own folder, for example
   `~/actions-runner-<repository>`.
2. Create a registration token and configure the runner:

   ```bash
   gh api -X POST repos/OWNER/REPO/actions/runners/registration-token --jq .token
   ```

   ```bash
   ./config.sh --url https://github.com/OWNER/REPO --token TOKEN --name "$(scutil --get LocalHostName)-REPO" --labels xcode-27.3 --unattended
   ```

3. Install and start it as a LaunchAgent for the logged-in user:

   ```bash
   ./svc.sh install && ./svc.sh start
   ```

When `nativeBuild.xcode` changes, install the new Xcode and add the matching `xcode-<version>`
label to the runner before merging the change.

## Dedicated simulator

The simulator jobs install and launch test apps. Launching an app in the foreground suspends
whatever app another tool had running on that simulator, so these jobs must not share a simulator
with anything else on the Mac. The workflows set `E2E_SIMULATOR_NAME=GoogleApisCI-iPhone`, and
`tools/e2e/select-simulator.sh` fails the job if no available simulator has exactly that name, or
if several do. It never falls back to another simulator.

Create it once, as the user the runner service runs as, from an iPhone device type and an iOS
runtime that the pinned Xcode can run. A runtime may support only some device types, so check the
pair first (each runtime's `supportedDeviceTypes`); `simctl create` fails with "Incompatible
device" otherwise:

```bash
xcrun simctl list runtimes available -j
```

```bash
xcrun simctl create GoogleApisCI-iPhone "iPhone 17 Pro" com.apple.CoreSimulator.SimRuntime.iOS-27-2
```

The jobs boot it when needed and leave it booted. Do not use it for anything else. When
`nativeBuild.xcode` moves to a new iOS runtime, delete it and create it again with that runtime:

```bash
xcrun simctl delete GoogleApisCI-iPhone
```

The ML Kit job is the exception: Google's SDK only runs on simulators that support x86_64 apps, which
iOS 27 runtimes do not. It creates and deletes a simulator of its own, and needs an older runtime such
as iOS 18.6 installed. See [MLKIT_RELEASES.md](MLKIT_RELEASES.md).

Register one runner per repository on a Mac: two runners for this repository would share the
dedicated simulator. Local runs without `E2E_SIMULATOR_NAME` or `E2E_SIMULATOR_UDID` use the first
available simulator whose name starts with `iPhone`, so they never pick `GoogleApisCI-iPhone`.

## Throughput and sharing

One runner runs one job at a time, so native jobs from several merges or manual runs queue behind
each other. Firebase validations for pushes to `main` do not pile up: only the last one
to queue behind the current one is kept (see [FIREBASE_RELEASES.md](FIREBASE_RELEASES.md)). Other runners on the same Mac can run at the same time; they share the CPU and the simulator
service, but not a simulator. The Firestore emulator checks pick free loopback ports for each run, so they do not
collide with emulators started by other jobs.

## Caches

The runner keeps CocoaPods, NuGet, and workload caches between jobs. Checkout removes ignored
build output such as `output/` and `externals/`, and the consumer suites restore into fresh
package folders, so packages built by earlier runs are not reused. If a run looks stale, clear
`~/Library/Caches/CocoaPods` and `~/.nuget/packages`.
