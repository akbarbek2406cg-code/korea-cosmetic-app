const tg = window.Telegram?.WebApp;
if (tg) {
  try {
    tg.ready();
    tg.expand();
  } catch (err) {
    console.warn("Telegram WebApp ishga tushirishda xatolik:", err);
  }
}

let products = [];
let cart = [];

const productsGrid = document.getElementById("productsGrid");
const cartCount = document.getElementById("cartCount");
const cartModal = document.getElementById("cartModal");
const cartItemsEl = document.getElementById("cartItems");
const cartTotalEl = document.getElementById("cartTotal");

function formatPrice(num) {
  return Number(num || 0).toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ") + " so‘m";
}

async function loadProducts(category = "Barchasi") {
  productsGrid.innerHTML = `<p class="loading">Mahsulotlar yuklanmoqda...</p>`;
  try {
    const url = category === "Barchasi"
      ? "/api/products"
      : `/api/products?category=${encodeURIComponent(category)}`;
    const res = await fetch(url);
    if (!res.ok) {
      throw new Error(`Server xatoligi: ${res.status}`);
    }
    const data = await res.json();
    products = data.products || [];
    renderProducts();
  } catch (err) {
    console.error("Mahsulotlarni yuklashda xatolik:", err);
    productsGrid.innerHTML = `<p class="loading">Xatolik yuz berdi: ${err.message}</p>`;
  }
}

function renderProducts() {
  if (!products.length) {
    productsGrid.innerHTML = `<p class="loading">Bu bo‘limda hozircha mahsulot yo‘q.</p>`;
    return;
  }
  productsGrid.innerHTML = products.map(p => `
    <div class="card">
      <img src="${p.image_url}" alt="${p.name}" onerror="this.src='https://via.placeholder.com/300x300.png?text=No+Image'" />
      <div class="card-body">
        <span class="brand">${p.brand}</span>
        <h3 class="title">${p.name}</h3>
        <p class="meta">${p.volume || ""} • ${p.skin_type}</p>
        <div class="price-row">
          <span class="price">${formatPrice(p.price)}</span>
          <button class="add-btn" onclick="addToCart(${p.id})">+ Qo‘shish</button>
        </div>
      </div>
    </div>
  `).join("");
}

function addToCart(id) {
  const product = products.find(p => p.id === id);
  if (!product) return;
  const existing = cart.find(i => i.id === id);
  if (existing) {
    existing.qty += 1;
  } else {
    cart.push({ id: product.id, name: product.name, price: product.price, qty: 1 });
  }
  updateCartUI();
}

function changeQty(id, delta) {
  const item = cart.find(i => i.id === id);
  if (!item) return;
  item.qty += delta;
  if (item.qty <= 0) {
    cart = cart.filter(i => i.id !== id);
  }
  updateCartUI();
}

function updateCartUI() {
  const totalQty = cart.reduce((s, i) => s + i.qty, 0);
  const totalPrice = cart.reduce((s, i) => s + i.price * i.qty, 0);
  cartCount.textContent = totalQty;
  cartTotalEl.textContent = formatPrice(totalPrice);

