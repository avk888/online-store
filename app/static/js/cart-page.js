/**
 * Renders the /cart page from localStorage cart contents.
 * Loaded only on cart.html (see extra_js block).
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
      return `
        <div class="cart-line d-flex align-items-center gap-3">
          <div class="thumb rounded" style="width:84px;height:104px;flex:0 0 auto;overflow:hidden;">
            ${
              item.image_url
                ? `<img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.name)}" style="width:100%;height:100%;object-fit:cover;">`
                : `<div class="thumb h-100 w-100"><span>No image</span></div>`
            }
          </div>
          <div class="flex-grow-1">
            <div class="fw-semibold font-display">${escapeHtml(item.name)}</div>
            ${
              item.variant
                ? `<div class="category-label mb-2">${escapeHtml(item.variant_name || "Option")}: ${escapeHtml(item.variant)}</div>`
                : ""
            }
            <div class="d-flex align-items-center gap-3">
              <div class="qty-stepper">
                <button type="button" aria-label="Decrease quantity" onclick="updateQuantity('${item.product_id}',${item.variant ? `'${item.variant}'` : "null"}, ${item.quantity - 1})">−</button>
                <input type="text" readonly value="${item.quantity}" aria-label="Quantity">
                <button type="button" aria-label="Increase quantity" onclick="updateQuantity('${item.product_id}',${item.variant ? `'${item.variant}'` : "null"}, ${item.quantity + 1})">+</button>
              </div>
              <button type="button" class="btn btn-sm btn-link text-danger p-0" onclick="removeFromCart('${item.product_id}',${item.variant ? `'${item.variant}'` : "null"})">Remove</button>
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
}

document.addEventListener("DOMContentLoaded", renderCartPage);
