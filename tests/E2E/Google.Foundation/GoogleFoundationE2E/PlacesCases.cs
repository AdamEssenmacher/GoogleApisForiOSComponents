#if ENABLE_TARGET_PLACES
using System.Diagnostics.CodeAnalysis;
using System.Reflection;
using System.Runtime.InteropServices;
using CoreLocation;
using Foundation;
using Google.Places;
using ObjCRuntime;

namespace GoogleFoundationE2E;

/// <summary>
/// Delivery-focused checks for AdamE.Google.iOS.Places.
///
/// These validate that the native SDK reached the app bundle and linked, not that the Places
/// backend works. Every check is keyless on purpose: CI must not need an API key. Native or
/// configuration errors are acceptable; binding-layer failures are not.
/// </summary>
public static class PlacesCases
{
    const string BundleName = "GooglePlaces";
    const int ExpectedBundleFileCount = 62;

    public static async Task RunAsync(
        GoogleE2ERunResult result,
        StatusViewController status,
        Func<GoogleE2ERunResult, StatusViewController, string, Func<Task<string>>, Task> execute)
    {
        await execute(result, status, "places-managed-binding-loads", VerifyManagedBindingLoadsAsync);
        await execute(result, status, "places-sdk-version", () => VerifySdkVersionAsync(result.PackageVersion));
        await execute(result, status, "places-pinvoke-linkage", VerifyPInvokeLinkageAsync);
        await execute(result, status, "places-rectangular-location-option", VerifyRectangularLocationOptionAsync);
        await execute(result, status, "places-autocomplete-filter", VerifyAutocompleteFilterAsync);
        await execute(result, status, "places-types", VerifyPlaceTypesAsync);
        await execute(result, status, "places-opening-hours", VerifyOpeningHoursAsync);
        await execute(result, status, "places-objc-class-lookup", VerifyObjCClassLookupAsync);
        await execute(result, status, "places-native-members", VerifyNativeMembersAsync);
        await execute(result, status, "places-resource-bundle-present", VerifyResourceBundlePresentAsync);
        await execute(result, status, "places-resource-bundle-contents", VerifyResourceBundleContentsAsync);
    }

    /// <summary>
    /// Loads a type from the managed binding assembly. Beyond checking the assembly shipped, this
    /// keeps a hard reference to it: an app that never touches the binding lets the trimmer drop the
    /// assembly, and with it the native payload, which would make every check below fail for a
    /// reason that has nothing to do with packaging.
    /// </summary>
    static Task<string> VerifyManagedBindingLoadsAsync()
    {
        var type = typeof(AutocompleteFilter);
        var name = type.Assembly.GetName();

        return Task.FromResult($"{type.FullName} loaded from {name.Name} {name.Version}.");
    }

    /// <summary>The SDK that the build downloaded has to be the one the package version names.</summary>
    static Task<string> VerifySdkVersionAsync(string? packageVersion)
    {
        var expected = string.Join('.', (packageVersion ?? string.Empty).Split('.').Take(3));
        var actual = PlacesClient.SdkVersion;
        if (actual.Split(' ')[0] != expected)
        {
            throw new InvalidOperationException($"The app links Places SDK {actual}; expected {expected}.");
        }

        return Task.FromResult($"The app links Places SDK {actual}.");
    }

    /// <summary>
    /// Resolves a plain C symbol out of the GooglePlaces static framework. The symbol only exists in
    /// the app binary if the xcframework actually linked, so EntryPointNotFoundException is the
    /// precise signature of a delivery failure.
    ///
    /// This declares its own P/Invoke so that a failure here can only mean the symbol is missing.
    /// The binding's own helper is exercised separately, in VerifyRectangularLocationOptionAsync.
    /// </summary>
    [DllImport("__Internal", EntryPoint = "GMSPlaceRectangularLocationOption")]
    static extern IntPtr GMSPlaceRectangularLocationOption(
        CLLocationCoordinate2D northEastBounds,
        CLLocationCoordinate2D southWestBounds);

    static Task<string> VerifyPInvokeLinkageAsync()
    {
        var northEast = new CLLocationCoordinate2D(37.785, -122.395);
        var southWest = new CLLocationCoordinate2D(37.775, -122.415);

        try
        {
            var handle = GMSPlaceRectangularLocationOption(northEast, southWest);
            return Task.FromResult(
                $"GMSPlaceRectangularLocationOption resolved and returned handle 0x{handle:x}.");
        }
        catch (EntryPointNotFoundException ex)
        {
            throw new InvalidOperationException(
                "GMSPlaceRectangularLocationOption did not resolve, so the GooglePlaces native library " +
                "was not linked into the app. This is a package delivery failure.", ex);
        }
        catch (DllNotFoundException ex)
        {
            throw new InvalidOperationException(
                "The __Internal native library was not found, so the GooglePlaces static framework " +
                "was not linked into the app. This is a package delivery failure.", ex);
        }
    }

    /// <summary>
    /// Calls the binding's public helper. What comes back has to be a usable wrapper for the native
    /// object: one the SDK accepts as a location bias and hands back unchanged.
    /// </summary>
    static Task<string> VerifyRectangularLocationOptionAsync()
    {
        var option = AutocompleteFilter.PlaceRectangularLocationOption(
            new CLLocationCoordinate2D(37.785, -122.395),
            new CLLocationCoordinate2D(37.775, -122.415));
        if (option is null || option.Handle == IntPtr.Zero)
        {
            throw new InvalidOperationException("PlaceRectangularLocationOption returned no object.");
        }

        foreach (var protocol in new[] { "GMSPlaceLocationBias", "GMSPlaceLocationRestriction" })
        {
            if (!option.ConformsToProtocol(Protocol.GetHandle(protocol)))
            {
                throw new InvalidOperationException($"The returned {option.Class.Name} does not conform to {protocol}.");
            }
        }

        using var filter = new AutocompleteFilter { LocationBias = option };
        if (filter.LocationBias?.Handle != option.Handle)
        {
            throw new InvalidOperationException("AutocompleteFilter.LocationBias did not hand back the object it was given.");
        }

        // The binding's protocol types have to reach the same object.
        var bias = Runtime.GetINativeObject<IPlaceLocationBias>(option.Handle, false)?.LocationBiasUrlQueryItem;
        var restriction = Runtime.GetINativeObject<IPlaceLocationRestriction>(option.Handle, false)?.LocationRestrictionUrlQueryItem;
        if (string.IsNullOrEmpty(bias?.Value) || string.IsNullOrEmpty(restriction?.Value))
        {
            throw new InvalidOperationException("The location option returned no bias or restriction query item.");
        }

        return Task.FromResult(
            $"PlaceRectangularLocationOption returned a {option.Class.Name} the filter accepts as its location bias; " +
            $"its query items are {bias.Name} and {restriction.Name}.");
    }

    /// <summary>Sets the filter's lists, reads them back, and clears them.</summary>
    static Task<string> VerifyAutocompleteFilterAsync()
    {
        string[] types = [PlaceType.CollectionCity.GetConstant()!];
        string[] countries = ["us", "ca"];
        using var filter = new AutocompleteFilter { Types = types, Countries = countries };
        if (filter.Types?.SequenceEqual(types) != true || filter.Countries?.SequenceEqual(countries) != true)
        {
            throw new InvalidOperationException("AutocompleteFilter did not hand back the types and countries it was given.");
        }

        filter.Types = null;
        filter.Countries = null;
        if (filter.Types is not null || filter.Countries is not null)
        {
            throw new InvalidOperationException("AutocompleteFilter kept types or countries that were cleared.");
        }

        return Task.FromResult($"AutocompleteFilter set, read back and cleared {types[0]} and {string.Join(", ", countries)}.");
    }

    /// <summary>
    /// Google returns types that the binding's enum does not list. Those have to come back as Unknown
    /// instead of throwing. Only the backend fills these read-only objects, so this sets their storage.
    /// </summary>
    static Task<string> VerifyPlaceTypesAsync()
    {
        string[] names = ["bar", "italian_restaurant"];
        using var component = new AddressComponent();
        using var values = NSArray.FromStrings(names);
        using var unlisted = new NSString(names[1]);
        component.SetValueForKey(values!, new NSString("types"));
        component.SetValueForKey(unlisted, new NSString("type"));

        if (!component.TypeNames.SequenceEqual(names) || !component.Types.SequenceEqual([PlaceType.Bar, PlaceType.Unknown]))
        {
            throw new InvalidOperationException(
                $"Types {string.Join(", ", names)} came back as {string.Join(", ", component.TypeNames)} and {string.Join(", ", component.Types)}.");
        }

#pragma warning disable CS0618 // The SDK still has the deprecated single type.
        var single = component.Type;
#pragma warning restore CS0618
        if (single != PlaceType.Unknown)
        {
            throw new InvalidOperationException($"The single type {names[1]} came back as {single}.");
        }

        return Task.FromResult($"{string.Join(", ", names)} came back as {string.Join(", ", component.Types)}.");
    }

    /// <summary>Reads special days and event details through the binding, set the same way.</summary>
    static Task<string> VerifyOpeningHoursAsync()
    {
        using var date = NSDate.FromTimeIntervalSince1970(1_700_000_000);
        using var yes = NSNumber.FromBoolean(true);
        using var day = new PlaceSpecialDay();
        day.SetValueForKey(date, new NSString("date"));
        day.SetValueForKey(yes, new NSString("isExceptional"));
        using var hours = new OpeningHours();
        using var days = NSArray.FromNSObjects(day);
        hours.SetValueForKey(days!, new NSString("specialDays"));
        using var closing = new Event();
        closing.SetValueForKey(date, new NSString("date"));
        closing.SetValueForKey(yes, new NSString("truncated"));

        if (hours.SpecialDays is not [{ IsExceptional: true } special] || !special.Date.IsEqual(date))
        {
            throw new InvalidOperationException("OpeningHours.SpecialDays did not return the special day it holds.");
        }

        if (closing.Date?.IsEqual(date) != true || !closing.Truncated)
        {
            throw new InvalidOperationException("Event did not return the date and truncation it holds.");
        }

        return Task.FromResult($"Special day {special.Date} is exceptional, and an event returned its date and truncation.");
    }

    /// <summary>
    /// Proves the Objective-C classes are present in the loaded image, which is what ForceLoad and
    /// the -ObjC linker flag exist to guarantee. Pure runtime lookup: no SDK initialization, no key.
    /// </summary>
    static Task<string> VerifyObjCClassLookupAsync()
    {
        string[] expectedClasses = ["GMSPlacesClient", "GMSPlace", "GMSAutocompleteFilter"];

        var missing = expectedClasses
            .Where(name => (IntPtr)Class.GetHandle(name) == IntPtr.Zero)
            .ToArray();

        if (missing.Length > 0)
        {
            throw new InvalidOperationException(
                "Objective-C classes missing from the loaded image: " + string.Join(", ", missing) +
                ". ForceLoad or the -ObjC linker flag did not survive packaging.");
        }

        return Task.FromResult($"Resolved {expectedClasses.Length} Objective-C classes: {string.Join(", ", expectedClasses)}.");
    }

    [DllImport("/usr/lib/libobjc.dylib")]
    static extern IntPtr class_getInstanceMethod(IntPtr cls, IntPtr selector);

    [DllImport("/usr/lib/libobjc.dylib")]
    static extern IntPtr class_getClassMethod(IntPtr cls, IntPtr selector);

    [StructLayout(LayoutKind.Sequential)]
    struct MethodDescription
    {
        public IntPtr Name;
        public IntPtr Types;
    }

    [DllImport("/usr/lib/libobjc.dylib")]
    static extern MethodDescription protocol_getMethodDescription(
        IntPtr protocol, IntPtr selector, [MarshalAs(UnmanagedType.I1)] bool required, [MarshalAs(UnmanagedType.I1)] bool instance);

    /// <summary>
    /// Every native class and method the binding names has to exist in the linked SDK. Most of them
    /// need a place from the backend to call, so this looks them up instead. The app is not trimmed,
    /// so reflection sees the whole binding. A class may leave out a protocol's optional methods.
    /// </summary>
    [UnconditionalSuppressMessage("Trimming", "IL2026", Justification = "The app is not trimmed.")]
    [UnconditionalSuppressMessage("Trimming", "IL2065", Justification = "The app is not trimmed.")]
#pragma warning disable IL2075 // The app is not trimmed. The compiler and the linker report this under different codes.
    static Task<string> VerifyNativeMembersAsync()
    {
        const BindingFlags Declared = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly;
        var missing = new List<string>();
        int classes = 0, members = 0;

        foreach (var type in typeof(PlacesClient).Assembly.GetTypes())
        {
            // Only classes the SDK implements: not the delegates an app implements, or the binding's own helpers.
            var name = type.GetCustomAttribute<RegisterAttribute>(false)?.Name;
            if (name?.StartsWith("GMS", StringComparison.Ordinal) != true || type.IsDefined(typeof(ModelAttribute), false))
            {
                continue;
            }

            classes++;
            IntPtr cls = Class.GetHandle(name);
            if (cls == IntPtr.Zero)
            {
                missing.Add(name);
                continue;
            }

            var protocols = type.GetInterfaces()
                .Select(adopted => adopted.GetCustomAttribute<ProtocolAttribute>(false)?.Name)
                .Where(protocol => !string.IsNullOrEmpty(protocol))
                .Select(protocol => (IntPtr)Protocol.GetHandle(protocol!))
                .Where(protocol => protocol != IntPtr.Zero)
                .ToArray();

            foreach (var method in type.GetMembers(Declared).OfType<MethodBase>())
            {
                if (method.GetCustomAttribute<ExportAttribute>(false)?.Selector is not { } selector)
                {
                    continue;
                }

                members++;
                var isClassMethod = method.IsStatic;
                var found = isClassMethod
                    ? class_getClassMethod(cls, Selector.GetHandle(selector))
                    : class_getInstanceMethod(cls, Selector.GetHandle(selector));
                var optional = !isClassMethod && protocols.Any(protocol =>
                    protocol_getMethodDescription(protocol, Selector.GetHandle(selector), false, true).Name != IntPtr.Zero);
                if (found == IntPtr.Zero && !optional)
                {
                    missing.Add($"{(isClassMethod ? '+' : '-')}[{name} {selector}]");
                }
            }
        }

        if (missing.Count > 0)
        {
            throw new InvalidOperationException("The SDK does not have: " + string.Join(", ", missing));
        }

        if (classes == 0 || members == 0)
        {
            throw new InvalidOperationException("Found no native classes or methods in the binding to check.");
        }

        return Task.FromResult($"The SDK has all {classes} classes and {members} methods the binding names.");
    }
#pragma warning restore IL2075

    /// <summary>
    /// GooglePlaces.xcframework is static, so its internal Resources are not copied automatically.
    /// The package has to place GooglePlaces.bundle at the app root itself. This is the check with
    /// no build-time failure mode: get it wrong and the SDK silently loses its assets and strings.
    /// </summary>
    static Task<string> VerifyResourceBundlePresentAsync()
    {
        var bundlePath = NSBundle.MainBundle.PathForResource(BundleName, "bundle");

        if (string.IsNullOrWhiteSpace(bundlePath) || !Directory.Exists(bundlePath))
        {
            throw new InvalidOperationException(
                $"{BundleName}.bundle was not found in the app bundle. The package did not deliver its " +
                "BundleResource items.");
        }

        return Task.FromResult($"{BundleName}.bundle resolved at {bundlePath}.");
    }

    static Task<string> VerifyResourceBundleContentsAsync()
    {
        var bundlePath = NSBundle.MainBundle.PathForResource(BundleName, "bundle");

        if (string.IsNullOrWhiteSpace(bundlePath))
        {
            throw new InvalidOperationException($"{BundleName}.bundle was not found in the app bundle.");
        }

        // A spot check across the three content shapes in the bundle: a loose data file, a
        // localized strings file, and an image asset.
        string[] expectedFiles =
        [
            "oss_licenses_places.txt.gz",
            Path.Combine("en.lproj", "GooglePlaces.strings"),
            "sad_cloud@2x.png",
        ];

        var missing = expectedFiles
            .Where(relative => !File.Exists(Path.Combine(bundlePath, relative)))
            .ToArray();

        if (missing.Length > 0)
        {
            throw new InvalidOperationException(
                $"{BundleName}.bundle is present but missing expected files: " + string.Join(", ", missing));
        }

        var fileCount = Directory.GetFiles(bundlePath, "*", SearchOption.AllDirectories).Length;

        if (fileCount != ExpectedBundleFileCount)
        {
            throw new InvalidOperationException(
                $"{BundleName}.bundle contains {fileCount} files; expected the " +
                $"{ExpectedBundleFileCount}-file Places 8.3.0 delivery baseline.");
        }

        return Task.FromResult($"{BundleName}.bundle contains {fileCount} files including all {expectedFiles.Length} spot-checked entries.");
    }
}
#endif
