using System.Diagnostics;
using System.Diagnostics.CodeAnalysis;
using System.Text.Json;
using Firebase.Analytics;
using Firebase.Core;
using Firebase.Installations;
using Foundation;

namespace FirebaseFoundationE2E;

[UnconditionalSuppressMessage("Trimming", "IL2026", Justification = "The E2E harness inspects binding assemblies by reflection, and the app assembly itself is not trimmed.")]
public static class FirebaseSelfTestRunner
{
    const string ExpectedBundleId = "com.googleapisforioscomponents.tests.firebase.e2e";
    const string ResultFileName = "firebase-foundation-e2e-result.json";
    static readonly TimeSpan InstallationsTimeout = TimeSpan.FromSeconds(45);

    /// <summary>Runs the configured lane and returns whether every case passed.</summary>
    public static async Task<bool> RunAsync(IStatusSink status)
    {
        var result = new FirebaseE2ERunResult
        {
            BundleId = NSBundle.MainBundle.BundleIdentifier ?? ExpectedBundleId,
#if __MACOS__
            Platform = "macos",
#else
            Platform = "ios",
#endif
            StartedAtUtc = DateTimeOffset.UtcNow,
        };

        await status.AppendLineAsync($"Bundle id: {result.BundleId}");
        await status.AppendLineAsync("Running Firebase binding smoke tests...");
#if ENABLE_NULLABILITY_VALIDATION
        await status.AppendLineAsync("Firebase nullability validation mode enabled.");
#endif
#if ENABLE_BINDING_SURFACE_COVERAGE
        await status.AppendLineAsync("Firebase binding surface coverage mode enabled.");
#endif
        var runtimeDriftCases = FirebaseRuntimeDriftCases.GetConfiguredCases();
        if (runtimeDriftCases.Count > 0)
        {
            var configuredCaseId = FirebaseRuntimeDriftCases.GetConfiguredCaseId();
            var caseDisplay = string.Equals(configuredCaseId, "all", StringComparison.OrdinalIgnoreCase)
                ? $"all ({runtimeDriftCases.Count} cases)"
                : runtimeDriftCases[0].Id;
            await status.AppendLineAsync($"Runtime drift case mode enabled: {caseDisplay}");
        }

        try
        {
            await ExecuteCaseAsync(result, status, "ConfigureApp", async () =>
            {
                EnsureBundleId();
#if ENABLE_FIRESTORE_EMULATOR
                const string emulatorProjectId = "demo-firebase-bindings";
                var emulatorOptions = new Options("1:1234567890:ios:0123456789abcdef", "1234567890")
                {
                    ProjectId = emulatorProjectId,
                    BundleId = ExpectedBundleId,
                    // Analytics initializes Installations, which requires an API-key-shaped value.
                    // This synthetic demo key does not authorize any hosted Firebase service.
                    ApiKey = "AIzaSy000000000000000000000000000000000",
                };
                App.Configure(emulatorOptions);
#else
                EnsureConfigFileIsBundled();
                App.Configure();
#endif

                var defaultApp = App.DefaultInstance ?? throw new InvalidOperationException("Firebase.Core.App.DefaultInstance returned null after App.Configure().");
                var options = defaultApp.Options ?? throw new InvalidOperationException("Configured app options were null.");
#if !ENABLE_FIRESTORE_EMULATOR
                var plistOptions = Options.DefaultInstance ?? throw new InvalidOperationException("Options.DefaultInstance returned null for the bundled plist.");
                if (string.IsNullOrWhiteSpace(plistOptions.GoogleAppId) || string.IsNullOrWhiteSpace(plistOptions.ProjectId)
                    || plistOptions.GoogleAppId != options.GoogleAppId || plistOptions.ProjectId != options.ProjectId
                    || plistOptions.BundleId != options.BundleId)
                {
                    throw new InvalidOperationException("Options.DefaultInstance did not match the configured app options.");
                }
#endif

                result.DefaultAppName = defaultApp.Name;
                result.GoogleAppId = options.GoogleAppId;
                result.ProjectId = options.ProjectId;

#if ENABLE_FIRESTORE_EMULATOR
                return $"Configured app '{defaultApp.Name}'; demo project {emulatorProjectId}.";
#else
                return $"Configured app '{defaultApp.Name}'.";
#endif
            });

#if ENABLE_FIRESTORE_EMULATOR
            await ExecuteCaseAsync(result, status, "ConnectFirestoreEmulator", async () =>
            {
                var emulatorHost = Environment.GetEnvironmentVariable("E2E_FIRESTORE_EMULATOR_HOST");
                if (string.IsNullOrWhiteSpace(emulatorHost)
                    || !System.Net.IPEndPoint.TryParse(emulatorHost, out var endpoint)
                    || !endpoint.Address.Equals(System.Net.IPAddress.Loopback) || endpoint.Port < 1)
                {
                    throw new InvalidOperationException("Firestore emulator mode requires 127.0.0.1:<port> with a valid port.");
                }

                var firestore = Firebase.CloudFirestore.Firestore.SharedInstance;
                firestore.UseEmulatorWithHost(endpoint.Address.ToString(), endpoint.Port);
                var settings = firestore.Settings;
                // The native useEmulator helper changes the host only; TLS must be disabled
                // explicitly, as in Firebase's Apple emulator connection guide.
                settings.SslEnabled = false;
                settings.CacheSettings = new Firebase.CloudFirestore.MemoryCacheSettings();
                firestore.Settings = settings;
                var connectedSettings = firestore.Settings;
                if (connectedSettings.Host != endpoint.ToString() || connectedSettings.SslEnabled)
                {
                    throw new InvalidOperationException("Native Firestore emulator settings did not retain the requested host and disabled TLS.");
                }

                return $"Firestore emulator {endpoint}; project {result.ProjectId}; memory cache; TLS disabled.";
            });
#endif

            if (runtimeDriftCases.Count > 0)
            {
                foreach (var runtimeDriftCase in runtimeDriftCases)
                {
                    await ExecuteCaseAsync(result, status, $"RuntimeDrift:{runtimeDriftCase.Id}", () =>
                        FirebaseRuntimeDriftCases.ExecuteConfiguredCaseAsync(runtimeDriftCase));
                }
            }
#if ENABLE_BINDING_SURFACE_COVERAGE
            else if (!string.IsNullOrWhiteSpace(FirebaseBindingSurfaceCoverage.GetConfiguredTarget()))
            {
                await ExecuteCaseAsync(result, status, "BindingSurfaceCoverage", () =>
                    FirebaseBindingSurfaceCoverage.VerifyConfiguredAsync(result));
            }
#endif
            else
            {
                await ExecuteCaseAsync(result, status, "CoreSurface", async () =>
                {
                    var defaultApp = App.DefaultInstance ?? throw new InvalidOperationException("Firebase.Core.App.DefaultInstance returned null.");
                    var firebaseVersion = App.FirebaseVersion;

                    if (string.IsNullOrWhiteSpace(firebaseVersion))
                    {
                        throw new InvalidOperationException("Firebase.Core.App.FirebaseVersion returned an empty value.");
                    }

                    result.FirebaseVersion = firebaseVersion;
                    return $"Firebase version: {firebaseVersion}; app name: {defaultApp.Name}.";
                });

#if ENABLE_NULLABILITY_VALIDATION
                await ExecuteCaseAsync(result, status, "CoreNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyCoreNullabilityAsync());

                await ExecuteCaseAsync(result, status, "AnalyticsNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyAnalyticsNullabilityAsync());

                await ExecuteCaseAsync(result, status, "AppCheckNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyAppCheckNullabilityAsync());

                await ExecuteCaseAsync(result, status, "CloudMessagingNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyCloudMessagingNullabilityAsync());

                await ExecuteCaseAsync(result, status, "CloudFirestoreNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyCloudFirestoreNullabilityAsync());

                await ExecuteCaseAsync(result, status, "CrashlyticsNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyCrashlyticsNullabilityAsync());

                await ExecuteCaseAsync(result, status, "DatabaseNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyDatabaseNullabilityAsync());

                await ExecuteCaseAsync(result, status, "PerformanceNullabilitySurface", () =>
                    FirebaseNullabilityValidation.VerifyPerformanceNullabilityAsync());
#endif

                await ExecuteCaseAsync(result, status, "InstallationsSurface", async () =>
                {
                    var installations = Installations.DefaultInstance ?? throw new InvalidOperationException("Firebase.Installations.Installations.DefaultInstance returned null.");
#if __MACOS__
                    string installationId;
                    try
                    {
                        installationId = await GetInstallationIdAsync(installations);
                    }
                    catch (KeychainEntitlementException ex)
                    {
                        // Firebase stores the installation id in the data-protection keychain, which on macOS needs
                        // a keychain access group entitlement. An ad-hoc signed host cannot hold one, so this lane
                        // accepts that one native error: it still proves the call and its error cross the binding.
                        return "No installation id: " + ex.Message;
                    }
#else
                    var installationId = await GetInstallationIdAsync(installations);
#endif
                    result.InstallationsIdPreview = installationId.Length > 16
                        ? installationId[..8] + "..." + installationId[^8..]
                        : installationId;
                    return $"Installation id: {result.InstallationsIdPreview}.";
                });

                await ExecuteCaseAsync(result, status, "AnalyticsSurface", async () =>
                {
                    Analytics.SetAnalyticsCollectionEnabled(true);
                    Analytics.SetConsent(new Dictionary<ConsentType, ConsentStatus>
                    {
                        [ConsentType.AnalyticsStorage] = ConsentStatus.Granted,
                        [ConsentType.AdStorage] = ConsentStatus.Denied,
                    });

                    Analytics.LogEvent(EventNamesConstants.ScreenView.ToString(), new Dictionary<object, object>
                    {
                        [ParameterNamesConstants.ScreenName] = new NSString("firebase_nuget_e2e"),
                        [ParameterNamesConstants.ScreenClass] = new NSString(nameof(FirebaseSelfTestRunner)),
                        [ParameterNamesConstants.Success] = NSNumber.FromBoolean(true),
                    });

                    return "Analytics collection and event APIs completed without throwing.";
                });
            }
        }
        catch (Exception ex)
        {
            result.FatalError = ex.ToString();
            E2ELogger.WriteLine($"Unhandled E2E failure: {ex}");
            await status.AppendLineAsync("Unhandled failure: " + ex.Message);
        }

        result.CompletedAtUtc = DateTimeOffset.UtcNow;
        result.Success = string.IsNullOrWhiteSpace(result.FatalError) && result.Cases.All(c => c.Success);

        var indentedJson = JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true });
        var compactJson = JsonSerializer.Serialize(result);
        var resultFilePath = GetResultFilePath();
        Directory.CreateDirectory(Path.GetDirectoryName(resultFilePath)!);
        File.WriteAllText(resultFilePath, indentedJson);

        await status.AppendLineAsync(result.Success ? "All Firebase E2E checks passed." : "Firebase E2E checks failed.");
        await status.AppendLineAsync("Result file: " + resultFilePath);

        E2ELogger.WriteLine("E2E_RESULT:" + compactJson);
        E2ELogger.WriteLine("E2E_STATUS:" + (result.Success ? "PASS" : "FAIL"));
        return result.Success;
    }

    static async Task ExecuteCaseAsync(
        FirebaseE2ERunResult result,
        IStatusSink status,
        string name,
        Func<Task<string>> testCase)
    {
        await status.AppendLineAsync(string.Empty);
        await status.AppendLineAsync("Running " + name + "...");

        var caseResult = new FirebaseE2ETestCaseResult
        {
            Name = name,
        };

        var stopwatch = Stopwatch.StartNew();

        try
        {
            caseResult.Detail = await testCase();
            caseResult.Success = true;
            caseResult.Message = "OK";
            await status.AppendLineAsync("PASS " + name + ": " + caseResult.Detail);
        }
        catch (Exception ex)
        {
            caseResult.Success = false;
            caseResult.Message = ex.Message;
            caseResult.ExceptionType = ex.GetType().FullName;
            caseResult.Detail = ex.ToString();
            await status.AppendLineAsync("FAIL " + name + ": " + ex.Message);
        }
        finally
        {
            stopwatch.Stop();
            caseResult.DurationMs = stopwatch.ElapsedMilliseconds;
            result.Cases.Add(caseResult);
        }

        if (!caseResult.Success)
        {
            throw new InvalidOperationException($"{name} failed: {caseResult.Message}");
        }
    }

    static void EnsureConfigFileIsBundled()
    {
        var configPath = NSBundle.MainBundle.PathForResource("GoogleService-Info", "plist");
        if (string.IsNullOrWhiteSpace(configPath) || !File.Exists(configPath))
        {
            throw new InvalidOperationException("GoogleService-Info.plist was not found in the app bundle.");
        }
    }

    static void EnsureBundleId()
    {
        if (!string.Equals(NSBundle.MainBundle.BundleIdentifier, ExpectedBundleId, StringComparison.Ordinal))
        {
            throw new InvalidOperationException($"Unexpected bundle id '{NSBundle.MainBundle.BundleIdentifier}'. Expected '{ExpectedBundleId}'.");
        }
    }

    static async Task<string> GetInstallationIdAsync(Installations installations)
    {
        var tcs = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);

        installations.GetInstallationId((identifier, error) =>
        {
            if (error is not null)
            {
                var message = "Firebase Installations returned an error: " + error.LocalizedDescription;
                tcs.TrySetException(IsMissingKeychainEntitlement(error)
                    ? new KeychainEntitlementException(message)
                    : new InvalidOperationException(message));
                return;
            }

            if (string.IsNullOrWhiteSpace(identifier))
            {
                tcs.TrySetException(new InvalidOperationException("Firebase Installations returned an empty installation id."));
                return;
            }

            tcs.TrySetResult(identifier);
        });

        var completedTask = await Task.WhenAny(tcs.Task, Task.Delay(InstallationsTimeout));
        if (completedTask != tcs.Task)
        {
            throw new TimeoutException($"Firebase Installations did not complete within {InstallationsTimeout.TotalSeconds} seconds.");
        }

        return await tcs.Task;
    }

    // errSecMissingEntitlement, reported by Security.framework when the app has no keychain access group.
    const int MissingKeychainEntitlementStatus = -34018;

    static bool IsMissingKeychainEntitlement(NSError error)
    {
        for (NSError? current = error; current is not null; current = current.UserInfo?[NSError.UnderlyingErrorKey] as NSError)
        {
            if (current.Code == MissingKeychainEntitlementStatus
                || current.LocalizedDescription.Contains($"({MissingKeychainEntitlementStatus})", StringComparison.Ordinal))
            {
                return true;
            }
        }

        return false;
    }

    sealed class KeychainEntitlementException(string message) : InvalidOperationException(message);

    static string GetResultFilePath()
    {
        // A desktop host has no per-app container, so its runner names the file explicitly.
        var requestedPath = Environment.GetEnvironmentVariable("E2E_RESULT_FILE");
        if (!string.IsNullOrWhiteSpace(requestedPath))
        {
            return requestedPath;
        }

        var cacheDirectory = NSSearchPath.GetDirectories(NSSearchPathDirectory.CachesDirectory, NSSearchPathDomain.User).FirstOrDefault();
        if (string.IsNullOrWhiteSpace(cacheDirectory))
        {
            cacheDirectory = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        }

        return Path.Combine(cacheDirectory, ResultFileName);
    }
}
