# Google NuGet runtime harness

This consumer-style iOS simulator app validates the runtime delivery behavior of Google binding
NuGet packages produced by this repository. It answers whether the managed binding loads, its native
SDK links and loads, and required resources reach the built app.

The checks are keyless. Native service, backend, or configuration failures may be acceptable, while
binding-layer failures such as `EntryPointNotFoundException`, `DllNotFoundException`,
`TypeLoadException`, or `ObjCException` indicate a delivery problem.

## Current scope and baseline

Runtime adapters currently cover `AdamE.Google.iOS.Places` 8.3.0 and
`AdamE.Google.iOS.Maps` 11.4.0.

Both packages use `Xamarin.Build.Download` to fetch Google's SDK during the consumer build. That is
deliberate: the Maps and Places SDKs are proprietary, so these packages ship the binding and a
download hook rather than Google's binaries. The harness does not assert how the native SDK arrives;
it asserts the resulting consumer behavior.

The Places expectations were established against the 7.4.0.2 package. In 8.3.0 the bundle also has
strings for three more languages.

The Places adapter verifies:

- `Google.Places.AutocompleteFilter` loads from the restored binding assembly.
- The linked SDK reports the version the package names.
- `GMSPlaceRectangularLocationOption` resolves from the linked app binary.
- `AutocompleteFilter.PlaceRectangularLocationOption` returns an object that conforms to both location
  protocols, that a filter hands back as its location bias, and that the binding's protocol types can use.
- `AutocompleteFilter.Types` and `Countries` can be set, read back, and cleared.
- A place type that the binding does not list comes back as `PlaceType.Unknown`, with its name in
  `TypeNames`.
- `OpeningHours.SpecialDays`, `Event.Date` and `Event.Truncated` return the values the native objects
  hold. Only the backend fills these objects, so the test sets their storage.
- `GMSPlacesClient`, `GMSPlace`, and `GMSAutocompleteFilter` are present in the Objective-C runtime.
- Every native class and method the binding names exists in the linked SDK. Members that need a place
  from the backend are looked up, not called.
- `GooglePlaces.bundle` is present at the app root.
- The bundle contains the baseline's 62 files, including representative data, localized string, and
  image files.

The Maps expectations were established against the 9.2.0.8 package. Like the Places adapter, its
checks are independent of how the SDK arrives. The Maps adapter verifies:

- `Google.Maps.MapView` loads from the restored binding assembly.
- `GMSGeometryDistance` resolves and returns a finite, positive distance.
- `GMSMapView`, `GMSCameraPosition`, and `GMSMarker` are present in the Objective-C runtime.
- The `GeometryUtils` map-point helpers compose: interpolation agrees with `MapPointDistance` and
  `Unproject`, and the obsolete `MapPointInterpolate` returns the same values. `StyleHashForString`
  accepts a string and rejects null. A `MapPoint` built from doubles keeps them.
- The path helpers (`Length`, `Area`, `SignedArea`, `ContainsLocation`, `IsLocationOnPath`,
  `StyleSpans`) give sensible answers for a small triangle.
- `StrokeStyle.StampStyle` can be set, read back, and cleared, and `MutableFeatureStyle` keeps its
  four values. `MapServices.SetAbnormalTerminationReportingEnabled` returns nothing; it is not
  called, because that would start the SDK. `IndoorDisplay.ActiveLevel` and `MapView.TransitEnabled`
  are writable in the binding and the native classes have their methods; those are not called, because
  a map view needs an API key and an indoor display only exists inside one.
- Exactly one `GoogleMaps.bundle` is present at the app root.
- The bundle contains the upstream SDK's 284 files, including representative privacy, asset, model,
  and nested resource files.

The harness does not compare stored baselines, exercise a physical device, or test Google backends.

## Run it

Pack a target, then launch its runtime checks on an available iPhone simulator:

```sh
dotnet tool restore
dotnet tool run dotnet-cake -- --target=nuget --names=Google.Places
tools/e2e/run-google-foundation.sh --target Places --package-dir output
```

For the Maps baseline, replace `Google.Places` and `Places` with `Google.Maps` and `Maps`.

If the package directory contains exactly one matching nonsymbol package, the runner derives and
records its version. Zero or multiple matching packages are rejected so a run cannot silently
exercise the wrong artifact.

When the directory contains multiple versions, select one explicitly:

```sh
tools/e2e/run-google-foundation.sh \
  --target Places \
  --package-dir output \
  --package-version 8.3.0
```

`NuGet.config` maps `AdamE.*` packages to the repository's local `output/` feed. For another package
directory, the runner generates an equivalent restore configuration under the ignored `artifacts/`
directory.

Set `E2E_SIMULATOR_UDID` to choose a simulator, or `E2E_SIMULATOR_NAME` to choose one by name; a
name that matches no available simulator, or several, fails the run. Otherwise, the runner uses the
first available simulator whose name starts with `iPhone`. `E2E_TIMEOUT_SECONDS` changes the default 90-second result timeout.

## Results and diagnostics

The app writes a structured result that includes the selected target and requested NuGet version.
The runner copies it to:

```text
tests/E2E/Google.Foundation/artifacts/result.json
```

The same ignored directory contains the simulator log and target-neutral build diagnostics:

- `simulator.log`
- `manifest-iossimulator-arm64/app-files.txt`
- `manifest-iossimulator-arm64/native-symbols.txt`
- `manifest-iossimulator-arm64/linked-libraries.txt`
- `manifest-iossimulator-arm64/llvm-segment-count.txt`

These files aid failure investigation; they are not golden baselines.

When a run fails, CI uploads the text diagnostics under `artifacts/` (`*.json`, `*.log`, `*.txt`,
`*.diff`), so nothing restored or built belongs there. The runner restores packages into the
separate, ignored `tests/E2E/Google.Foundation/packages/` directory, so a failed run does not
publish package contents as a downloadable artifact.

## Adding another Google package

The host app is reusable, while each binding needs an explicit runtime adapter. Add a target by:

1. Adding its version property, conditional compilation symbol, `PackageReference`, and
   `TargetPackageVersion` metadata to `GoogleFoundationE2E.csproj`.
2. Adding a case class with keyless, package-specific checks and routing it from
   `GoogleSelfTestRunner`.
3. Mapping the target to its package ID and version property in `run-google-foundation.sh`.

A useful adapter normally includes a managed type reference so trimming cannot discard the binding,
then proves native delivery with an exported symbol or Objective-C class lookup. Resource checks must
match the SDK's actual form: static frameworks may need an app-root bundle, while dynamic frameworks
can carry bundles inside `App.app/Frameworks`.

## Target framework and Xcode

The harness targets `net10.0-ios` by default. The packages also target .NET 11: pass `--dotnet net11.0` to
test that. `global.json` pins the workload set used by the repository, and .NET for iOS enforces the compatible Xcode major/minor
version.

For a deliberate local toolchain experiment, `--allow-xcode-mismatch` passes
`ValidateXcodeVersion=false`. CI and trusted runtime validation should use the matching Xcode instead.

## Bundle identifier

The test app uses the generic public identifier
`com.googleapisforioscomponents.tests.googlefoundatione2e`. The runner reads it from `Info.plist` for
simulator install, launch, and result collection, so it is not duplicated in shell code.
