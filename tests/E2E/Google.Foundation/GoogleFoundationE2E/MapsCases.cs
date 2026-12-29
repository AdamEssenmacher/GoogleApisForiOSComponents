#if ENABLE_TARGET_MAPS
using System.Runtime.InteropServices;
using CoreLocation;
using Foundation;
using ObjCRuntime;
using UIKit;
using GeometryUtils = Google.Maps.GeometryUtils;
using MapPoint = Google.Maps.MapPoint;
using MapServices = Google.Maps.MapServices;
using MapsMapView = Google.Maps.MapView;

namespace GoogleFoundationE2E;

/// <summary>
/// Delivery-focused checks for AdamE.Google.iOS.Maps.
///
/// These checks require neither an API key nor network access. They prove that the managed binding,
/// native symbols, Objective-C classes, and packaged resources reached the app without initializing
/// the Maps service or contacting its backend.
/// </summary>
public static class MapsCases
{
    const string BundleName = "GoogleMaps";
    const int ExpectedBundleFileCount = 289;

    public static async Task RunAsync(
        GoogleE2ERunResult result,
        StatusViewController status,
        Func<GoogleE2ERunResult, StatusViewController, string, Func<Task<string>>, Task> execute)
    {
        await execute(result, status, "maps-managed-binding-loads", VerifyManagedBindingLoadsAsync);
        await execute(result, status, "maps-sdk-version", () => VerifySdkVersionAsync(result.PackageVersion));
        await execute(result, status, "maps-pinvoke-linkage", VerifyPInvokeLinkageAsync);
        await execute(result, status, "maps-objc-class-lookup", VerifyObjCClassLookupAsync);
        await execute(result, status, "maps-geometry-helpers", VerifyGeometryHelpersAsync);
        await execute(result, status, "maps-writable-properties", VerifyWritablePropertiesAsync);
        await execute(result, status, "maps-resource-bundle-present", VerifyResourceBundlePresentAsync);
        await execute(result, status, "maps-resource-bundle-contents", VerifyResourceBundleContentsAsync);
    }

    static Task<string> VerifyManagedBindingLoadsAsync()
    {
        var type = typeof(MapsMapView);
        var name = type.Assembly.GetName();

        return Task.FromResult($"{type.FullName} loaded from {name.Name} {name.Version}.");
    }

    /// <summary>The SDK that the build downloaded has to be the one the package version names.</summary>
    static Task<string> VerifySdkVersionAsync(string? packageVersion)
    {
        var expected = string.Join('.', (packageVersion ?? string.Empty).Split('.').Take(3));
        var actual = MapServices.SdkVersion;
        if (actual.Split(' ')[0] != expected)
        {
            throw new InvalidOperationException($"The app links Maps SDK {actual}; expected {expected}.");
        }

        MapServices.AddInternalUsageAttributionId(string.Empty);
        return Task.FromResult($"The app links Maps SDK {actual}.");
    }

    [DllImport("__Internal", EntryPoint = "GMSGeometryDistance")]
    static extern double GMSGeometryDistance(
        CLLocationCoordinate2D fromCoordinate,
        CLLocationCoordinate2D toCoordinate);

    static Task<string> VerifyPInvokeLinkageAsync()
    {
        var fromCoordinate = new CLLocationCoordinate2D(37.7749, -122.4194);
        var toCoordinate = new CLLocationCoordinate2D(37.7849, -122.4094);

        try
        {
            var distance = GMSGeometryDistance(fromCoordinate, toCoordinate);
            if (!double.IsFinite(distance) || distance <= 0)
            {
                throw new InvalidOperationException(
                    $"GMSGeometryDistance resolved but returned invalid distance {distance}.");
            }

            return Task.FromResult($"GMSGeometryDistance resolved and returned {distance:F2} meters.");
        }
        catch (EntryPointNotFoundException ex)
        {
            throw new InvalidOperationException(
                "GMSGeometryDistance did not resolve, so the GoogleMaps native library was not " +
                "linked into the app. This is a package delivery failure.", ex);
        }
        catch (DllNotFoundException ex)
        {
            throw new InvalidOperationException(
                "The __Internal native library was not found, so the GoogleMaps native framework " +
                "was not linked into the app. This is a package delivery failure.", ex);
        }
    }

    /// <summary>
    /// Calls the binding's own C-function helpers, which need no API key. Interpolation has to give
    /// back a map point that composes with the other map-point helpers, and the style hash has to
    /// accept a real NSString.
    /// </summary>
    static Task<string> VerifyGeometryHelpersAsync()
    {
        var a = GeometryUtils.Project(new CLLocationCoordinate2D(37.7749, -122.4194));
        var b = GeometryUtils.Project(new CLLocationCoordinate2D(37.7849, -122.4094));
        var whole = GeometryUtils.MapPointDistance(a, b);
        var middle = GeometryUtils.InterpolateMapPoint(a, b, 0.5);

        void Near(double actual, double expected, string what)
        {
            if (!(Math.Abs(actual - expected) <= 1e-9))
            {
                throw new InvalidOperationException($"{what}: expected {expected:R}, got {actual:R}.");
            }
        }

        if (!(whole > 0))
        {
            throw new InvalidOperationException($"MapPointDistance returned {whole:R} for two different points.");
        }

        Near(GeometryUtils.MapPointDistance(GeometryUtils.InterpolateMapPoint(a, b, 0), a), 0, "Interpolating at 0 should give the first point");
        Near(GeometryUtils.MapPointDistance(GeometryUtils.InterpolateMapPoint(a, b, 1), b), 0, "Interpolating at 1 should give the second point");
        Near(GeometryUtils.MapPointDistance(a, middle), whole / 2, "The midpoint should be half way from the first point");
        Near(GeometryUtils.MapPointDistance(middle, b), whole / 2, "The midpoint should be half way from the second point");

        var coordinate = GeometryUtils.Unproject(middle);
        if (!(coordinate.Latitude > 37.7749 && coordinate.Latitude < 37.7849 &&
              coordinate.Longitude > -122.4194 && coordinate.Longitude < -122.4094))
        {
            throw new InvalidOperationException(
                $"The midpoint unprojects to {coordinate.Latitude:R}, {coordinate.Longitude:R}, outside the two inputs.");
        }

#pragma warning disable CS0618 // The older overload stays for existing callers and must agree.
        var legacy = GeometryUtils.MapPointInterpolate(a, b, 0.5);
#pragma warning restore CS0618
        Near(legacy.Latitude, middle.X, "The older overload's Latitude should hold X");
        Near(legacy.Longitude, middle.Y, "The older overload's Longitude should hold Y");

        var exact = new MapPoint(middle.X, middle.Y);
        if (exact.X != middle.X || exact.Y != middle.Y)
        {
            throw new InvalidOperationException("MapPoint did not keep the double values it was built from.");
        }

        // Path helpers, each given a path nothing else holds on to.
        static Google.Maps.Path Triangle()
        {
            var path = new Google.Maps.MutablePath();
            path.AddLatLon(0, 0);
            path.AddLatLon(0, 1);
            path.AddLatLon(1, 0);
            return path;
        }

        var inside = new CLLocationCoordinate2D(0.25, 0.25);
        var onEdge = new CLLocationCoordinate2D(0, 0.5);
        var length = GeometryUtils.Length(Triangle());
        var area = GeometryUtils.Area(Triangle());
        if (!(length > 0) || !(area > 0) || !(Math.Abs(Math.Abs(GeometryUtils.SignedArea(Triangle())) - area) <= area * 1e-9))
        {
            throw new InvalidOperationException($"Path measurements look wrong: length {length:R}, area {area:R}.");
        }

        if (!GeometryUtils.ContainsLocation(inside, Triangle(), true) ||
            !GeometryUtils.IsLocationOnPath(onEdge, Triangle(), true) ||
            !GeometryUtils.IsLocationOnPath(onEdge, Triangle(), true, 10))
        {
            throw new InvalidOperationException("A point inside or on the triangle was not found there.");
        }

        using var red = Google.Maps.StrokeStyle.GetSolidColor(UIColor.Red);
        using var blue = Google.Maps.StrokeStyle.GetSolidColor(UIColor.Blue);
        Google.Maps.StrokeStyle[] styles = [red, blue];
        NSNumber[] lengths = [NSNumber.FromDouble(length / 6), NSNumber.FromDouble(length / 6)];
        var spans = GeometryUtils.StyleSpans(Triangle(), styles, lengths, Google.Maps.LengthKind.Geodesic);
        var offsetSpans = GeometryUtils.StyleSpans(Triangle(), styles, lengths, Google.Maps.LengthKind.Geodesic, length / 12);
        if (spans.Length == 0 || offsetSpans.Length == 0)
        {
            throw new InvalidOperationException("StyleSpans returned no spans for a path with a repeating style.");
        }

        using var text = new NSString("road.arterial");
        using var same = new NSString("road.arterial");
        var hash = GeometryUtils.StyleHashForString(text);
        if (hash != GeometryUtils.StyleHashForString(same))
        {
            throw new InvalidOperationException("StyleHashForString gave two hashes for equal strings.");
        }

        try
        {
            GeometryUtils.StyleHashForString(null!);
            throw new InvalidOperationException("StyleHashForString accepted null.");
        }
        catch (ArgumentNullException)
        {
        }

        return Task.FromResult(
            $"Interpolated ({middle.X:F6}, {middle.Y:F6}) between two projected points; style hash {hash}.");
    }

    [DllImport("/usr/lib/libobjc.dylib")]
    static extern IntPtr class_getInstanceMethod(IntPtr cls, IntPtr selector);

    /// <summary>
    /// Properties the native SDK declares readwrite. The stroke style is set and read back on a real
    /// object. A map view and its indoor display need an API key, so their accessors are checked on the
    /// class and on the managed property instead.
    /// </summary>
    static Task<string> VerifyWritablePropertiesAsync()
    {
        using var image = new UIGraphicsImageRenderer(new CoreGraphics.CGSize(2, 2)).CreateImage(_ => { });
        using var stamp = new Google.Maps.SpriteStyle(image);
        using var stroke = Google.Maps.StrokeStyle.GetSolidColor(UIColor.Red);

        stroke.StampStyle = stamp;
        if (stroke.StampStyle?.Handle != stamp.Handle)
        {
            throw new InvalidOperationException("StrokeStyle.StampStyle did not keep the style it was given.");
        }

        stroke.StampStyle = null;
        if (stroke.StampStyle is not null)
        {
            throw new InvalidOperationException("StrokeStyle.StampStyle did not clear.");
        }

        using var feature = Google.Maps.MutableFeatureStyle.Style();
        feature.FillColor = UIColor.Red;
        feature.StrokeColor = UIColor.Blue;
        feature.StrokeWidth = 3;
        feature.PointRadius = 7;
        if (feature.FillColor is null || !feature.FillColor.Equals(UIColor.Red) ||
            feature.StrokeColor is null || !feature.StrokeColor.Equals(UIColor.Blue) ||
            feature.StrokeWidth != 3 || feature.PointRadius != 7)
        {
            throw new InvalidOperationException("MutableFeatureStyle did not keep the values it was given.");
        }

        // Read through the base type too: the same native object has to answer.
        Google.Maps.FeatureStyle asBase = feature;
        if (asBase.PointRadius != 7)
        {
            throw new InvalidOperationException("FeatureStyle.PointRadius does not see the value set through MutableFeatureStyle.");
        }

        // Calling into GMSServices would start the SDK, so the corrected method is checked by its shape.
        var reporting = typeof(Google.Maps.MapServices).GetMethod("SetAbnormalTerminationReportingEnabled");
        if (reporting is null || reporting.ReturnType != typeof(void))
        {
            throw new InvalidOperationException("MapServices.SetAbnormalTerminationReportingEnabled is missing or does not return void.");
        }

        if (class_getInstanceMethod(Class.GetHandle("GMSIndoorDisplay"), Selector.GetHandle("setActiveLevel:")) == IntPtr.Zero)
        {
            throw new InvalidOperationException("GMSIndoorDisplay has no setActiveLevel: method.");
        }

        if (typeof(Google.Maps.IndoorDisplay).GetProperty("ActiveLevel")?.CanWrite != true)
        {
            throw new InvalidOperationException("IndoorDisplay.ActiveLevel has no setter in the binding.");
        }

        foreach (var selector in new[] { "isTransitEnabled", "setTransitEnabled:" })
        {
            if (class_getInstanceMethod(Class.GetHandle("GMSMapView"), Selector.GetHandle(selector)) == IntPtr.Zero)
            {
                throw new InvalidOperationException($"GMSMapView has no {selector} method.");
            }
        }

        if (typeof(MapsMapView).GetProperty("TransitEnabled") is not { CanRead: true, CanWrite: true })
        {
            throw new InvalidOperationException("MapView.TransitEnabled is not readable and writable in the binding.");
        }

        return Task.FromResult(
            "StrokeStyle.StampStyle set, read back and cleared; MutableFeatureStyle keeps its four values; " +
            "IndoorDisplay.ActiveLevel and MapView.TransitEnabled are writable.");
    }

    static Task<string> VerifyObjCClassLookupAsync()
    {
        string[] expectedClasses = ["GMSMapView", "GMSCameraPosition", "GMSMarker"];

        var missing = expectedClasses
            .Where(name => (IntPtr)Class.GetHandle(name) == IntPtr.Zero)
            .ToArray();

        if (missing.Length > 0)
        {
            throw new InvalidOperationException(
                "Objective-C classes missing from the loaded image: " + string.Join(", ", missing) +
                ". ForceLoad or the -ObjC linker flag did not survive packaging.");
        }

        return Task.FromResult(
            $"Resolved {expectedClasses.Length} Objective-C classes: {string.Join(", ", expectedClasses)}.");
    }

    static Task<string> VerifyResourceBundlePresentAsync()
    {
        var appBundlePath = NSBundle.MainBundle.BundlePath;
        var expectedBundlePath = Path.Combine(appBundlePath, BundleName + ".bundle");
        var matches = Directory
            .GetDirectories(appBundlePath, BundleName + ".bundle", SearchOption.AllDirectories)
            .Select(Path.GetFullPath)
            .ToArray();

        if (matches.Length != 1)
        {
            throw new InvalidOperationException(
                $"Expected exactly one {BundleName}.bundle in the app, found {matches.Length}: " +
                string.Join(", ", matches));
        }

        if (!string.Equals(matches[0], Path.GetFullPath(expectedBundlePath), StringComparison.Ordinal))
        {
            throw new InvalidOperationException(
                $"{BundleName}.bundle was delivered at {matches[0]}, expected the app root at " +
                $"{expectedBundlePath}.");
        }

        return Task.FromResult($"Exactly one root {BundleName}.bundle resolved at {matches[0]}.");
    }

    static Task<string> VerifyResourceBundleContentsAsync()
    {
        var bundlePath = Path.Combine(NSBundle.MainBundle.BundlePath, BundleName + ".bundle");
        if (!Directory.Exists(bundlePath))
        {
            throw new InvalidOperationException($"{BundleName}.bundle was not found at the app root.");
        }

        string[] expectedFiles =
        [
            "Info.plist",
            "PrivacyInfo.xcprivacy",
            "Assets.car",
            Path.Combine("GMSCacheStorage.momd", "Storage.mom"),
            Path.Combine("GMSCoreResources.bundle", "en.lproj", "GMSCore.strings"),
        ];

        var missingOrEmpty = expectedFiles
            .Where(relative =>
            {
                var path = Path.Combine(bundlePath, relative);
                return !File.Exists(path) || new FileInfo(path).Length == 0;
            })
            .ToArray();

        if (missingOrEmpty.Length > 0)
        {
            throw new InvalidOperationException(
                $"{BundleName}.bundle is missing expected non-empty files: " +
                string.Join(", ", missingOrEmpty));
        }

        var fileCount = Directory.GetFiles(bundlePath, "*", SearchOption.AllDirectories).Length;
        if (fileCount != ExpectedBundleFileCount)
        {
            throw new InvalidOperationException(
                $"{BundleName}.bundle contains {fileCount} files; expected the " +
                $"{ExpectedBundleFileCount}-file Maps 10.10.0 delivery baseline.");
        }

        return Task.FromResult(
            $"{BundleName}.bundle contains {fileCount} files including all " +
            $"{expectedFiles.Length} spot-checked entries.");
    }
}
#endif
