
import { ShoppingBag, Plus, Minus, Trash2 } from "lucide-react";

export default function CartPanel({
  cart,
  onUpdate,
  onRemove,
  onClear,
  onCheckout,
}) {
  const items = cart?.items || [];

  return (
    <aside className="cart-panel">
      <div className="cart-heading">
        <div>
          <h2>Your cart</h2>
          <p>{cart?.total_items || 0} items</p>
          {cart?.restaurant_name && <p>{cart.restaurant_name}</p>}
        </div>
        <ShoppingBag size={21} />
      </div>

      {items.length === 0 ? (
        <div className="empty-cart">
          <ShoppingBag size={35} />
          <h3>Your cart is empty</h3>
          <p>Discover something delicious.</p>
        </div>
      ) : (
        <>
          <div className="cart-items">
            {items.map((item) => (
              <div className="cart-item" key={item.dish_id}>
                <div className="cart-item-info">
                  <strong>{item.dish_name}</strong>
                  <small>₹{item.unit_price}</small>
                </div>

                <div className="quantity-controls">
                  <button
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
                    onClick={() =>
                      onUpdate(item.dish_id, item.quantity + 1)
                    }
                  >
                    <Plus size={13} />
                  </button>
                </div>

                <button
                  className="remove-button"
                  onClick={() => onRemove(item.dish_id)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
          </div>

          <div className="cart-total">
            <span>Subtotal</span>
            <strong>₹{cart.subtotal}</strong>
          </div>

          <button className="text-button" onClick={onClear}>Clear cart</button>

          <button className="checkout-button" onClick={onCheckout}>
            Preview order
          </button>
        </>
      )}
    </aside>
  );
}
