import { useCallback, useEffect, useRef, useState } from "react";

/** Loads data when the page opens and whenever `deps` change. Late answers to old requests are ignored. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  const latest = useRef(0);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const reload = useCallback(async () => {
    const request = ++latest.current;
    setState((previous) => ({ data: previous.data, loading: true }));
    try {
      const data = await load();
      if (request === latest.current) setState({ data, loading: false });
    } catch (error) {
      if (request === latest.current) {
        setState((previous) => ({ data: previous.data, error: (error as Error).message, loading: false }));
      }
    }
  }, deps);

  useEffect(() => {
    void reload();
    return () => {
      latest.current++;
    };
  }, [reload]);

  return { ...state, reload };
}

export function formatDate(iso: string): string {
  // The server stores UTC, and SQLite drops the time zone marker
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/.test(iso) ? iso : `${iso}Z`);
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" }).format(date);
}

export const formatNumber = (value: number) => new Intl.NumberFormat("en").format(value);

export function countOf(count: number, one: string, many = `${one}s`): string {
  return `${formatNumber(count)} ${count === 1 ? one : many}`;
}

/** Whether phones on other networks would fail to open this address. */
export function isPrivateAddress(url: string): boolean {
  try {
    const host = new URL(url).hostname;
    return /^(localhost|127\.|0\.0\.0\.0|\[::1\])/.test(host);
  } catch {
    return true;
  }
}
