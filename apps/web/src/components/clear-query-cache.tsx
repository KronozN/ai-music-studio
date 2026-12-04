"use client";

import { useEffect } from "react";
import { getQueryClient } from "@/lib/query/client";

/** Rendered on the sign-in page. Cached API data belongs to the previous session, never the next. */
export function ClearQueryCache() {
  useEffect(() => {
    getQueryClient().clear();
  }, []);
  return null;
}