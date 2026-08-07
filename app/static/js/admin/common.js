/**
 * Shared across every admin page (loaded from admin/base.html).
 */

document.addEventListener("DOMContentLoaded", () => {
  const logoutBtn = document.getElementById("admin-logout-btn");
  if (!logoutBtn) return;

  logoutBtn.addEventListener("click", async () => {
    try {
      await fetch("/api/admin/logout", { method: "POST" });
    } catch (err) {
      console.error("Logout request failed:", err);
    }
    window.location.href = "/admin/login";
  });
});

/**
 * Shared helper: parse a FastAPI error response body and return a
 * human-readable message, falling back to a generic one.
 */
async function extractErrorMessage(response, fallback) {
  try {
    const data = await response.json();
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.errors) && data.errors.length) {
      return data.errors.map((e) => e.msg).join("; ");
    }
  } catch (err) {
    // response body wasn't JSON -- ignore, use fallback
  }
  return fallback;
}
