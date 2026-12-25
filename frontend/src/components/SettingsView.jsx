import { useEffect, useState } from "react";
import {
  CheckCircle2,
  LocateFixed,
  MapPin,
  ShieldCheck,
  Loader2,
  AlertCircle,
} from "lucide-react";
import { CITY_COORDS, requestDeviceLocation, reverseGeocode } from "../utils/location";

const DIET_LABELS = {
  veg: "Vegetarian",
  eggetarian: "Eggetarian",
  nonveg: "Non-vegetarian",
  jain: "Jain",
};

const KNOWN_ALLERGENS = [
  "peanut",
  "tree_nut",
  "dairy",
  "egg",
  "gluten",
  "shellfish",
  "soy",
];

export default function SettingsView({ profile, onSave, saving, onLogout, onOpenMapPicker }) {
  const [form, setForm] = useState(null);
  const [locBusy, setLocBusy] = useState(false);
  const [locStatus, setLocStatus] = useState(null); // { kind: 'success' | 'error', text }

  useEffect(() => {
    if (!profile) {
      setForm(null);
      return;
    }
    setForm((prev) => {
      // Initialize once per account load; on partial location saves preserve unsaved edits.
      if (!prev || prev.email !== profile.email) {
        return {
          name: profile.name || "",
          email: profile.email || "",
          city: profile.city || "",
          delivery_address: profile.delivery_address || "",
          hasLocation: profile.delivery_lat != null && profile.delivery_lng != null,
          delivery_lat: profile.delivery_lat ?? null,
          delivery_lng: profile.delivery_lng ?? null,
          diet: profile.diet || "veg",
          allergens: Array.isArray(profile.allergens) ? [...profile.allergens] : [],
          customAllergen: "",
          default_budget: profile.default_budget ?? 500,
        };
      }
      return {
        ...prev,
        hasLocation: profile.delivery_lat != null && profile.delivery_lng != null,
        delivery_lat: profile.delivery_lat ?? prev.delivery_lat,
        delivery_lng: profile.delivery_lng ?? prev.delivery_lng,
      };
    });
  }, [profile]);

  if (!form) return <p className="muted">Loading profile…</p>;

  const change = (key, value) => setForm((old) => ({ ...old, [key]: value }));

  const toggleAllergen = (item) => {
    setForm((old) => {
      const exists = old.allergens.includes(item);
      return {
        ...old,
        allergens: exists
          ? old.allergens.filter((a) => a !== item)
          : [...old.allergens, item],
      };
    });
  };

  const detectLocation = async () => {
    setLocBusy(true);
    setLocStatus(null);
    try {
      const coords = await requestDeviceLocation();
      const place = await reverseGeocode(coords.lat, coords.lng);
      const updates = {
        delivery_lat: coords.lat,
        delivery_lng: coords.lng,
      };
      if (place?.city) updates.city = place.city;
      if (place?.address) updates.delivery_address = place.address;

      const saved = await onSave(updates, {
        rethrow: true,
        successMessage: place?.city
          ? `Live location saved to your account (${place.city}).`
          : "Live device location saved to your account.",
      });

      // Preserve any unrelated unsaved form edits (name, diet, allergens, budget).
      setForm((old) => ({
        ...old,
        delivery_lat: saved?.delivery_lat ?? coords.lat,
        delivery_lng: saved?.delivery_lng ?? coords.lng,
        hasLocation: true,
        city: place?.city || old.city,
        delivery_address: place?.address || old.delivery_address,
      }));
      setLocStatus({
        kind: "success",
        text: place?.city
          ? `Live location saved to your account: ${place.address || place.city}.`
          : "Live device location saved to your account. Delivery ETAs are now updated.",
      });
    } catch (err) {
      setLocStatus({
        kind: "error",
        text: err.response?.data?.detail || err.message || "Could not update location.",
      });
    } finally {
      setLocBusy(false);
    }
  };

  const useCityArea = async () => {
    const coords = CITY_COORDS[form.city];
    if (!coords) return;
    setLocBusy(true);
    setLocStatus(null);
    try {
      const updates = {
        city: form.city,
        delivery_lat: coords.lat,
        delivery_lng: coords.lng,
      };
      const saved = await onSave(updates, {
        rethrow: true,
        successMessage: `Account city & ETA location updated to ${form.city}.`,
      });
      setForm((old) => ({
        ...old,
        city: saved?.city ?? form.city,
        delivery_lat: saved?.delivery_lat ?? coords.lat,
        delivery_lng: saved?.delivery_lng ?? coords.lng,
        hasLocation: true,
      }));
      setLocStatus({
        kind: "success",
        text: `Updated your account city and delivery area to ${form.city}.`,
      });
    } catch (err) {
      setLocStatus({
        kind: "error",
        text: err.response?.data?.detail || err.message || "Could not update city area.",
      });
    } finally {
      setLocBusy(false);
    }
  };

  const submit = (event) => {
    event.preventDefault();
    const extra = form.customAllergen
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const payload = {
      name: form.name,
      city: form.city,
      delivery_address: form.delivery_address || undefined,
      diet: form.diet,
      allergens: [...new Set([...form.allergens, ...extra])],
      default_budget: Number(form.default_budget),
    };
    if (form.delivery_lat != null && form.delivery_lng != null) {
      payload.delivery_lat = form.delivery_lat;
      payload.delivery_lng = form.delivery_lng;
    }
    onSave(payload);
  };

  return (
    <section className="page-section settings-page">
      <div className="section-heading">
        <div>
          <span className="eyebrow">YOUR PROFILE</span>
          <h2>Profile &amp; Safety Settings</h2>
          <p className="muted">
            <ShieldCheck size={13} /> Diet and allergen exclusions are enforced in PostgreSQL across menus, cart, MCP, and Genie.
          </p>
        </div>
      </div>

      {/* Device Location Permission Card — no raw coordinates */}
      <div className={`location-permission-card ${form.hasLocation ? "enabled" : "needed"}`}>
        <div className="loc-card-icon">
          {form.hasLocation ? <CheckCircle2 size={22} /> : <LocateFixed size={22} />}
        </div>
        <div className="loc-card-body">
          <strong>
            {form.hasLocation
              ? `Delivery location active (${form.city || "saved"})`
              : "Enable device location for accurate delivery ETA"}
          </strong>
          <p>
            {form.hasLocation
              ? "Your browser granted location access (or a city area is saved). No manual coordinates needed."
              : "Allow your browser to share your current location securely so Twiggy calculates real travel time from each kitchen."}
          </p>
          {locStatus && (
            <div className={`loc-inline-msg ${locStatus.kind}`}>
              {locStatus.kind === "error" ? <AlertCircle size={13} /> : <CheckCircle2 size={13} />}
              {locStatus.text}
            </div>
          )}
        </div>
        <div className="loc-card-actions">
          {onOpenMapPicker && (
            <button
              type="button"
              className="checkout-button loc-btn"
              onClick={onOpenMapPicker}
            >
              <MapPin size={15} /> Pick delivery on map
            </button>
          )}
          <button
            type="button"
            className="secondary-button"
            onClick={detectLocation}
            disabled={locBusy}
          >
            {locBusy ? (
              <>
                <Loader2 size={15} className="spin" /> Detecting…
              </>
            ) : (
              <>
                <LocateFixed size={15} />{" "}
                {form.hasLocation ? "Use live GPS" : "Allow live GPS"}
              </>
            )}
          </button>
          {CITY_COORDS[form.city] && (
            <button
              type="button"
              className="secondary-button"
              onClick={useCityArea}
              disabled={locBusy}
            >
              <MapPin size={13} /> Use {form.city} area
            </button>
          )}
        </div>
      </div>

      <form className="settings-form" onSubmit={submit}>
        <label>
          Full name
          <input
            required
            minLength={2}
            value={form.name}
            onChange={(e) => change("name", e.target.value)}
          />
        </label>

        <label>
          Email
          <input value={form.email} disabled />
        </label>

        <label>
          City
          <input
            required
            list="twiggy-cities"
            value={form.city}
            onChange={(e) => change("city", e.target.value)}
          />
          <datalist id="twiggy-cities">
            {Object.keys(CITY_COORDS).map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </label>

        <label>
          Default budget (₹)
          <input
            type="number"
            min="1"
            step="1"
            value={form.default_budget}
            onChange={(e) => change("default_budget", e.target.value)}
          />
        </label>

        <label className="full-span">
          Delivery address
          <input
            required
            minLength={3}
            placeholder="Flat / house number, building, street, landmark"
            value={form.delivery_address}
            onChange={(e) => change("delivery_address", e.target.value)}
          />
        </label>

        <label className="full-span">
          Dietary preference
          <div className="diet-selector">
            {Object.entries(DIET_LABELS).map(([value, label]) => (
              <button
                type="button"
                key={value}
                className={`diet-option ${form.diet === value ? "active" : ""}`}
                onClick={() => change("diet", value)}
              >
                {label}
              </button>
            ))}
          </div>
        </label>

        <label className="full-span">
          Allergen exclusions
          <small>Tap any allergens to strictly block across every restaurant &amp; order.</small>
          <div className="allergen-chips">
            {KNOWN_ALLERGENS.map((item) => (
              <button
                type="button"
                key={item}
                className={`allergen-chip ${form.allergens.includes(item) ? "active" : ""}`}
                onClick={() => toggleAllergen(item)}
              >
                {item.replace("_", " ")}
              </button>
            ))}
          </div>
          <input
            placeholder="Add other allergens (comma separated)"
            value={form.customAllergen}
            onChange={(e) => change("customAllergen", e.target.value)}
          />
        </label>

        <div className="form-actions">
          <button type="submit" className="checkout-button" disabled={saving}>
            {saving ? "Saving…" : "Save profile changes"}
          </button>
          <button type="button" className="text-button danger" onClick={onLogout}>
            Log out
          </button>
        </div>
      </form>
    </section>
  );
}
