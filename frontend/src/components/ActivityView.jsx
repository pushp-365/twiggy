import {
  Bike,
  CheckCircle2,
  Clock,
  Flame,
  MapPin,
  PackageCheck,
  ReceiptText,
  RefreshCw,
  ShieldCheck,
  ShoppingBag,
  XCircle,
} from "lucide-react";
import { Link } from "react-router-dom";

const STATUS_META = {
  PLACED: { label: "Order placed", icon: ReceiptText, tone: "orange" },
  ACCEPTED: { label: "Accepted by kitchen", icon: CheckCircle2, tone: "green" },
  PREPARING: { label: "Preparing your food", icon: Flame, tone: "amber" },
  OUT_FOR_DELIVERY: { label: "Out for delivery", icon: Bike, tone: "blue" },
  DELIVERED: { label: "Delivered", icon: PackageCheck, tone: "green" },
  CANCELLED: { label: "Cancelled", icon: XCircle, tone: "red" },
};

export default function ActivityView({ orders = [], cart, profile, loading, onRefresh }) {
  // Build a distinct chronological account activity feed instead of duplicating OrdersView cards.
  const events = [];

  if (cart?.total_items > 0) {
    events.push({
      id: "cart-active",
      time: new Date().toISOString(),
      icon: ShoppingBag,
      tone: "orange",
      title: `Cart updated (${cart.total_items} item${cart.total_items === 1 ? "" : "s"})`,
      detail: `${cart.restaurant_name || "Kitchen"} · Subtotal ₹${cart.subtotal}`,
      to: "/restaurants",
      action: "Continue browsing",
    });
  }

  for (const order of orders) {
    const meta = STATUS_META[order.status] || STATUS_META.PLACED;
    events.push({
      id: `ord-${order.order_id}`,
      time: order.updated_at || order.created_at,
      icon: meta.icon,
      tone: meta.tone,
      title: `Order #${order.order_id} · ${meta.label}`,
      detail: `${order.restaurant_name || "Kitchen"} · ₹${order.total_amount} · ${order.items
        .map((it) => `${it.quantity}× ${it.dish_name}`)
        .join(", ")}`,
      to: "/orders",
      action: "View order",
    });
  }

  if (profile) {
    events.push({
      id: "safety-profile",
      time: null,
      icon: ShieldCheck,
      tone: "green",
      title: `Safety profile active (${profile.diet})`,
      detail: profile.allergens?.length
        ? `Blocking allergens: ${profile.allergens.join(", ")} · Budget ₹${profile.default_budget}`
        : `No allergen exclusions · Default budget ₹${profile.default_budget}`,
      to: "/settings",
      action: "Edit safety rules",
    });

    if (profile.city || profile.delivery_address) {
      events.push({
        id: "location-profile",
        time: null,
        icon: MapPin,
        tone: "blue",
        title: `Delivery location: ${profile.city || "Not set"}`,
        detail: profile.delivery_address || "Add a delivery address for checkout",
        to: "/settings",
        action: "Change location",
      });
    }
  }

  const totalSpent = orders
    .filter((o) => o.status !== "CANCELLED")
    .reduce((sum, o) => sum + Number(o.total_amount || 0), 0);

  return (
    <section className="page-section">
      <div className="section-heading">
        <div>
          <span className="eyebrow">ACCOUNT TIMELINE</span>
          <h2>Recent activity</h2>
        </div>
        <button type="button" className="secondary-button" onClick={onRefresh}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {/* Quick account snapshot stats */}
      <div className="activity-stats-grid">
        <div className="activity-stat-card">
          <span>Total orders</span>
          <strong>{orders.length}</strong>
        </div>
        <div className="activity-stat-card">
          <span>Total spent</span>
          <strong>₹{Math.round(totalSpent).toLocaleString("en-IN")}</strong>
        </div>
        <div className="activity-stat-card">
          <span>Items in cart</span>
          <strong>{cart?.total_items || 0}</strong>
        </div>
        <div className="activity-stat-card">
          <span>Saved diet</span>
          <strong className="cap">{profile?.diet || "—"}</strong>
        </div>
      </div>

      {loading && events.length === 0 ? (
        <p className="muted">Loading activity…</p>
      ) : (
        <div className="activity-feed">
          {events.map((ev) => {
            const Icon = ev.icon;
            return (
              <div key={ev.id} className="activity-row">
                <div className={`activity-icon ${ev.tone}`}>
                  <Icon size={17} />
                </div>
                <div className="activity-copy">
                  <div className="activity-title-row">
                    <strong>{ev.title}</strong>
                    {ev.time && (
                      <small className="activity-time">
                        <Clock size={11} /> {new Date(ev.time).toLocaleString()}
                      </small>
                    )}
                  </div>
                  <p>{ev.detail}</p>
                </div>
                <Link to={ev.to} className="activity-link">
                  {ev.action} →
                </Link>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
