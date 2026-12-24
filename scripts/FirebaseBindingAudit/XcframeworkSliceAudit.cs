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

    /// <summary>
    /// Anything that stops the check from running is returned as one failure for this target, so the
    /// rest of the audit still runs and reports.
    /// </summary>
    public static IReadOnlyList<AuditFinding> Check(
        AuditTargetDefinition target,
        AuditConfiguration configuration,
        string repoRoot,
        string xcframeworksDirectory)
    {
        try
        {
            return CheckSlices(target, configuration, repoRoot, xcframeworksDirectory);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return [Failure(target.Xcframework, $"The slices of {target.Xcframework}.xcframework could not be checked: {exception.Message}")];
        }
    }

    private static AuditFinding Failure(string typeName, string message) =>
        new(Category, "failure", message, typeName, null, null, null, null);

    private static IReadOnlyList<AuditFinding> CheckSlices(
        AuditTargetDefinition target,
        AuditConfiguration configuration,
        string repoRoot,
        string xcframeworksDirectory)
    {
        var xcframeworkPath = Path.Combine(xcframeworksDirectory, target.Xcframework + ".xcframework");
        var infoPlistPath = Path.Combine(xcframeworkPath, "Info.plist");
        if (!Directory.Exists(xcframeworkPath))
        {
            // The main comparison already reports a framework that is not there.
            return [];
        }

        if (!File.Exists(infoPlistPath))
        {
            // The main comparison can still find a framework by searching the folder, so say it here.
            return [Failure(target.Xcframework, $"{target.Xcframework}.xcframework has no Info.plist, so its slices could not be checked.")];
        }

        var projectDirectory = target.BaselineDirectoryPath(repoRoot);
        var comparableFiles = target.BaselineFiles.Select(file => Path.Combine(projectDirectory, file)).ToList();
        var helperFiles = target.HelperFiles.Select(file => Path.Combine(projectDirectory, file)).ToList();
        var selectorsByPlatform = new Dictionary<BindingSourcePlatform, IReadOnlyList<BoundSelector>>();
        var findings = new List<AuditFinding>();
        var platformsWithSlice = new HashSet<BindingSourcePlatform>();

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

            platformsWithSlice.Add(platform);

            if (!selectorsByPlatform.TryGetValue(platform, out var selectors))
            {
                selectors = ReadBoundSelectors(configuration, platform, comparableFiles, helperFiles);
                selectorsByPlatform[platform] = selectors;
            }

            // Some frameworks are a thin layer over a companion that holds the implementation. Without
            // every binary for this slice, a selector cannot be called missing, so say which is unreadable.
            var binaries = new[] { target.Xcframework }
                .Concat(target.SharpieFrameworkDependencies)
                .Select(name => (Name: name, Path: FindBinary(Path.Combine(xcframeworksDirectory, name + ".xcframework"), library)))
                .ToList();
            var unreadable = binaries.Where(static binary => binary.Path is null).ToList();
            if (unreadable.Count > 0)
            {
                findings.AddRange(unreadable.Select(binary => Failure(
                    target.Xcframework,
                    $"No framework binary was found in {binary.Name}.xcframework for the {identifier} slice of {target.Xcframework}.xcframework, so that slice's selectors could not be checked.")));
                continue;
            }

            var missing = new HashSet<string>(selectors.Select(static selector => selector.Selector), StringComparer.Ordinal);
            foreach (var binary in binaries.Select(static binary => binary.Path!))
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

        // A platform the project builds for but the framework has no slice for lacks every selector.
        findings.AddRange(new[] { BindingSourcePlatform.IOS, BindingSourcePlatform.MacCatalyst, BindingSourcePlatform.MacOS }
            .Where(platform => platform.IsTargetedBy(projectDirectory) && !platformsWithSlice.Contains(platform))
            .Select(platform => Failure(
                target.Xcframework,
                $"The binding project builds for {platform.Id} but {target.Xcframework}.xcframework has no {platform.Id} slice.")));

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

    // The slice is matched by platform and variant, not by identifier: a companion may be built for
    // different architectures and so name the same platform's slice differently.
    private static string? FindBinary(string xcframeworkPath, IReadOnlyDictionary<string, string> slice)
    {
        static string Key(IReadOnlyDictionary<string, string> library) =>
            $"{library.GetValueOrDefault("SupportedPlatform")}/{library.GetValueOrDefault("SupportedPlatformVariant")}".ToLowerInvariant();

        var infoPlistPath = Path.Combine(xcframeworkPath, "Info.plist");
        if (!File.Exists(infoPlistPath))
        {
            return null;
        }

        var library = AuditRunner.ParseAvailableLibraries(infoPlistPath)
            .FirstOrDefault(candidate => Key(candidate) == Key(slice));
        var libraryIdentifier = library?.GetValueOrDefault("LibraryIdentifier");
        var libraryPath = library?.GetValueOrDefault("LibraryPath");
        if (string.IsNullOrWhiteSpace(libraryIdentifier) || string.IsNullOrWhiteSpace(libraryPath))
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
    /// Which of the wanted strings a binary contains as the end of a NUL-terminated string, which is
    /// how Objective-C method names are stored. The start is not checked, because the first name in a
    /// section follows the previous section's bytes with no NUL between them. So this can pass a
    /// selector that is gone as a method but ends some other string; it does not report one that is there.
    /// </summary>
    internal static HashSet<string> FindStrings(string binaryPath, IReadOnlyCollection<string> wanted)
    {
        var found = new HashSet<string>(StringComparer.Ordinal);
        if (wanted.Count == 0)
        {
            return found;
        }

        var wantedSet = new HashSet<string>(wanted, StringComparer.Ordinal);
        var lookup = wantedSet.GetAlternateLookup<ReadOnlySpan<char>>();
        var lengths = wantedSet.Select(static value => value.Length).Distinct().Order().ToArray();
        var maxLength = lengths[^1];
        // The last maxLength bytes of the string being read; anything earlier cannot be part of a match.
        var tail = new byte[maxLength];
        var tailLength = 0;
        Span<char> characters = maxLength <= 1024 ? stackalloc char[maxLength] : new char[maxLength];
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
                if (piece.Length >= maxLength)
                {
                    piece[^maxLength..].CopyTo(tail);
                    tailLength = maxLength;
                }
                else
                {
                    var kept = Math.Min(tailLength, maxLength - piece.Length);
                    tail.AsSpan(tailLength - kept, kept).CopyTo(tail);
                    piece.CopyTo(tail.AsSpan(kept));
                    tailLength = kept + piece.Length;
                }

                if (end < 0)
                {
                    break;
                }

                if (tailLength >= lengths[0])
                {
                    var text = characters[..Encoding.Latin1.GetChars(tail.AsSpan(0, tailLength), characters)];
                    foreach (var length in lengths)
                    {
                        if (length > text.Length)
                        {
                            break;
                        }

                        if (lookup.TryGetValue(text[^length..], out var match))
                        {
                            found.Add(match);
                        }
                    }
                }

                tailLength = 0;
                chunk = chunk[(end + 1)..];
            }
        }

        return found;
    }

    private sealed record BoundSelector(string Selector, string TypeName, string MemberName, string SourceFile);
}
