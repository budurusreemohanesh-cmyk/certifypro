import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { getMe, whenSignedOut, type ApiError, type Me, type Role } from "./api";
import { Loading, LoadError } from "./components/ui";

const RANK: Record<Role, number> = { volunteer: 1, organiser: 2, owner: 3 };

interface Auth {
  me: Me | null; // null when signed out
  refresh: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>();
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setError("");
    try {
      setMe(await getMe());
    } catch (failure) {
      if ((failure as ApiError).status === 401) setMe(null);
      else setError((failure as Error).message);
    }
  }, []);

  useEffect(() => {
    whenSignedOut(() => setMe(null));
    void refresh();
  }, [refresh]);

  if (error) {
    return (
      <div className="mx-auto max-w-lg p-6">
        <LoadError message={error} retry={refresh} />
      </div>
    );
  }
  if (me === undefined) return <Loading label="Loading" />;
  return <AuthContext.Provider value={{ me, refresh }}>{children}</AuthContext.Provider>;
}

export function useAuth(): Auth {
  return useContext(AuthContext)!;
}

/** For pages behind sign-in, where there is always someone. */
export function useMe() {
  const { me, refresh } = useAuth();
  return { me: me!, refresh, can: (role: Role) => RANK[me!.role] >= RANK[role] };
}
