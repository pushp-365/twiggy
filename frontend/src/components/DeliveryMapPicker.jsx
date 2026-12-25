import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  LocateFixed,
  Loader2,
  MapPin,
  Search,
  X,
  CheckCircle2,
} from "lucide-react";
import {
  CITY_COORDS,
  requestDeviceLocation,
  reverseGeocode,
  searchPlaces,
} from "../utils/location";

// Custom crisp orange SVG pin (avoids Vite broken default Leaflet PNG paths).
const PIN_ICON = L.divIcon({
  className: "twiggy-map-pin",
  html: `<div class="twiggy-pin-head"><div class="twiggy-pin-dot"></div></div><div class="twiggy-pin-shadow"></div>`,
  iconSize: [34, 42],
  iconAnchor: [17, 38],
});

const DEFAULT_CENTER = CITY_COORDS.Delhi;

export default function DeliveryMapPicker({
  isOpen,
  onClose,
  initialLat,
  initialLng,
  initialCity,
  initialAddress,
  onConfirm,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const markerRef = useRef(null);

  const startLat = initialLat ?? CITY_COORDS[initialCity]?.lat ?? DEFAULT_CENTER.lat;
  const startLng = initialLng ?? CITY_COORDS[initialCity]?.lng ?? DEFAULT_CENTER.lng;

  const [picked, setPicked] = useState({ lat: startLat, lng: startLng });
  const [city, setCity] = useState(initialCity || "Delhi");
  const [address, setAddress] = useState(initialAddress || "");
  const [searchQuery, setSearchQuery] = useState("");
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [geocoding, setGeocoding] = useState(false);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState("");

  // Close on Escape
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  const updatePinAndGeocode = async (lat, lng, { moveMap = true, presetCity = null, presetAddress = null } = {}) => {
    const fixedLat = Number(Number(lat).toFixed(6));
    const fixedLng = Number(Number(lng).toFixed(6));
    setPicked({ lat: fixedLat, lng: fixedLng });
    setNote("");

    if (markerRef.current) {
      markerRef.current.setLatLng([fixedLat, fixedLng]);
    }
    if (moveMap && mapRef.current) {
      mapRef.current.setView([fixedLat, fixedLng], Math.max(mapRef.current.getZoom(), 14), {
        animate: true,
      });
    }

    if (presetCity) setCity(presetCity);
    if (presetAddress) {
      setAddress(presetAddress.slice(0, 240));
      return;
    }

    setGeocoding(true);
    try {
      const place = await reverseGeocode(fixedLat, fixedLng);
      if (place?.city) setCity(place.city);
      if (place?.address) setAddress(place.address);
    } finally {
      setGeocoding(false);
    }
  };

  // Initialize Leaflet map when modal opens
  useEffect(() => {
    if (!isOpen || !containerRef.current) return;

    const initLat = initialLat ?? CITY_COORDS[initialCity]?.lat ?? DEFAULT_CENTER.lat;
    const initLng = initialLng ?? CITY_COORDS[initialCity]?.lng ?? DEFAULT_CENTER.lng;
    setPicked({ lat: initLat, lng: initLng });
    setCity(initialCity || "Delhi");
    setAddress(initialAddress || "");
    setResults([]);
    setSearchQuery("");
    setNote("");

    const map = L.map(containerRef.current, {
      center: [initLat, initLng],
      zoom: 14,
      zoomControl: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    const marker = L.marker([initLat, initLng], {
      draggable: true,
      icon: PIN_ICON,
    }).addTo(map);

    marker.on("dragend", () => {
      const pos = marker.getLatLng();
      updatePinAndGeocode(pos.lat, pos.lng, { moveMap: false });
    });

    map.on("click", (e) => {
      updatePinAndGeocode(e.latlng.lat, e.latlng.lng, { moveMap: false });
    });

    mapRef.current = map;
    markerRef.current = marker;

    // Ensure tiles render properly after modal animation/mount.
    setTimeout(() => map.invalidateSize(), 120);

    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSearch = async (e) => {
    e.preventDefault();
    if (searchQuery.trim().length < 3) return;
    setSearching(true);
    setNote("");
    try {
      const hits = await searchPlaces(searchQuery);
      setResults(hits);
      if (hits.length === 0) {
        setNote("No matching places found. Try a broader area or drag the pin directly.");
      }
    } finally {
      setSearching(false);
    }
  };

  const handleSnapToGps = async () => {
    setGpsLoading(true);
    setNote("");
    try {
      const coords = await requestDeviceLocation();
      await updatePinAndGeocode(coords.lat, coords.lng, { moveMap: true });
      setNote("Snapped pin to your live device GPS location.");
    } catch (err) {
      setNote(err.message);
    } finally {
      setGpsLoading(false);
    }
  };

  const handleJumpCity = (cityName) => {
    const coords = CITY_COORDS[cityName];
    if (!coords) return;
    setResults([]);
    updatePinAndGeocode(coords.lat, coords.lng, {
      moveMap: true,
      presetCity: cityName,
    });
  };

  const handleSave = async () => {
    const finalAddress = address.trim() || `${city} delivery pin`;
    if (finalAddress.length < 3) {
      setNote("Please enter a short delivery address or pick a spot on the map.");
      return;
    }
    setSaving(true);
    setNote("");
    try {
      await onConfirm?.({
        city: city.trim() || "Delhi",
        delivery_address: finalAddress,
        delivery_lat: picked.lat,
        delivery_lng: picked.lng,
      });
      onClose?.();
    } catch (err) {
      setNote(err.response?.data?.detail || err.message || "Could not save delivery location.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <section
        className="map-picker-modal"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="Choose delivery location on map"
      >
        <div className="map-modal-head">
          <div>
            <span className="eyebrow">
              <MapPin size={12} /> INTERACTIVE MAP (OPENSTREETMAP)
            </span>
            <h2>Choose delivery location</h2>
          </div>
          <button
            type="button"
            className="drawer-close-btn"
            onClick={onClose}
            aria-label="Close map picker"
          >
            <X size={18} />
          </button>
        </div>

        <div className="map-toolbar">
          <form className="map-search-form" onSubmit={handleSearch}>
            <Search size={16} />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search street, landmark, office, or city in India…"
            />
            <button type="submit" disabled={searching || searchQuery.trim().length < 3}>
              {searching ? <Loader2 size={14} className="spin" /> : "Search"}
            </button>
          </form>

          <button
            type="button"
            className="secondary-button"
            onClick={handleSnapToGps}
            disabled={gpsLoading}
          >
            {gpsLoading ? <Loader2 size={14} className="spin" /> : <LocateFixed size={14} />}
            Snap to live GPS
          </button>
        </div>

        {results.length > 0 && (
          <ul className="map-search-results">
            {results.map((item, idx) => (
              <li key={idx}>
                <button
                  type="button"
                  onClick={() => {
                    setResults([]);
                    setSearchQuery(item.label.split(",")[0]);
                    updatePinAndGeocode(item.lat, item.lng, {
                      moveMap: true,
                      presetCity: item.city,
                      presetAddress: item.label,
                    });
                  }}
                >
                  <MapPin size={13} />
                  <span>{item.label}</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        <div className="map-city-chips">
          <span>Quick jump:</span>
          {Object.keys(CITY_COORDS).map((c) => (
            <button
              type="button"
              key={c}
              className={`map-city-chip ${city.toLowerCase() === c.toLowerCase() ? "active" : ""}`}
              onClick={() => handleJumpCity(c)}
            >
              {c}
            </button>
          ))}
        </div>

        <div className="map-canvas-wrap">
          <div ref={containerRef} className="leaflet-map-canvas" />
          <div className="map-hint-overlay">
            Click anywhere or drag the pin to set your exact drop-off spot
          </div>
        </div>

        <div className="map-address-fields">
          <label>
            Detected city
            <input
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="City"
            />
          </label>
          <label className="addr-grow">
            Delivery address / flat / landmark
            <input
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder={geocoding ? "Detecting address…" : "Flat / floor / street / landmark"}
            />
          </label>
        </div>

        {note && <div className="map-note">{note}</div>}

        <div className="map-modal-footer">
          <span className="muted">
            {geocoding ? (
              <>
                <Loader2 size={12} className="spin" /> Looking up street address…
              </>
            ) : (
              <>
                <CheckCircle2 size={12} /> Drop-off pin set (separate from live GPS if you moved it)
              </>
            )}
          </span>
          <div className="map-footer-btns">
            <button type="button" className="secondary-button" onClick={onClose}>
              Cancel
            </button>
            <button
              type="button"
              className="checkout-button"
              disabled={saving}
              onClick={handleSave}
            >
              {saving ? "Saving…" : "Save delivery location"}
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
