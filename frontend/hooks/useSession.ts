"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/services/api";
import type { User } from "@/types/api";

export function useSession() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<User>("/auth/me")
      .then(setUser)
      .catch((e: ApiError) => {
        if (e.status === 401) router.replace("/login");
        else setError(e.message);
      });
  }, [router]);

  async function logout() {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    router.replace("/login");
  }

  return { user, error, logout };
}
