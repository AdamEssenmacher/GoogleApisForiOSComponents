using System.Text.Json;
using Foundation;
using MLKitProbe;
using UIKit;

UIApplication.Main(args, null, typeof(AppDelegate));

namespace MLKitProbe
{
    [Register("AppDelegate")]
    public sealed class AppDelegate : UIApplicationDelegate
    {
        const string Text = "mlkit-e2e";

        public override bool FinishedLaunching(UIApplication application, NSDictionary? launchOptions)
        {
            try
            {
                var firebase = "";
#if FIREBASE
                // The native classes must be linked beside ML Kit's. Auth itself needs a configured project to start.
                firebase = Firebase.Core.App.FirebaseVersion;
                foreach (var type in new[] { typeof(Firebase.Auth.Auth), typeof(Google.SignIn.SignIn) })
                    if (ObjCRuntime.Class.GetHandle(type) == IntPtr.Zero)
                        throw new InvalidOperationException($"{type} has no native class");
#endif
                Scanner.ReadBack(Text, (value, error) => Finish(value == Text, firebase, error ?? $"read: {value ?? "nothing"}"));
            }
            catch (Exception exception)
            {
                Finish(false, "", exception.ToString());
            }
            return true;
        }

        static void Finish(bool success, string firebase, string message)
        {
            Console.WriteLine("E2E_RESULT:" + JsonSerializer.Serialize(new Dictionary<string, object>
            {
                ["Success"] = success, ["Firebase"] = firebase, ["Message"] = message,
            }));
            Environment.Exit(success ? 0 : 1);
        }
    }

    // Apps built with the iOS 27 SDK must adopt the scene lifecycle; Info.plist names this delegate.
    [Register("SceneDelegate")]
    public sealed class SceneDelegate : UIResponder, IUIWindowSceneDelegate
    {
        [Export("window")]
        public UIWindow? Window { get; set; }
    }
}
