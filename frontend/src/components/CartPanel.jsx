import { useEffect } from "react";
import { ShoppingBag, Plus, Minus, Trash2, AlertTriangle, X, ArrowRight } from "lucide-react";

export default function CartPanel({
  cart,
  isOpen,
  onOpen,
  onClose,
  onUpdate,
  onRemove,
  onClear,
  onCheckout,
}) {
  const items = cart?.items || [];
  const totalItems = cart?.total_items || 0;
  const subtotal = cart?.subtotal || 0;
  const highValue = Boolean(cart?.high_value_confirmation_required || subtotal > 2000);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  return (
    <>
      {/* Floating bottom-right cart button */}
      <button
        type="button"
        className={`floating-cart-fab ${totalItems > 0 ? "has-items" : ""}`}
        onClick={onOpen}
        aria-label={`Open cart (${totalItems} items)`}
      >
        <span className="fab-icon-wrap">
          <ShoppingBag size={20} />
          {totalItems > 0 && <span className="fab-badge">{totalItems}</span>}
        </span>
        <span className="fab-label">
          {totalItems > 0 ? (
            <>
              <strong>View Cart</strong>
              <small>₹{subtotal}</small>
            </>
          ) : (
            <strong>Cart</strong>
          )}
        </span>
      </button>

      {/* Slide-over cart drawer */}
      {isOpen && (
        <div
          className="cart-drawer-backdrop"
          onClick={onClose}
          role="presentation"
        >
          <aside
            className="cart-drawer"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-label="Your cart"
          >
            <div className="cart-heading">
              <div>
                <h2>Your cart</h2>
                <p>
                  {totalItems} item{totalItems === 1 ? "" : "s"}
                  {cart?.restaurant_name ? ` · ${cart.restaurant_name}` : ""}
                </p>
              </div>
              <button
                type="button"
                className="drawer-close-btn"
                onClick={onClose}
                aria-label="Close cart"
              >
                <X size={19} />
              </button>
            </div>

            {items.length === 0 ? (
              <div className="empty-cart">
                <div className="empty-cart-icon">
                  <ShoppingBag size={34} />
                </div>
                <h3>Your cart is empty</h3>
                <p>Browse delicious kitchens or ask Genie to build your meal.</p>
                <button type="button" className="secondary-button" onClick={onClose}>
                  Keep browsing
                </button>
              </div>
            ) : (
              <>
                <div className="cart-items">
                  {items.map((item) => (
                    <div className="cart-item" key={item.dish_id}>
                      <div className="cart-item-info">
                        <strong>{item.dish_name}</strong>
                        <small>₹{item.unit_price} each · ₹{item.subtotal}</small>
                      </div>

                      <div className="quantity-controls">
                        <button
                          type="button"
                          aria-label={`Decrease quantity of ${item.dish_name}`}
                          onClick={() =>
                            item.quantity > 1
                              ? onUpdate(item.dish_id, item.quantity - 1)
                              : onRemove(item.dish_id)
                          }
                        >
                          <Minus size={13} />
                        </button>

                        <span>{item.quantity}</span>

                        <button
                          type="button"
                          aria-label={`Increase quantity of ${item.dish_name}`}
                          onClick={() => onUpdate(item.dish_id, item.quantity + 1)}
                        >
                          <Plus size={13} />
                        </button>
                      </div>

                      <button
                        type="button"
                        className="remove-button"
                        aria-label={`Remove ${item.dish_name}`}
                        onClick={() => onRemove(item.dish_id)}
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  ))}
                </div>

                <div className="cart-drawer-footer">
                  {highValue && (
                    <div className="high-value-warning">
                      <AlertTriangle size={15} />
                      <span>Total exceeds ₹2,000. Extra confirmation required at checkout.</span>
                    </div>
                  )}

                  <div className="cart-total">
                    <span>Subtotal</span>
                    <strong>₹{subtotal}</strong>
                  </div>

                  <button type="button" className="text-button danger" onClick={onClear}>
                    Clear cart
                  </button>

                  <button
                    type="button"
                    className="checkout-button"
                    onClick={() => {
                      onClose?.();
                      onCheckout?.();
                    }}
                  >
                    Preview order <ArrowRight size={16} />
                  </button>
                </div>
              </>
            )}
          </aside>
        </div>
      )}
    </>
  );
}
