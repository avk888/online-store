/**
 * Product detail page: variant group selection (one selector per group the
 * product has, if any), quantity stepper, and add-to-cart. Product data is
 * embedded server-side as JSON (see product_detail.html) so this file
 * never has to re-fetch or parse HTML.
 */

document.addEventListener("DOMContentLoaded", () => {
  const dataEl = document.getElementById("product-data");
  if (!dataEl) return;

  const product = JSON.parse(dataEl.textContent);
  const variantGroups = product.variant_groups || [];
  const hasVariants = variantGroups.length > 0;

  // Tracks the selected value per group name, e.g. {"Size": "M", "Color": "Red"}.
  const selectedVariants = {};
  let quantity = 1;

  const qtyInput = document.getElementById("pd-qty-input");
  const qtyDecrement = document.getElementById("pd-qty-decrement");
  const qtyIncrement = document.getElementById("pd-qty-increment");
  const addBtn = document.getElementById("pd-add-to-cart");

  document.querySelectorAll(".js-variant-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.disabled) return;
      const groupName = btn.dataset.group;
      const value = btn.dataset.value;

      // Deselect siblings within the same group only -- other groups are independent.
      document.querySelectorAll(`.js-variant-chip[data-group="${cssEscape(groupName)}"]`).forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      selectedVariants[groupName] = value;

      const groupError = document.querySelector(
        `.js-variant-group[data-group-name="${cssEscape(groupName)}"] .js-variant-group-error`
      );
      if (groupError) groupError.classList.add("d-none");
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
      if (hasVariants) {
        let missingAny = false;
        variantGroups.forEach((group) => {
          if (!selectedVariants[group.name]) {
            missingAny = true;
            const groupError = document.querySelector(
              `.js-variant-group[data-group-name="${cssEscape(group.name)}"] .js-variant-group-error`
            );
            if (groupError) groupError.classList.remove("d-none");
          }
        });
        if (missingAny) return;
      }

      addToCart({
        product_id: product.id,
        name: product.name,
        price: product.price,
        selected_variants: hasVariants ? { ...selectedVariants } : {},
        quantity: quantity,
        image_url: product.image_urls && product.image_urls[0] ? product.image_urls[0] : "",
        max_stock: product.stock,
      });
    });
  }

  function cssEscape(str) {
    return window.CSS && CSS.escape ? CSS.escape(str) : str;
  }

  renderQty();
});
