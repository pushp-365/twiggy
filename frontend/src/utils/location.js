export const CITY_COORDS = {
  Bengaluru: { lat: 12.96801, lng: 77.5871 },
  Chennai: { lat: 13.06893, lng: 80.27467 },
  Delhi: { lat: 28.62248, lng: 77.21457 },
  Hyderabad: { lat: 17.38923, lng: 78.48036 },
  Mumbai: { lat: 19.05897, lng: 72.87822 },
  Pune: { lat: 18.51159, lng: 73.87447 },
};

export function requestDeviceLocation() {
  return new Promise((resolve, reject) => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      reject(new Error("Your browser does not support device location."));
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (position) => {
        resolve({
          lat: Number(position.coords.latitude.toFixed(6)),
          lng: Number(position.coords.longitude.toFixed(6)),
          accuracy: Math.round(position.coords.accuracy || 0),
        });
      },
      (err) => {
        if (err.code === err.PERMISSION_DENIED) {
          reject(
            new Error(
              "Location permission was denied. Allow location access in your browser settings for live delivery ETAs."
            )
          );
        } else if (err.code === err.POSITION_UNAVAILABLE) {
          reject(new Error("Unable to detect your device location right now. Please try again."));
        } else if (err.code === err.TIMEOUT) {
          reject(new Error("Location request timed out. Please try again."));
        } else {
          reject(new Error("Could not access your device location."));
        }
      },
      {
        enableHighAccuracy: true,
        timeout: 12000,
        maximumAge: 0, // Always fetch a fresh live position on click.
      }
    );
  });
}

/**
 * Best-effort reverse geocoding using OpenStreetMap Nominatim.
 * Returns { city, address } or null if unavailable/offline — never blocks saving GPS coords.
 */
export async function reverseGeocode(lat, lng) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  try {
    const resp = await fetch(
      `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}`,
      {
        signal: controller.signal,
        headers: { Accept: "application/json" },
      }
    );
    if (!resp.ok) return null;
    const data = await resp.json();
    const addr = data?.address || {};
    const rawCity =
      addr.city || addr.town || addr.village || addr.state_district || addr.county || "";
    const parts = [
      addr.road || addr.neighbourhood || addr.suburb,
      rawCity,
      addr.state,
    ].filter(Boolean);
    return {
      city: rawCity.trim() || null,
      address: (parts.length ? parts.join(", ") : data?.display_name || "").slice(0, 240) || null,
    };
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Search addresses/places via OpenStreetMap Nominatim (India-prioritized, zero API key).
 */
export async function searchPlaces(query) {
  const trimmed = (query || "").trim();
  if (trimmed.length < 3) return [];
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 6000);
  try {
    const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&q=${encodeURIComponent(trimmed)}&countrycodes=in&limit=5&addressdetails=1`;
    const resp = await fetch(url, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    if (!resp.ok) return [];
    const results = await resp.json();
    return (Array.isArray(results) ? results : []).map((item) => {
      const addr = item.address || {};
      const city =
        addr.city || addr.town || addr.village || addr.state_district || addr.county || "";
      return {
        label: item.display_name,
        city: city.trim() || null,
        lat: Number(Number(item.lat).toFixed(6)),
        lng: Number(Number(item.lon).toFixed(6)),
      };
    });
  } catch {
    return [];
  } finally {
    clearTimeout(timer);
  }
}
