(() => {
  const cart = new Map();
  const searchInput = document.getElementById("pos-search");
  const productTiles = document.querySelectorAll(".product-tile");
  const cartBody = document.getElementById("cart-body");
  const subtotalEl = document.getElementById("summary-subtotal");
  const discountInput = document.getElementById("discount-input");
  const taxRateInput = document.getElementById("tax-rate-input");
  const taxAmountEl = document.getElementById("summary-tax");
  const totalEl = document.getElementById("summary-total");
  const checkoutBtn = document.getElementById("checkout-btn");
  const errorBox = document.getElementById("pos-error");

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("d-none");
  }

  function clearError() {
    errorBox.classList.add("d-none");
    errorBox.textContent = "";
  }

  function addToCart(product) {
    clearError();
    if (product.stock <= 0) {
      showError(`'${product.name}' is out of stock.`);
      return;
    }
    const existing = cart.get(product.id);
    if (existing) {
      if (existing.qty + 1 > product.stock) {
        showError(`Cannot add more '${product.name}'. Only ${product.stock} in stock.`);
        return;
      }
      existing.qty += 1;
    } else {
      cart.set(product.id, { ...product, qty: 1 });
    }
    renderCart();
  }

  function updateQty(id, delta) {
    clearError();
    const item = cart.get(id);
    if (!item) return;
    const nextQty = item.qty + delta;
    if (nextQty <= 0) {
      cart.delete(id);
    } else if (nextQty > item.stock) {
      showError(`Only ${item.stock} units available for '${item.name}'.`);
      return;
    } else {
      item.qty = nextQty;
    }
    renderCart();
  }

  function setQty(id, value) {
    clearError();
    const item = cart.get(id);
    if (!item) return;
    const parsed = parseInt(value, 10);
    if (isNaN(parsed) || parsed <= 0) {
      cart.delete(id);
    } else if (parsed > item.stock) {
      showError(`Only ${item.stock} units available for '${item.name}'.`);
      item.qty = item.stock;
    } else {
      item.qty = parsed;
    }
    renderCart();
  }

  function calculateTotals() {
    let subtotal = 0;
    cart.forEach((item) => {
      subtotal += item.price * item.qty;
    });
    let discount = Math.max(0, parseFloat(discountInput.value) || 0);
    if (discount > subtotal) discount = subtotal;
    const taxRate = Math.max(0, parseFloat(taxRateInput.value) || 0);
    const taxable = subtotal - discount;
    const tax = (taxable * taxRate) / 100;
    const total = taxable + tax;

    subtotalEl.textContent = subtotal.toFixed(2);
    taxAmountEl.textContent = tax.toFixed(2);
    totalEl.textContent = total.toFixed(2);
  }

  function renderCart() {
    cartBody.innerHTML = "";
    if (cart.size === 0) {
      cartBody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">Cart is empty. Click a product or scan a barcode.</td></tr>`;
      checkoutBtn.disabled = true;
      calculateTotals();
      return;
    }

    checkoutBtn.disabled = false;
    cart.forEach((item) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>
          <div class="fw-semibold">${item.name}</div>
          <small class="text-muted">Rs. ${item.price.toFixed(2)} | Stock: ${item.stock}</small>
        </td>
        <td style="width: 120px;">
          <div class="input-group input-group-sm">
            <button class="btn btn-outline-secondary btn-dec" type="button">-</button>
            <input type="number" class="form-control text-center qty-input" value="${item.qty}" min="1" max="${item.stock}">
            <button class="btn btn-outline-secondary btn-inc" type="button">+</button>
          </div>
        </td>
        <td class="text-end fw-semibold">Rs. ${(item.price * item.qty).toFixed(2)}</td>
        <td class="text-end">
          <button class="btn btn-sm btn-link text-danger p-0 btn-remove" title="Remove">
            <i class="bi bi-trash"></i>
          </button>
        </td>
      `;
      tr.querySelector(".btn-dec").addEventListener("click", () => updateQty(item.id, -1));
      tr.querySelector(".btn-inc").addEventListener("click", () => updateQty(item.id, 1));
      tr.querySelector(".qty-input").addEventListener("change", (e) => setQty(item.id, e.target.value));
      tr.querySelector(".btn-remove").addEventListener("click", () => {
        cart.delete(item.id);
        renderCart();
      });
      cartBody.appendChild(tr);
    });

    calculateTotals();
  }

  productTiles.forEach((tile) => {
    tile.addEventListener("click", () => {
      const product = {
        id: parseInt(tile.dataset.id, 10),
        name: tile.dataset.name,
        price: parseFloat(tile.dataset.price),
        stock: parseInt(tile.dataset.stock, 10),
        barcode: tile.dataset.barcode || "",
      };
      addToCart(product);
    });
  });

  // Search filter + USB barcode scanner (Enter key)
  searchInput.addEventListener("input", () => {
    const q = searchInput.value.trim().toLowerCase();
    productTiles.forEach((tile) => {
      const name = tile.dataset.name.toLowerCase();
      const barcode = (tile.dataset.barcode || "").toLowerCase();
      const match = !q || name.includes(q) || barcode.includes(q);
      tile.parentElement.classList.toggle("d-none", !match);
    });
  });

  searchInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const q = searchInput.value.trim().toLowerCase();
      if (!q) return;
      const exactTile = Array.from(productTiles).find(
        (t) => (t.dataset.barcode || "").toLowerCase() === q
      );
      if (exactTile) {
        exactTile.click();
        searchInput.value = "";
        searchInput.dispatchEvent(new Event("input"));
      }
    }
  });

  discountInput.addEventListener("input", calculateTotals);
  taxRateInput.addEventListener("input", calculateTotals);

  const customerNameInput = document.getElementById("customer-name");
  const customerPhoneInput = document.getElementById("customer-phone");
  const customerModalEl = document.getElementById("customerModal");
  const customerForm = document.getElementById("customer-checkout-form");
  const modalTotalEl = document.getElementById("modal-total");
  const modalErrorEl = document.getElementById("modal-error");
  const confirmBillBtn = document.getElementById("confirm-bill-btn");

  if (customerNameInput) {
    customerNameInput.addEventListener("input", () => {
      // Allow letters, spaces, and basic name punctuation (no numbers)
      customerNameInput.value = customerNameInput.value.replace(/[^a-zA-Z\s.'-]/g, "");
      if (modalErrorEl) modalErrorEl.classList.add("d-none");
    });
  }

  if (customerPhoneInput) {
    customerPhoneInput.addEventListener("input", () => {
      customerPhoneInput.value = customerPhoneInput.value.replace(/\D/g, "").slice(0, 10);
      if (modalErrorEl) modalErrorEl.classList.add("d-none");
    });
  }

  // Step 1: Click "Generate Bill" -> open Customer Details modal
  checkoutBtn.addEventListener("click", () => {
    clearError();
    if (modalErrorEl) modalErrorEl.classList.add("d-none");
    if (cart.size === 0) return;
    if (modalTotalEl) modalTotalEl.textContent = totalEl.textContent;
    const modal = bootstrap.Modal.getOrCreateInstance(customerModalEl);
    modal.show();
    setTimeout(() => {
      if (customerNameInput) customerNameInput.focus();
    }, 200);
  });

  // Step 2: Submit Customer Details -> save bill & redirect
  customerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearError();
    if (modalErrorEl) modalErrorEl.classList.add("d-none");
    if (cart.size === 0) return;

    const phoneVal = customerPhoneInput ? customerPhoneInput.value.trim() : "";
    if (phoneVal && !/^\d{10}$/.test(phoneVal)) {
      if (modalErrorEl) {
        modalErrorEl.textContent = "Phone number must be exactly 10 digits.";
        modalErrorEl.classList.remove("d-none");
      }
      if (customerPhoneInput) customerPhoneInput.focus();
      return;
    }

    confirmBillBtn.disabled = true;
    confirmBillBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Saving...';

    const items = Array.from(cart.values()).map((i) => ({
      product_id: i.id,
      quantity: i.qty,
    }));

    try {
      const res = await fetch("/billing/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_name: customerNameInput ? customerNameInput.value.trim() : "",
          customer_phone: customerPhoneInput ? customerPhoneInput.value.trim() : "",
          payment_mode: document.getElementById("payment-mode").value,
          discount: parseFloat(discountInput.value) || 0,
          tax_rate: parseFloat(taxRateInput.value) || 0,
          items,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.success) {
        bootstrap.Modal.getOrCreateInstance(customerModalEl).hide();
        showError(data.error || "Failed to generate bill.");
        confirmBillBtn.disabled = false;
        confirmBillBtn.innerHTML = '<i class="bi bi-check2-circle me-1"></i>Confirm &amp; Generate Bill';
        return;
      }
      // Replace history entry so browser Back button cannot return to the completed bill's cart
      window.location.replace(data.redirect_url);
    } catch (err) {
      bootstrap.Modal.getOrCreateInstance(customerModalEl).hide();
      showError("Network error while saving bill.");
      confirmBillBtn.disabled = false;
      confirmBillBtn.innerHTML = '<i class="bi bi-check2-circle me-1"></i>Confirm &amp; Generate Bill';
    }
  });

  // Ensure a fresh cart if the page is restored from browser back/forward cache
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) {
      window.location.reload();
    }
  });

  renderCart();
})();

