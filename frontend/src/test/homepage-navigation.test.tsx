import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import Navbar from "@/components/Navbar";
import Index from "@/pages/Index";
import { useAuth } from "@/lib/auth-context";
import { useCart } from "@/lib/cart-context";
import { productService } from "@/lib/services/product-service";
import { reviewService } from "@/lib/services/review-service";

vi.mock("@/lib/auth-context", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/cart-context", () => ({
  useCart: vi.fn(),
}));

vi.mock("@/lib/services/product-service", () => ({
  productService: {
    getProducts: vi.fn(),
    getCategories: vi.fn(),
  },
}));

vi.mock("@/lib/services/review-service", () => ({
  reviewService: {
    getApprovedTestimonials: vi.fn(),
  },
}));

vi.mock("@/components/ShopByCategorySection", () => ({
  default: () => <section data-testid="shop-by-category">Categories</section>,
}));

vi.mock("@/components/TestimonialSubmissionModal", () => ({
  default: () => null,
}));

class MockIntersectionObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

beforeAll(() => {
  vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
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

describe("Homepage messaging and Navbar About Us navigation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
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
      totalItems: 3,
      totalPrice: 12,
    });
    vi.mocked(productService.getProducts).mockResolvedValue([]);
    vi.mocked(productService.getCategories).mockResolvedValue([]);
    vi.mocked(reviewService.getApprovedTestimonials).mockResolvedValue([]);
  });

  it("renders About Us in both desktop and mobile nav and navigates client-side to /about", () => {
    const { container } = render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<Navbar />} />
          <Route path="/about" element={<h1>About FarmConnect Route</h1>} />
        </Routes>
      </MemoryRouter>,
    );

    // Cart badge and desktop About Us link are present
    expect(screen.getByText("3")).toBeInTheDocument();
    const desktopAboutLink = screen.getByRole("link", { name: "About Us" });
    expect(desktopAboutLink).toHaveAttribute("href", "/about");

    // Open mobile drawer and verify About Us appears there too
    const buttons = container.querySelectorAll("button");
    const mobileToggle = buttons[buttons.length - 1];
    fireEvent.click(mobileToggle);
    const aboutLinks = screen.getAllByRole("link", { name: "About Us" });
    expect(aboutLinks).toHaveLength(2);

    // Click mobile About Us link -> navigates via React Router without full-page reload
    fireEvent.click(aboutLinks[1]);
    expect(screen.getByText("About FarmConnect Route")).toBeInTheDocument();
  });

  it("displays factual homepage feature highlights and farmer CTA without unverified claims", () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <Index />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByText("Direct from Farmers")).toBeInTheDocument();
    expect(screen.getByText("Simple Online Ordering")).toBeInTheDocument();
    expect(screen.getByText("Transparent Listings")).toBeInTheDocument();
    expect(
      screen.getByText(/List your agricultural produce directly for customers to discover/i),
    ).toBeInTheDocument();

    expect(screen.queryByText(/100% Organic/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/within 24 hours/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/hand-selected/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/thousands of farmers/i)).not.toBeInTheDocument();
  });
});
