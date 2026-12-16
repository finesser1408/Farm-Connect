import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { ShoppingCart, Search, Menu, X, Leaf, User, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import ThemeToggle from "@/components/ThemeToggle";
import { useCart } from "@/lib/cart-context";
import { useAuth } from "@/lib/auth-context";

type NavItemKey = "home" | "marketplace" | "cart" | "about" | "contact";

interface NavItem {
  key: NavItemKey;
  label: string;
  to: string;
}

const NAV_ITEMS: ReadonlyArray<NavItem> = [
  { key: "home", label: "Home", to: "/" },
  { key: "marketplace", label: "Marketplace", to: "/marketplace" },
  { key: "cart", label: "Cart", to: "/cart" },
  { key: "about", label: "About Us", to: "/about" },
  { key: "contact", label: "Contact", to: "/about#contact" },
];

interface IndicatorState {
  left: number;
  width: number;
  visible: boolean;
  animateGeometry: boolean;
}

function getActiveNavKey(pathname: string, hash: string): NavItemKey | null {
  if (pathname === "/") return "home";
  if (pathname === "/marketplace" || pathname.startsWith("/product/")) {
    return "marketplace";
  }
  if (pathname === "/cart") return "cart";
  if (pathname === "/about") {
    return hash === "#contact" ? "contact" : "about";
  }
  return null;
}

export default function Navbar() {
  const { totalItems } = useCart();
  const { user, logout } = useAuth();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [interactiveKey, setInteractiveKey] = useState<NavItemKey | null>(null);
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(() =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
      : false,
  );

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updatePreference = () => setPrefersReducedMotion(mediaQuery.matches);
    updatePreference();
    if (typeof mediaQuery.addEventListener === "function") {
      mediaQuery.addEventListener("change", updatePreference);
      return () => mediaQuery.removeEventListener("change", updatePreference);
    }
  }, []);

  const navRef = useRef<HTMLElement | null>(null);
  const linkRefs = useRef<Partial<Record<NavItemKey, HTMLAnchorElement | null>>>({});
  const wasVisibleRef = useRef(false);

  const activeKey = getActiveNavKey(location.pathname, location.hash);
  const targetKey = interactiveKey ?? activeKey;

  const [indicator, setIndicator] = useState<IndicatorState>({
    left: 0,
    width: 0,
    visible: false,
    animateGeometry: false,
  });

  const measureLink = useCallback((key: NavItemKey) => {
    const el = linkRefs.current[key];
    const navEl = navRef.current;
    if (!el) return null;

    if (el.offsetWidth > 0) {
      return { left: el.offsetLeft, width: el.offsetWidth };
    }
    const rect = el.getBoundingClientRect();
    const navRect = navEl?.getBoundingClientRect();
    return {
      left: navRect ? rect.left - navRect.left : rect.left,
      width: rect.width,
    };
  }, []);

  // Reset hover/focus override on route or hash navigation so indicator tracks actual location
  useEffect(() => {
    setInteractiveKey(null);
  }, [location.pathname, location.hash]);

  // Synchronise single shared Magic Line indicator position, width, and reveal state
  useLayoutEffect(() => {
    if (!targetKey) {
      wasVisibleRef.current = false;
      setIndicator((prev) =>
        prev.visible || prev.animateGeometry
          ? { ...prev, visible: false, animateGeometry: false }
          : prev,
      );
      return;
    }

    const metrics = measureLink(targetKey);
    if (!metrics) return;

    const shouldGlide = wasVisibleRef.current;
    wasVisibleRef.current = true;
    setIndicator((prev) => {
      if (
        prev.left === metrics.left &&
        prev.width === metrics.width &&
        prev.visible &&
        prev.animateGeometry === shouldGlide
      ) {
        return prev;
      }
      return {
        left: metrics.left,
        width: metrics.width,
        visible: true,
        animateGeometry: shouldGlide,
      };
    });
  }, [targetKey, measureLink]);

  // Keep indicator aligned on viewport resize, layout change, and webfont completion
  useEffect(() => {
    const syncLayout = () => {
      if (!targetKey) return;
      const metrics = measureLink(targetKey);
      if (!metrics) return;
      setIndicator((prev) => {
        if (prev.left === metrics.left && prev.width === metrics.width) {
          return prev;
        }
        return {
          ...prev,
          left: metrics.left,
          width: metrics.width,
          animateGeometry: false,
        };
      });
    };

    window.addEventListener("resize", syncLayout);

    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined" && navRef.current) {
      observer = new ResizeObserver(syncLayout);
      observer.observe(navRef.current);
    }

    let cancelled = false;
    if (typeof document !== "undefined" && "fonts" in document && document.fonts?.ready) {
      document.fonts.ready.then(() => {
        if (!cancelled) syncLayout();
      });
    }

    return () => {
      cancelled = true;
      window.removeEventListener("resize", syncLayout);
      observer?.disconnect();
    };
  }, [targetKey, measureLink]);

  const handleNavLeave = () => {
    setInteractiveKey(null);
  };

  const handleNavBlur = (event: React.FocusEvent<HTMLElement>) => {
    const nextTarget = event.relatedTarget as Node | null;
    if (!nextTarget || !navRef.current?.contains(nextTarget)) {
      setInteractiveKey(null);
    }
  };

  return (
    <header className="sticky top-0 z-50 border-b border-border bg-card/95 backdrop-blur supports-[backdrop-filter]:bg-card/80">
      <div className="container flex h-16 items-center justify-between gap-4">
        {/* Logo */}
        <Link to="/" className="flex items-center gap-2 font-display text-xl text-primary">
          <Leaf className="h-6 w-6" aria-hidden="true" />
          Farm Connect
        </Link>

        {/* Desktop Nav with single shared Magic Line indicator */}
        <nav
          ref={navRef}
          aria-label="Main navigation"
          className="relative hidden items-center gap-6 md:flex"
          onMouseLeave={handleNavLeave}
          onBlur={handleNavBlur}
        >
          {NAV_ITEMS.map((item) => {
            const isActive = activeKey === item.key;
            return (
              <Link
                key={item.key}
                ref={(el) => {
                  linkRefs.current[item.key] = el;
                }}
                to={item.to}
                aria-current={
                  isActive ? (item.key === "contact" ? "location" : "page") : undefined
                }
                onMouseEnter={() => setInteractiveKey(item.key)}
                onFocus={() => setInteractiveKey(item.key)}
                className={`relative rounded-sm py-1.5 text-sm font-medium transition-colors hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card ${
                  isActive ? "text-primary" : "text-foreground/80"
                }`}
              >
                {item.label}
              </Link>
            );
          })}

          <span
            aria-hidden="true"
            data-testid="nav-magic-line"
            data-visible={indicator.visible ? "true" : "false"}
            data-active-key={activeKey ?? ""}
            data-target-key={targetKey ?? ""}
            className="pointer-events-none absolute bottom-0 left-0 h-[2px] rounded-full bg-primary motion-reduce:!transition-none"
            style={{
              left: `${indicator.left}px`,
              width: `${indicator.width}px`,
              transformOrigin: "left center",
              transform: indicator.visible ? "scaleX(1)" : "scaleX(0)",
              transitionProperty: prefersReducedMotion
                ? "none"
                : indicator.animateGeometry
                  ? "transform, left, width"
                  : "transform",
              transitionDuration: prefersReducedMotion ? "0ms" : "240ms",
              transitionTimingFunction: "cubic-bezier(0.22, 1, 0.36, 1)",
            }}
          />
        </nav>

        {/* Actions */}
        <div className="flex items-center gap-3">
          <Link to="/marketplace">
            <Button variant="ghost" size="icon" className="text-foreground/70 hover:text-primary">
              <Search className="h-5 w-5" />
            </Button>
          </Link>
          <Link to="/cart" className="relative">
            <Button variant="ghost" size="icon" className="text-foreground/70 hover:text-primary">
              <ShoppingCart className="h-5 w-5" />
              {totalItems > 0 && (
                <span className="absolute -right-1 -top-1 flex h-5 w-5 items-center justify-center rounded-full bg-brand-green text-[10px] font-bold text-brand-green-foreground">
                  {totalItems}
                </span>
              )}
            </Button>
          </Link>
          <ThemeToggle />
          {user ? (
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-2 rounded-md border border-border bg-muted/50 px-3 py-1.5">
                <div className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-green text-brand-green-foreground text-xs font-medium">
                  {(user.first_name || user.username || "U").charAt(0).toUpperCase()}
                </div>
                <span className="hidden text-sm font-medium text-foreground sm:block">
                  {user.first_name || user.username}
                </span>
              </div>
              <Button
                variant="ghost"
                size="icon"
                onClick={logout}
                className="text-foreground/70 hover:text-destructive"
                title="Logout"
              >
                <LogOut className="h-4 w-4" />
              </Button>
            </div>
          ) : (
            <Link to="/login" className="hidden md:block">
              <Button variant="outline" size="sm" className="gap-2">
                <User className="h-4 w-4" /> Login
              </Button>
            </Link>
          )}
          <Button variant="ghost" size="icon" className="md:hidden" onClick={() => setMobileOpen(!mobileOpen)}>
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </Button>
        </div>
      </div>

      {/* Mobile Nav */}
      {mobileOpen && (
        <div className="border-t border-border bg-card p-4 md:hidden">
          <nav aria-label="Mobile navigation" className="flex flex-col gap-3">
            {NAV_ITEMS.map((item) => {
              const isActive = activeKey === item.key;
              return (
                <Link
                  key={item.key}
                  to={item.to}
                  aria-current={
                    isActive ? (item.key === "contact" ? "location" : "page") : undefined
                  }
                  onClick={() => setMobileOpen(false)}
                  className={`rounded-md px-3 py-2 text-sm font-medium transition-colors hover:bg-muted ${
                    isActive ? "bg-muted text-primary" : "text-foreground"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
            {user ? (
              <>
                <Link
                  to={user.is_staff || user.user_type === "admin" ? "/admin" : user.user_type === "farmer" ? "/farmer" : "/customer"}
                  onClick={() => setMobileOpen(false)}
                  className="rounded-md px-3 py-2 text-sm font-medium hover:bg-muted"
                >
                  Dashboard
                </Link>
                <button
                  onClick={() => {
                    logout();
                    setMobileOpen(false);
                  }}
                  className="rounded-md px-3 py-2 text-sm font-medium text-left text-destructive hover:bg-muted"
                >
                  Logout
                </button>
              </>
            ) : (
              <Link to="/login" onClick={() => setMobileOpen(false)} className="rounded-md px-3 py-2 text-sm font-medium hover:bg-muted">Login / Register</Link>
            )}
          </nav>
        </div>
      )}
    </header>
  );
}
