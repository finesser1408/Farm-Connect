import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "next-themes";
import { beforeAll, describe, expect, it, vi } from "vitest";
import Footer from "@/components/Footer";

beforeAll(() => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: false,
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

describe("FC-031C-T Global Design Tokens & Footer Refinement", () => {
  it("renders Footer with dedicated semantic footer tokens, factual tagline, and preserved contact details", () => {
    render(
      <ThemeProvider attribute="class" defaultTheme="dark" forcedTheme="dark" enableSystem={false}>
        <MemoryRouter initialEntries={["/"]}>
          <Footer />
        </MemoryRouter>
      </ThemeProvider>,
    );

    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveClass("bg-footer", "text-footer-foreground", "border-footer-border");
    expect(footer.className).not.toContain("bg-primary");
    expect(footer.className).not.toContain("text-primary-foreground");

    // Factual tagline without unsupported organic/delivery/sustainability claims
    const tagline = screen.getByText(
      /A marketplace where customers discover produce and connect with the farmers who grow it\./i,
    );
    expect(tagline).toHaveClass("text-footer-muted");
    expect(footer.textContent).not.toMatch(/organic/i);
    expect(footer.textContent).not.toMatch(/sustainably grown/i);
    expect(footer.textContent).not.toMatch(/deliver/i);

    // Exact existing contact details preserved
    expect(screen.getByText("info@farmconnect.co.zw")).toBeInTheDocument();
    expect(screen.getByText("+263 77 123 4567")).toBeInTheDocument();
    expect(screen.getByText("Harare, Zimbabwe")).toBeInTheDocument();

    // Copyright readable via text-footer-muted (no failing /50 opacity)
    const copyright = screen.getByText(/© 2026 Farm Connect\. All rights reserved\./i);
    expect(copyright).toHaveClass("text-footer-muted");
  });

  it("preserves all Footer navigation links and client-side routing in light and dark themes", () => {
    render(
      <ThemeProvider attribute="class" defaultTheme="light" forcedTheme="light" enableSystem={false}>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route path="/" element={<Footer />} />
            <Route path="/marketplace" element={<h1>Marketplace Route</h1>} />
            <Route path="/cart" element={<h1>Cart Route</h1>} />
            <Route path="/about" element={<h1>About Route</h1>} />
            <Route path="/register" element={<h1>Register Route</h1>} />
            <Route path="/login" element={<h1>Login Route</h1>} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>,
    );

    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Marketplace" })).toHaveAttribute("href", "/marketplace");
    expect(screen.getByRole("link", { name: "Cart" })).toHaveAttribute("href", "/cart");
    expect(screen.getByRole("link", { name: "About Us" })).toHaveAttribute("href", "/about");
    expect(screen.getByRole("link", { name: "Register as Farmer" })).toHaveAttribute("href", "/register");
    expect(screen.getByRole("link", { name: "Farmer Login" })).toHaveAttribute("href", "/login");

    fireEvent.click(screen.getByRole("link", { name: "About Us" }));
    expect(screen.getByRole("heading", { name: "About Route" })).toBeInTheDocument();
  });

  it("defines approved light and dark semantic tokens including elevated and footer variables in index.css", () => {
    const css = readFileSync(resolve(process.cwd(), "src/index.css"), "utf-8");

    // Light editorial tokens
    const lightBlock = css.slice(0, css.indexOf(".dark {"));
    expect(lightBlock).toContain("--background: 40 28% 97%;");
    expect(lightBlock).toContain("--card: 40 33% 99%;");
    expect(lightBlock).toContain("--elevated: 40 22% 94%;");
    expect(lightBlock).toContain("--brand-green: 146 38% 25%;");
    expect(lightBlock).toContain("--brand-green-foreground: 40 33% 98%;");
    expect(lightBlock).toContain("--primary: 146 38% 25%;");
    expect(lightBlock).toContain("--secondary: 140 16% 88%;");
    expect(lightBlock).toContain("--muted-foreground: 30 8% 38%;");
    expect(lightBlock).toContain("--footer: 150 22% 14%;");
    expect(lightBlock).toContain("--footer-foreground: 40 20% 93%;");
    expect(lightBlock).toContain("--footer-muted: 145 10% 72%;");

    // Dark editorial tokens (fixed --brand-green & theme-aware accessible pale-sage --primary)
    const darkBlock = css.slice(css.indexOf(".dark {"));
    expect(darkBlock).toContain("--background: 150 12% 8%;");
    expect(darkBlock).toContain("--card: 150 11% 12%;");
    expect(darkBlock).toContain("--elevated: 150 10% 16%;");
    expect(darkBlock).toContain("--brand-green: 146 38% 25%;");
    expect(darkBlock).toContain("--brand-green-foreground: 40 33% 98%;");
    expect(darkBlock).toContain("--primary: 145 28% 64%;");
    expect(darkBlock).toContain("--primary-foreground: 150 28% 7%;");
    expect(darkBlock).toContain("--secondary: 148 16% 20%;");
    expect(darkBlock).toContain("--muted-foreground: 40 10% 70%;");
    expect(darkBlock).toContain("--ring: 145 28% 64%;");
    expect(darkBlock).toContain("--footer: 150 14% 6%;");
    expect(darkBlock).toContain("--footer-foreground: 40 18% 92%;");
    expect(darkBlock).toContain("--footer-muted: 145 10% 68%;");
  });
});
