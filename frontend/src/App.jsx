import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  Clock,
  Flame,
  MapPin,
  Sparkles,
  Star,
  Utensils,
  X,
} from "lucide-react";
import api, { clearAuthToken, getAuthToken } from "./services/api";
import Sidebar from "./components/Sidebar";
import Header from "./components/Header";
import RestaurantCard from "./components/RestaurantCard";
import CartPanel from "./components/CartPanel";
import Auth from "./components/Auth";
import GenieChat from "./components/GenieChat";
import OrdersView, {
  ACTIVE_STATUSES,
  ActiveOrderBanner,
} from "./components/OrdersView";
import SettingsView from "./components/SettingsView";
import DeliveryMapPicker from "./components/DeliveryMapPicker";
import ActivityView from "./components/ActivityView";
import AboutView from "./components/AboutView";
import {
  CUISINE_CARDS,
  HERO_IMAGE,
  getCuisineImage,
  getDishImage,
} from "./utils/foodImages";
import "./App.css";

const messageFor = (error, fallback) =>
  error.response?.data?.detail || error.message || fallback;

const dietLabels = {
  veg: "Vegetarian",
  eggetarian: "Eggetarian",
  nonveg: "Non-vegetarian",
  jain: "Jain",
};

function Notice({ notice, onClose }) {
  if (!notice) return null;
  return (
    <div
      className={`notice ${notice.kind === "error" ? "error-notice" : "success-notice"}`}
    >
      <span>{notice.text}</span>
      <button type="button" onClick={onClose} aria-label="Dismiss notification">
        ×
      </button>
    </div>
  );
}

function FoodMark({ vegType }) {
  return (
    <span
      className={`fssai-mark ${vegType}`}
      title={vegType === "veg" ? "Vegetarian" : vegType === "egg" ? "Contains egg" : "Non-vegetarian"}
    >
      <span className="fssai-dot" />
    </span>
  );
}

function SpiceFlames({ level = 0 }) {
  const count = Math.max(0, Math.min(5, Number(level) || 0));
  if (count === 0) return <span className="mild-label">No spice</span>;
  return (
    <span className="spice-flames" title={`Spice level ${count} of 5`}>
      {Array.from({ length: count }).map((_, i) => (
        <Flame key={i} size={11} fill="currentColor" />
      ))}
    </span>
  );
}

function DishCard({ dish, cuisine, onAdd, busy }) {
  const thumb = getDishImage(dish.name, cuisine);
  return (
    <article className="dish-card-v2">
      <div className="dish-thumb-wrap">
        <img src={thumb} alt={dish.name} className="dish-thumb" loading="lazy" />
        {dish.jain_friendly && <span className="dish-jain-corner">Jain</span>}
      </div>

      <div className="dish-info-col">
        <div className="dish-title">
          <FoodMark vegType={dish.veg_type} />
          <h3>{dish.name}</h3>
        </div>
        <div className="dish-meta-row">
          <span className="rating-inline">
            <Star size={12} fill="currentColor" /> {dish.rating ?? "New"}
          </span>
          <SpiceFlames level={dish.spice_level} />
          <span>
            <Clock size={11} />{" "}
            {dish.delivery_eta?.estimated_delivery_minutes != null
              ? `${dish.delivery_eta.estimated_delivery_minutes} min`
              : `${dish.prep_minutes} min prep`}
          </span>
        </div>
        {dish.allergens?.length > 0 && (
          <small className="dish-allergens">
            Contains: {dish.allergens.join(", ")}
          </small>
        )}
        <div className="dish-bottom-row">
          <strong className="dish-price">₹{dish.price}</strong>
          <button type="button" className="add-dish-btn" onClick={() => onAdd(dish)} disabled={busy}>
            {busy ? "Adding…" : "ADD +"}
          </button>
        </div>
      </div>
    </article>
  );
}

function Filters({ filters, setFilters, profile }) {
  const update = (name, value) =>
    setFilters((previous) => ({ ...previous, [name]: value }));
  const hasActive =
    Boolean(filters.cuisine) ||
    Boolean(filters.city) ||
    Boolean(filters.min_rating) ||
    Boolean(filters.max_price) ||
    Boolean(filters.max_eta) ||
    Boolean(filters.price_band) ||
    !filters.nearbyOnly;
  return (
    <section className="filters" aria-label="Restaurant filters">
      <select
        value={filters.nearbyOnly ? "nearby" : "all"}
        onChange={(e) => update("nearbyOnly", e.target.value === "nearby")}
      >
        <option value="nearby">Nearby (≤ 50 km)</option>
        <option value="all">All cities</option>
      </select>
      <select
        value={filters.cuisine}
        onChange={(e) => update("cuisine", e.target.value)}
      >
        <option value="">All cuisines</option>
        {CUISINE_CARDS.map((c) => (
          <option key={c.name} value={c.name}>
            {c.name}
          </option>
        ))}
      </select>
      <input
        value={filters.city}
        onChange={(e) => update("city", e.target.value)}
        placeholder={profile?.city || "Filter city"}
      />
      <select
        value={filters.min_rating}
        onChange={(e) => update("min_rating", e.target.value)}
      >
        <option value="">Any rating</option>
        <option value="3.5">3.5+</option>
        <option value="4">4.0+</option>
        <option value="4.5">4.5+</option>
      </select>
      <select
        value={filters.max_price}
        onChange={(e) => update("max_price", e.target.value)}
      >
        <option value="">Any price</option>
        <option value="200">Under ₹200</option>
        <option value="300">Under ₹300</option>
        <option value="500">Under ₹500</option>
      </select>
      <select
        value={filters.max_eta}
        onChange={(e) => update("max_eta", e.target.value)}
      >
        <option value="">Any ETA</option>
        <option value="25">≤ 25 min</option>
        <option value="30">≤ 30 min</option>
        <option value="45">≤ 45 min</option>
      </select>
      {hasActive && (
        <button
          type="button"
          className="clear-filters-btn"
          onClick={() =>
            setFilters({
              cuisine: "",
              city: "",
              min_rating: "",
              max_price: "",
              max_eta: "",
              price_band: "",
              nearbyOnly: true,
            })
          }
        >
          Clear
        </button>
      )}
    </section>
  );
}

export default function App() {
  const [token, setToken] = useState(getAuthToken());
  const [profile, setProfile] = useState(null);
  const [restaurants, setRestaurants] = useState([]);
  const [cart, setCart] = useState(null);
  const [orders, setOrders] = useState([]);
  const [menu, setMenu] = useState([]);
  const [menuRestaurant, setMenuRestaurant] = useState(null);
  const [menuSearch, setMenuSearch] = useState("");
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState({
    cuisine: "",
    city: "",
    min_rating: "",
    max_price: "",
    max_eta: "",
    price_band: "",
    nearbyOnly: true,
  });
  const [nearbyFallback, setNearbyFallback] = useState(false);
  const [notice, setNotice] = useState(null);
  const [loading, setLoading] = useState(false);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [cancellingId, setCancellingId] = useState(null);
  const [clearingHistory, setClearingHistory] = useState(false);
  const [saving, setSaving] = useState(false);
  const [busyDish, setBusyDish] = useState("");
  const [cartOpen, setCartOpen] = useState(false);
  const [mapPickerOpen, setMapPickerOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const [hvConfirmed, setHvConfirmed] = useState(false);
  const [placing, setPlacing] = useState(false);

  const navigate = useNavigate();
  const location = useLocation();
  const restaurantId = location.pathname.match(/^\/restaurants\/([^/]+)$/)?.[1];

  const flash = useCallback((text, kind = "success") => setNotice({ text, kind }), []);

  const loadCart = useCallback(async () => {
    const response = await api.get("/cart/");
    setCart(response.data);
  }, []);

  const loadOrders = useCallback(async () => {
    setOrdersLoading(true);
    try {
      const response = await api.get("/orders");
      setOrders(response.data);
    } catch (error) {
      flash(messageFor(error, "Could not load orders."), "error");
    } finally {
      setOrdersLoading(false);
    }
  }, [flash]);

  const loadRestaurants = useCallback(async () => {
    setLoading(true);
    try {
      const hasCoords = profile?.delivery_lat != null && profile?.delivery_lng != null;
      const shouldFilterNearby = filters.nearbyOnly && !filters.city.trim();
      const baseParams = {
        search: search || undefined,
        cuisine: filters.cuisine || undefined,
        city: filters.city || undefined,
        min_rating: filters.min_rating || undefined,
        max_price: filters.max_price || undefined,
        max_eta: filters.max_eta || undefined,
        price_band: filters.price_band || undefined,
        is_open: true,
      };

      const params = shouldFilterNearby
        ? hasCoords
          ? { ...baseParams, max_distance_km: 50 }
          : { ...baseParams, city: profile?.city || undefined }
        : baseParams;

      const response = await api.get("/restaurants", { params });
      let list = response.data || [];
      let fallback = false;

      // If no partner kitchens exist within 50 km, show the closest available kitchens (nearest-first).
      if (shouldFilterNearby && list.length === 0) {
        const fallbackResp = await api.get("/restaurants", { params: baseParams });
        list = (fallbackResp.data || []).slice(0, 12);
        fallback = list.length > 0;
      }

      setNearbyFallback(fallback);
      setRestaurants(list);
    } catch (error) {
      flash(messageFor(error, "Could not load restaurants."), "error");
    } finally {
      setLoading(false);
    }
  }, [search, filters, profile?.delivery_lat, profile?.delivery_lng, profile?.city, flash]);

  useEffect(() => {
    if (!token) return;
    Promise.all([api.get("/auth/me"), loadCart(), loadOrders()])
      .then(([me]) => setProfile(me.data))
      .catch((error) => flash(messageFor(error, "Could not load your account."), "error"));
  }, [token, loadCart, loadOrders, flash]);

  useEffect(() => {
    if (token && profile) loadRestaurants();
  }, [token, profile, loadRestaurants]);

  useEffect(() => {
    if (!token || !restaurantId) {
      setMenu([]);
      setMenuRestaurant(null);
      return;
    }
    api
      .get(`/restaurants/${restaurantId}/menu`, {
        params: { search: menuSearch || undefined },
      })
      .then((response) => {
        setMenu(response.data.menu);
        setMenuRestaurant(response.data.restaurant);
      })
      .catch((error) => flash(messageFor(error, "Could not load this menu."), "error"));
  }, [token, restaurantId, menuSearch, flash]);

  // Auto-poll live orders whenever on Orders/Activity OR while an active order exists!
  const hasActiveOrder = useMemo(
    () => orders.some((o) => ACTIVE_STATUSES.has(o.status)),
    [orders]
  );
  const latestActiveOrder = useMemo(
    () => orders.find((o) => ACTIVE_STATUSES.has(o.status)) || null,
    [orders]
  );

  useEffect(() => {
    if (!token) return;
    const onOrdersPage =
      location.pathname.startsWith("/orders") ||
      location.pathname.startsWith("/activity");
    if (onOrdersPage) {
      loadOrders();
    }
    if (!onOrdersPage && !hasActiveOrder) return;
    const timer = setInterval(loadOrders, 4500);
    return () => clearInterval(timer);
  }, [token, location.pathname, hasActiveOrder, loadOrders]);

  useEffect(() => {
    const expired = () => {
      setToken(null);
      setProfile(null);
      flash("Your session expired. Please sign in again.", "error");
    };
    window.addEventListener("twiggy:auth-expired", expired);
    return () => window.removeEventListener("twiggy:auth-expired", expired);
  }, [flash]);

  const addToCart = async (dish) => {
    setBusyDish(dish.id);
    try {
      const response = await api.post("/cart/add", { dish_id: dish.id, quantity: 1 });
      setCart(response.data.cart);
      flash(`${dish.name} added to your cart.`);
    } catch (error) {
      flash(messageFor(error, "Could not add this dish."), "error");
    } finally {
      setBusyDish("");
    }
  };

  const updateCart = async (dishId, quantity) => {
    try {
      const response = await api.patch(`/cart/update/${dishId}`, { quantity });
      setCart(response.data.cart);
    } catch (error) {
      flash(messageFor(error, "Could not update your cart."), "error");
    }
  };

  const removeFromCart = async (dishId) => {
    try {
      const response = await api.delete(`/cart/remove/${dishId}`);
      setCart(response.data.cart);
    } catch (error) {
      flash(messageFor(error, "Could not remove this item."), "error");
    }
  };

  const clearCart = async () => {
    if (!window.confirm("Clear every item from your cart?")) return;
    try {
      const response = await api.delete("/cart/clear");
      setCart(response.data.cart);
      flash("Cart cleared.");
    } catch (error) {
      flash(messageFor(error, "Could not clear the cart."), "error");
    }
  };

  const previewOrder = async () => {
    try {
      const response = await api.post("/orders/preview");
      setPreview(response.data);
      setHvConfirmed(false);
    } catch (error) {
      flash(messageFor(error, "Could not preview your order."), "error");
    }
  };

  const placeOrder = async () => {
    if (!preview?.confirmation_id) return;
    if (preview.high_value_confirmation_required && !hvConfirmed) {
      flash("Please tick the high-value confirmation box first.", "error");
      return;
    }
    setPlacing(true);
    try {
      const response = await api.post("/orders/place", {
        confirmation_id: preview.confirmation_id,
        confirm_high_value: hvConfirmed,
      });
      setPreview(null);
      setHvConfirmed(false);
      await Promise.all([loadCart(), loadOrders()]);
      flash(`Order #${response.data.order_id} placed! Watch live tracking below.`);
      navigate("/orders");
    } catch (error) {
      flash(messageFor(error, "Could not place your order."), "error");
    } finally {
      setPlacing(false);
    }
  };

  const cancelOrder = async (orderId) => {
    if (!window.confirm(`Cancel Order #${orderId}?`)) return;
    setCancellingId(orderId);
    try {
      await api.post(`/orders/${orderId}/cancel`);
      await loadOrders();
      flash(`Order #${orderId} cancelled.`);
    } catch (error) {
      flash(messageFor(error, "Could not cancel this order."), "error");
    } finally {
      setCancellingId(null);
    }
  };

  const clearOrderHistory = async () => {
    const pastCount = orders.filter((o) => !ACTIVE_STATUSES.has(o.status)).length;
    if (pastCount === 0) return;
    if (
      !window.confirm(
        `Clear ${pastCount} past order(s) from history? Active orders won't be affected.`
      )
    ) {
      return;
    }
    setClearingHistory(true);
    try {
      const response = await api.delete("/orders/history");
      await loadOrders();
      flash(response.data?.message || "Order history cleared.");
    } catch (error) {
      flash(messageFor(error, "Could not clear order history."), "error");
    } finally {
      setClearingHistory(false);
    }
  };

  const deletePastOrder = async (orderId) => {
    if (!window.confirm(`Remove Order #${orderId} from your history?`)) return;
    try {
      await api.delete(`/orders/${orderId}`);
      await loadOrders();
      flash(`Order #${orderId} removed from history.`);
    } catch (error) {
      flash(messageFor(error, "Could not remove this order."), "error");
    }
  };

  const saveProfile = async (changes, { rethrow = false, successMessage } = {}) => {
    setSaving(true);
    try {
      const response = await api.patch("/auth/me", changes);
      setProfile(response.data);
      await Promise.all([loadCart(), loadRestaurants()]);
      flash(
        successMessage ||
          "Profile saved. Menus, ETA, and Genie now respect your updated settings."
      );
      return response.data;
    } catch (error) {
      flash(messageFor(error, "Could not save your profile."), "error");
      if (rethrow) throw error;
      return null;
    } finally {
      setSaving(false);
    }
  };

  const handleHeaderLocation = async (payload) => {
    const updates = {
      delivery_lat: payload.lat,
      delivery_lng: payload.lng,
    };
    if (payload.city) updates.city = payload.city;
    if (payload.address && !profile?.delivery_address) {
      updates.delivery_address = payload.address;
    }
    const label = payload.city ? ` (${payload.city})` : "";
    await saveProfile(updates, {
      rethrow: true,
      successMessage: `Live location updated in your account${label}. ETAs refreshed.`,
    });
  };

  const handleSaveDeliveryLocation = async (payload) => {
    await saveProfile(payload, {
      rethrow: true,
      successMessage: `Delivery location saved: ${payload.city}. ETAs updated.`,
    });
  };

  const selectCuisineCard = (cuisineName) => {
    setFilters((prev) => ({
      ...prev,
      cuisine: prev.cuisine === cuisineName ? "" : cuisineName,
    }));
    navigate("/restaurants");
  };

  const logout = () => {
    clearAuthToken();
    setToken(null);
    setProfile(null);
    setCart(null);
    setOrders([]);
    navigate("/");
  };

  const page = useMemo(() => location.pathname.split("/")[1] || "overview", [location.pathname]);

  if (!token) return <Auth onLogin={setToken} />;

  const showRestaurants = page === "restaurants" && !restaurantId;

  return (
    <div className="app-layout">
      <Sidebar profile={profile} onLogout={logout} />

      <main className={`main-content ${page === "genie" ? "genie-mode" : ""}`}>
        <Header
          profile={profile}
          search={search}
          onSearch={setSearch}
          onSearchSubmit={() => {
            if (page !== "restaurants") navigate("/restaurants");
          }}
          onLocationDetected={handleHeaderLocation}
          onLocationError={(msg) => flash(msg, "error")}
          onOpenMapPicker={() => setMapPickerOpen(true)}
        />
        <Notice notice={notice} onClose={() => setNotice(null)} />

        {/* Show live order banner on non-orders pages whenever food is on the way */}
        {page !== "orders" && page !== "activity" && latestActiveOrder && (
          <ActiveOrderBanner order={latestActiveOrder} />
        )}

        {page === "overview" && (
          <>
            {/* Editorial Food Hero Banner */}
            <section className="hero-banner">
              <img src={HERO_IMAGE} alt="Fresh delicious food spread" className="hero-bg-img" />
              <div className="hero-scrim" />
              <div className="hero-content">
                <span className="hero-eyebrow">
                  <Sparkles size={13} /> SAFE · PERSONALIZED · FAST
                </span>
                <h1>
                  Good food. <span>Great mood.</span>
                </h1>
                <p>
                  Showing open kitchens matching your{" "}
                  <strong>{dietLabels[profile?.diet]?.toLowerCase() || "saved"}</strong> diet
                  {profile?.allergens?.length
                    ? ` without ${profile.allergens.join(", ")}`
                    : ""}
                  .
                </p>
                <div className="hero-actions">
                  <Link className="hero-primary-btn" to="/genie">
                    <Sparkles size={16} /> Order with Genie AI
                  </Link>
                  <Link className="hero-secondary-btn" to="/restaurants">
                    Browse kitchens
                  </Link>
                </div>
              </div>
            </section>

            {/* Visual Cuisine Strip */}
            <section className="cuisine-strip-section">
              <div className="section-heading">
                <div>
                  <span className="eyebrow">WHAT'S ON YOUR MIND?</span>
                  <h2>Explore by cuisine</h2>
                </div>
              </div>
              <div className="cuisine-scroll-grid">
                {CUISINE_CARDS.map((c) => (
                  <button
                    type="button"
                    key={c.name}
                    className={`cuisine-photo-card ${filters.cuisine === c.name ? "active" : ""}`}
                    onClick={() => selectCuisineCard(c.name)}
                  >
                    <div className="cuisine-img-ring">
                      <img src={c.image} alt={c.name} loading="lazy" />
                    </div>
                    <strong>{c.name}</strong>
                    <small>{c.tagline}</small>
                  </button>
                ))}
              </div>
            </section>

            {/* Top Restaurants */}
            <section className="restaurants-section">
              <div className="section-heading">
                <div>
                  <span className="eyebrow">
                    {nearbyFallback
                      ? "CLOSEST AVAILABLE KITCHENS"
                      : `NEAR ${profile?.city?.toUpperCase() || "YOU"}`}
                  </span>
                  <h2>
                    {nearbyFallback ? "Nearest partner restaurants" : "Open restaurants near you"}
                  </h2>
                </div>
                <Link className="view-all-link" to="/restaurants">
                  View all ({restaurants.length})
                </Link>
              </div>
              {nearbyFallback && restaurants[0] && (
                <div className="nearby-fallback-banner">
                  <MapPin size={15} />
                  <span>
                    No partner kitchens within 50 km of <strong>{profile?.city || "your location"}</strong>. Showing the closest kitchens starting in <strong>{restaurants[0].city}</strong>
                    {restaurants[0].distance_km != null
                      ? ` (~${Math.round(restaurants[0].distance_km)} km away)`
                      : ""}
                    .
                  </span>
                  <button type="button" onClick={() => setMapPickerOpen(true)}>
                    Choose city on map
                  </button>
                </div>
              )}
              {loading ? (
                <p className="muted">Loading restaurants…</p>
              ) : (
                <div className="restaurant-grid">
                  {restaurants.slice(0, 6).map((restaurant) => (
                    <RestaurantCard
                      key={restaurant.id}
                      restaurant={restaurant}
                      onClick={() => navigate(`/restaurants/${restaurant.id}`)}
                    />
                  ))}
                </div>
              )}
            </section>
          </>
        )}

        {showRestaurants && (
          <section className="page-section">
            <div className="section-heading">
              <div>
                <span className="eyebrow">DISCOVER</span>
                <h2>
                  {filters.cuisine
                    ? `${filters.cuisine} kitchens`
                    : filters.nearbyOnly && !filters.city
                      ? nearbyFallback
                        ? "Nearest partner kitchens"
                        : `Restaurants near ${profile?.city || "you"}`
                      : "All open restaurants"}
                </h2>
              </div>
              <span className="restaurant-count">{restaurants.length} matches</span>
            </div>
            <Filters filters={filters} setFilters={setFilters} profile={profile} />
            {nearbyFallback && restaurants[0] && (
              <div className="nearby-fallback-banner">
                <MapPin size={15} />
                <span>
                  No partner kitchens within 50 km of <strong>{profile?.city || "your location"}</strong>. Showing the 12 closest kitchens starting in <strong>{restaurants[0].city}</strong>.
                </span>
                <button type="button" onClick={() => setMapPickerOpen(true)}>
                  Choose city on map
                </button>
              </div>
            )}
            {loading ? (
              <p className="muted">Loading restaurants…</p>
            ) : restaurants.length ? (
              <div className="restaurant-grid">
                {restaurants.map((restaurant) => (
                  <RestaurantCard
                    key={restaurant.id}
                    restaurant={restaurant}
                    onClick={() => navigate(`/restaurants/${restaurant.id}`)}
                  />
                ))}
              </div>
            ) : (
              <div className="empty-state">
                <h3>No restaurants match these filters</h3>
                <p>Try clearing a filter or broadening your city/ETA limit.</p>
              </div>
            )}
          </section>
        )}

        {restaurantId && (
          <section className="menu-section">
            <div className="menu-hero">
              <img
                src={getCuisineImage(menuRestaurant?.cuisine)}
                alt={menuRestaurant?.name || "Restaurant"}
                className="menu-hero-img"
              />
              <div className="menu-hero-scrim" />
              <div className="menu-hero-content">
                <button
                  type="button"
                  className="menu-back-btn"
                  onClick={() => navigate("/restaurants")}
                >
                  ← All restaurants
                </button>
                <span className="hero-eyebrow">{menuRestaurant?.cuisine || "SAFE MENU"}</span>
                <h2>{menuRestaurant?.name || "Loading menu…"}</h2>
                <div className="menu-hero-meta">
                  {menuRestaurant?.rating != null && (
                    <span className="rating-overlay static">
                      <Star size={12} fill="currentColor" /> {menuRestaurant.rating}
                    </span>
                  )}
                  <span>
                    <MapPin size={13} /> {menuRestaurant?.city}
                    {menuRestaurant?.distance_km != null && ` · ${menuRestaurant.distance_km} km`}
                  </span>
                  {menuRestaurant?.open_hours && (
                    <span>
                      <Clock size={13} /> {menuRestaurant.open_hours}
                    </span>
                  )}
                </div>
              </div>
            </div>

            <div className="menu-search-bar">
              <input
                value={menuSearch}
                onChange={(e) => setMenuSearch(e.target.value)}
                placeholder="Search dishes in this menu…"
              />
              <span className="restaurant-count">{menu.length} safe dishes</span>
            </div>

            {!menuRestaurant ? (
              <p className="muted">Loading menu…</p>
            ) : menu.length ? (
              <div className="dish-grid-v2">
                {menu.map((dish) => (
                  <DishCard
                    key={dish.id}
                    dish={dish}
                    cuisine={menuRestaurant.cuisine}
                    onAdd={addToCart}
                    busy={busyDish === dish.id}
                  />
                ))}
              </div>
            ) : (
              <div className="empty-state">
                <h3>No suitable dishes</h3>
                <p>Update your dietary or allergen settings to see other options.</p>
              </div>
            )}
          </section>
        )}

        {page === "genie" && (
          <GenieChat
            profile={profile}
            activeOrderId={latestActiveOrder?.order_id || null}
            onCartChange={setCart}
            onOrderPlaced={(order) => {
              flash(`Order #${order.order_id} placed! Live updates will appear in chat.`);
              Promise.all([loadCart(), loadOrders()]);
            }}
            onOrderUpdate={() => loadOrders()}
            onAddDish={addToCart}
            busyDish={busyDish}
          />
        )}

        {page === "orders" && (
          <OrdersView
            orders={orders}
            loading={ordersLoading}
            onRefresh={loadOrders}
            onCancel={cancelOrder}
            onClearHistory={clearOrderHistory}
            onDeleteOrder={deletePastOrder}
            clearingHistory={clearingHistory}
            cancellingId={cancellingId}
          />
        )}

        {page === "activity" && (
          <ActivityView
            orders={orders}
            cart={cart}
            profile={profile}
            loading={ordersLoading}
            onRefresh={loadOrders}
          />
        )}

        {page === "settings" && (
          <SettingsView
            profile={profile}
            onSave={saveProfile}
            saving={saving}
            onLogout={logout}
            onOpenMapPicker={() => setMapPickerOpen(true)}
          />
        )}

        {page === "about" && <AboutView />}

        {!["overview", "restaurants", "genie", "orders", "activity", "settings", "about"].includes(page) && (
          <div className="empty-state">
            <h3>Page not found</h3>
            <Link className="primary-link" to="/">Return home</Link>
          </div>
        )}

        {page !== "genie" && (
          <footer>
            <Utensils size={15} /> Twiggy Genie · Fresh food ordering powered by Groq &amp; MCP
          </footer>
        )}
      </main>

      <CartPanel
        cart={cart}
        isOpen={cartOpen}
        onOpen={() => {
          setCartOpen(true);
          loadCart();
        }}
        onClose={() => setCartOpen(false)}
        onUpdate={updateCart}
        onRemove={removeFromCart}
        onClear={clearCart}
        onCheckout={previewOrder}
      />

      <DeliveryMapPicker
        isOpen={mapPickerOpen}
        onClose={() => setMapPickerOpen(false)}
        initialLat={profile?.delivery_lat}
        initialLng={profile?.delivery_lng}
        initialCity={profile?.city}
        initialAddress={profile?.delivery_address}
        onConfirm={handleSaveDeliveryLocation}
      />

      {preview && (
        <div className="modal-backdrop" role="presentation">
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label="Confirm your order"
          >
            <button
              type="button"
              className="modal-close"
              onClick={() => setPreview(null)}
              aria-label="Close preview"
            >
              <X size={18} />
            </button>
            <span className="eyebrow">ORDER PREVIEW</span>
            <h2>Review before ordering</h2>
            <p>
              <strong>{preview.restaurant_name}</strong> · {preview.delivery_address}
            </p>
            <div className="preview-items">
              {preview.items.map((item) => (
                <div key={item.dish_id}>
                  <span>
                    {item.quantity}× {item.dish_name}
                  </span>
                  <strong>₹{item.subtotal}</strong>
                </div>
              ))}
            </div>
            <div className="eta-grid">
              <span>
                Preparation <strong>{preview.preparation_minutes} min</strong>
              </span>
              <span>
                Travel{" "}
                <strong>
                  {preview.travel_minutes != null
                    ? `${preview.travel_minutes} min`
                    : "Enable GPS"}
                </strong>
              </span>
              <span>
                Delivery ETA{" "}
                <strong>
                  {preview.estimated_delivery_minutes != null
                    ? `${preview.estimated_delivery_minutes} min`
                    : "Enable GPS"}
                </strong>
              </span>
            </div>
            {preview.distance_km != null && (
              <p className="muted">Estimated road distance: {preview.distance_km} km</p>
            )}
            <div className="cart-total">
              <span>Subtotal</span>
              <strong>₹{preview.subtotal}</strong>
            </div>
            {preview.high_value_confirmation_required && (
              <label className="hv-confirm-box">
                <input
                  type="checkbox"
                  checked={hvConfirmed}
                  onChange={(e) => setHvConfirmed(e.target.checked)}
                />
                <span>
                  <AlertTriangle size={14} /> I confirm placing this high-value order exceeding ₹2,000 (₹{preview.subtotal}).
                </span>
              </label>
            )}
            <button
              type="button"
              className="checkout-button"
              onClick={placeOrder}
              disabled={
                placing ||
                (preview.high_value_confirmation_required && !hvConfirmed)
              }
            >
              {placing ? "Placing order…" : "Confirm and place order"}
            </button>
          </section>
        </div>
      )}
    </div>
  );
}
