using System.Text;

namespace FirebaseBindingAudit;

/// <summary>
/// Checks that every selector a binding exposes on a platform exists in that platform's slice of the
/// native framework. The main comparison reads one iOS slice only, so a selector the SDK leaves out of
/// the Mac Catalyst or macOS build would otherwise go unnoticed until a call fails at run time.
/// </summary>
internal static class XcframeworkSliceAudit
{
    public const string Category = "selector-missing-from-slice";

    public static IReadOnlyList<AuditFinding> Check(
        AuditTargetDefinition target,
        AuditConfiguration configuration,
        string repoRoot,
        string xcframeworksDirectory)
    {
        var xcframeworkPath = Path.Combine(xcframeworksDirectory, target.Xcframework + ".xcframework");
        var infoPlistPath = Path.Combine(xcframeworkPath, "Info.plist");
        if (!File.Exists(infoPlistPath))
        {
            // The main comparison already reports a framework that is not there.
            return [];
        }

        var projectDirectory = target.BaselineDirectoryPath(repoRoot);
        var comparableFiles = target.BaselineFiles.Select(file => Path.Combine(projectDirectory, file)).ToList();
        var helperFiles = target.HelperFiles.Select(file => Path.Combine(projectDirectory, file)).ToList();
        var selectorsByPlatform = new Dictionary<BindingSourcePlatform, IReadOnlyList<BoundSelector>>();
        var findings = new List<AuditFinding>();

        foreach (var library in AuditRunner.ParseAvailableLibraries(infoPlistPath))
        {
            var platform = PlatformFor(library);
            var identifier = library.GetValueOrDefault("LibraryIdentifier");
            var libraryPath = library.GetValueOrDefault("LibraryPath");
            if (platform is null || string.IsNullOrWhiteSpace(identifier) || string.IsNullOrWhiteSpace(libraryPath) ||
                !platform.IsTargetedBy(projectDirectory))
            {
                continue;
            }

            if (!selectorsByPlatform.TryGetValue(platform, out var selectors))
            {
                selectors = ReadBoundSelectors(configuration, platform, comparableFiles, helperFiles);
                selectorsByPlatform[platform] = selectors;
            }

            // Some frameworks are a thin layer over a companion that holds the implementation.
            var binaries = new[] { target.Xcframework }
                .Concat(target.SharpieFrameworkDependencies)
                .Select(name => FindBinary(Path.Combine(xcframeworksDirectory, name + ".xcframework"), identifier))
                .ToList();
            if (binaries[0] is null)
            {
                findings.Add(new AuditFinding(
                    Category,
                    "failure",
                    $"No framework binary was found for the {identifier} slice of {target.Xcframework}.xcframework, so its selectors could not be checked.",
                    target.Xcframework,
                    null,
                    null,
                    null,
                    null));
                continue;
            }

            var missing = new HashSet<string>(selectors.Select(static selector => selector.Selector), StringComparer.Ordinal);
            foreach (var binary in binaries.OfType<string>())
            {
                missing.ExceptWith(FindStrings(binary, missing));
            }

            findings.AddRange(selectors
                .Where(selector => missing.Contains(selector.Selector))
                .Select(selector => new AuditFinding(
                    Category,
                    "failure",
                    $"'{selector.Selector}' is bound for {platform.Id} but the {identifier} slice of {target.Xcframework}.xcframework does not contain it. " +
                    $"Mark the member unavailable on {platform.Id} or correct the selector.",
                    selector.TypeName,
                    selector.MemberName,
                    selector.Selector,
                    selector.SourceFile,
                    null)));
        }

        return findings;
    }

    private static BindingSourcePlatform? PlatformFor(IReadOnlyDictionary<string, string> library)
    {
        var variant = library.GetValueOrDefault("SupportedPlatformVariant");
        return library.GetValueOrDefault("SupportedPlatform")?.ToLowerInvariant() switch
        {
            "ios" when string.Equals(variant, "maccatalyst", StringComparison.OrdinalIgnoreCase) => BindingSourcePlatform.MacCatalyst,
            "ios" => BindingSourcePlatform.IOS,
            "macos" => BindingSourcePlatform.MacOS,
            // No binding project builds for any other platform.
            _ => null
        };
    }

    private static IReadOnlyList<BoundSelector> ReadBoundSelectors(
        AuditConfiguration configuration,
        BindingSourcePlatform platform,
        IReadOnlyList<string> comparableFiles,
        IReadOnlyList<string> helperFiles)
    {
        var snapshot = new BindingSyntaxParser(configuration.ManualAttributes, configuration.BindingAttributes, platform)
            .Parse(comparableFiles, helperFiles);
        var bound = snapshot.BoundTypes.Values
            .SelectMany(static boundType => boundType.Members.Values.SelectMany(member =>
                BindingSurfaceCoverageBuilder.BuildNativeSelectors(boundType, member)
                    .Select(selector => new BoundSelector(selector.Selector, boundType.DisplayName, member.Name, member.SourceFile))));
        // A bound member that also carries a manual attribute, such as [Async], is recorded as a manual item.
        var manual = snapshot.ManualItems
            .SelectMany(static item => BindingSurfaceCoverageBuilder.BuildManualNativeSelectors(item)
                .Select(selector => new BoundSelector(selector.Selector, item.TypeName, item.MemberName ?? string.Empty, item.SourceFile)));
        return bound.Concat(manual)
            .DistinctBy(static selector => (selector.Selector, selector.TypeName, selector.MemberName))
            .OrderBy(static selector => selector.TypeName, StringComparer.Ordinal)
            .ThenBy(static selector => selector.Selector, StringComparer.Ordinal)
            .ToList();
    }

    private static string? FindBinary(string xcframeworkPath, string libraryIdentifier)
    {
        var infoPlistPath = Path.Combine(xcframeworkPath, "Info.plist");
        if (!File.Exists(infoPlistPath))
        {
            return null;
        }

        var library = AuditRunner.ParseAvailableLibraries(infoPlistPath)
            .FirstOrDefault(candidate => string.Equals(candidate.GetValueOrDefault("LibraryIdentifier"), libraryIdentifier, StringComparison.Ordinal));
        var libraryPath = library?.GetValueOrDefault("LibraryPath");
        if (string.IsNullOrWhiteSpace(libraryPath))
        {
            return null;
        }

        var frameworkPath = Path.Combine(xcframeworkPath, libraryIdentifier, libraryPath);
        var name = Path.GetFileNameWithoutExtension(libraryPath);
        // iOS frameworks are flat; macOS and Mac Catalyst frameworks are versioned bundles.
        return new[] { Path.Combine(frameworkPath, name), Path.Combine(frameworkPath, "Versions", "A", name) }
            .FirstOrDefault(File.Exists);
    }

    /// <summary>
    /// Which of the wanted strings occur in a binary as whole NUL-terminated strings, which is how
    /// Objective-C method names are stored. Presence anywhere counts, so this can miss a selector
    /// that is absent as a method but present as some other string; it does not report one that is there.
    /// </summary>
    internal static HashSet<string> FindStrings(string binaryPath, IReadOnlyCollection<string> wanted)
    {
        var found = new HashSet<string>(StringComparer.Ordinal);
        if (wanted.Count == 0)
        {
            return found;
        }

        var wantedSet = wanted as IReadOnlySet<string> ?? new HashSet<string>(wanted, StringComparer.Ordinal);
        var maxLength = wanted.Max(static value => value.Length);
        var carry = new List<byte>(maxLength + 1);
        var carryOverflowed = false;
        var buffer = new byte[1 << 20];
        using var stream = File.OpenRead(binaryPath);
        int read;
        while ((read = stream.Read(buffer, 0, buffer.Length)) > 0)
        {
            var chunk = buffer.AsSpan(0, read);
            while (!chunk.IsEmpty)
            {
                var end = chunk.IndexOf((byte)0);
                var piece = end < 0 ? chunk : chunk[..end];
                if (carryOverflowed || carry.Count + piece.Length > maxLength)
                {
                    carryOverflowed = true;
                }
                else
                {
                    carry.AddRange(piece);
                }

                if (end < 0)
                {
                    break;
                }

                if (!carryOverflowed && carry.Count > 0)
                {
                    var value = Encoding.Latin1.GetString(System.Runtime.InteropServices.CollectionsMarshal.AsSpan(carry));
                    if (wantedSet.Contains(value))
                    {
                        found.Add(value);
                    }
                }

                carry.Clear();
                carryOverflowed = false;
                chunk = chunk[(end + 1)..];
            }
        }

        return found;
    }

    private sealed record BoundSelector(string Selector, string TypeName, string MemberName, string SourceFile);
}
