/**
 * Admin login flow:
 *   1. Sign in directly against Firebase Auth with email/password.
 *   2. Get a short-lived ID token from the signed-in user.
 *   3. POST that token to /api/admin/session, which verifies it, checks
 *      the admins allow-list, and sets an httponly session cookie.
 *   4. Redirect to the originally-requested admin page.
 */

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("admin-login-form");
  const errorBox = document.getElementById("login-error");
  const submitBtn = document.getElementById("login-submit");
  if (!form) return;

  const config = window.__FIREBASE_CONFIG__ || {};
  if (!config.apiKey) {
    // No Firebase Web config yet (placeholder mode) -- the page already
    // shows a warning; keep the form from throwing a confusing JS error.
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      showError("Firebase isn't configured yet. See the README for setup steps.");
    });
    return;
  }

  firebase.initializeApp(config);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError();
    setLoading(true);

    const email = document.getElementById("admin-email").value.trim();
    const password = document.getElementById("admin-password").value;

    try {
      const credential = await firebase.auth().signInWithEmailAndPassword(email, password);
      const idToken = await credential.user.getIdToken();

      const response = await fetch("/api/admin/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_token: idToken }),
      });

      if (!response.ok) {
        const message = await extractErrorMessage(response, "Sign-in failed. Please try again.");
        await firebase.auth().signOut();
        throw new Error(message);
      }

      window.location.href = window.__NEXT_PATH__ || "/admin";
    } catch (err) {
      console.error("Admin login failed:", err);
      showError(friendlyMessage(err));
      setLoading(false);
    }
  });

  function friendlyMessage(err) {
    const code = err && err.code;
    if (code === "auth/invalid-credential" || code === "auth/wrong-password" || code === "auth/user-not-found") {
      return "Incorrect email or password.";
    }
    if (code === "auth/too-many-requests") {
      return "Too many attempts. Please wait a moment and try again.";
    }
    return err.message || "Sign-in failed. Please try again.";
  }

  function showError(message) {
    errorBox.textContent = message;
    errorBox.classList.remove("d-none");
  }
  function hideError() {
    errorBox.classList.add("d-none");
  }
  function setLoading(isLoading) {
    submitBtn.disabled = isLoading;
    submitBtn.textContent = isLoading ? "Signing in…" : "Sign in";
  }
});

/** Duplicated minimal copy since admin/common.js isn't loaded on the (pre-auth) login page. */
async function extractErrorMessage(response, fallback) {
  try {
    const data = await response.json();
    if (typeof data.detail === "string") return data.detail;
  } catch (err) {
    /* not JSON, ignore */
  }
  return fallback;
}
