import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ThemeProvider } from "next-themes";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import Navbar from "@/components/Navbar";
import ProductCard from "@/components/ProductCard";
import type { Product } from "@/lib/services/product-service";

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: {
      id: 1,
      email: "buyer@example.com",
      username: "buyer",
      first_name: "Tendai",
      last_name: "Moyo",
      user_type: "customer",
      is_staff: false,
    },
    isLoading: false,
    isAuthenticated: true,
    logout: vi.fn(),
  }),
}));

vi.mock("@/lib/cart-context", () => ({
  useCart: () => ({
    items: [],
    addItem: vi.fn().mockResolvedValue({ success: true }),
    totalItems: 2,
    totalPrice: 5,
  }),
}));

vi.mock("@/hooks/use-toast", () => ({
  useToast: () => ({ toast: vi.fn() }),
}));

beforeAll(() => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query === "(prefers-color-scheme: dark)",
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

const sampleProduct: Product = {
  id: 10,
  farmer_email: "farmer@example.com",
  farmer_name: "Rudo Chikwanda",
  farmer_location: "Harare",
  category: 1,
  category_details: { id: 1, name: "Vegetables", slug: "vegetables", description: "" },
  name: "Fresh Spinach",
  slug: "fresh-spinach",
  description: "Crisp green spinach",
  price: "1.50",
  stock: 20,
  unit: "bunch",
  unit_description: "",
  min_order_quantity: 1,
  image: null,
  is_available: true,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("FC-031C2A Brand Token Architecture & Dark-Mode Contrast", () => {
  it("keeps --brand-green identical across light and dark themes while separating accessible theme-aware --primary", () => {
    const css = readFileSync(resolve(process.cwd(), "src/index.css"), "utf-8");
    const lightBlock = css.slice(0, css.indexOf(".dark {"));
    const darkBlock = css.slice(css.indexOf(".dark {"));

    expect(lightBlock).toContain("--brand-green: 146 38% 25%;");
    expect(lightBlock).toContain("--brand-green-foreground: 40 33% 98%;");
    expect(darkBlock).toContain("--brand-green: 146 38% 25%;");
    expect(darkBlock).toContain("--brand-green-foreground: 40 33% 98%;");

    // Theme-aware --primary adapts from dark leaf green (light) to accessible pale sage (dark)
    expect(lightBlock).toContain("--primary: 146 38% 25%;");
    expect(darkBlock).toContain("--primary: 145 28% 64%;");
    expect(darkBlock).toContain("--ring: 145 28% 64%;");
  });

  it("renders primary Button and Badge with fixed brand green while keeping link and secondary variants readable", () => {
    render(
      <ThemeProvider attribute="class" defaultTheme="dark" forcedTheme="dark" enableSystem={false}>
        <div>
          <Button>Primary Action</Button>
          <Button variant="link">Text Link</Button>
          <Button variant="secondary">Secondary Action</Button>
          <Badge>Default Badge</Badge>
          <Badge variant="secondary">Secondary Badge</Badge>
        </div>
      </ThemeProvider>,
    );

    expect(screen.getByRole("button", { name: "Primary Action" })).toHaveClass(
      "bg-brand-green",
      "text-brand-green-foreground",
    );
    expect(screen.getByRole("button", { name: "Text Link" })).toHaveClass("text-primary");
    expect(screen.getByRole("button", { name: "Secondary Action" })).toHaveClass(
      "bg-secondary",
      "text-secondary-foreground",
    );
    expect(screen.getByText("Default Badge")).toHaveClass(
      "bg-brand-green",
      "text-brand-green-foreground",
    );
    expect(screen.getByText("Secondary Badge")).toHaveClass(
      "bg-secondary",
      "text-secondary-foreground",
    );
  });

  it("keeps Navbar brand/nav links accessible via text-primary and badges in fixed brand green", () => {
    render(
      <ThemeProvider attribute="class" defaultTheme="dark" forcedTheme="dark" enableSystem={false}>
        <MemoryRouter initialEntries={["/"]}>
          <Navbar />
        </MemoryRouter>
      </ThemeProvider>,
    );

    const brandLink = screen.getByRole("link", { name: /Farm Connect/i });
    expect(brandLink).toHaveClass("text-primary");

    const marketplaceLink = screen.getByRole("link", { name: "Marketplace" });
    expect(marketplaceLink).toHaveClass("text-foreground/80", "hover:text-primary");

    const cartBadge = screen.getByText("2");
    expect(cartBadge).toHaveClass("bg-brand-green", "text-brand-green-foreground");

    const avatar = screen.getByText("T");
    expect(avatar).toHaveClass("bg-brand-green", "text-brand-green-foreground");
  });

  it("keeps ProductCard category/title readable via semantic tokens and Add button in fixed brand green", () => {
    render(
      <ThemeProvider attribute="class" defaultTheme="dark" forcedTheme="dark" enableSystem={false}>
        <MemoryRouter initialEntries={["/"]}>
          <ProductCard product={sampleProduct} />
        </MemoryRouter>
      </ThemeProvider>,
    );

    expect(screen.getByText("Vegetables")).toHaveClass("text-primary");
    expect(screen.getByRole("heading", { name: "Fresh Spinach" })).toHaveClass(
      "text-foreground",
      "group-hover:text-primary",
    );
    expect(screen.getByRole("button", { name: /Add/i })).toHaveClass(
      "bg-brand-green",
      "text-brand-green-foreground",
    );
  });
});
