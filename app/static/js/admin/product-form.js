/**
 * Admin product create/edit form.
 *
 * Images are uploaded immediately on selection (POST /api/admin/upload-image,
 * multipart) rather than deferred to form submit -- this gives the admin
 * instant previews and means a large image doesn't block the rest of the
 * save. The resulting URLs are tracked in `imageUrls` and sent as plain
 * strings when the product itself is created/updated.
 *
 * Variants: zero or more independent groups (e.g. "Size" -> [S,M,L],
 * "Color" -> [Red,Blue], "Material" -> [Cotton,Linen]), each managed as an
 * in-memory array of {name, options[]} and rendered dynamically.
 */

const MAX_VARIANT_GROUPS = 5;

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
  const subcategoryInput = document.getElementById("pf-subcategory");
  const descriptionInput = document.getElementById("pf-description");
  const priceInput = document.getElementById("pf-price");
  const stockInput = document.getElementById("pf-stock");
  const activeInput = document.getElementById("pf-active");

  const groupsContainer = document.getElementById("pf-variant-groups");
  const addGroupBtn = document.getElementById("pf-add-variant-group");

  // In-memory state: [{name: "Size", options: ["S","M","L"]}, ...]
  let variantGroups = existingProduct
    ? (existingProduct.variant_groups || []).map((g) => ({ name: g.name, options: [...g.options] }))
    : [];

  const dropzone = document.getElementById("image-dropzone");
  const dropzoneLabel = document.getElementById("dropzone-label");
  const imageInput = document.getElementById("image-input");
  const previewGrid = document.getElementById("image-preview-grid");
  let imageUrls = existingProduct ? [...existingProduct.image_urls] : [];

  // --- Prefill (edit mode) -----------------------------------------------------------
  if (existingProduct) {
    nameInput.value = existingProduct.name;
    categoryInput.value = existingProduct.category;
    subcategoryInput.value = existingProduct.subcategory || "";
    descriptionInput.value = existingProduct.description || "";
    priceInput.value = existingProduct.price;
    stockInput.value = existingProduct.stock;
    activeInput.checked = existingProduct.active;
  }

  renderPreviews();
  renderVariantGroups();

  // --- Variant groups -----------------------------------------------------------
  addGroupBtn.addEventListener("click", () => {
    if (variantGroups.length >= MAX_VARIANT_GROUPS) {
      showError(`A product may have at most ${MAX_VARIANT_GROUPS} variant groups.`);
      return;
    }
    variantGroups.push({ name: "", options: [] });
    renderVariantGroups();
  });

  function renderVariantGroups() {
    groupsContainer.innerHTML = variantGroups
      .map(
        (group, groupIdx) => `
          <div class="variant-group-card" data-group-idx="${groupIdx}">
            <div class="d-flex justify-content-between align-items-start mb-2">
              <div class="flex-grow-1 me-2">
                <label>Group name</label>
                <input type="text" class="form-control js-group-name" data-group-idx="${groupIdx}"
                       maxlength="50" placeholder="e.g. Size, Color, Material" value="${escapeAttr(group.name)}">
              </div>
              <button type="button" class="remove-group-btn js-remove-group" data-group-idx="${groupIdx}" style="margin-top:1.6rem;">Remove group</button>
            </div>
            <div class="row g-2 align-items-end mb-2">
              <div class="col-md-8">
                <label>Add option value</label>
                <input type="text" class="form-control js-option-input" data-group-idx="${groupIdx}"
                       maxlength="50" placeholder="e.g. Medium, Red, Cotton">
              </div>
              <div class="col-md-4">
                <button type="button" class="btn btn-outline-accent w-100 js-add-option" data-group-idx="${groupIdx}">Add value</button>
              </div>
            </div>
            <div class="d-flex flex-wrap gap-2 js-options-list" data-group-idx="${groupIdx}">
              ${group.options
                .map(
                  (opt, optIdx) => `
                    <span class="swatch-chip active" style="cursor:default;">
                      ${escapeHtml(opt)}
                      <button type="button" class="js-remove-option" data-group-idx="${groupIdx}" data-opt-idx="${optIdx}"
                        aria-label="Remove ${escapeAttr(opt)}"
                        style="background:none;border:none;color:inherit;margin-left:0.35rem;font-weight:700;line-height:1;">×</button>
                    </span>
                  `
                )
                .join("")}
            </div>
          </div>
        `
      )
      .join("");

    // Wire up events for the freshly-rendered DOM.
    groupsContainer.querySelectorAll(".js-group-name").forEach((input) => {
      input.addEventListener("input", () => {
        variantGroups[Number(input.dataset.groupIdx)].name = input.value;
      });
    });

    groupsContainer.querySelectorAll(".js-remove-group").forEach((btn) => {
      btn.addEventListener("click", () => {
        variantGroups.splice(Number(btn.dataset.groupIdx), 1);
        renderVariantGroups();
      });
    });

    groupsContainer.querySelectorAll(".js-add-option").forEach((btn) => {
      btn.addEventListener("click", () => addOption(Number(btn.dataset.groupIdx)));
    });

    groupsContainer.querySelectorAll(".js-option-input").forEach((input) => {
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          addOption(Number(input.dataset.groupIdx));
        }
      });
    });

    groupsContainer.querySelectorAll(".js-remove-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        const groupIdx = Number(btn.dataset.groupIdx);
        const optIdx = Number(btn.dataset.optIdx);
        variantGroups[groupIdx].options.splice(optIdx, 1);
        renderVariantGroups();
      });
    });
  }

  function addOption(groupIdx) {
    const input = groupsContainer.querySelector(`.js-option-input[data-group-idx="${groupIdx}"]`);
    const value = input.value.trim();
    if (!value) return;
    const group = variantGroups[groupIdx];
    if (group.options.includes(value)) {
      showError(`"${value}" is already added to this group.`);
      return;
    }
    if (group.options.length >= 30) {
      showError("A variant group may have at most 30 option values.");
      return;
    }
    group.options.push(value);
    renderVariantGroups();
    // Re-focus the equivalent input after re-render for fast repeated entry.
    const newInput = groupsContainer.querySelector(`.js-option-input[data-group-idx="${groupIdx}"]`);
    if (newInput) newInput.focus();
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

    // Validate variant groups: every group needs a non-empty name and at
    // least one option value.
    const cleanedGroups = [];
    const seenNames = new Set();
    for (const group of variantGroups) {
      const name = group.name.trim();
      if (!name && group.options.length === 0) continue; // fully empty row -- silently skip
      if (!name) {
        showError("Every variant group needs a name (e.g. Size, Color).");
        return;
      }
      if (group.options.length === 0) {
        showError(`Add at least one option value for "${name}", or remove that group.`);
        return;
      }
      const lowerName = name.toLowerCase();
      if (seenNames.has(lowerName)) {
        showError(`Variant group "${name}" is listed more than once.`);
        return;
      }
      seenNames.add(lowerName);
      cleanedGroups.push({ name, options: group.options });
    }

    const payload = {
      name: nameInput.value.trim(),
      description: descriptionInput.value.trim(),
      category: categoryInput.value.trim(),
      subcategory: subcategoryInput.value.trim(),
      price: parseFloat(priceInput.value),
      stock: parseInt(stockInput.value, 10),
      variant_groups: cleanedGroups,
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
  function escapeAttr(str) {
    return escapeHtml(str).replace(/"/g, "&quot;");
  }
});
