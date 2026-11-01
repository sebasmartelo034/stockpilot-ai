"use client";

import { createContext, useContext } from "react";
import type { User } from "@/types/api";

export const SessionContext = createContext<User | null>(null);

export function useUser(): User {
  const u = useContext(SessionContext);
  if (!u) throw new Error("useUser debe usarse dentro del panel autenticado");
  return u;
}
