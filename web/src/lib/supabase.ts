"use client";

import { createClient, type SupabaseClient } from "@supabase/supabase-js";

// Browser client for Supabase Auth only. Data never goes through it: the browser talks to
// our API, which checks the session token on every request.
let client: SupabaseClient | null = null;

/** False (the default) means no sign-in at all: everyone is the local owner. */
export function authRequired(): boolean {
  return process.env.NEXT_PUBLIC_AUTH_REQUIRED === "true";
}

export function authConfigured(): boolean {
  return Boolean(process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY);
}

export function supabase(): SupabaseClient {
  if (!client) {
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
    if (!url || !key) throw new Error("Sign-in is not configured (NEXT_PUBLIC_SUPABASE_URL / _PUBLISHABLE_KEY).");
    client = createClient(url, key, {
      auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
    });
  }
  return client;
}

/** The current access token (refreshed automatically when close to expiry), or null. */
export async function accessToken(): Promise<string | null> {
  if (!authRequired() || !authConfigured()) return null;
  const { data } = await supabase().auth.getSession();
  return data.session?.access_token ?? null;
}
