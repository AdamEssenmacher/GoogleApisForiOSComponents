using CoreGraphics;
using CoreImage;
using Foundation;
using MLKit.BarcodeScanning;
using MLKit.Core;
using UIKit;

namespace MLKitProbe;

// Compiled into the app, or into a class library the app references, depending on the variant.
public static class Scanner
{
    static BarcodeScanner? scanner;

    /// <summary>Draws a QR code holding <paramref name="text"/> and reads it back with ML Kit.</summary>
    public static void ReadBack(string text, Action<string?, string?> completed)
    {
        using var filter = CIFilter.FromName("CIQRCodeGenerator")!;
        filter.SetValueForKey(NSData.FromString(text), new NSString("inputMessage"));
        using var code = filter.OutputImage!.ImageByApplyingTransform(CGAffineTransform.MakeScale(12, 12));
        using var context = CIContext.FromOptions(null);
        using var pixels = new UIImage(context.CreateCGImage(code, code.Extent)!);
        // ML Kit needs the quiet zone around the code.
        using var renderer = new UIGraphicsImageRenderer(new CGSize(500, 500), new UIGraphicsImageRendererFormat { Scale = 1, Opaque = true });
        var image = renderer.CreateImage(_ =>
        {
            UIColor.White.SetFill();
            UIGraphics.RectFill(new CGRect(0, 0, 500, 500));
            pixels.Draw(new CGRect(60, 60, 380, 380));
        });

        scanner = BarcodeScanner.BarcodeScannerWithOptions(new BarcodeScannerOptions(BarcodeFormat.All));
        scanner.ProcessImage(new VisionImage(image), (barcodes, error) =>
            completed(barcodes?.FirstOrDefault()?.RawValue, error?.LocalizedDescription));
    }
}
