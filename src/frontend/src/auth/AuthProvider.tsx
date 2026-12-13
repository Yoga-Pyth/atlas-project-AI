import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";

import {
  clearStoredBearerToken,
  getStoredBearerToken,
  storeBearerToken,
  validateBearerToken,
} from "../services/authService";

interface AuthContextValue {
  token: string | null;
  isReady: boolean;
  sessionNotice: string | null;
  signIn: (token: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(getStoredBearerToken);
  const [isReady, setIsReady] = useState(false);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const storedToken = getStoredBearerToken();

    if (!storedToken) {
      setIsReady(true);
      return () => {
        active = false;
      };
    }

    void validateBearerToken(storedToken)
      .catch(() => {
        clearStoredBearerToken();
        if (active) {
          setToken(null);
          setSessionNotice("Your saved session could not be verified. Sign in again.");
        }
      })
      .finally(() => {
        if (active) {
          setIsReady(true);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  const signIn = useCallback(async (candidate: string) => {
    await validateBearerToken(candidate);
    storeBearerToken(candidate);
    setToken(candidate);
    setSessionNotice(null);
  }, []);

  const signOut = useCallback(() => {
    clearStoredBearerToken();
    setToken(null);
  }, []);

  const value = useMemo(
    () => ({ token, isReady, sessionNotice, signIn, signOut }),
    [token, isReady, sessionNotice, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return context;
}
