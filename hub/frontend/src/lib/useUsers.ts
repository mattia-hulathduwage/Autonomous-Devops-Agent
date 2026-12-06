import { useCallback, useEffect, useState } from "react";
import { getUsers } from "../api/client";
import type { User } from "../api/types";

/** User list for super-user screens. Pass enabled=false for regular users (the endpoint is super-only). */
export function useUsers(enabled = true) {
  const [users, setUsers] = useState<User[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    if (!enabled) return;
    try {
      setUsers(await getUsers());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoaded(true);
    }
  }, [enabled]);

  useEffect(() => {
    reload();
  }, [reload]);

  return { users, loaded, error, reload };
}
