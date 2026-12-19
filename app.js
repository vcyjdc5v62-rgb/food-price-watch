// Google Analytics (GA4)
window.dataLayer = window.dataLayer || [];
function gtag() { dataLayer.push(arguments); }
gtag("js", new Date());
gtag("config", "G-WQXKJFL4K4");

const state = { items: [], category: "すべて", query: "", sort: "default", watch: new Set() };

try {
  const saved = JSON.parse(localStorage.getItem("fpw-watch") || "[]");
  saved.forEach((u) => state.watch.add(u));
} catch (e) {}

function yen(n) {
  return "¥" + Number(n).toLocaleString("ja-JP");
}

// prices.json 由来の文字列を innerHTML に入れる前にエスケープする。
// データ側に "P&amp;G" のようなエンティティが残っている場合があるため、
// 基本エンティティを先にデコードしてからエスケープし、二重エスケープを防ぐ。
function esc(s) {
  return String(s ?? "")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#0?39;|&apos;/g, "'")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// prev_price は、同一出品か、同一JANで入数表記も一致する場合だけ
// 日次更新側で付与される（代表商品の入れ替わりによる見かけの変動を出さないため）。
function diffBadge(i) {
  const prev = Number(i.prev_price);
  if (!prev || prev === Number(i.price)) return "";
  const diff = Number(i.price) - prev;
  const pct = Math.round((diff / prev) * 100);
  const cls = diff < 0 ? "diff down" : "diff up";
  const arrow = diff < 0 ? "▼" : "▲";
  return `<p class="${cls}">前日比 ${arrow}${yen(Math.abs(diff))}（${diff < 0 ? "" : "+"}${pct}%）</p>`;
}

// shipping は日次更新側で Yahoo! API の送料区分（送料無料／条件付き送料無料／設定なし）を付与する。
// 「設定なし」は送料無料が明示されていない出品なので、無料とは表示しない。
function shippingBadge(i) {
  if (i.shipping === "送料無料") return `<p class="shipping free">送料無料</p>`;
  if (i.shipping === "条件付き送料無料") return `<p class="shipping conditional">条件付き送料無料</p>`;
  if (i.shipping) return `<p class="shipping unknown">送料要確認</p>`;
  return "";
}

function saveWatch() {
  try {
    localStorage.setItem("fpw-watch", JSON.stringify([...state.watch]));
  } catch (e) {}
}

function renderTabs() {
  const cats = ["すべて", ...new Set(state.items.map((i) => i.category))];
  const tabs = document.getElementById("tabs");
  tabs.innerHTML = "";
  cats.forEach((c) => {
    const b = document.createElement("button");
    b.textContent = c;
    b.className = "tab" + (state.category === c ? " active" : "");
    b.addEventListener("click", () => {
      state.category = c;
      render();
    });
    tabs.appendChild(b);
  });
}

function visibleItems() {
  let list = state.items.filter(
    (i) =>
      (state.category === "すべて" || i.category === state.category) &&
      (i.name + i.store).toLowerCase().includes(state.query.toLowerCase())
  );
  if (state.sort === "price-asc") list = [...list].sort((a, b) => a.price - b.price);
  if (state.sort === "price-desc") list = [...list].sort((a, b) => b.price - a.price);
  if (state.sort === "name") list = [...list].sort((a, b) => a.name.localeCompare(b.name, "ja"));
  return list;
}

function render() {
  renderTabs();
  const grid = document.getElementById("grid");
  const list = visibleItems();
  document.getElementById("empty").hidden = list.length > 0;
  grid.innerHTML = "";
  list.forEach((i) => {
    const card = document.createElement("article");
    card.className = "card";
    const watched = state.watch.has(i.url);
    card.innerHTML = `
      <div class="card-top">
        <span class="cat">${esc(i.category)}</span>
        <button class="star" aria-label="買い物メモに追加">${watched ? "★" : "☆"}</button>
      </div>
      <h3>${esc(i.name)}</h3>
      <p class="price">${yen(i.price)}</p>
      ${diffBadge(i)}
      ${shippingBadge(i)}
      <p class="store">${esc(i.store)}</p>
      <a class="buy" href="${esc(i.url)}" target="_blank" rel="noopener sponsored">商品を見る</a>
      <a class="buy amazon" href="${esc(amazonUrl(i))}" target="_blank" rel="noopener sponsored">Amazonで探す</a>`;
    card.querySelector(".star").addEventListener("click", () => {
      if (state.watch.has(i.url)) state.watch.delete(i.url);
      else state.watch.add(i.url);
      saveWatch();
      render();
    });
    grid.appendChild(card);
  });
  renderWatch();
}

function renderWatch() {
  const ul = document.getElementById("watch-list");
  const picked = state.items.filter((i) => state.watch.has(i.url));
  document.getElementById("watch-count").textContent = picked.length ? `（${picked.length}件）` : "";
  ul.innerHTML = "";
  picked.forEach((i) => {
    const li = document.createElement("li");
    li.textContent = `${i.name} — ${yen(i.price)}`;
    ul.appendChild(li);
  });
  const total = picked.reduce((s, i) => s + Number(i.price), 0);
  document.getElementById("watch-total").textContent = picked.length
    ? `合計目安：${yen(total)}（送料別）`
    : "カードの ☆ を押すとメモに追加されます。";
}

const VC_BASE = "https://ck.jp.ap.valuecommerce.com/servlet/referral?sid=3789335&pid=892759628&vc_url=";

function affiliateUrl(u) {
  if (!u || u.startsWith("https://ck.jp.ap.valuecommerce.com/")) return u;
  return VC_BASE + encodeURIComponent(u);
}

// Amazonアソシエイトの検索リンク。品目の query（なければ商品名）で検索する。
const AMAZON_TAG = "kouki2308-22";

function amazonUrl(i) {
  const q = i.query || i.name || "";
  return `https://www.amazon.co.jp/s?k=${encodeURIComponent(q)}&tag=${AMAZON_TAG}`;
}

async function load() {
  try {
    const res = await fetch("prices.json");
    const data = await res.json();
    state.items = (data.items || []).map((i) => ({ ...i, url: affiliateUrl(i.url) }));
    document.getElementById("data-meta").textContent =
      `出典：${data.source}／${data.fetched_at} 時点の価格`;
  } catch (e) {
    document.getElementById("data-meta").textContent = "価格データの読み込みに失敗しました。";
  }
  render();
}

document.getElementById("search").addEventListener("input", (e) => {
  state.query = e.target.value;
  render();
});
document.getElementById("sort").addEventListener("change", (e) => {
  state.sort = e.target.value;
  render();
});

load();
