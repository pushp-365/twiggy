
import { Star, Clock, ArrowUpRight } from "lucide-react";

export default function RestaurantCard({ restaurant, onClick }) {
  return (
    <article className="restaurant-card" onClick={onClick} role="button" tabIndex="0" onKeyDown={(event) => event.key === "Enter" && onClick()}>
      <div className="restaurant-image">
        <div className="restaurant-placeholder">
          <span>🍽️</span>
        </div>

        <span className="cuisine-tag">
          {restaurant.cuisine || "Restaurant"}
        </span>
      </div>

      <div className="restaurant-details">
        <div className="restaurant-heading">
          <h3>{restaurant.name}</h3>
          <ArrowUpRight size={17} />
        </div>

        <div className="restaurant-meta">
          <span><Star size={14} /> {restaurant.rating ?? "N/A"}</span>
          <span><Clock size={14} /> {restaurant.estimated_delivery_minutes ? `${restaurant.estimated_delivery_minutes} min` : "ETA unavailable"}</span>
          <span className="price-range">
            {Number.isFinite(restaurant.minimum_price) && Number.isFinite(restaurant.maximum_price)
              ? `Price ₹${restaurant.minimum_price}–₹${restaurant.maximum_price}`
              : `Price ${"₹".repeat(restaurant.price_band || 1)}`}
          </span>
        </div>

        <button className="menu-button" onClick={onClick}>
          Explore menu
        </button>
      </div>
    </article>
  );
}
