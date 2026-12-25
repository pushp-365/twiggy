import { useState } from "react";
import {
  Search,
  MapPin,
  ShieldCheck,
  LocateFixed,
  Loader2,
  CheckCircle2,
} from "lucide-react";
import { requestDeviceLocation, reverseGeocode } from "../utils/location";

const DIET_LABELS = {
  veg: "Veg",
  eggetarian: "Egg",
  nonveg: "Non-veg",
  jain: "Jain",
};

export default function Header({
  profile,
  search,
  onSearch,
  onSearchSubmit,
  onLocationDetected,
  onLocationError,
  onOpenMapPicker,
}) {
  const [locLoading, setLocLoading] = useState(false);
  const hasLocation =
    profile?.delivery_lat != null && profile?.delivery_lng != null;

  const handleEnableLocation = async () => {
    setLocLoading(true);
    try {
      const coords = await requestDeviceLocation();
      const place = await reverseGeocode(coords.lat, coords.lng);
      await onLocationDetected?.({
        ...coords,
        city: place?.city || null,
        address: place?.address || null,
      });
    } catch (err) {
      onLocationError?.(err.message || "Could not update your live location.");
    } finally {
      setLocLoading(false);
    }
  };

  return (
    <header className="header">
      <div>
        <div className="location">
          <MapPin size={13} />
          DELIVERY LOCATION
        </div>
        <div className="header-location-row">
          <strong>{profile?.city || "Your city"}</strong>
          <button
            type="button"
            className="map-pill-btn"
            onClick={onOpenMapPicker}
            title="Pick a custom delivery spot on the map (can differ from live GPS)"
          >
            <MapPin size={12} /> Choose on map
          </button>
          <button
            type="button"
            className={`gps-pill ${hasLocation ? "active" : "prompt"}`}
            onClick={handleEnableLocation}
            disabled={locLoading}
            title={
              hasLocation
                ? "Click to refresh live device GPS"
                : "Share your device GPS location"
            }
          >
            {locLoading ? (
              <Loader2 size={12} className="spin" />
            ) : hasLocation ? (
              <CheckCircle2 size={12} />
            ) : (
              <LocateFixed size={12} />
            )}
            {locLoading
              ? "Locating…"
              : hasLocation
                ? "Live location"
                : "Use my location"}
          </button>
          {profile?.diet && (
            <span className={`diet-pill ${profile.diet}`}>
              <ShieldCheck size={12} />
              {DIET_LABELS[profile.diet] || profile.diet}
            </span>
          )}
          {profile?.allergens?.length > 0 && (
            <span className="allergen-pill">
              No {profile.allergens.join(", ")}
            </span>
          )}
        </div>
      </div>

      <div className="header-actions">
        <form
          className="search-box"
          onSubmit={(e) => {
            e.preventDefault();
            onSearchSubmit?.();
          }}
        >
          <Search size={17} />
          <input
            value={search}
            onChange={(event) => onSearch(event.target.value)}
            placeholder="Search restaurants or cuisines..."
            aria-label="Search restaurants"
          />
        </form>
      </div>
    </header>
  );
}
