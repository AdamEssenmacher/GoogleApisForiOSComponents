# Firebase support package

This package is a native dependency of the `AdamE.Firebase.iOS.*` .NET bindings for the Firebase Apple SDK. It is normally restored through the packages that depend on it, so an application rarely references it directly.

## Scope

The package carries one of the shared native libraries the Firebase Apple SDK links against, with the managed assembly that links it. Use the Firebase package for the product you need, and the official native SDK documentation for setup and behavior.

## Target frameworks

iOS and Mac Catalyst for .NET 10 and .NET 11, for example `net10.0-ios` and `net11.0-maccatalyst`. Some of these packages also support native macOS, for example `net11.0-macos`; check the package's listed frameworks.

Keep every Firebase and support package in an application on the same release line. Mixing lines can cause duplicate symbols, linker failures or runtime loading failures.

## Native delivery

From Firebase 13 the packages carry Google's official prebuilt frameworks inside the NuGets. Restore is the only step that needs the network; application builds download nothing. See [Firebase 13 native delivery](https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/blob/main/docs/FIREBASE_13_NATIVE_DELIVERY.md) for package contents and compatibility limits.

## Repository

- Repository: https://github.com/AdamEssenmacher/GoogleApisForiOSComponents
- Issues: https://github.com/AdamEssenmacher/GoogleApisForiOSComponents/issues
