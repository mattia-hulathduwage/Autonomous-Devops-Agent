import { useEffect, useState, type MouseEvent } from "react";

// Minimal client-side routing: the Hub serves index.html for every non-API path,
// and this keeps the current path in sync with history.pushState / Back button.

const NAV_EVENT = "acrwin:navigate";

export function navigate(path: string): void {
  if (path === window.location.pathname) return;
  window.history.pushState({ inApp: true }, "", path);
  window.dispatchEvent(new Event(NAV_EVENT));
  window.scrollTo(0, 0);
}

export function usePath(): string {
  const [path, setPath] = useState(window.location.pathname);
  useEffect(() => {
    const update = () => setPath(window.location.pathname);
    window.addEventListener("popstate", update);
    window.addEventListener(NAV_EVENT, update);
    return () => {
      window.removeEventListener("popstate", update);
      window.removeEventListener(NAV_EVENT, update);
    };
  }, []);
  return path;
}

/** Plain-left-click navigates in-app; ctrl/middle-click still opens a new tab. */
export function onLinkClick(path: string) {
  return (e: MouseEvent) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    navigate(path);
  };
}
