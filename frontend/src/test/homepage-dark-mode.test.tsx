import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import Index from "@/pages/Index";
import TestimonialSubmissionModal from "@/components/TestimonialSubmissionModal";
import { useAuth, type User } from "@/lib/auth-context";
import { useCart } from "@/lib/cart-context";
import { productService } from "@/lib/services/product-service";
import { reviewService } from "@/lib/services/review-service";

vi.mock("@/lib/auth-context", () => ({
  useAuth: vi.fn(),
  getAuthErrorMessage: (err: unknown) => (err instanceof Error ? err.message : "An error occurred"),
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
    getMyTestimonial: vi.fn(),
    submitTestimonial: vi.fn(),
  },
}));

vi.mock("@/components/ShopByCategorySection", () => ({
  default: () => <section data-testid="shop-by-category">Categories</section>,
}));

vi.mock("@/hooks/use-toast", () => ({
  useToast: () => ({ toast: vi.fn() }),
}));

class MockIntersectionObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

beforeAll(() => {
  vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
  vi.stubGlobal("ResizeObserver", MockResizeObserver);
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

function createCustomer(): User {
  return {
    id: 7,
    email: "buyer@example.com",
    username: "buyer_kudzai",
    first_name: "Kudzai",
    last_name: "Moyo",
    user_type: "customer",
    is_staff: false,
  };
}

function renderHomepage(theme: "light" | "dark" = "dark") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <ThemeProvider
      attribute="class"
      defaultTheme={theme}
      forcedTheme={theme}
      enableSystem={false}
      storageKey="farmconnect-theme"
    >
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/"]}>
          <Index />
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe("FC-031C1 Homepage & TestimonialSubmissionModal dark mode", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.documentElement.classList.remove("light", "dark");

    vi.mocked(useAuth).mockReturnValue({
      user: createCustomer(),
      isLoading: false,
      isAuthenticated: true,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: vi.fn(),
    });

    vi.mocked(useCart).mockReturnValue({
      items: [],
      addItem: vi.fn().mockResolvedValue({ success: true }),
      removeItem: vi.fn(),
      updateQuantity: vi.fn(),
      syncCart: vi.fn(),
      clearCart: vi.fn(),
      totalItems: 0,
      totalPrice: 0,
    });

    vi.mocked(productService.getProducts).mockResolvedValue([
      {
        id: 11,
        farmer_email: "farmer@example.com",
        farmer_name: "Tendai Moyo",
        farmer_location: "Marondera",
        category: 1,
        category_details: { id: 1, name: "Vegetables", slug: "vegetables", description: "" },
        name: "Fresh Tomatoes",
        slug: "fresh-tomatoes",
        description: "Ripe field tomatoes",
        price: "2.50",
        stock: 25,
        unit: "kg",
        unit_description: "",
        min_order_quantity: 1,
        image: null,
        is_available: true,
        created_at: "2026-12-01T00:00:00Z",
        updated_at: "2026-12-01T00:00:00Z",
      },
    ]);
    vi.mocked(productService.getCategories).mockResolvedValue([]);
    vi.mocked(reviewService.getApprovedTestimonials).mockResolvedValue([
      {
        id: 1,
        display_name: "Rudo N.",
        role_or_title: "Home Cook",
        rating: 4,
        comment: "Clear farm listings and great quality produce every order.",
        is_verified_buyer: false,
        created_at: "2026-12-02T10:00:00Z",
      },
    ]);
  });

  it("uses semantic surfaces on homepage sections while preserving Hero, CTA branding, and ProductCard", async () => {
    const { container } = renderHomepage("dark");

    // Hero intentional photographic branding preserved
    const heroSection = container.querySelector("section.home-hero") as HTMLElement;
    expect(heroSection).toBeInTheDocument();
    expect(heroSection.innerHTML).toContain("from-black/80");
    expect(screen.getByRole("heading", { name: "Fresh produce. Straight from the farm." })).toHaveClass("text-white");

    // Root wrapper uses semantic theme canvas instead of hardcoded white
    const pageRoot = heroSection.parentElement as HTMLElement;
    expect(pageRoot.className).toContain("from-background");
    expect(pageRoot.className).not.toContain("from-white");

    // Feature cards use semantic card/border/text tokens
    const featureHeading = screen.getByRole("heading", { name: "Direct from Farmers" });
    expect(featureHeading).toHaveClass("text-foreground");
    const featureCard = featureHeading.closest("div.rounded-2xl") as HTMLElement;
    expect(featureCard).toHaveClass("bg-card", "border", "border-border");
    expect(featureCard.className).not.toContain("bg-white");

    // Featured Products section uses bg-muted/40 and renders ProductCard
    const featuredHeading = screen.getByRole("heading", { name: /Featured Products/i });
    const featuredSection = featuredHeading.closest("section") as HTMLElement;
    expect(featuredSection).toHaveClass("bg-muted/40");
    expect(featuredHeading).toHaveClass("text-foreground");
    expect(await screen.findByText("Fresh Tomatoes")).toBeInTheDocument();

    // Testimonials section uses bg-background and semantic cards with theme-aware empty stars
    const testimonialsHeading = screen.getByRole("heading", { name: /What Our Customers Say/i });
    const testimonialsSection = testimonialsHeading.closest("section") as HTMLElement;
    expect(testimonialsSection).toHaveClass("bg-background");
    expect(testimonialsSection.className).not.toContain("bg-white");

    const author = await screen.findByText("Rudo N.");
    const testimonialCard = author.closest("div.rounded-2xl") as HTMLElement;
    expect(testimonialCard).toHaveClass("bg-card", "border", "border-border");
    expect(testimonialCard.innerHTML).toContain("text-muted-foreground/40");
    expect(testimonialCard.innerHTML).not.toContain("text-gray-300");

    // Community CTA intentional dark emerald branding preserved
    const ctaSection = container.querySelector("section.community-cta") as HTMLElement;
    expect(ctaSection).toHaveClass("bg-emerald-950");
    expect(screen.getByRole("heading", { name: "Are You a Farmer or Producer?" })).toHaveClass("text-white");
    expect(screen.getByRole("button", { name: /Start Selling Today/i })).toHaveClass("bg-white");
  });

  it("renders theme-aware testimonials empty state when no testimonials exist", async () => {
    vi.mocked(reviewService.getApprovedTestimonials).mockResolvedValue([]);
    renderHomepage("dark");

    const emptyHeading = await screen.findByText("No customer testimonials published yet.");
    expect(emptyHeading).toHaveClass("text-foreground");
    const emptyBox = emptyHeading.closest("div.rounded-2xl") as HTMLElement;
    expect(emptyBox).toHaveClass("bg-muted/40", "border-border");
    expect(emptyBox.className).not.toContain("bg-gray-50");
  });

  it("renders TestimonialSubmissionModal with dark-compatible amber notice, accessible rating focus rings, validation, and cancel/submit flow", async () => {
    vi.mocked(reviewService.getMyTestimonial).mockResolvedValue({
      has_testimonial: true,
      testimonial: {
        id: 5,
        display_name: "Kudzai M.",
        role_or_title: "Customer",
        rating: 3,
        comment: "Reliable local produce marketplace for our household.",
        status: "pending",
        consent_public: true,
        is_verified_buyer: false,
        created_at: "2026-12-01T00:00:00Z",
      },
    });
    vi.mocked(reviewService.submitTestimonial).mockResolvedValue({
      id: 5,
      display_name: "Kudzai M.",
      role_or_title: "Customer",
      rating: 4,
      comment: "Reliable local produce marketplace for our household.",
      is_verified_buyer: false,
      created_at: "2026-12-01T00:00:00Z",
    });

    const onOpenChange = vi.fn();
    const onSuccess = vi.fn();

    render(
      <ThemeProvider attribute="class" defaultTheme="dark" forcedTheme="dark" enableSystem={false}>
        <TestimonialSubmissionModal open={true} onOpenChange={onOpenChange} onSuccess={onSuccess} />
      </ThemeProvider>,
    );

    // Existing pending-status amber notice includes both light and dark classes
    const pendingNoticeText = await screen.findByText(/pending administrative moderation/i);
    const noticeBox = pendingNoticeText.closest("div") as HTMLElement;
    expect(noticeBox).toHaveClass(
      "border-amber-200",
      "bg-amber-50",
      "text-amber-800",
      "dark:border-amber-800/60",
      "dark:bg-amber-950/40",
      "dark:text-amber-200",
    );

    // Rating buttons are accessible, have focus-visible ring tokens, and semantic unselected star colors
    const fifthStarBtn = screen.getByRole("button", { name: "Rate 5 stars" });
    expect(fifthStarBtn).toHaveClass("focus-visible:ring-ring", "focus-visible:ring-offset-background");
    const fifthStarSvg = fifthStarBtn.querySelector("svg");
    expect(fifthStarSvg?.getAttribute("class")).toContain("text-muted-foreground/40");

    // Clicking star updates rating and submitting sends updated payload
    fireEvent.click(screen.getByRole("button", { name: "Rate 4 stars" }));
    fireEvent.click(screen.getByRole("button", { name: "Update Feedback" }));

    await waitFor(() => {
      expect(reviewService.submitTestimonial).toHaveBeenCalledWith({
        rating: 4,
        comment: "Reliable local produce marketplace for our household.",
        display_name: "Kudzai M.",
        role_or_title: "Customer",
        consent_public: true,
      });
      expect(onSuccess).toHaveBeenCalled();
    });

    // Cancel closes the modal cleanly
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
