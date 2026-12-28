# Google Maps and Google Places releases

`AdamE.Google.iOS.Maps` and `AdamE.Google.iOS.Places` each publish through their own channel of the
`firebase-release.yml` workflow. The channels are independent of each other and of the Firebase and
Google Sign-In channels: neither package depends on another package in this repository.

Both use the protected `firebase-release` deployment environment, NuGet Trusted Publishing, and the
shared publication concurrency group, which runs one publication at a time and keeps the others
waiting. Pull requests only plan. A maintainer merges the release PR
and separately approves its deployment; merging alone does not publish.

## What the packages contain

Google's Maps and Places SDKs are proprietary. Each package carries the managed binding and an
MSBuild hook that downloads the SDK from Google during the consumer's build, through
`Xamarin.Build.Download`. Package inspection enforces that:

- the only files are the binding assembly for each target framework (`net10.0-ios`, and for Maps also
  `net11.0-ios`), the `build` and `buildTransitive`
  targets, the license, the declared icon, and NuGet's own metadata;
- the targets download exactly the pinned SDK archive from `dl.google.com`;
- the package depends on `Xamarin.Build.Download` and on no other package from this repository.

A package holding any other file, including an SDK binary or resource under any name, fails
inspection and cannot publish.

## Maps version notes

### 10.0.0

These changes come from Google's SDK and affect apps that upgrade from 9.x:

- **iOS 16 is the minimum.** Set the app's `SupportedOSPlatformVersion` to `16.0` or later. Apps that
  support iOS 15 stay on Maps 9.x.
- **Maps follow dark mode by default.** Earlier versions stayed light. To keep a light map, set
  `mapView.OverrideUserInterfaceStyle = UIUserInterfaceStyle.Light`.
- **The compass button has a new size and style.** Its default position is the same.
- **`MapServices.SetMetalRendererEnabled` does nothing.** Google removed the setting from the SDK's
  public headers. The method stays so existing code compiles, and is marked obsolete.

## Configuration

| Channel | Config | Baseline | Tag |
| --- | --- | --- | --- |
| Maps | `eng/maps-release.json` | `eng/maps-release-baseline.json` | `google-maps-v<version>` |
| Places | `eng/places-release.json` | `eng/places-release-baseline.json` | `google-places-v<version>` |

`releaseVersion` in the config is the package version to publish, or `null` to validate without
publishing. `nativeBuild` pins the runner label and Xcode used for the build.

The baseline records the package's version and an input fingerprint from before the channel's first
release, and is immutable. After a release, the published release's manifest takes its place. A
change to the package's inputs needs a version bump, whether or not the previous version was ever
published; the inputs include the project's files, the shared build files, and the SDK pin in
`global.json`.

## Releasing

1. Make the package changes and set the new version in the project, `components.cake`, and the
   test host's default. The project and Cake versions must agree.
2. Set `releaseVersion` in the channel's config to that version. This can be the same PR.
3. Merge. On main the workflow plans, builds and validates the merged commit:
   - release tooling unit tests;
   - package inspection, as above;
   - direct and transitive consumer builds (`tools/e2e/check-consumer-shapes.sh`), and for Maps the
     resource manifest check;
   - the simulator tests (`tools/e2e/run-google-foundation.sh`), which need no API key.

   The consumer and simulator checks restore the staged candidate, the exact file that would
   publish. The evidence records the candidate it was collected for and cannot seal another.
4. Review the run summary, then approve the `firebase-release` deployment for the channel's publish
   job. It pushes the package to NuGet.org and GitHub Packages, verifies the published bytes, tags
   the commit and creates the GitHub release with the package, manifest and checksums.

A publication that was interrupted can be resumed by re-running the failed job. To publish a
configured release from a later state of main, run the workflow manually on main.

## Local checks

```sh
dotnet tool restore
dotnet tool run dotnet-cake -- component_publish.cake --component=Google.Maps --metadata-output=output/maps-metadata.json
python3 scripts/firebase-release/release.py --channel maps plan
python3 -m unittest discover -s tests/firebase-release
```

Use `Google.Places`, `places` and `output/places-metadata.json` for Places. `plan` without
`--online` compares against the checked-in baseline and contacts no registry.
