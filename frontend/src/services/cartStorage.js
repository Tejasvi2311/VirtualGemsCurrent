const STORAGE_PREFIX = "virtualgems_cart";
const COOKIE_PREFIX = "virtualgems_cart_v1";
const COOKIE_MAX_DAYS = 400;

function safeScope(scope) {
  return String(scope || "guest").replace(/[^a-zA-Z0-9_-]/g, "_");
}

function keyForScope(scope) {
  return `${STORAGE_PREFIX}_${safeScope(scope)}`;
}

function cookieForScope(scope) {
  return `${COOKIE_PREFIX}_${safeScope(scope)}`;
}

function readCookie(name) {
  const match = document.cookie.match(
    new RegExp(`(?:^|; )${name.replace(/([.$?*|{}()[\]\\/+^])/g, "\\$1")}=([^;]*)`)
  );
  return match ? decodeURIComponent(match[1]) : "";
}

function writeCookie(name, value, days) {
  const d = new Date();
  d.setTime(d.getTime() + days * 24 * 60 * 60 * 1000);
  document.cookie = `${name}=${encodeURIComponent(value)};expires=${d.toUTCString()};path=/;SameSite=Lax`;
}

function normalizeItems(raw) {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((x) => x && x.id != null)
    .map((x) => ({
      id: String(x.id),
      name: x.name || "Item",
      type: x.type || "",
      style: x.style || "",
      image: x.image || "",
      price: Math.max(0, Number(x.price) || 0),
      qty: Math.max(1, Number(x.qty) || 1),
    }));
}

export function loadCart(scope = "guest") {
  const storageKey = keyForScope(scope);
  const cookieKey = cookieForScope(scope);
  try {
    const fromLs = localStorage.getItem(storageKey);
    if (fromLs) {
      const parsed = JSON.parse(fromLs);
      return normalizeItems(parsed);
    }
  } catch {
    // ignore
  }
  try {
    const fromCk = readCookie(cookieKey);
    if (fromCk) {
      const parsed = JSON.parse(fromCk);
      return normalizeItems(parsed);
    }
  } catch {
    // ignore
  }
  return [];
}

export function saveCart(items, scope = "guest") {
  const storageKey = keyForScope(scope);
  const cookieKey = cookieForScope(scope);
  const next = normalizeItems(items);
  try {
    localStorage.setItem(storageKey, JSON.stringify(next));
  } catch {
    // ignore
  }
  const payload = JSON.stringify(next);
  if (payload.length < 3500) {
    try {
      writeCookie(cookieKey, payload, COOKIE_MAX_DAYS);
    } catch {
      // ignore oversized or blocked cookies
    }
  }
}

export function addCartLine(item, scope = "guest") {
  const list = loadCart(scope);
  const id = String(item.id);
  const idx = list.findIndex((x) => x.id === id);
  if (idx >= 0) {
    list[idx] = {
      ...list[idx],
      qty: list[idx].qty + 1,
      name: item.name || list[idx].name,
      type: item.type ?? list[idx].type,
      style: item.style ?? list[idx].style,
      image: item.image ?? list[idx].image,
      price: Number(item.price) > 0 ? Number(item.price) : list[idx].price,
    };
  } else {
    list.push({
      id,
      name: item.name || "Item",
      type: item.type || "",
      style: item.style || "",
      image: item.image || "",
      price: Math.max(0, Number(item.price) || 0),
      qty: 1,
    });
  }
  saveCart(list, scope);
  return list;
}

export function removeCartLine(id, scope = "guest") {
  const list = loadCart(scope).filter((x) => x.id !== String(id));
  saveCart(list, scope);
  return list;
}

export function setCartLineQty(id, qty, scope = "guest") {
  const q = Math.max(0, Math.floor(Number(qty) || 0));
  let list = loadCart(scope);
  if (q === 0) {
    list = list.filter((x) => x.id !== String(id));
  } else {
    const idx = list.findIndex((x) => x.id === String(id));
    if (idx >= 0) list[idx] = { ...list[idx], qty: q };
  }
  saveCart(list, scope);
  return list;
}

export function cartItemCount(items) {
  return items.reduce((n, x) => n + (x.qty || 1), 0);
}

export function cartTotal(items) {
  return items.reduce((sum, x) => sum + (Number(x.price) || 0) * (x.qty || 1), 0);
}

export function clearCart(scope = "guest") {
  saveCart([], scope);
  return [];
}
