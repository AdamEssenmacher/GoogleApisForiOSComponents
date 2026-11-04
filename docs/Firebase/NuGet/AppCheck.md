# AdamE.Firebase.iOS.AppCheck

.NET bindings for Firebase App Check on Apple platforms.

## Scope

App Check provider, token, debug-provider, and limited-use token APIs exposed by the Firebase Apple SDK.

These packages are thin bindings over the native Firebase Apple SDK. The native documentation is the source of truth for product behavior, Firebase console setup, quotas, policy requirements, and feature workflows.

## Native Documentation

- Firebase Apple setup: https://firebase.google.com/docs/ios/setup
- Firebase App Check documentation: https://firebase.google.com/docs/app-check

## Package

- Package ID: `AdamE.Firebase.iOS.AppCheck`
- Managed namespace: `Firebase.AppCheck`

Supported target frameworks include:

- `net10.0-ios`
- `net10.0-maccatalyst`
- `net10.0-macos`

When multi-targeting, condition package references so they restore only for Apple targets:

```xml
<ItemGroup Condition="$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'ios' Or $([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'maccatalyst' Or $([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'macos'">
  <PackageReference Include="AdamE.Firebase.iOS.AppCheck" Version="x.y.z" />
</ItemGroup>
```

## Installation

```sh
dotnet add package AdamE.Firebase.iOS.AppCheck
```

## Binding Notes

Use the official Firebase Apple docs for setup and usage. In .NET, call the equivalent APIs from the managed namespace listed above. Keep app-specific Firebase configuration, such as `GoogleService-Info.plist`, in the application project.

Most Firebase feature packages require `AdamE.Firebase.iOS.Core` and app startup should call `Firebase.Core.App.Configure()` before feature APIs are used. This is the .NET binding for native `FirebaseApp.configure()`.

If you use a debug or custom provider factory, call `Firebase.AppCheck.AppCheck.SetAppCheckProviderFactory(...)` before `Firebase.Core.App.Configure()`.

On macOS, `RecaptchaProvider` and `RecaptchaProviderFactory` are unavailable, as they are on Mac Catalyst. The debug, DeviceCheck and App Attest providers are available. The binding exposes the App Attest provider on every supported macOS version, but App Attest itself only works on macOS 27 and later; on earlier versions it cannot produce a token. Check the native `DCAppAttestService.isSupported` value before choosing that provider.

App Check stores each standard token in the data-protection keychain. A macOS app needs a keychain access group (the Keychain Sharing capability) and a signing identity that can carry it. Without one, standard token requests such as `TokenForcingRefresh`, and the automatic refresh, fail with a keychain error even when the provider returned a token. Limited-use tokens from `LimitedUseTokenWithCompletion` are not stored, so that call does not hit this failure.

## Version Alignment

Firebase Apple SDKs are packaged as native xcframeworks. Applications should pin package versions intentionally and keep all `AdamE.Firebase.iOS.*` packages on the same major/minor Firebase line.

Avoid mixing unrelated Firebase binding package sets or mismatched Firebase native SDK lines in one application. That can cause duplicate symbols, linker failures, runtime loading failures, or undefined native SDK behavior.

## Repository

- Repository: https://github.com/AdamEssenmacher/GoogleApisForiOSComponents
- Issues: https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/issues

## Firebase 13 native delivery

Firebase 13 candidates use Xamarin.Build.Download to acquire Google’s official binary archive during the first application build. Native binaries and bundles are not included in these NuGets. Restore does not acquire the native SDK. A populated XBD cache supports offline `--no-restore` builds. See [Firebase 13 XBD delivery](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/FIREBASE_13_XBD.md) for cache configuration, compatibility limits, and validation status. These changes do not apply to published Firebase 12 packages.
