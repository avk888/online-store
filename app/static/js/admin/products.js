/**
 * Admin products list: soft-delete (deactivate) for active products, and
 * permanent delete for already-inactive ones. (Create/edit live on the
 * dedicated product_form.html page.)
 */

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".js-delete-product").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const productId = btn.dataset.productId;
      const productName = btn.dataset.productName;

      if (!confirm(`Remove "${productName}" from the storefront? This can be reversed by an admin later, but it will disappear from the shop immediately.`)) {
        return;
      }

      btn.disabled = true;
      btn.textContent = "Removing…";

      try {
        const response = await fetch(`/api/admin/products/${encodeURIComponent(productId)}`, {
          method: "DELETE",
        });
        if (!response.ok && response.status !== 204) {
          const message = await extractErrorMessage(response, "Could not delete this product.");
          throw new Error(message);
        }
        window.location.reload(); // becomes "inactive" with a new "Delete permanently" action
      } catch (err) {
        console.error("Delete product failed:", err);
        alert(err.message || "Could not delete this product.");
        btn.disabled = false;
        btn.textContent = "Delete";
      }
    });
  });

  document.querySelectorAll(".js-hard-delete-product").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const productId = btn.dataset.productId;
      const productName = btn.dataset.productName;

      if (
        !confirm(
          `Permanently delete "${productName}"? This cannot be undone -- the product record itself will be gone (past orders that included it are unaffected, since they keep their own copy of the name and price).`
        )
      ) {
        return;
      }

      btn.disabled = true;
      btn.textContent = "Deleting…";

      try {
        const response = await fetch(`/api/admin/products/${encodeURIComponent(productId)}/permanent`, {
          method: "DELETE",
        });
        if (!response.ok && response.status !== 204) {
          const message = await extractErrorMessage(response, "Could not permanently delete this product.");
          throw new Error(message);
        }
        const row = document.querySelector(`tr[data-product-id="${CSS.escape(productId)}"]`);
        if (row) row.remove();
      } catch (err) {
        console.error("Permanent delete failed:", err);
        alert(err.message || "Could not permanently delete this product.");
        btn.disabled = false;
        btn.textContent = "Delete permanently";
      }
    });
  });
});
