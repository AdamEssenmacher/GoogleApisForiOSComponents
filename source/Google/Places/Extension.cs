using System;
using System.Runtime.InteropServices;
using CoreLocation;
using Foundation;

namespace Google.Places {
	public partial class AutocompleteFilter {
		// extern id<GMSPlaceLocationBias,GMSPlaceLocationRestriction> _Nonnull GMSPlaceRectangularLocationOption (CLLocationCoordinate2D northEastBounds, CLLocationCoordinate2D southWestBounds);
		[DllImport ("__Internal", EntryPoint = "GMSPlaceRectangularLocationOption")]
		internal extern static IntPtr _PlaceRectangularLocationOption (CLLocationCoordinate2D northEastBounds, CLLocationCoordinate2D southWestBounds);
		// The native function returns an object it does not hand over ownership of, so the wrapper takes its own reference.
		public static NSObject PlaceRectangularLocationOption (CLLocationCoordinate2D northEastBounds, CLLocationCoordinate2D southWestBounds)
			=> ObjCRuntime.Runtime.GetNSObject (_PlaceRectangularLocationOption (northEastBounds, southWestBounds))!;
	}
}
