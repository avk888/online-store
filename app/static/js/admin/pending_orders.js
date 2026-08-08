/**
 * Pending Orders queue: confirm or reject each card. Stock for these
 * orders was already reserved at checkout (see order_service.create_order)
 * -- confirming just marks the order confirmed, rejecting restores the
 * reserved stock back to inventory (order_service.cancel_order). Either
 * way, the card is removed from this queue once actioned.
 */

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".js-confirm-order").forEach((btn) => {
    btn.addEventListener("click", () => handleAction(btn, "confirm", "Confirm this order?"));
  });
  document.querySelectorAll(".js-cancel-order").forEach((btn) => {
    btn.addEventListener("click", () =>
      handleAction(btn, "cancel", "Reject this order? Its reserved stock will be added back to inventory.")
    );
  });

  async function handleAction(btn, action, confirmMessage) {
    if (!confirm(confirmMessage)) return;

    const orderId = btn.dataset.orderId;
    const card = document.querySelector(`[data-order-id="${CSS.escape(orderId)}"]`);
    const siblingButtons = card ? card.querySelectorAll("button") : [btn];
    siblingButtons.forEach((b) => (b.disabled = true));
    const originalText = btn.textContent;
    btn.textContent = action === "confirm" ? "Confirming…" : "Rejecting…";

    try {
      const response = await fetch(`/api/admin/orders/${encodeURIComponent(orderId)}/${action}`, {
        method: "PUT",
      });

      if (!response.ok) {
        const message = await extractErrorMessage(
          response,
          action === "confirm" ? "Could not confirm this order." : "Could not reject this order."
        );
        throw new Error(message);
      }

      if (card) {
        card.style.transition = "opacity 0.2s ease";
        card.style.opacity = "0";
        setTimeout(() => {
          card.remove();
          const remaining = document.querySelectorAll("#pending-orders-list [data-order-id]");
          if (remaining.length === 0) {
            window.location.reload(); // show the "all caught up" empty state
          }
        }, 200);
      }
    } catch (err) {
      console.error(`Order ${action} failed:`, err);
      alert(err.message || `Could not ${action === "confirm" ? "confirm" : "reject"} this order.`);
      siblingButtons.forEach((b) => (b.disabled = false));
      btn.textContent = originalText;
    }
  }
});
