import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import {
  addCartLine as addLineStorage,
  cartItemCount,
  cartTotal,
  clearCart as clearCartStorage,
  loadCart,
  removeCartLine as removeLineStorage,
  saveCart,
  setCartLineQty,
} from "../services/cartStorage";
import { useAuth } from "./AuthContext";

const CartContext = createContext(null);

export function CartProvider({ children }) {
  const { user } = useAuth();
  const scope = user?.email || user?.id || "guest";
  const [items, setItems] = useState(() => loadCart(scope));

  useEffect(() => {
    setItems(loadCart(scope));
  }, [scope]);

  useEffect(() => {
    const onStorage = (e) => {
      if (e.key === null || e.key === `virtualgems_cart_${String(scope).replace(/[^a-zA-Z0-9_-]/g, "_")}`) {
        setItems(loadCart(scope));
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [scope]);

  const sync = useCallback((next) => {
    saveCart(next, scope);
    setItems(next);
  }, [scope]);

  const addItem = useCallback(
    (item) => {
      const next = addLineStorage(item, scope);
      setItems(next);
      return next;
    },
    [scope]
  );

  const removeItem = useCallback((id) => {
    const next = removeLineStorage(id, scope);
    setItems(next);
  }, [scope]);

  const setQty = useCallback((id, qty) => {
    const next = setCartLineQty(id, qty, scope);
    setItems(next);
  }, [scope]);

  const clearCart = useCallback(() => {
    const next = clearCartStorage(scope);
    setItems(next);
  }, [scope]);

  const count = useMemo(() => cartItemCount(items), [items]);
  const total = useMemo(() => cartTotal(items), [items]);

  const value = useMemo(
    () => ({
      items,
      count,
      total,
      addItem,
      removeItem,
      setQty,
      clearCart,
      sync,
    }),
    [items, count, total, addItem, removeItem, setQty, clearCart, sync]
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart() {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used within CartProvider");
  return ctx;
}
