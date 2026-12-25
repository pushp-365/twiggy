import { Star, Clock, ArrowUpRight, MapPin } from "lucide-react";
import { getCuisineImage } from "../utils/foodImages";

export default function RestaurantCard({ restaurant, onClick }) {
  const imageSrc = getCuisineImage(restaurant.cuisine);
  const distLabel =
    restaurant.distance_km != null
      ? restaurant.distance_km >= 100
        ? `${Math.round(restaurant.distance_km).toLocaleString("en-IN")} km`
        : `${restaurant.distance_km.toFixed(1)} km`
      : null;

  const etaLabel =
    restaurant.estimated_delivery_minutes == null
      ? "Enable location"
      : restaurant.estimated_delivery_minutes > 180
        ? "Far away"
        : `${restaurant.estimated_delivery_minutes} min`;

  return (
    <article
      className="restaurant-card"
      onClick={onClick}
      role="button"
      tabIndex={0}
      onKeyDown={(event) => event.key === "Enter" && onClick()}
    >
      <div className="restaurant-image">
        <img
          src={imageSrc}
          alt={`${restaurant.name} — ${restaurant.cuisine}`}
          className="restaurant-photo"
          loading="lazy"
        />
        <div className="restaurant-photo-scrim" />

        <span className={`open-badge ${restaurant.is_open ? "open" : "closed"}`}>
          {restaurant.is_open ? "Open now" : "Closed"}
        </span>

        <span className="rating-overlay">
          <Star size={12} fill="currentColor" /> {restaurant.rating ?? "New"}
        </span>

        <span className="cuisine-tag">
          {restaurant.cuisine || "Kitchen"}
        </span>
      </div>

      <div className="restaurant-details">
        <div className="restaurant-heading">
          <h3>{restaurant.name}</h3>
          <ArrowUpRight size={17} />
        </div>

        <div className="restaurant-sub">
          <MapPin size={12} /> {restaurant.city}
          {distLabel && ` · ${distLabel}`}
        </div>

        <div className="restaurant-meta">
          <span className="eta-pill">
            <Clock size={12} /> {etaLabel}
          </span>
          <span className="price-range">
            {Number.isFinite(restaurant.minimum_price) && Number.isFinite(restaurant.maximum_price)
              ? `₹${restaurant.minimum_price}–₹${restaurant.maximum_price}`
              : "₹".repeat(restaurant.price_band || 1)}
          </span>
        </div>

        <button
          type="button"
          className="menu-button"
          onClick={(e) => {
            e.stopPropagation();
            onClick();
          }}
        >
          Explore menu
          {restaurant.safe_dish_count > 0 && ` · ${restaurant.safe_dish_count} dishes`}
        </button>
      </div>
    </article>
  );
}
