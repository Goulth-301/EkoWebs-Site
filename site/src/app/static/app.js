const bagStorageKey = "ecommerce-hub-demo-bag-v1";
const featuredIds = ["iphone-17e", "galaxy-a37", "pixel-10a", "motorola-edge-70"];
let bag = readBag();
let catalogPromise;

function readBag() {
  try {
    const value = JSON.parse(window.localStorage.getItem(bagStorageKey) || "{}");
    if (!value || typeof value !== "object" || Array.isArray(value)) return {};
    return Object.fromEntries(
      Object.entries(value).filter(([sku, quantity]) =>
        typeof sku === "string" && sku.length <= 40 && Number.isInteger(quantity) && quantity > 0 && quantity <= 20,
      ),
    );
  } catch {
    return {};
  }
}

function saveBag() {
  try {
    window.localStorage.setItem(bagStorageKey, JSON.stringify(bag));
  } catch {
    // Controls remain usable until this page is refreshed if storage is unavailable.
  }
  updateBagCount();
}

function itemCount() {
  return Object.values(bag).reduce((total, quantity) => total + quantity, 0);
}

function updateBagCount() {
  const count = document.querySelector("#bag-count");
  const link = document.querySelector(".bag-link");
  if (count) count.textContent = String(itemCount());
  if (link) link.setAttribute("aria-label", `Shopping bag, ${itemCount()} ${itemCount() === 1 ? "item" : "items"}`);
}

function moneyFromCents(cents) {
  return new Intl.NumberFormat("pl-PL", { style: "currency", currency: "PLN" }).format(cents / 100);
}

function configurationLabel(variant) {
  return `${variant.storageGB} GB · ${variant.ramGB} GB RAM · ${variant.color.replaceAll("-", " ")}`;
}

async function getCatalog() {
  if (!catalogPromise) {
    catalogPromise = fetch("/api/products")
      .then((response) => {
        if (!response.ok) throw new Error("Catalog unavailable");
        return response.json();
      })
      .then((data) => {
        if (!Array.isArray(data.products)) throw new Error("Invalid catalog response");
        return data.products;
      });
  }
  return catalogPromise;
}

function normalizeBag(products) {
  const variants = new Map(products.flatMap((product) => product.variants.map((variant) => [variant.sku, variant])));
  bag = Object.fromEntries(Object.entries(bag).filter(([sku, quantity]) => {
    const variant = variants.get(sku);
    return variant && variant.stock > 0 && quantity <= Math.min(20, variant.stock);
  }));
  saveBag();
}

function addToBag(variant, feedbackNode = null) {
  if (!variant || variant.stock < 1) {
    if (feedbackNode) feedbackNode.textContent = "This configuration is currently out of stock.";
    return false;
  }
  const current = bag[variant.sku] || 0;
  if (current >= Math.min(20, variant.stock)) {
    if (feedbackNode) feedbackNode.textContent = "Your bag already has the available demo quantity for this configuration.";
    return false;
  }
  bag[variant.sku] = current + 1;
  saveBag();
  if (feedbackNode) feedbackNode.textContent = "Added to your bag. Checkout is a demo and will not submit an order.";
  return true;
}

function productPhoto(product, className = "product-photo") {
  const frame = document.createElement("div");
  frame.className = className;
  if (product.imageUrl) {
    const image = document.createElement("img");
    image.src = product.imageUrl;
    image.alt = `${product.name} smartphone`;
    image.loading = "lazy";
    image.addEventListener("error", () => {
      frame.classList.add("photo-missing");
      frame.textContent = product.name;
    }, { once: true });
    frame.append(image);
  } else {
    frame.classList.add("photo-missing");
    frame.textContent = product.name;
  }
  return frame;
}

function cheapestAvailable(product) {
  return product.variants
    .filter((variant) => variant.stock > 0)
    .sort((a, b) => a.pricePLN - b.pricePLN)[0] || null;
}

function makeProductCard(product) {
  const card = document.createElement("article");
  card.className = "product-card";
  const variant = cheapestAvailable(product);
  const photoLink = document.createElement("a");
  photoLink.href = `/product/${encodeURIComponent(product.id)}`;
  photoLink.setAttribute("aria-label", `View ${product.name}`);
  photoLink.append(productPhoto(product));

  const details = document.createElement("div");
  details.className = "product-card-info";
  const brand = document.createElement("p");
  brand.className = "product-brand";
  brand.textContent = product.brand;
  const heading = document.createElement("div");
  heading.className = "product-card-heading";
  const name = document.createElement("a");
  name.href = `/product/${encodeURIComponent(product.id)}`;
  name.className = "product-name";
  name.textContent = product.name;
  heading.append(name);
  const description = document.createElement("p");
  description.className = "product-description";
  description.textContent = product.description;
  const tech = document.createElement("p");
  tech.className = "product-short-specs";
  const screen = product.specs.screenInches ? `${product.specs.screenInches}-inch display` : "Smartphone";
  const camera = product.specs.mainCameraMP ? `${product.specs.mainCameraMP} MP camera` : "";
  tech.textContent = [screen, camera].filter(Boolean).join(" · ");

  const purchase = document.createElement("div");
  purchase.className = "product-card-purchase";
  const priceBlock = document.createElement("div");
  const priceLabel = document.createElement("span");
  priceLabel.className = "price-caption";
  priceLabel.textContent = variant ? "From" : "Availability";
  const price = document.createElement("strong");
  price.className = "product-price";
  price.textContent = variant ? moneyFromCents(variant.pricePLN) : "Sold out";
  priceBlock.append(priceLabel, price);
  const addButton = document.createElement("button");
  addButton.type = "button";
  addButton.className = "button button-small button-outline";
  addButton.textContent = variant ? "Add to bag +" : "Out of stock";
  addButton.disabled = !variant;
  addButton.setAttribute("aria-label", variant ? `Add ${product.name} to bag` : `${product.name} is out of stock`);
  addButton.addEventListener("click", () => {
    if (addToBag(variant)) {
      addButton.textContent = "Added ✓";
      window.setTimeout(() => { addButton.textContent = "Add to bag +"; }, 1100);
    }
  });
  purchase.append(priceBlock, addButton);
  details.append(brand, heading, description, tech, purchase);
  card.append(photoLink, details);
  return card;
}

function renderProducts(target, products, emptyState) {
  target.replaceChildren(...products.map(makeProductCard));
  if (emptyState) emptyState.hidden = products.length > 0;
}

async function setupHome() {
  const grid = document.querySelector("#home-featured");
  if (!grid) return;
  const errorNode = document.querySelector("#home-error");
  try {
    const products = await getCatalog();
    normalizeBag(products);
    const byId = new Map(products.map((product) => [product.id, product]));
    const featured = featuredIds.map((id) => byId.get(id)).filter(Boolean);
    const selection = (featured.length ? featured : products).slice(0, Number(grid.dataset.productLimit) || 4);
    renderProducts(grid, selection, errorNode);
  } catch {
    if (errorNode) errorNode.hidden = false;
  }
}

async function setupShop() {
  const grid = document.querySelector("#product-grid");
  if (!grid) return;
  const search = document.querySelector("#search-input");
  const brandSelect = document.querySelector("#brand-select");
  const sortSelect = document.querySelector("#sort-select");
  const resultCount = document.querySelector("#result-count");
  const emptyState = document.querySelector("#empty-state");
  try {
    const allProducts = await getCatalog();
    normalizeBag(allProducts);
    const render = () => {
      const query = search.value.trim().toLocaleLowerCase();
      const brand = brandSelect.value;
      let products = allProducts.filter((product) => {
        const searchable = [product.name, product.brand, product.description, ...product.tags, ...product.useCases, ...Object.values(product.specs)]
          .join(" ").toLocaleLowerCase();
        return (!query || searchable.includes(query)) && (brand === "all" || product.brand === brand);
      });
      if (sortSelect.value === "price-asc") products.sort((a, b) => (cheapestAvailable(a)?.pricePLN ?? Infinity) - (cheapestAvailable(b)?.pricePLN ?? Infinity));
      if (sortSelect.value === "price-desc") products.sort((a, b) => (cheapestAvailable(b)?.pricePLN ?? -Infinity) - (cheapestAvailable(a)?.pricePLN ?? -Infinity));
      if (sortSelect.value === "name-asc") products.sort((a, b) => a.name.localeCompare(b.name));
      renderProducts(grid, products, emptyState);
      if (resultCount) resultCount.textContent = `${products.length} ${products.length === 1 ? "model" : "models"}`;
    };
    search.addEventListener("input", render);
    brandSelect.addEventListener("change", render);
    sortSelect.addEventListener("change", render);
    render();
  } catch {
    grid.textContent = "The catalog could not load. Refresh the page to try again.";
  }
}

async function setupProductDetail() {
  const selector = document.querySelector("#variant-select");
  const addButton = document.querySelector("[data-add-variant]");
  if (!selector || !addButton) return;
  const priceNode = document.querySelector("#detail-price");
  const stockNode = document.querySelector("#stock-note");
  const feedback = document.querySelector("#detail-feedback");
  const updateSelection = () => {
    const option = selector.selectedOptions[0];
    if (!option) {
      addButton.disabled = true;
      return;
    }
    const stock = Number(option.dataset.stock || 0);
    priceNode.textContent = moneyFromCents(Number(option.dataset.pricePln || 0));
    stockNode.textContent = stock > 0 ? `${stock} available in this demo catalog.` : "Out of stock in this configuration.";
    addButton.disabled = stock < 1;
    if (feedback) feedback.textContent = "";
  };
  selector.addEventListener("change", updateSelection);
  updateSelection();
  try {
    const products = await getCatalog();
    normalizeBag(products);
    const productId = document.querySelector("[data-product-id]")?.dataset.productId;
    const product = products.find((item) => item.id === productId);
    addButton.addEventListener("click", () => {
      const variant = product?.variants.find((item) => item.sku === selector.value);
      addToBag(variant, feedback);
    });
  } catch {
    addButton.disabled = true;
    if (feedback) feedback.textContent = "The catalog could not load. Refresh the page to try again.";
  }
}

function makeBagRow(product, variant, quantity, onChange) {
  const row = document.createElement("article");
  row.className = "bag-row";
  const photo = productPhoto(product, "bag-product-photo");
  const details = document.createElement("div");
  details.className = "bag-item-detail";
  const brand = document.createElement("p");
  brand.className = "product-brand";
  brand.textContent = product.brand;
  const name = document.createElement("a");
  name.href = `/product/${encodeURIComponent(product.id)}`;
  name.textContent = product.name;
  const config = document.createElement("p");
  config.className = "bag-configuration";
  config.textContent = configurationLabel(variant);
  details.append(brand, name, config);

  const controls = document.createElement("div");
  controls.className = "quantity-controls";
  const decrease = document.createElement("button");
  decrease.type = "button";
  decrease.setAttribute("aria-label", `Remove one ${product.name}`);
  decrease.textContent = "−";
  const count = document.createElement("span");
  count.textContent = String(quantity);
  const increase = document.createElement("button");
  increase.type = "button";
  increase.setAttribute("aria-label", `Add one ${product.name}`);
  increase.textContent = "+";
  increase.disabled = quantity >= Math.min(20, variant.stock);
  decrease.addEventListener("click", () => onChange(variant.sku, -1));
  increase.addEventListener("click", () => onChange(variant.sku, 1));
  controls.append(decrease, count, increase);
  const linePrice = document.createElement("strong");
  linePrice.className = "bag-line-total";
  linePrice.textContent = moneyFromCents(variant.pricePLN * quantity);
  const remove = document.createElement("button");
  remove.className = "remove-item";
  remove.type = "button";
  remove.textContent = "Remove";
  remove.addEventListener("click", () => onChange(variant.sku, -quantity));
  row.append(photo, details, controls, linePrice, remove);
  return row;
}

function changeQuantity(sku, amount) {
  const next = (bag[sku] || 0) + amount;
  if (next <= 0) delete bag[sku];
  else bag[sku] = Math.min(20, next);
  saveBag();
  setupBag();
}

async function setupBag() {
  const container = document.querySelector("#bag-items");
  if (!container) return;
  const empty = document.querySelector("#bag-empty");
  const subtotalNode = document.querySelector("#bag-subtotal");
  const totalNode = document.querySelector("#bag-total");
  const checkoutLink = document.querySelector("#checkout-link");
  try {
    const products = await getCatalog();
    normalizeBag(products);
    const variants = new Map(products.flatMap((product) => product.variants.map((variant) => [variant.sku, { product, variant }])));
    container.replaceChildren();
    let subtotal = 0;
    for (const [sku, quantity] of Object.entries(bag)) {
      const entry = variants.get(sku);
      if (!entry) continue;
      subtotal += entry.variant.pricePLN * quantity;
      container.append(makeBagRow(entry.product, entry.variant, quantity, changeQuantity));
    }
    const isEmpty = container.childElementCount === 0;
    if (empty) empty.hidden = !isEmpty;
    if (subtotalNode) subtotalNode.textContent = moneyFromCents(subtotal);
    if (totalNode) totalNode.textContent = moneyFromCents(subtotal);
    if (checkoutLink) {
      checkoutLink.setAttribute("aria-disabled", String(isEmpty));
      checkoutLink.tabIndex = isEmpty ? -1 : 0;
    }
  } catch {
    container.textContent = "The shopping bag could not load. Refresh the page to try again.";
  }
}

function makePayRow(product, variant, quantity) {
  const row = document.createElement("article");
  row.className = "pay-item";
  const photo = productPhoto(product, "pay-item-photo");
  const details = document.createElement("div");
  details.className = "pay-item-detail";
  const brand = document.createElement("p");
  brand.className = "pay-item-brand";
  brand.textContent = product.brand;
  const name = document.createElement("p");
  name.className = "pay-item-name";
  name.textContent = product.name;
  const config = document.createElement("p");
  config.className = "pay-item-config";
  config.textContent = `${configurationLabel(variant)} · Qty ${quantity}`;
  details.append(brand, name, config);
  const price = document.createElement("strong");
  price.className = "pay-item-price";
  price.textContent = moneyFromCents(variant.pricePLN * quantity);
  row.append(photo, details, price);
  return row;
}

async function postJson(url, body, csrfToken) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken || "" },
    body: JSON.stringify(body),
  });
  if (response.status === 401) {
    window.location.href = "/login";
    return null;
  }
  const data = await response.json().catch(() => ({}));
  return { ok: response.ok, status: response.status, data };
}

function readCardForm() {
  const value = (id) => (document.querySelector(id)?.value || "").trim();
  const card = {
    cardNumber: value("#card-number"),
    expiryMonth: Number.parseInt(value("#card-month"), 10),
    expiryYear: Number.parseInt(value("#card-year"), 10),
    cvv: value("#card-cvv"),
  };
  const digits = card.cardNumber.replaceAll(" ", "");
  if (!/^[0-9]{13,19}$/.test(digits)) return { error: "Enter a card number with 13 to 19 digits." };
  if (!(card.expiryMonth >= 1 && card.expiryMonth <= 12)) return { error: "Enter the expiry month as a number from 1 to 12." };
  if (!(card.expiryYear >= 2000 && card.expiryYear <= 2099)) return { error: "Enter the expiry year with four digits, for example 2030." };
  if (!/^[0-9]{3,4}$/.test(card.cvv)) return { error: "Enter the 3 or 4 digit CVV." };
  return { card };
}

function clearCardForm() {
  for (const id of ["#card-number", "#card-month", "#card-year", "#card-cvv"]) {
    const input = document.querySelector(id);
    if (input) input.value = "";
  }
}

function setText(id, text) {
  const node = document.querySelector(id);
  if (node) node.textContent = text;
}

async function setupCheckout() {
  const container = document.querySelector("#checkout-items");
  if (!container) return;
  const form = document.querySelector("#payment-form");
  const payButton = document.querySelector("#pay-button");
  const message = document.querySelector("#payment-message");
  const checkoutView = document.querySelector("#checkout-view");
  const approvedPanel = document.querySelector("#payment-approved");
  const declinedPanel = document.querySelector("#payment-declined");
  let orderId = null; // created once; a declined order can be paid again with another card

  const showMessage = (text) => {
    if (!message) return;
    message.textContent = text;
    message.hidden = !text;
  };
  const showView = (view) => {
    if (checkoutView) checkoutView.hidden = view !== "checkout";
    if (approvedPanel) approvedPanel.hidden = view !== "approved";
    if (declinedPanel) declinedPanel.hidden = view !== "declined";
    window.scrollTo({ top: 0 });
  };

  try {
    const products = await getCatalog();
    normalizeBag(products);
    const variants = new Map(products.flatMap((product) => product.variants.map((variant) => [variant.sku, { product, variant }])));
    container.replaceChildren();
    let total = 0;
    for (const [sku, quantity] of Object.entries(bag)) {
      const entry = variants.get(sku);
      if (!entry) continue;
      total += entry.variant.pricePLN * quantity;
      container.append(makePayRow(entry.product, entry.variant, quantity));
    }
    if (!container.childElementCount) container.textContent = "Your bag is empty. Add a phone from the shop first.";
    if (container.childElementCount === 0) {
      const note = document.createElement("p");
      note.className = "pay-empty";
      note.textContent = "Your bag is empty. Add a phone before checking out.";
      container.append(note);
    }
    setText("#checkout-subtotal", moneyFromCents(total));
    setText("#checkout-total", moneyFromCents(total));
    setText("#pay-amount", moneyFromCents(total));
    if (payButton) payButton.disabled = total === 0;
  } catch {
    container.textContent = "Checkout could not load. Refresh the page to try again.";
    if (payButton) payButton.disabled = true;
    return;
  }

  document.querySelector("#retry-payment")?.addEventListener("click", () => {
    showMessage("");
    showView("checkout");
    document.querySelector("#card-number")?.focus();
  });

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const { card, error } = readCardForm();
    if (error) {
      showMessage(error);
      return;
    }
    showMessage("");
    payButton.disabled = true;
    const csrfToken = payButton.dataset.csrf;
    try {
      // 1. Create the order once (Juan's endpoint). The server checks the prices.
      if (!orderId) {
        const items = Object.entries(bag).map(([sku, qty]) => ({ sku, qty }));
        const placed = await postJson("/api/orders", { items }, csrfToken);
        if (!placed) return;
        if (!placed.ok) {
          showMessage(placed.data.detail || "The order could not be placed. Please try again.");
          return;
        }
        orderId = placed.data.id;
        bag = {}; // the order is saved, so the bag is no longer needed
        saveBag();
      }

      // 2. Pay the order. The amount comes from the saved order on the server.
      const paid = await postJson(`/api/orders/${encodeURIComponent(orderId)}/pay`, card, csrfToken);
      if (!paid) return;
      if (!paid.ok) {
        showMessage(paid.data.detail || "The payment could not be processed. Please try again.");
        return;
      }
      const result = paid.data;
      if (result.approved) {
        setText("#approved-order", orderId);
        setText("#approved-auth", result.authCode || "");
        setText("#approved-card", result.panMasked || "");
        setText("#approved-amount", moneyFromCents(result.amount || 0));
        document.querySelector("#approved-order-link")?.setAttribute("href", `/orders/${encodeURIComponent(orderId)}`);
        showView("approved");
      } else {
        setText("#declined-reason", result.message || "Payment declined");
        setText("#declined-code", `Response code ${result.responseCode || "-"}`);
        setText("#declined-card", result.panMasked || "");
        setText("#declined-amount", moneyFromCents(result.amount || 0));
        showView("declined");
      }
    } catch {
      showMessage("The payment could not be sent. Check your connection and try again.");
    } finally {
      clearCardForm(); // never leave card details on the page
      if (payButton) payButton.disabled = false;
    }
  });
}

function setupContact() {
  const form = document.querySelector("#contact-form");
  form?.addEventListener("submit", (event) => {
    event.preventDefault();
    form.reset();
    const response = document.querySelector("#contact-response");
    if (response) response.textContent = "Preview only: your message was cleared and was not sent or saved.";
  });
}

updateBagCount();
function setupAssistant() {
  const form = document.querySelector("#chat-form");
  if (!form) return;
  const log = document.querySelector("#chat-log");
  const input = document.querySelector("#chat-input");
  const send = document.querySelector("#chat-send");
  const reset = document.querySelector("#chat-reset");
  const csrf = form.dataset.csrf || "";
  const add = (who, text) => {
    const bubble = document.createElement("p");
    bubble.className = `chat-bubble chat-${who}`;
    bubble.textContent = text;
    log.append(bubble);
    log.scrollTop = log.scrollHeight;
    return bubble;
  };
  const post = (url, body) => fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    body: JSON.stringify(body),
  });
  add("bot", "Hi, I'm EkoAgent. Ask me about phones, the shop or your orders.");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message) return;
    input.value = "";
    add("user", message);
    const waiting = add("bot", "Thinking…");
    send.disabled = true;
    try {
      const response = await post("/api/chat", { message });
      const data = await response.json().catch(() => ({}));
      if (response.status === 401) {
        waiting.textContent = "Your session expired. ";
        const link = document.createElement("a");
        link.href = "/login";
        link.textContent = "Sign in again";
        waiting.append(link);
        return;
      }
      waiting.textContent = response.ok ? data.reply : (data.detail || "Something went wrong. Please try again.");
      if (response.ok && data.tools && data.tools.length) {
        const note = document.createElement("span");
        note.className = "chat-tools";
        note.textContent = ` (looked up: ${[...new Set(data.tools)].join(", ")})`;
        waiting.append(note);
      }
    } catch {
      waiting.textContent = "I could not reach the server. Please try again.";
    } finally {
      send.disabled = false;
      input.focus();
    }
  });
  reset?.addEventListener("click", async () => {
    await post("/api/chat/reset", {}).catch(() => {});
    log.replaceChildren();
    add("bot", "Conversation cleared. What would you like to know?");
  });
}

setupHome();
setupShop();
setupProductDetail();
setupBag();
setupCheckout();
setupContact();
setupAssistant();
