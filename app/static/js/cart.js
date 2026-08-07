/**
 * Cart engine — the storefront has no customer accounts, so the cart lives
 * entirely in the browser (localStorage) until checkout, when its contents
 * are posted once to POST /api/orders. This file is loaded on every page
 * (via base.html) so the navbar cart badge stays accurate everywhere.
 *
 * Products may or may not have a variant (e.g. "Size: M", "Color: Red", or
 * nothing at all) -- cart items carry both the variant's label
 * (`variant_name`, e.g. "Size") and its selected value (`variant`, e.g.
 * "M") so the UI can display it meaningfully, or omit it entirely when a
 * product has no variant.
 */

const CART_STORAGE_KEY = "online_store_cart_v1";

/** @typedef {{product_id: string, name: string, price: number, variant_name: (string|null), variant: (string|null), quantity: number, image_url: string, max_stock: number}} CartItem */

/** @returns {CartItem[]} */
function getCart() {
  try {
    const raw = localStorage.getItem(CART_STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch (err) {
    console.error("Cart storage read failed:", err);
    return [];
  }
}

/** @param {CartItem[]} items */
function setCart(items) {
  try {
    localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
  } catch (err) {
    console.error("Cart storage write failed:", err);
  }
  updateCartBadge();
}

function cartKey(productId, variant) {
  return `${productId}::${variant || ""}`;
}

/** @param {CartItem} newItem */
function addToCart(newItem) {
  const items = getCart();
  const existing = items.find(
    (i) => cartKey(i.product_id, i.variant) === cartKey(newItem.product_id, newItem.variant)
  );

  if (existing) {
    existing.quantity = Math.min(existing.quantity + newItem.quantity, existing.max_stock || 20);
  } else {
    items.push(newItem);
  }

  setCart(items);
  const variantSuffix = newItem.variant ? ` (${newItem.variant})` : "";
  showToast(`Added "${newItem.name}"${variantSuffix} to your cart`);
}

function removeFromCart(productId, variant) {
  const items = getCart().filter((i) => cartKey(i.product_id, i.variant) !== cartKey(productId, variant));
  setCart(items);
  if (typeof renderCartPage === "function" && document.getElementById("cart-container")) {
    renderCartPage();
  }
}

function updateQuantity(productId, variant, quantity) {
  const items = getCart();
  const item = items.find((i) => cartKey(i.product_id, i.variant) === cartKey(productId, variant));
  if (!item) return;

  const clamped = Math.max(1, Math.min(quantity, item.max_stock || 20));
  item.quantity = clamped;
  setCart(items);
  if (typeof renderCartPage === "function" && document.getElementById("cart-container")) {
    renderCartPage();
  }
}

function clearCart() {
  setCart([]);
}

function cartCount() {
  return getCart().reduce((sum, i) => sum + i.quantity, 0);
}

function cartTotal() {
  return getCart().reduce((sum, i) => sum + i.price * i.quantity, 0);
}

function currencySymbol() {
  return window.__CURRENCY_SYMBOL__ || "$";
}

function formatMoney(amount) {
  return `${currencySymbol()}${amount.toFixed(2)}`;
}

function updateCartBadge() {
  const count = cartCount();
  document.querySelectorAll(".js-cart-count").forEach((el) => {
    el.textContent = String(count);
    el.style.display = count > 0 ? "inline-flex" : "none";
  });
}

/** Small transient confirmation, e.g. after "Add to cart". */
function showToast(message) {
  let toast = document.querySelector(".mini-toast");
  if (!toast) {
    toast = document.createElement("div");
    toast.className = "mini-toast";
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toast._hideTimer);
  toast._hideTimer = setTimeout(() => toast.classList.remove("show"), 2400);
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

document.addEventListener("DOMContentLoaded", updateCartBadge);
