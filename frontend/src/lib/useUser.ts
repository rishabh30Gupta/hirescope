"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api, auth, type User } from "./api";

/** Loads the signed-in user and sends them to /login or /onboarding when needed. */
export function useUser(opts: { requireOnboarded?: boolean } = {}) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    if (!auth.token) {
      router.replace("/login");
      return;
    }
    api
      .me()
      .then((u) => {
        if (opts.requireOnboarded && !u.onboarded) router.replace("/onboarding");
        else setUser(u);
      })
      .catch(() => router.replace("/login"));
  }, [router, opts.requireOnboarded]);

  return user;
}
