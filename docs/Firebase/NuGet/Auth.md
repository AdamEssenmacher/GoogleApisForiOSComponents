# AdamE.Firebase.iOS.Auth

.NET bindings for Firebase Auth on Apple platforms.

## Scope

Authentication, provider credential, user, action-code, tenant, reCAPTCHA, and token APIs exposed by the Firebase Apple SDK.

These packages are thin bindings over the native Firebase Apple SDK. The native documentation is the source of truth for product behavior, Firebase console setup, quotas, policy requirements, and feature workflows.

## Native Documentation

- Firebase Apple setup: https://firebase.google.com/docs/ios/setup
- Firebase Auth documentation: https://firebase.google.com/docs/auth/ios/start

## Package

- Package ID: `AdamE.Firebase.iOS.Auth`
- Managed namespace: `Firebase.Auth`

Supported target frameworks include:

- `net10.0-ios`
- `net10.0-maccatalyst`
- `net10.0-macos`

When multi-targeting, condition package references so they restore only for Apple targets:

```xml
<ItemGroup Condition="$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'ios' Or $([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'maccatalyst' Or $([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'macos'">
  <PackageReference Include="AdamE.Firebase.iOS.Auth" Version="x.y.z" />
</ItemGroup>
```

## Installation

```sh
dotnet add package AdamE.Firebase.iOS.Auth
```

## Binding Notes

Use the official Firebase Apple docs for setup and usage. In .NET, call the equivalent APIs from the managed namespace listed above. Keep app-specific Firebase configuration, such as `GoogleService-Info.plist`, in the application project.

Most Firebase feature packages require `AdamE.Firebase.iOS.Core` and app startup should call `Firebase.Core.App.Configure()` before feature APIs are used. This is the .NET binding for native `FirebaseApp.configure()`.

App delegate callback helpers are exposed on `Firebase.Auth.Auth.DefaultInstance`, including `CanHandleUrl(url)`, `CanHandleNotification(userInfo)`, and `SetApnsToken(...)`. For phone-auth test flows, set `Auth.DefaultInstance.Settings.AppVerificationDisabledForTesting` before verification calls.

On macOS the native SDK leaves out the parts of Auth that depend on UIKit or on push notifications, and the binding marks them unavailable there:

- `AuthUIDelegate` and every member that takes one: provider sign-in, link and reauthenticate with a `FederatedAuthProvider`, and `FederatedAuthProvider.Completion`.
- `PhoneAuthProvider`, phone number verification and `User.UpdatePhoneNumberCredential`.
- `Auth.ApnsToken`, `SetApnsToken`, `CanHandleNotification` and `CanHandleUrl`.
- `Auth.InitializeRecaptchaConfig`, which is also unavailable on Mac Catalyst.

Email and password, anonymous, custom token and credential-based sign-in are available. Auth saves the signed-in user in the data-protection keychain as part of signing in. A macOS app needs a keychain access group (the Keychain Sharing capability) and a signing identity that can carry it. Without one, sign-in fails with a keychain error.

## Version Alignment

Firebase Apple SDKs are packaged as native xcframeworks. Applications should pin package versions intentionally and keep all `AdamE.Firebase.iOS.*` packages on the same major/minor Firebase line.

Avoid mixing unrelated Firebase binding package sets or mismatched Firebase native SDK lines in one application. That can cause duplicate symbols, linker failures, runtime loading failures, or undefined native SDK behavior.

## Repository

- Repository: https://github.com/AdamEssenmacher/GoogleApisForiOSComponents
- Issues: https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/issues

## Firebase 13 native delivery

Firebase 13 candidates use Xamarin.Build.Download to acquire Google’s official binary archive during the first application build. Native binaries and bundles are not included in these NuGets. Restore does not acquire the native SDK. A populated XBD cache supports offline `--no-restore` builds. See [Firebase 13 XBD delivery](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/FIREBASE_13_XBD.md) for cache configuration, compatibility limits, and validation status. These changes do not apply to published Firebase 12 packages.
