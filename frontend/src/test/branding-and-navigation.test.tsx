import fs from "node:fs";
import path from "node:path";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import Navbar from "@/components/Navbar";
import RouteCanonical from "@/components/RouteCanonical";
import About from "@/pages/About";
import { useAuth } from "@/lib/auth-context";
import { useCart } from "@/lib/cart-context";

vi.mock("@/lib/auth-context", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/cart-context", () => ({
  useCart: vi.fn(),
}));

class MockIntersectionObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

let reducedMotionEnabled = false;

beforeAll(() => {
  vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query === "(prefers-reduced-motion: reduce)" ? reducedMotionEnabled : false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
});

function mockLinkGeometry(nav: HTMLElement) {
  const links = Array.from(nav.querySelectorAll("a"));
  const widths = [44, 88, 32, 68, 60];
  let cursor = 0;
  links.forEach((link, index) => {
    const width = widths[index] ?? 60;
    const left = cursor;
    Object.defineProperty(link, "offsetLeft", { configurable: true, value: left });
    Object.defineProperty(link, "offsetWidth", { configurable: true, value: width });
    cursor += width + 24;
  });
}

describe("FarmConnect Brand Identity, Metadata & Public Assets", () => {
  const frontendRoot = path.resolve(__dirname, "../..");
  const publicDir = path.join(frontendRoot, "public");
  const indexHtmlPath = path.join(frontendRoot, "index.html");

  it("removes customer-facing Lovable metadata and declares official FarmConnect SEO & icons in index.html", () => {
    const html = fs.readFileSync(indexHtmlPath, "utf-8");

    expect(html).not.toMatch(/lovable/i);
    expect(html).not.toContain("TODO:");
    expect(html).not.toContain('href="/favicon.png"');

    expect(html).toContain("<title>FarmConnect — Local Agricultural Marketplace</title>");
    expect(html).toContain('<meta name="author" content="FarmConnect" />');
    expect(html).toContain('<meta name="theme-color" content="#28583D" />');
    expect(html).not.toContain('rel="canonical"');
    expect(html).not.toContain('property="og:url"');
    expect(html).toContain(
      '<meta property="og:image" content="https://farmconnect.hpc.ac.zw/og-image.png" />',
    );
    expect(html).toContain(
      '<meta name="twitter:image" content="https://farmconnect.hpc.ac.zw/og-image.png" />',
    );
    expect(html).toContain('<link rel="icon" type="image/svg+xml" href="/favicon.svg" />');
    expect(html).toContain('<link rel="icon" href="/favicon.ico" sizes="48x48 32x32 16x16" />');
    expect(html).toContain('<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png" />');
    expect(html).toContain('<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png" />');
    expect(html).toContain('<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png" />');
    expect(html).toContain('<link rel="manifest" href="/site.webmanifest" />');
  });

  it("provides all required FarmConnect public icon, manifest, and Open Graph assets without legacy favicon.png", () => {
    const requiredAssets = [
      "favicon.svg",
      "favicon.ico",
      "favicon-16x16.png",
      "favicon-32x32.png",
      "apple-touch-icon.png",
      "android-chrome-192x192.png",
      "android-chrome-512x512.png",
      "site.webmanifest",
      "og-image.png",
    ];

    for (const asset of requiredAssets) {
      const fullPath = path.join(publicDir, asset);
      expect(fs.existsSync(fullPath), `${asset} should exist`).toBe(true);
      expect(fs.statSync(fullPath).size, `${asset} should be non-empty`).toBeGreaterThan(0);
    }

    expect(fs.existsSync(path.join(publicDir, "favicon.png"))).toBe(false);
    expect(fs.existsSync(path.join(frontendRoot, "src/assets/favicon.png"))).toBe(false);

    const manifest = JSON.parse(fs.readFileSync(path.join(publicDir, "site.webmanifest"), "utf-8"));
    expect(manifest.name).toBe("FarmConnect");
    expect(manifest.theme_color).toBe("#28583D");
    expect(manifest.icons).toHaveLength(2);
  });

  it("sets route-aware canonical URLs for public routes and omits them on non-public routes", () => {
    const cases: Array<{ entry: string; expectedHref: string | null }> = [
      { entry: "/", expectedHref: "https://farmconnect.hpc.ac.zw/" },
      { entry: "/marketplace", expectedHref: "https://farmconnect.hpc.ac.zw/marketplace" },
      { entry: "/marketplace?category=vegetables", expectedHref: "https://farmconnect.hpc.ac.zw/marketplace" },
      { entry: "/about", expectedHref: "https://farmconnect.hpc.ac.zw/about" },
      { entry: "/about#contact", expectedHref: "https://farmconnect.hpc.ac.zw/about" },
      { entry: "/product/fresh-tomatoes", expectedHref: "https://farmconnect.hpc.ac.zw/product/fresh-tomatoes" },
      { entry: "/login", expectedHref: null },
      { entry: "/cart", expectedHref: null },
    ];

    for (const testCase of cases) {
      const { unmount } = render(
        <MemoryRouter initialEntries={[testCase.entry]}>
          <RouteCanonical />
        </MemoryRouter>,
      );

      const canonical = document.head.querySelector('link[rel="canonical"]');
      if (testCase.expectedHref) {
        expect(canonical).not.toBeNull();
        expect(canonical).toHaveAttribute("href", testCase.expectedHref);
      } else {
        expect(canonical).toBeNull();
      }

      unmount();
    }
  });
});

describe("Navbar Contact Navigation & Hybrid Magic Line Animation", () => {
  let scrollIntoViewSpy: ReturnType<typeof vi.fn>;
  let scrollToSpy: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    reducedMotionEnabled = false;
    scrollIntoViewSpy = vi.fn();
    scrollToSpy = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoViewSpy;
    window.scrollTo = scrollToSpy;
    vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => {
      cb(0);
      return 1;
    });
    vi.stubGlobal("cancelAnimationFrame", vi.fn());

    vi.mocked(useAuth).mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: vi.fn(),
    });
    vi.mocked(useCart).mockReturnValue({
      items: [],
      addItem: vi.fn(),
      removeItem: vi.fn(),
      updateQuantity: vi.fn(),
      syncCart: vi.fn(),
      clearCart: vi.fn(),
      totalItems: 2,
      totalPrice: 10,
    });
  });

  it("renders Contact right after About Us in desktop and mobile nav and closes mobile drawer on click", async () => {
    const { container } = render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<Navbar />} />
          <Route path="/about" element={<About />} />
        </Routes>
      </MemoryRouter>,
    );

    const desktopNav = screen.getByRole("navigation", { name: "Main navigation" });
    const desktopLabels = Array.from(desktopNav.querySelectorAll("a")).map((a) => a.textContent);
    expect(desktopLabels).toEqual(["Home", "Marketplace", "Cart", "About Us", "Contact"]);

    const desktopContact = screen.getByRole("link", { name: "Contact" });
    expect(desktopContact).toHaveAttribute("href", "/about#contact");

    // Open mobile drawer using last button selector
    const buttons = container.querySelectorAll("button");
    fireEvent.click(buttons[buttons.length - 1]);

    const mobileNav = screen.getByRole("navigation", { name: "Mobile navigation" });
    const mobileContact = Array.from(mobileNav.querySelectorAll("a")).find(
      (a) => a.textContent === "Contact",
    );
    expect(mobileContact).toBeDefined();
    expect(mobileContact).toHaveAttribute("href", "/about#contact");

    fireEvent.click(mobileContact!);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Get in Touch" })).toBeInTheDocument();
      expect(scrollIntoViewSpy).toHaveBeenCalledWith({ behavior: "smooth", block: "start" });
    });

    // Mobile drawer should be closed after navigating to About
    expect(screen.queryByRole("navigation", { name: "Mobile navigation" })).not.toBeInTheDocument();
  });

  it("scrolls to #contact from /about, on direct /about#contact visits, and respects prefers-reduced-motion", async () => {
    const { container, unmount } = render(
      <MemoryRouter initialEntries={["/about"]}>
        <Routes>
          <Route path="/about" element={<About />} />
        </Routes>
      </MemoryRouter>,
    );

    // Confirm sticky navbar scroll-margin-top offset and stable #contact section ID
    const styleText = container.querySelector("main style")?.textContent || "";
    expect(styleText).toContain("scroll-margin-top: 80px;");
    expect(container.querySelector("section#contact")).toBeInTheDocument();

    scrollIntoViewSpy.mockClear();
    fireEvent.click(screen.getByRole("link", { name: "Contact" }));

    await waitFor(() => {
      expect(scrollIntoViewSpy).toHaveBeenCalledWith({ behavior: "smooth", block: "start" });
    });

    // Clicking Contact again while already at /about#contact still scrolls cleanly
    scrollIntoViewSpy.mockClear();
    fireEvent.click(screen.getByRole("link", { name: "Contact" }));
    await waitFor(() => {
      expect(scrollIntoViewSpy).toHaveBeenCalledTimes(1);
    });

    unmount();

    // Direct visit to /about#contact with prefers-reduced-motion: reduce uses behavior: "auto"
    reducedMotionEnabled = true;
    scrollIntoViewSpy.mockClear();
    render(
      <MemoryRouter initialEntries={["/about#contact"]}>
        <Routes>
          <Route path="/about" element={<About />} />
        </Routes>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(scrollIntoViewSpy).toHaveBeenCalledWith({ behavior: "auto", block: "start" });
    });
  });

  it("uses one shared Magic Line indicator with accurate route mapping including Marketplace on /product/:id", () => {
    const cases: Array<{ entry: string; expectedKey: string; expectedVisible: string }> = [
      { entry: "/", expectedKey: "home", expectedVisible: "true" },
      { entry: "/marketplace", expectedKey: "marketplace", expectedVisible: "true" },
      { entry: "/product/fresh-tomatoes", expectedKey: "marketplace", expectedVisible: "true" },
      { entry: "/cart", expectedKey: "cart", expectedVisible: "true" },
      { entry: "/about", expectedKey: "about", expectedVisible: "true" },
      { entry: "/about#contact", expectedKey: "contact", expectedVisible: "true" },
      { entry: "/login", expectedKey: "", expectedVisible: "false" },
    ];

    for (const testCase of cases) {
      const { unmount } = render(
        <MemoryRouter initialEntries={[testCase.entry]}>
          <Navbar />
        </MemoryRouter>,
      );

      const indicators = screen.getAllByTestId("nav-magic-line");
      expect(indicators).toHaveLength(1);

      const line = indicators[0];
      expect(line).toHaveAttribute("aria-hidden", "true");
      expect(line).toHaveClass("pointer-events-none");
      expect(line).toHaveAttribute("data-active-key", testCase.expectedKey);
      expect(line).toHaveAttribute("data-visible", testCase.expectedVisible);

      unmount();
    }
  });

  it("reveals left-to-right on initial hover, glides between links, and retracts on mouse leave when no route is active", () => {
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <Navbar />
      </MemoryRouter>,
    );

    const desktopNav = screen.getByRole("navigation", { name: "Main navigation" });
    mockLinkGeometry(desktopNav);
    const line = screen.getByTestId("nav-magic-line");

    // Hidden initially on unrelated route (/login)
    expect(line).toHaveAttribute("data-visible", "false");
    expect(line.style.transform).toBe("scaleX(0)");
    expect(line.style.transformOrigin).toBe("left center");

    // Initial hover on About Us: snaps left/width immediately and reveals transform only
    const aboutLink = screen.getByRole("link", { name: "About Us" });
    fireEvent.mouseEnter(aboutLink);

    expect(line).toHaveAttribute("data-visible", "true");
    expect(line).toHaveAttribute("data-target-key", "about");
    expect(line.style.left).toBe("236px");
    expect(line.style.width).toBe("68px");
    expect(line.style.transform).toBe("scaleX(1)");
    expect(line.style.transitionProperty).toBe("transform");

    // Move to Contact: glides & resizes smoothly using the same shared indicator
    const contactLink = screen.getByRole("link", { name: "Contact" });
    fireEvent.mouseEnter(contactLink);

    expect(line).toHaveAttribute("data-target-key", "contact");
    expect(line.style.left).toBe("328px");
    expect(line.style.width).toBe("60px");
    expect(line.style.transform).toBe("scaleX(1)");
    expect(line.style.transitionProperty).toBe("transform, left, width");

    // Mouse leave with no active route: retracts to left via scaleX(0)
    fireEvent.mouseLeave(desktopNav);
    expect(line).toHaveAttribute("data-visible", "false");
    expect(line.style.transform).toBe("scaleX(0)");
    expect(line.style.transformOrigin).toBe("left center");
  });

  it("glides back to active route on mouse leave/blur and disables transitions under prefers-reduced-motion", () => {
    reducedMotionEnabled = true;
    render(
      <MemoryRouter initialEntries={["/about"]}>
        <Navbar />
      </MemoryRouter>,
    );

    const desktopNav = screen.getByRole("navigation", { name: "Main navigation" });
    mockLinkGeometry(desktopNav);
    const line = screen.getByTestId("nav-magic-line");

    expect(line).toHaveAttribute("data-active-key", "about");
    expect(line.style.transitionProperty).toBe("none");
    expect(line.style.transitionDuration).toBe("0ms");

    // Keyboard focus on Contact moves the shared indicator to Contact
    const contactLink = screen.getByRole("link", { name: "Contact" });
    fireEvent.focus(contactLink);
    expect(line).toHaveAttribute("data-target-key", "contact");
    expect(line.style.left).toBe("328px");
    expect(line.style.width).toBe("60px");

    // Keyboard blur leaving nav restores the active About Us indicator
    fireEvent.blur(desktopNav, { relatedTarget: document.body });
    expect(line).toHaveAttribute("data-target-key", "about");
    expect(line).toHaveAttribute("data-visible", "true");
    expect(line.style.transform).toBe("scaleX(1)");
  });
});
