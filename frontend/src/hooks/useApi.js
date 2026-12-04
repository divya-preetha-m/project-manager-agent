import { useCallback, useEffect, useState } from "react";
import api, { apiError } from "../api/client";

/**
 * Small data hook: GET on mount and when `path` changes, with a manual refresh.
 * Pass `null` as the path to skip the request.
 */
export function useApi(path, { enabled = true } = {}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(Boolean(path) && enabled);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    if (!path || !enabled) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const response = await api.get(path);
      setData(response.data);
      setError(null);
      return response.data;
    } catch (err) {
      setError(apiError(err));
      return null;
    } finally {
      setLoading(false);
    }
  }, [path, enabled]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return { data, loading, error, refresh, setData };
}
