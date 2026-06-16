/**
 * Auth store — JWT token, user info, login/logout, localStorage persistence.
 */

import { create } from "zustand";
import { ApiError, login as apiLogin, setToken } from "@/api/client";
import type { AuthUser, LoginRequest } from "@/types/api";

const TOKEN_KEY = "lip_access_token";
const USER_KEY = "lip_user";

function decodeJwtPayload(token: string): Record<string, unknown> {
  const part = token.split(".")[1];
  if (!part) throw new Error("Invalid token");
  const base64 = part.replace(/-/g, "+").replace(/_/g, "/");
  const json = atob(base64);
  return JSON.parse(json) as Record<string, unknown>;
}

interface AuthState {
  token: string | null;
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoggingIn: boolean;
  loginError: string | null;

  login: (req: LoginRequest) => Promise<void>;
  logout: () => void;
  hydrate: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: null,
  user: null,
  isAuthenticated: false,
  isLoggingIn: false,
  loginError: null,

  login: async (req: LoginRequest) => {
    set({ isLoggingIn: true, loginError: null });
    try {
      const res = await apiLogin(req);
      const token = res.access_token;

      const payload = decodeJwtPayload(token);
      const user: AuthUser = {
        id: Number(payload.sub),
        username: req.username,
        full_name: req.username,
        role: payload.role as AuthUser["role"],
        branch_id: (payload.branch_id as number | undefined) ?? null,
      };

      localStorage.setItem(TOKEN_KEY, token);
      localStorage.setItem(USER_KEY, JSON.stringify(user));
      setToken(token);

      set({
        token,
        user,
        isAuthenticated: true,
        isLoggingIn: false,
        loginError: null,
      });
    } catch (err: unknown) {
      const message =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Login failed";
      set({ isLoggingIn: false, loginError: message });
    }
  },

  logout: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    setToken(null);
    set({
      token: null,
      user: null,
      isAuthenticated: false,
      loginError: null,
    });
  },

  hydrate: () => {
    const token = localStorage.getItem(TOKEN_KEY);
    const userJson = localStorage.getItem(USER_KEY);
    if (token && userJson) {
      try {
        const payload = decodeJwtPayload(token);
        const exp = payload.exp as number | undefined;
        if (exp !== undefined && exp * 1000 < Date.now()) {
          localStorage.removeItem(TOKEN_KEY);
          localStorage.removeItem(USER_KEY);
          setToken(null);
          set({ token: null, user: null, isAuthenticated: false });
          return;
        }

        const user = JSON.parse(userJson) as AuthUser;
        setToken(token);
        set({ token, user, isAuthenticated: true });
      } catch {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
      }
    }
  },
}));
