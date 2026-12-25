import { useEffect, useRef, useState } from "react";
import {
  Sparkles,
  Mail,
  Lock,
  User,
  MapPin,
  Eye,
  EyeOff,
  ChefHat,
  ArrowRight,
  LocateFixed,
  CheckCircle2,
  Loader2,
} from "lucide-react";
import api, {
  API_BASE_URL,
  REMEMBER_KEY,
  setAuthToken,
} from "../services/api";
import { CITY_COORDS, requestDeviceLocation, reverseGeocode } from "../utils/location";
import { HERO_IMAGE } from "../utils/foodImages";

const GOOGLE_AUTH_URL = `${API_BASE_URL}/auth/google`;

const GOOGLE_ERROR_MESSAGES = {
  account_exists_link_required:
    "An account with this email already exists. Sign in with email and password instead.",
  email_not_verified:
    "Your Google account email is not verified.",
  invalid_audience:
    "Google token audience validation failed.",
  oauth_state_or_token_invalid:
    "Google sign-in session expired or failed validation. Please try again.",
  userinfo_failed:
    "Could not fetch your Google profile details.",
  account_conflict:
    "Could not complete account creation due to a conflict.",
};

export default function Auth({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [locLoading, setLocLoading] = useState(false);
  const [deviceCoords, setDeviceCoords] = useState(null);
  const [locNote, setLocNote] = useState("");
  const [error, setError] = useState("");
  const exchangedRef = useRef(false);

  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    city: "Delhi",
    delivery_address: "",
    diet: "veg",
    allergens: "",
    remember: (() => {
      const saved = window.localStorage.getItem(REMEMBER_KEY);
      return saved === null ? true : saved === "true";
    })(),
  });

  function update(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleDeviceLocation() {
    setLocLoading(true);
    setLocNote("");
    try {
      const coords = await requestDeviceLocation();
      setDeviceCoords(coords);
      const place = await reverseGeocode(coords.lat, coords.lng);
      if (place?.address) {
        setForm((prev) => ({
          ...prev,
          delivery_address: prev.delivery_address || place.address,
        }));
      }
      setLocNote(
        place?.city
          ? `Device location enabled (${place.city}).`
          : "Device location enabled for accurate delivery ETA."
      );
    } catch (err) {
      setLocNote(err.message);
    } finally {
      setLocLoading(false);
    }
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const authError = params.get("auth_error");

    if (authError) {
      setError(GOOGLE_ERROR_MESSAGES[authError] || "Google sign-in failed.");
      window.history.replaceState({}, document.title, "/");
      return;
    }

    if (!code || exchangedRef.current) return;
    exchangedRef.current = true;

    const rememberPreference = (() => {
      const saved = window.localStorage.getItem(REMEMBER_KEY);
      return saved === null ? true : saved === "true";
    })();

    setLoading(true);
    setError("");

    api
      .post("/auth/google/exchange", { code })
      .then((response) => {
        const token = response.data?.access_token;
        if (!token) throw new Error("No access token received");

        setAuthToken(token, rememberPreference);
        window.history.replaceState({}, document.title, "/");
        onLogin(token);
      })
      .catch((err) => {
        setError(
          err.response?.data?.detail || err.message || "Google sign-in failed"
        );
        window.history.replaceState({}, document.title, "/");
      })
      .finally(() => setLoading(false));
  }, [onLogin]);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      if (mode === "signup") {
        const fallbackCoords = CITY_COORDS[form.city] || null;
        await api.post("/auth/signup", {
          name: form.name,
          email: form.email,
          password: form.password,
          city: form.city,
          diet: form.diet,
          allergens: form.allergens
            .split(",")
            .map((a) => a.trim())
            .filter(Boolean),
          default_budget: 500,
          delivery_address: form.delivery_address,
          delivery_lat: deviceCoords?.lat ?? fallbackCoords?.lat ?? null,
          delivery_lng: deviceCoords?.lng ?? fallbackCoords?.lng ?? null,
        });
      }

      const body = new URLSearchParams();
      body.append("username", form.email);
      body.append("password", form.password);

      const response = await api.post("/auth/login", body, {
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
        },
      });

      const token = response.data.access_token;
      if (!token) throw new Error("No access token received");

      setAuthToken(token, form.remember);
      onLogin(token);
    } catch (err) {
      setError(err.response?.data?.detail || "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  function googleLogin() {
    window.localStorage.setItem(REMEMBER_KEY, String(form.remember));
    window.location.href = GOOGLE_AUTH_URL;
  }

  return (
    <div className="auth-page-split">
      <div className="auth-visual-panel">
        <img src={HERO_IMAGE} alt="Fresh Indian feast" className="auth-hero-img" />
        <div className="auth-visual-overlay">
          <div className="auth-brand light">
            <div className="auth-logo">
              <ChefHat size={24} />
            </div>
            <span>twiggy<span>.</span></span>
          </div>
          <div className="auth-visual-copy">
            <span className="eyebrow light">AI-POWERED FOOD ORDERING</span>
            <h2>
              Crave it. Ask Genie.<br />
              <span>Delivered hot.</span>
            </h2>
            <p>
              Real restaurants, allergy-safe filtering enforced on the server, live delivery tracking, and instant ordering in plain English.
            </p>
            <div className="auth-stat-row">
              <div>
                <strong>120+</strong>
                <span>Kitchens</span>
              </div>
              <div>
                <strong>3,000+</strong>
                <span>Dishes</span>
              </div>
              <div>
                <strong>6</strong>
                <span>Cities</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="auth-form-side">
        <div className="auth-card">
          <div className="auth-heading">
            <div className="auth-welcome-icon">
              <Sparkles size={16} />
              YOUR AI FOOD ASSISTANT
            </div>

            <h1>
              {mode === "login"
                ? <>Good food.<br /><span>Great to see you!</span></>
                : <>Let's get<br /><span>you started.</span></>}
            </h1>

            <p>
              {mode === "login"
                ? "Order safely with your saved dietary and allergen preferences."
                : "Create your account and let Genie find your cravings."}
            </p>
          </div>

          <button type="button" className="google-button" onClick={googleLogin} disabled={loading}>
            <svg width="19" height="19" viewBox="0 0 48 48">
              <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
              <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.74 7.17l7.28 5.65c4.25-3.92 7.5-9.73 7.5-17.29z" />
              <path fill="#FBBC05" d="M10.54 28.42A14.4 14.4 0 0 1 9.75 24c0-1.54.27-3.03.76-4.42l-7.98-6.2A23.9 23.9 0 0 0 0 24c0 3.86.92 7.5 2.53 10.62z" />
              <path fill="#34A853" d="M24 48c6.47 0 11.9-2.13 15.87-5.78l-7.28-5.65c-2.02 1.36-4.6 2.17-8.59 2.17-6.26 0-11.57-4.22-13.46-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
            </svg>
            Continue with Google
          </button>

          <div className="auth-divider">
            <span>OR CONTINUE WITH EMAIL</span>
          </div>

          <form onSubmit={handleSubmit}>
            {mode === "signup" && (
              <>
                <label>Full name</label>
                <div className="auth-input">
                  <User size={18} />
                  <input
                    required
                    minLength={2}
                    placeholder="Enter your name"
                    value={form.name}
                    onChange={(e) => update("name", e.target.value)}
                  />
                </div>

                <div className="auth-two-col">
                  <div>
                    <label>Delivery city</label>
                    <select
                      value={form.city}
                      onChange={(e) => update("city", e.target.value)}
                    >
                      {Object.keys(CITY_COORDS).map((city) => (
                        <option key={city} value={city}>{city}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label>Food preference</label>
                    <select
                      value={form.diet}
                      onChange={(e) => update("diet", e.target.value)}
                    >
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-vegetarian</option>
                    </select>
                  </div>
                </div>

                <label>Allergens to exclude (optional)</label>
                <div className="auth-input">
                  <Sparkles size={18} />
                  <input
                    placeholder="e.g. peanuts, dairy, shellfish"
                    value={form.allergens}
                    onChange={(e) => update("allergens", e.target.value)}
                  />
                </div>

                <label>Delivery address</label>
                <div className="auth-input">
                  <MapPin size={18} />
                  <input
                    required
                    minLength={3}
                    placeholder="House, street, area"
                    value={form.delivery_address}
                    onChange={(e) => update("delivery_address", e.target.value)}
                  />
                </div>

                <button
                  type="button"
                  className={`auth-loc-btn ${deviceCoords ? "enabled" : ""}`}
                  onClick={handleDeviceLocation}
                  disabled={locLoading}
                >
                  {locLoading ? (
                    <Loader2 size={15} className="spin" />
                  ) : deviceCoords ? (
                    <CheckCircle2 size={15} />
                  ) : (
                    <LocateFixed size={15} />
                  )}
                  {deviceCoords
                    ? "Device location enabled"
                    : "Allow device location for live ETA"}
                </button>
                {locNote && <small className="auth-loc-note">{locNote}</small>}
              </>
            )}

            <label>Email address</label>
            <div className="auth-input">
              <Mail size={18} />
              <input
                type="email"
                required
                placeholder="you@example.com"
                value={form.email}
                onChange={(e) => update("email", e.target.value)}
              />
            </div>

            <label>Password</label>
            <div className="auth-input">
              <Lock size={18} />
              <input
                type={showPassword ? "text" : "password"}
                required
                minLength={mode === "signup" ? 8 : 1}
                placeholder={mode === "signup" ? "At least 8 characters" : "Enter your password"}
                value={form.password}
                onChange={(e) => update("password", e.target.value)}
              />
              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>

            {mode === "login" && (
              <div className="auth-options">
                <label className="remember-option">
                  <input
                    type="checkbox"
                    checked={form.remember}
                    onChange={(e) => update("remember", e.target.checked)}
                  />
                  Remember me
                </label>
              </div>
            )}

            {error && <div className="auth-error">{error}</div>}

            <button type="submit" className="auth-submit" disabled={loading}>
              {loading ? "Please wait..." : (
                <>
                  {mode === "login" ? "Sign in" : "Create account"}
                  <ArrowRight size={18} />
                </>
              )}
            </button>
          </form>

          <div className="auth-switch">
            {mode === "login" ? "New to Twiggy?" : "Already have an account?"}
            <button
              type="button"
              onClick={() => {
                setMode(mode === "login" ? "signup" : "login");
                setError("");
              }}
            >
              {mode === "login" ? "Create account" : "Sign in"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
