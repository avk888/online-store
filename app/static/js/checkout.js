/**
 * Renders the order summary on /checkout from localStorage cart contents,
 * and submits the checkout form to POST /api/orders. Loaded only on
 * checkout.html.
 */

function renderCheckoutSummary() {
  const items = getCart();
  const list = document.getElementById("checkout-items");
  const totalEl = document.getElementById("checkout-total");
  const form = document.getElementById("checkout-form");

  if (items.length === 0) {
    // Nothing to check out -- send the shopper back to browse.
    window.location.href = "/cart";
    return;
  }

  if (list) {
    list.innerHTML = items
      .map((item) => {
        const display = variantsDisplay(item.selected_variants);
        const variantLabel = display ? ` · ${escapeHtml(display)}` : "";
        return `
          <div class="d-flex justify-content-between small mb-2">
            <span>${escapeHtml(item.name)}${variantLabel} × ${item.quantity}</span>
            <span>${formatMoney(item.price * item.quantity)}</span>
          </div>
        `;
      })
      .join("");
  }

  if (totalEl) totalEl.textContent = formatMoney(cartTotal());
  if (form) form.addEventListener("submit", handleCheckoutSubmit);
}

async function handleCheckoutSubmit(event) {
  event.preventDefault();

  const form = document.getElementById("checkout-form");
  if (form && !form.checkValidity()) {
    form.reportValidity();
    return;
  }

  const submitBtn = document.getElementById("checkout-submit");
  const errorBox = document.getElementById("checkout-error");
  if (errorBox) {
    errorBox.classList.add("d-none");
    errorBox.textContent = "";
  }

  const items = getCart();
  if (items.length === 0) {
    window.location.href = "/cart";
    return;
  }

  const payload = {
    customer: {
      name: document.getElementById("customer-name").value.trim(),
      phone: document.getElementById("customer-phone").value.trim(),
      address: document.getElementById("customer-address").value.trim(),
    },
    items: items.map((i) => ({
      product_id: i.product_id,
      selected_variants: i.selected_variants || {},
      quantity: i.quantity,
    })),
  };

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Placing order…";
  }

  try {
    const response = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || "We couldn't place your order. Please try again.");
    }

    const order = await response.json();
    clearCart();
    window.location.href = `/order-success?order_id=${encodeURIComponent(order.id)}`;
  } catch (err) {
    console.error("Checkout failed:", err);
    if (errorBox) {
      errorBox.textContent = err.message || "Something went wrong placing your order.";
      errorBox.classList.remove("d-none");
    }
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Place order (Cash on Delivery)";
    }
  }
}

document.addEventListener("DOMContentLoaded", renderCheckoutSummary);
