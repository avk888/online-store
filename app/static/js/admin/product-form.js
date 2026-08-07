/**
 * Admin product create/edit form.
 *
 * Images are uploaded immediately on selection (POST /api/admin/upload-image,
 * multipart) rather than deferred to form submit -- this gives the admin
 * instant previews and means a large image doesn't block the rest of the
 * save. The resulting URLs are tracked in `imageUrls` and sent as plain
 * strings when the product itself is created/updated.
 *
 * Variants are a single admin-defined dimension (a name + list of values,
 * e.g. "Size" -> ["S","M","L"], or "Color" -> ["Red","Blue"]), or none at
 * all if variantName is left blank.
 */

document.addEventListener("DOMContentLoaded", () => {
  const dataEl = document.getElementById("product-data");
  const existingProduct = dataEl ? JSON.parse(dataEl.textContent) : null;
  const isEdit = Boolean(existingProduct);
  const productId = existingProduct ? existingProduct.id : null;

  const form = document.getElementById("product-form");
  const errorBox = document.getElementById("form-error");
  const submitBtn = document.getElementById("pf-submit");

  const nameInput = document.getElementById("pf-name");
  const categoryInput = document.getElementById("pf-category");
  const descriptionInput = document.getElementById("pf-description");
  const priceInput = document.getElementById("pf-price");
  const stockInput = document.getElementById("pf-stock");
  const activeInput = document.getElementById("pf-active");

  const variantNameInput = document.getElementById("pf-variant-name");
  const variantOptionInput = document.getElementById("pf-variant-option-input");
  const variantOptionAddBtn = document.getElementById("pf-variant-option-add");
  const variantOptionsList = document.getElementById("pf-variant-options-list");
  let variantOptions = existingProduct ? [...(existingProduct.variant_options || [])] : [];

  const dropzone = document.getElementById("image-dropzone");
  const dropzoneLabel = document.getElementById("dropzone-label");
  const imageInput = document.getElementById("image-input");
  const previewGrid = document.getElementById("image-preview-grid");
  let imageUrls = existingProduct ? [...existingProduct.image_urls] : [];

  // --- Prefill (edit mode) -----------------------------------------------------------
  if (existingProduct) {
    nameInput.value = existingProduct.name;
    categoryInput.value = existingProduct.category;
    descriptionInput.value = existingProduct.description || "";
    priceInput.value = existingProduct.price;
    stockInput.value = existingProduct.stock;
    activeInput.checked = existingProduct.active;
    variantNameInput.value = existingProduct.variant_name || "";
  }

  renderPreviews();
  renderVariantOptions();

  // --- Variant options -----------------------------------------------------------
  function addVariantOption() {
    const value = variantOptionInput.value.trim();
    if (!value) return;
    if (variantOptions.includes(value)) {
      showError(`"${value}" is already added.`);
      return;
    }
    if (variantOptions.length >= 30) {
      showError("A product may have at most 30 variant options.");
      return;
    }
    variantOptions.push(value);
    variantOptionInput.value = "";
    renderVariantOptions();
  }

  variantOptionAddBtn.addEventListener("click", addVariantOption);
  variantOptionInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      addVariantOption();
    }
  });

  function renderVariantOptions() {
    variantOptionsList.innerHTML = variantOptions
      .map(
        (opt, idx) => `
          <span class="swatch-chip active" style="cursor:default;">
            ${escapeHtml(opt)}
            <button type="button" class="js-remove-variant-option" data-idx="${idx}" aria-label="Remove ${escapeHtml(opt)}"
              style="background:none;border:none;color:inherit;margin-left:0.35rem;font-weight:700;line-height:1;">×</button>
          </span>
        `
      )
      .join("");

    variantOptionsList.querySelectorAll(".js-remove-variant-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        variantOptions.splice(Number(btn.dataset.idx), 1);
        renderVariantOptions();
      });
    });
  }

  // --- Image upload -----------------------------------------------------------
  dropzone.addEventListener("click", () => imageInput.click());
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.style.borderColor = "var(--color-accent)";
  });
  dropzone.addEventListener("dragleave", () => {
    dropzone.style.borderColor = "";
  });
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.style.borderColor = "";
    if (e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files);
  });
  imageInput.addEventListener("change", () => {
    if (imageInput.files.length) uploadFiles(imageInput.files);
    imageInput.value = "";
  });

  async function uploadFiles(fileList) {
    if (imageUrls.length + fileList.length > 10) {
      showError("A product may have at most 10 images.");
      return;
    }

    const formData = new FormData();
    Array.from(fileList).forEach((file) => formData.append("images", file));
    if (productId) formData.append("product_id", productId);

    dropzoneLabel.textContent = "Uploading…";
    hideError();

    try {
      const response = await fetch("/api/admin/upload-image", { method: "POST", body: formData });
      if (!response.ok) {
        const message = await extractErrorMessage(response, "Image upload failed.");
        throw new Error(message);
      }
      const urls = await response.json();
      imageUrls = imageUrls.concat(urls);
      renderPreviews();
    } catch (err) {
      console.error("Image upload failed:", err);
      showError(err.message || "Image upload failed.");
    } finally {
      dropzoneLabel.textContent = "Click to choose images, or drag and drop (JPEG/PNG/WebP, up to 10)";
    }
  }

  function renderPreviews() {
    previewGrid.innerHTML = imageUrls
      .map(
        (url, idx) => `
          <div class="image-preview-item">
            <img src="${url}" alt="Product image ${idx + 1}">
            <button type="button" class="remove-btn" data-idx="${idx}" aria-label="Remove image">×</button>
          </div>
        `
      )
      .join("");

    previewGrid.querySelectorAll(".remove-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        imageUrls.splice(Number(btn.dataset.idx), 1);
        renderPreviews();
      });
    });
  }

  // --- Submit -----------------------------------------------------------
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideError();

    if (!form.checkValidity()) {
      form.reportValidity();
      return;
    }

    const variantName = variantNameInput.value.trim();
    if (variantName && variantOptions.length === 0) {
      showError(`Add at least one option value for "${variantName}", or clear the variant name.`);
      return;
    }
    if (!variantName && variantOptions.length > 0) {
      showError("Give the variant a name (e.g. Size, Color), or remove the option values.");
      return;
    }

    const payload = {
      name: nameInput.value.trim(),
      description: descriptionInput.value.trim(),
      category: categoryInput.value.trim(),
      price: parseFloat(priceInput.value),
      stock: parseInt(stockInput.value, 10),
      variant_name: variantName || null,
      variant_options: variantOptions,
      image_urls: imageUrls,
      active: activeInput.checked,
    };

    submitBtn.disabled = true;
    submitBtn.textContent = isEdit ? "Saving…" : "Creating…";

    try {
      const url = isEdit ? `/api/admin/products/${encodeURIComponent(productId)}` : "/api/admin/products";
      const method = isEdit ? "PUT" : "POST";
      const response = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const message = await extractErrorMessage(response, "Could not save this product.");
        throw new Error(message);
      }

      window.location.href = "/admin/products";
    } catch (err) {
      console.error("Save product failed:", err);
      showError(err.message || "Could not save this product.");
      submitBtn.disabled = false;
      submitBtn.textContent = isEdit ? "Save changes" : "Create product";
    }
  });

  function showError(message) {
    errorBox.textContent = message;
    errorBox.classList.remove("d-none");
  }
  function hideError() {
    errorBox.classList.add("d-none");
  }
  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str ?? "";
    return div.innerHTML;
  }
});
