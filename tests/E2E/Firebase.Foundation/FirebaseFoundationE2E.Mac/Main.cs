using AppKit;
using Foundation;
using FirebaseFoundationE2E;

NSApplication.Init();

var application = NSApplication.SharedApplication;
// Firebase delivers its callbacks on the main queue, so the tests run inside the AppKit run loop.
application.ActivationPolicy = NSApplicationActivationPolicy.Prohibited;
NSRunLoop.Main.BeginInvokeOnMainThread(() => _ = RunAndExitAsync());
application.Run();

static async Task RunAndExitAsync()
{
    var exitCode = 1;
    try
    {
        exitCode = await FirebaseSelfTestRunner.RunAsync(new ConsoleStatusSink()) ? 0 : 1;
    }
    catch (Exception ex)
    {
        E2ELogger.WriteLine($"Unhandled E2E host failure: {ex}");
    }

    Environment.Exit(exitCode);
}

sealed class ConsoleStatusSink : IStatusSink
{
    public Task AppendLineAsync(string line)
    {
        Console.WriteLine(line);
        return Task.CompletedTask;
    }
}
