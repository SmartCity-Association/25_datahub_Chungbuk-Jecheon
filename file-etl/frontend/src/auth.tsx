import { createContext, useContext } from "react";

export const AuthContext = createContext<string | null>(null);
export const useUsername = () => useContext(AuthContext);
export const ApiAccessContext = createContext<{
  secret: string;
  setSecret: (value: string) => void;
}>({ secret: "", setSecret: () => {} });
export const useApiAccess = () => useContext(ApiAccessContext);
export function loginHref(route = window.location.hash.slice(2) || "datasets") {
  return `#/login?next=${encodeURIComponent(route)}`;
}
