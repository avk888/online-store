/**
 * Product detail page: variant selection (only if the product has one),
 * quantity stepper, and add-to-cart. Product data is embedded server-side
 * as JSON (see product_detail.html) so this file never has to re-fetch or
 * parse HTML.
 */

document.addEventListener("DOMContentLoaded", () => {
  const dataEl = document.getElementById("product-data");
  if (!dataEl) return;

  const product = JSON.parse(dataEl.textContent);
  const hasVariants = Boolean(product.variant_name && product.variant_options && product.variant_options.length);
  let selectedVariant = null;
  let quantity = 1;

  const variantButtons = document.querySelectorAll(".js-variant-chip");
  const qtyInput = document.getElementById("pd-qty-input");
  const qtyDecrement = document.getElementById("pd-qty-decrement");
  const qtyIncrement = document.getElementById("pd-qty-increment");
  const addBtn = document.getElementById("pd-add-to-cart");
  const variantError = document.getElementById("pd-variant-error");

  variantButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.disabled) return;
      variantButtons.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      selectedVariant = btn.dataset.variant;
      if (variantError) variantError.classList.add("d-none");
    });
  });

  function clampQty(value) {
    const max = Math.max(1, Math.min(product.stock, 20));
    return Math.max(1, Math.min(value, max));
  }

  function renderQty() {
    if (qtyInput) qtyInput.value = quantity;
  }

  if (qtyDecrement) {
    qtyDecrement.addEventListener("click", () => {
      quantity = clampQty(quantity - 1);
      renderQty();
    });
  }
  if (qtyIncrement) {
    qtyIncrement.addEventListener("click", () => {
      quantity = clampQty(quantity + 1);
      renderQty();
    });
  }

  if (addBtn) {
    addBtn.addEventListener("click", () => {
      if (hasVariants && !selectedVariant) {
        if (variantError) variantError.classList.remove("d-none");
        return;
      }
      addToCart({
        product_id: product.id,
        name: product.name,
        price: product.price,
        variant_name: hasVariants ? product.variant_name : null,
        variant: hasVariants ? selectedVariant : null,
        quantity: quantity,
        image_url: product.image_urls && product.image_urls[0] ? product.image_urls[0] : "",
        max_stock: product.stock,
      });
    });
  }

  renderQty();
});
