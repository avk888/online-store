/**
 * Admin orders list: confirm/cancel actions. Confirming atomically deducts
 * stock server-side (see order_service.confirm_order) -- this JS just
 * triggers it and reflects the result.
 */

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".js-confirm-order").forEach((btn) => {
    btn.addEventListener("click", () => handleAction(btn, "confirm", "Confirm this order?"));
  });
  document.querySelectorAll(".js-cancel-order").forEach((btn) => {
    btn.addEventListener("click", () => handleAction(btn, "cancel", "Cancel this order and restock its items?"));
  });

  async function handleAction(btn, action, confirmMessage) {
    if (!confirm(confirmMessage)) return;

    const orderId = btn.dataset.orderId;
    const row = document.querySelector(`tr[data-order-id="${CSS.escape(orderId)}"]`);
    const originalText = btn.textContent;
    btn.disabled = true;
    btn.textContent = action === "confirm" ? "Confirming…" : "Cancelling…";

    try {
      const response = await fetch(`/api/admin/orders/${encodeURIComponent(orderId)}/${action}`, {
        method: "PUT",
      });

      if (!response.ok) {
        const message = await extractErrorMessage(
          response,
          action === "confirm" ? "Could not confirm this order." : "Could not cancel this order."
        );
        throw new Error(message);
      }

      const order = await response.json();
      if (row) {
        const statusCell = row.querySelector(".status-pill");
        if (statusCell) {
          statusCell.className = `status-pill ${order.status}`;
          statusCell.textContent = order.status;
        }
        const actionsCell = row.querySelector("td:last-child");
        if (actionsCell) actionsCell.innerHTML = "";
      }
    } catch (err) {
      console.error(`Order ${action} failed:`, err);
      alert(err.message || `Could not ${action} this order.`);
      btn.disabled = false;
      btn.textContent = originalText;
    }
  }
});
