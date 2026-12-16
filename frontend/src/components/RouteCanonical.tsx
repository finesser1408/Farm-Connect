import { useEffect } from "react";
import { useLocation } from "react-router-dom";

export const CANONICAL_ORIGIN = "https://farmconnect.hpc.ac.zw";

const PUBLIC_EXACT_ROUTES = new Set(["/", "/marketplace", "/about"]);
const PUBLIC_PRODUCT_ROUTE = /^\/product\/[^/]+$/;

/**
 * Resolves the canonical URL for indexable public routes.
 * Excludes query strings and hash fragments (e.g. /about#contact -> /about).
 * Returns null for authenticated, transactional, or unmatched routes.
 */
export function resolveCanonicalUrl(pathname: string): string | null {
  const normalized = pathname === "/" ? "/" : pathname.replace(/\/+$/, "");

  if (PUBLIC_EXACT_ROUTES.has(normalized) || PUBLIC_PRODUCT_ROUTE.test(normalized)) {
    return `${CANONICAL_ORIGIN}${normalized}`;
  }

  return null;
}

const CANONICAL_SELECTOR = 'link[rel="canonical"][data-route-canonical="true"]';

/**
 * Dynamically manages <link rel="canonical"> per client-side route without
 * shipping a conflicting static root canonical in index.html.
 */
export default function RouteCanonical() {
  const { pathname } = useLocation();

  useEffect(() => {
    const canonicalUrl = resolveCanonicalUrl(pathname);
    let link = document.head.querySelector<HTMLLinkElement>(CANONICAL_SELECTOR);

    if (canonicalUrl) {
      if (!link) {
        link = document.createElement("link");
        link.setAttribute("rel", "canonical");
        link.setAttribute("data-route-canonical", "true");
        document.head.appendChild(link);
      }
      link.setAttribute("href", canonicalUrl);
    } else if (link) {
      link.remove();
    }
  }, [pathname]);

  useEffect(() => {
    return () => {
      const managed = document.head.querySelector<HTMLLinkElement>(CANONICAL_SELECTOR);
      if (managed) {
        managed.remove();
      }
    };
  }, []);

  return null;
}
