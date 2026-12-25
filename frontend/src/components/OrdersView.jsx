import {
  Bike,
  CheckCircle2,
  ChefHat,
  Clock,
  Flame,
  Home,
  MapPin,
  PackageCheck,
  ReceiptText,
  RefreshCw,
  Store,
  Trash2,
  XCircle,
  ArrowRight,
} from "lucide-react";
import { Link } from "react-router-dom";
import { getDishImage } from "../utils/foodImages";

const STEPS = [
  { key: "PLACED", label: "Order Placed", hint: "Waiting for restaurant confirmation", icon: ReceiptText, pct: 6 },
  { key: "ACCEPTED", label: "Accepted", hint: "Kitchen confirmed your order", icon: CheckCircle2, pct: 26 },
  { key: "PREPARING", label: "Preparing", hint: "Chef is cooking fresh food", icon: Flame, pct: 50 },
  { key: "OUT_FOR_DELIVERY", label: "On the Way", hint: "Delivery partner is heading to you", icon: Bike, pct: 78 },
  { key: "DELIVERED", label: "Delivered", hint: "Enjoy your meal!", icon: PackageCheck, pct: 100 },
];

export const ACTIVE_STATUSES = new Set(["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"]);

function getStepInfo(status) {
  const idx = STEPS.findIndex((s) => s.key === status);
  return idx >= 0 ? { index: idx, step: STEPS[idx] } : { index: 0, step: STEPS[0] };
}

function formatEtaSummary(order) {
  if (!order || order.status === "DELIVERED" || order.status === "CANCELLED") return null;
  if (!order.estimated_delivery_at || order.estimated_delivery_minutes == null) {
    return order.prep_minutes ? `~${order.prep_minutes} min prep` : null;
  }
  const etaDate = new Date(order.estimated_delivery_at);
  const minsLeft = Math.max(1, Math.round((etaDate.getTime() - Date.now()) / 60000));
  if (order.estimated_delivery_minutes > 180) {
    return "Long distance · Enable nearby city for accurate ETA";
  }
  const timeStr = etaDate.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `Est. ${timeStr} (~${minsLeft} min left)`;
}

function DeliveryRouteMap({ status, restaurantName, address, etaText }) {
  const { step } = getStepInfo(status);
  const progress = step.pct;
  const isDone = status === "DELIVERED";

  return (
    <div className="route-tracker">
      <div className="route-endpoints">
        <span className="route-label">
          <Store size={13} /> {restaurantName || "Kitchen"}
        </span>
        <span className="route-status-pill">
          {isDone ? (
            <>
              <CheckCircle2 size={12} /> Arrived
            </>
          ) : (
            <>
              <span className="pulse-dot" /> {etaText || step.hint}
            </>
          )}
        </span>
        <span className="route-label right">
          <Home size={13} /> {address ? address.split(",")[0] : "Your Door"}
        </span>
      </div>

      <div className="route-track-bar">
        <div className="route-line-bg" />
        <div className="route-line-fill" style={{ width: `${progress}%` }} />
        <span className="route-pin start">
          <Store size={13} />
        </span>
        <span
          className={`route-rider ${status === "OUT_FOR_DELIVERY" ? "moving" : ""}`}
          style={{ left: `calc(${Math.min(96, Math.max(4, progress))}% - 18px)` }}
          title={step.label}
        >
          {isDone ? <PackageCheck size={16} /> : <Bike size={16} />}
        </span>
        <span className={`route-pin end ${isDone ? "arrived" : ""}`}>
          <Home size={13} />
        </span>
      </div>
    </div>
  );
}

function OrderTimeline({ status }) {
  if (status === "CANCELLED") {
    return (
      <div className="order-cancelled-bar">
        <XCircle size={15} /> This order was cancelled.
      </div>
    );
  }
  const { index: activeIdx } = getStepInfo(status);
  return (
    <div className="order-timeline-v2">
      {STEPS.map((step, idx) => {
        const Icon = step.icon;
        const state = idx < activeIdx ? "done" : idx === activeIdx ? "current" : "pending";
        return (
          <div key={step.key} className={`timeline-step-v2 ${state}`}>
            <div className="timeline-icon-wrap">
              <Icon size={15} />
            </div>
            <strong>{step.label}</strong>
          </div>
        );
      })}
    </div>
  );
}

export function ActiveOrderBanner({ order }) {
  if (!order || !ACTIVE_STATUSES.has(order.status)) return null;
  const { step } = getStepInfo(order.status);
  const Icon = step.icon;
  const etaText = formatEtaSummary(order);

  return (
    <Link to="/orders" className="live-order-banner">
      <div className="live-banner-left">
        <div className="live-icon-circle">
          <Icon size={20} />
        </div>
        <div>
          <span className="live-tag">
            <span className="pulse-dot white" /> LIVE ORDER #{order.order_id}
          </span>
          <h3>
            {step.label}
            {order.restaurant_name ? ` · ${order.restaurant_name}` : ""}
          </h3>
          <p>{etaText ? `${step.hint} · ${etaText}` : step.hint}</p>
        </div>
      </div>

      <div className="live-banner-progress">
        <div className="live-mini-bar">
          <div className="live-mini-fill" style={{ width: `${step.pct}%` }} />
        </div>
        <span className="live-track-cta">
          Track live <ArrowRight size={14} />
        </span>
      </div>
    </Link>
  );
}

export default function OrdersView({
  orders,
  loading,
  onRefresh,
  onCancel,
  onClearHistory,
  onDeleteOrder,
  clearingHistory,
  cancellingId,
  heading = "My orders & live tracking",
}) {
  const activeOrders = orders.filter((o) => ACTIVE_STATUSES.has(o.status));
  const pastOrders = orders.filter((o) => !ACTIVE_STATUSES.has(o.status));

  const renderOrderCard = (order, featured = false) => {
    const thumb = getDishImage(order.items?.[0]?.dish_name, null);
    const etaText = formatEtaSummary(order);
    return (
      <article
        className={`order-card-v2 ${featured ? "featured-live" : ""}`}
        key={order.order_id}
      >
        <div className="order-card-head">
          <img src={thumb} alt={order.restaurant_name || "Order"} className="order-thumb" />
          <div className="order-head-info">
            <div className="order-top">
              <div>
                <strong>
                  Order #{order.order_id}
                  {order.restaurant_name ? ` · ${order.restaurant_name}` : ""}
                </strong>
                <p className="muted">
                  <Clock size={12} /> {new Date(order.created_at).toLocaleString()}
                  {order.prep_minutes > 0 && ` · ${order.prep_minutes} min prep`}
                  {order.travel_minutes != null && order.travel_minutes <= 180 &&
                    ` + ${order.travel_minutes} min travel`}
                </p>
              </div>
              <span className={`status ${order.status.toLowerCase()}`}>
                {order.status.replaceAll("_", " ")}
              </span>
            </div>
            <p className="order-items-line">
              {order.items
                .map((item) => `${item.quantity}× ${item.dish_name}`)
                .join(" · ")}
            </p>
          </div>
        </div>

        {order.status !== "CANCELLED" && (
          <DeliveryRouteMap
            status={order.status}
            restaurantName={order.restaurant_name}
            address={order.delivery_address}
            etaText={etaText}
          />
        )}

        <OrderTimeline status={order.status} />

        <div className="order-meta-footer">
          <span className="muted">
            <MapPin size={12} /> {order.delivery_address}
          </span>
          <div className="order-right-actions">
            <strong className="order-total-price">₹{order.total_amount}</strong>
            {order.cancellable && onCancel && (
              <button
                type="button"
                className="cancel-order-btn"
                disabled={cancellingId === order.order_id}
                onClick={() => onCancel(order.order_id)}
              >
                {cancellingId === order.order_id ? "Cancelling…" : "Cancel order"}
              </button>
            )}
            {order.deletable && onDeleteOrder && (
              <button
                type="button"
                className="remove-history-btn"
                title="Remove from history"
                aria-label={`Remove order #${order.order_id} from history`}
                onClick={() => onDeleteOrder(order.order_id)}
              >
                <Trash2 size={14} />
              </button>
            )}
          </div>
        </div>
      </article>
    );
  };

  return (
    <section className="page-section">
      <div className="section-heading">
        <div>
          <span className="eyebrow">LIVE DELIVERY TRACKER</span>
          <h2>{heading}</h2>
        </div>
        <div className="orders-header-actions">
          {pastOrders.length > 0 && onClearHistory && (
            <button
              type="button"
              className="clear-history-btn"
              disabled={clearingHistory}
              onClick={onClearHistory}
            >
              <Trash2 size={14} />{" "}
              {clearingHistory ? "Clearing…" : "Clear history"}
            </button>
          )}
          <button type="button" className="secondary-button" onClick={onRefresh}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </div>

      {loading && orders.length === 0 ? (
        <p className="muted">Loading your orders…</p>
      ) : orders.length === 0 ? (
        <div className="empty-state">
          <ChefHat size={34} />
          <h3>No orders yet</h3>
          <p>Place an order to watch live kitchen &amp; delivery tracking right here.</p>
          <Link className="primary-link" to="/restaurants">
            Browse restaurants
          </Link>
        </div>
      ) : (
        <div className="orders-stack">
          {activeOrders.length > 0 && (
            <div className="orders-group">
              <h3 className="group-title">
                <span className="pulse-dot" /> Active orders ({activeOrders.length})
              </h3>
              <div className="order-list">
                {activeOrders.map((order) => renderOrderCard(order, true))}
              </div>
            </div>
          )}

          {pastOrders.length > 0 && (
            <div className="orders-group">
              <div className="past-orders-head">
                <h3 className="group-title muted-title">
                  Past orders ({pastOrders.length})
                </h3>
              </div>
              <div className="order-list">
                {pastOrders.map((order) => renderOrderCard(order, false))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
