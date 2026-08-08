/**
 * Admin store settings form: PUT /api/admin/settings with only the fields
 * present (all are optional server-side, so this always sends the full
 * current form state as a convenience).
 */

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("settings-form");
  if (!form) return;

  const errorBox = document.getElementById("settings-error");
  const successBox = document.getElementById("settings-success");
  const submitBtn = document.getElementById("settings-submit");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorBox.classList.add("d-none");
    successBox.classList.add("d-none");

    const payload = {
      store_name: document.getElementById("s-store-name").value.trim(),
      tagline: document.getElementById("s-tagline").value.trim(),
      hero_headline: document.getElementById("s-hero-headline").value.trim(),
      hero_subtext: document.getElementById("s-hero-subtext").value.trim(),
      footer_about: document.getElementById("s-footer-about").value.trim(),
      contact_email: document.getElementById("s-contact-email").value.trim(),
      contact_phone: document.getElementById("s-contact-phone").value.trim(),
      whatsapp_number: document.getElementById("s-whatsapp-number").value.trim(),
      instagram_url: document.getElementById("s-instagram-url").value.trim(),
      currency_symbol: document.getElementById("s-currency-symbol").value.trim(),
      order_webhook_url: document.getElementById("s-order-webhook-url").value.trim(),
      public_base_url: document.getElementById("s-public-base-url").value.trim(),
    };

    submitBtn.disabled = true;
    submitBtn.textContent = "Saving…";

    try {
      const response = await fetch("/api/admin/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const message = await extractErrorMessage(response, "Could not save settings.");
        throw new Error(message);
      }

      successBox.classList.remove("d-none");
    } catch (err) {
      console.error("Save settings failed:", err);
      errorBox.textContent = err.message || "Could not save settings.";
      errorBox.classList.remove("d-none");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Save settings";
    }
  });
});
