# ML Kit releases

`AdamE.MLKit.iOS.Core` and `AdamE.MLKit.iOS.BarcodeScanning` publish together through the `mlkit`
channel of the `firebase-release.yml` workflow. The other ML Kit projects in `source/MLKit` are not
published and are not part of the channel.

The channel works like the [Maps and Places channels](MAPS_PLACES_RELEASES.md): the same deployment
environment, approval, publication queue and recovery. This page covers what differs.

## What the packages contain

Google's ML Kit SDK is proprietary. The packages carry the bindings and MSBuild hooks that download
the SDK from Google during the consumer's build. `Core` also carries GoogleToolboxForMac, which is
open source and built from its pod. Package inspection rejects any other file, including one nested
inside that framework, and any download that is not the pinned SDK archive on `dl.google.com`.

The SDK links against shared packages that Firebase releases publish. `Core` declares a version range
for each, and inspection fails if one is missing:

| Package | Range | Firebase 12 | Firebase 13 |
| --- | --- | --- | --- |
| `AdamE.Google.iOS.GTMSessionFetcher` | `[3.5.0, 6.0.0)` | 3.5.0 | 5.3.1 |
| `AdamE.Google.iOS.GoogleDataTransport` | `[10.1.0, 11.0.0)` | 10.1.0 | 10.1.1 |
| `AdamE.Google.iOS.GoogleUtilities` | `[8.1.0, 9.0.0)` | 8.1.5 | 8.1.5, 8.1.6 |
| `AdamE.Google.iOS.Nanopb` | `[3.30910.0, 4.0.0)` | 3.30910.0 | 3.30910.0 |
| `AdamE.Google.iOS.PromisesObjC` | `[2.4.0, 3.0.0)` | 2.4.0 | 2.4.1 |

Google's own podspec keeps GTMSessionFetcher below 4.0. The range here is wider because 5.3.1 still has
the classes ML Kit's SDK links against, and the tests below scan a barcode with it. They cover the
versions Firebase 12 and 13 use, not 4.x. Before widening a range again, run them with the new version.

## Configuration

| Config | Baseline | Tag |
| --- | --- | --- |
| `eng/mlkit-release.json` | `eng/mlkit-release-baseline.json` | `mlkit-barcode-scanning-v<version>` |

`releaseVersion` is the **Barcode Scanning** version, or `null` to validate without publishing. Barcode
Scanning depends on `Core`, so a new `Core` always needs a new Barcode Scanning, and one version names
the release. If only Barcode Scanning changes, the published `Core` is reused.

## Releasing

1. Set the new versions in the projects and in `components.cake`.
2. Set `releaseVersion` to the new Barcode Scanning version. The channel's first release needs this in
   a separate PR, after the one that adds the baseline.
3. Merge, review the run summary, and approve the `firebase-release` deployment for `mlkit-publish`.

The NuGet Trusted Publishing policy described in [FIREBASE_RELEASES.md](FIREBASE_RELEASES.md) has to
list both package IDs. If one is missing, the login step still succeeds and the job ends with
"Publication incomplete"; its log shows a 403 for the upload. Add the ID, then choose **Re-run failed jobs**.

## Consumer tests

```sh
dotnet tool restore
dotnet tool run dotnet-cake -- --target=nuget --names=MLKit.BarcodeScanning
python3 tests/E2E/MLKit/run.py --package-dir output
```

The test restores the packed files, draws a QR code and reads it back with ML Kit in the iOS
Simulator, in three apps: ML Kit alone through a class library, and ML Kit with Firebase Auth and
Google Sign-In from the Firebase 12 and the Firebase 13 generation. `--variants` runs fewer of them
while developing; a release needs all three. A NuGet version-conflict warning fails the build. Each app is also linked for a device, but not run on one.

The ML Kit SDK has no arm64 simulator slice, so the test needs an installed iOS runtime that runs
x86_64 apps, such as iOS 18.6; iOS 27 runtimes do not. It creates its own simulator with the newest
such runtime and deletes it afterwards.
