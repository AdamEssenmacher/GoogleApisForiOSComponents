# Building Locally

This repository builds .NET iOS and Mac Catalyst bindings plus NuGet packages using Cake. Most Firebase bindings also build for native macOS (`net10.0-macos`).

## Prerequisites

- .NET SDK from `global.json`.
- The .NET 10 runtime. The repository's own tools, such as the release fingerprint tool and the binding audit and its tests, target `net10.0` and do not start on a machine that only has the newer runtime the pinned SDK installs. CI installs both.
- Xcode matching `nativeBuild.xcode` in `eng/firebase-release.json` (currently 27.3). The pinned
  .NET Apple workload set requires that exact Xcode major.minor version.
- The Firebase bindings require at least Xcode 26.2 and Swift 6.2.3. The selected Xcode must also be compatible with the repository's pinned .NET Apple workloads.
- CocoaPods (`pod`).
- The `ios`, `maccatalyst` and `macos` .NET workloads (`dotnet workload restore Xamarin.Google.sln`).

Restore the checked-in Cake tool manifest before building:

```sh
dotnet tool restore
```

## GitHub Packages Feed for Forks

If you are working from a fork and need to restore packages published from that fork, configure a GitHub Packages source:

```sh
./scripts/configure-github-feed.sh --gh
```

You can also use a local personal access token with `read:packages` scope:

```sh
export GITHUB_PACKAGES_PAT="your_github_pat_here"
./scripts/configure-github-feed.sh
```

Do not commit tokens or generated local NuGet credentials.

The script detects the fork owner from the git remote, adds a source named like `github-<YourUsername>`, and allows `dotnet restore` to resolve fork-published packages.

## Build and Pack One Component

Build and produce `.nupkg` files under `./output`:

```sh
dotnet tool run dotnet-cake -- --target=nuget --names=Google.SignIn
```

## Clean Generated Output

```sh
dotnet tool run dotnet-cake -- --target=clean
```

## Troubleshooting

### MSB4057: The target "source/..." does not exist

This can happen when using MSBuild solution-level targets with some .NET SDK versions. The Cake script builds `.csproj` files directly in dependency order to avoid that failure mode.

### NU1101: Unable to find package AdamE.Google.iOS.AppCheckCore

Some packages depend on other packages built from this repository. The Cake script handles dependency-first packing, so run the component build through Cake instead of building the project directly.

Sign-In is the exception: on its own it restores its support packages from nuget.org. If this checkout's versions are not published yet, name the support packages too, and Sign-In is built against the ones just packed:

```sh
dotnet tool run dotnet-cake -- --target=nuget --names=Google.AppCheckCore,Google.GTMSessionFetcher,Google.SignIn
```

### Code signing errors during xcframework build

The Cake scripts disable code signing by default (`CODE_SIGNING_ALLOWED=NO`) for CI compatibility. If you need signed frameworks, override the build settings locally instead of committing signing material.

### NuGet feed issues

If restore cannot find packages from a fork, verify the configured sources:

```sh
dotnet nuget list source
```

Then clear local NuGet caches if needed:

```sh
dotnet nuget locals all --clear
dotnet restore
```
