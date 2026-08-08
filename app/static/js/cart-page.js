/**
 * Renders the /cart page from localStorage cart contents.
 * Loaded only on cart.html (see extra_js block).
 *
 * Uses event delegation with data-* attributes (rather than inline
 * onclick handlers) since each cart line's `selected_variants` is an
 * object -- awkward to safely inline into an HTML attribute as JS code,
 * easy to pass as a JSON string via a data attribute instead.
 */

function renderCartPage() {
  const container = document.getElementById("cart-container");
  const emptyState = document.getElementById("cart-empty");
  const summary = document.getElementById("cart-summary");
  if (!container) return;

  const items = getCart();

  if (items.length === 0) {
    container.innerHTML = "";
    if (emptyState) emptyState.classList.remove("d-none");
    if (summary) summary.classList.add("d-none");
    return;
  }

  if (emptyState) emptyState.classList.add("d-none");
  if (summary) summary.classList.remove("d-none");

  container.innerHTML = items
    .map((item) => {
      const lineTotal = item.price * item.quantity;
      const display = variantsDisplay(item.selected_variants);
      const variantsAttr = escapeAttr(JSON.stringify(item.selected_variants || {}));

      return `
        <div class="cart-line d-flex align-items-center gap-3" data-product-id="${escapeAttr(item.product_id)}" data-variants="${variantsAttr}">
          <div class="thumb rounded" style="width:84px;height:104px;flex:0 0 auto;overflow:hidden;">
            ${
              item.image_url
                ? `<img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.name)}" style="width:100%;height:100%;object-fit:cover;">`
                : `<div class="thumb h-100 w-100"><span>No image</span></div>`
            }
          </div>
          <div class="flex-grow-1">
            <div class="fw-semibold font-display">${escapeHtml(item.name)}</div>
            ${display ? `<div class="category-label mb-2">${escapeHtml(display)}</div>` : ""}
            <div class="d-flex align-items-center gap-3">
              <div class="qty-stepper">
                <button type="button" class="js-qty-decrement" aria-label="Decrease quantity">−</button>
                <input type="text" readonly value="${item.quantity}" aria-label="Quantity">
                <button type="button" class="js-qty-increment" aria-label="Increase quantity">+</button>
              </div>
              <button type="button" class="btn btn-sm btn-link text-danger p-0 js-remove-item">Remove</button>
            </div>
          </div>
          <div class="text-end">
            <div class="price">${formatMoney(lineTotal)}</div>
          </div>
        </div>
      `;
    })
    .join("");

  const totalEl = document.getElementById("cart-total");
  if (totalEl) totalEl.textContent = formatMoney(cartTotal());

  wireCartLineEvents();
}

function wireCartLineEvents() {
  document.querySelectorAll("#cart-container .cart-line").forEach((line) => {
    const productId = line.dataset.productId;
    const selectedVariants = JSON.parse(line.dataset.variants || "{}");
    const currentQty = getCart().find(
      (i) => cartKey(i.product_id, i.selected_variants) === cartKey(productId, selectedVariants)
    )?.quantity || 1;

    const decBtn = line.querySelector(".js-qty-decrement");
    const incBtn = line.querySelector(".js-qty-increment");
    const removeBtn = line.querySelector(".js-remove-item");

    if (decBtn) decBtn.addEventListener("click", () => updateQuantity(productId, selectedVariants, currentQty - 1));
    if (incBtn) incBtn.addEventListener("click", () => updateQuantity(productId, selectedVariants, currentQty + 1));
    if (removeBtn) removeBtn.addEventListener("click", () => removeFromCart(productId, selectedVariants));
  });
}

function escapeAttr(str) {
  return escapeHtml(str).replace(/"/g, "&quot;");
}

document.addEventListener("DOMContentLoaded", renderCartPage);
