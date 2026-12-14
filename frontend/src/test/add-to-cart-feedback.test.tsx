import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ProductCard from "@/components/ProductCard";
import ProductDetails from "@/pages/ProductDetails";
import Navbar from "@/components/Navbar";
import { Toaster } from "@/components/ui/toaster";
import { CartProvider } from "@/lib/cart-context";
import { useAuth } from "@/lib/auth-context";
import apiClient from "@/lib/api-client";
import { productService, type Product } from "@/lib/services/product-service";
import { reviewService } from "@/lib/services/review-service";

vi.mock("@/lib/auth-context", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  default: {
    get: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
  getImageUrl: (path: string) => path,
}));

vi.mock("@/lib/services/product-service", () => ({
  productService: {
    getProductBySlug: vi.fn(),
    getProducts: vi.fn(),
  },
}));

vi.mock("@/lib/services/review-service", () => ({
  reviewService: {
    getProductReviews: vi.fn(),
    getMyProductReview: vi.fn(),
    submitProductReview: vi.fn(),
  },
}));

const sampleProduct: Product = {
  id: 501,
  farmer_id: 2,
  farmer_name: "Tariro Moyo",
  farmer_location: "Harare",
  category: 1,
  category_details: {
    id: 1,
    name: "Vegetables",
    slug: "vegetables",
    description: "Fresh vegetables",
  },
  name: "Fresh Sugar Beans",
  slug: "fresh-sugar-beans",
  description: "Locally harvested sugar beans.",
  price: "4.50",
  stock: 10,
  unit: "kg",
  unit_display: "Kilogram",
  unit_description: "",
  formatted_unit: "kg",
  is_countable_unit: false,
  min_order_quantity: 1,
  image: null,
  is_available: true,
  moderation_status: "active",
  created_at: "2026-12-01T08:00:00Z",
};

describe("Add-to-Cart User Feedback", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    vi.mocked(useAuth).mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: vi.fn(),
    });
    vi.mocked(productService.getProductBySlug).mockResolvedValue(sampleProduct);
    vi.mocked(productService.getProducts).mockResolvedValue([]);
    vi.mocked(reviewService.getProductReviews).mockResolvedValue({
      product_slug: sampleProduct.slug,
      total_reviews: 0,
      average_rating: null,
      reviews: [],
    });
  });

  it("shows a toast with the product name, updates the Navbar cart badge, and navigates to /cart via View Cart on ProductCard add", async () => {
    render(
      <CartProvider>
        <MemoryRouter initialEntries={["/marketplace"]}>
          <Navbar />
          <Routes>
            <Route path="/marketplace" element={<ProductCard product={sampleProduct} />} />
            <Route path="/cart" element={<h1>Shopping Cart Page</h1>} />
          </Routes>
          <Toaster />
        </MemoryRouter>
      </CartProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: /^Add$/i }));

    expect(await screen.findByText("Added to cart")).toBeInTheDocument();
    expect(screen.getByText(/Fresh Sugar Beans has been added to your cart\./i)).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /View Cart/i }));
    expect(await screen.findByText("Shopping Cart Page")).toBeInTheDocument();
  });

  it("displays an error toast rather than a success toast when authenticated server cart sync fails", async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        id: 10,
        username: "buyer1",
        email: "buyer1@example.com",
        user_type: "customer",
        first_name: "Alice",
        last_name: "Moyo",
      },
      isLoading: false,
      isAuthenticated: true,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: vi.fn(),
    });

    vi.mocked(apiClient.get).mockResolvedValue({ data: { items: [], total_amount: "0.00" } });
    vi.mocked(apiClient.patch).mockRejectedValue({
      response: { data: { detail: "Requested quantity exceeds available stock." } },
    });

    render(
      <CartProvider>
        <MemoryRouter initialEntries={["/marketplace"]}>
          <Navbar />
          <ProductCard product={sampleProduct} />
          <Toaster />
        </MemoryRouter>
      </CartProvider>,
    );

    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith("/cart/"));

    fireEvent.click(screen.getByRole("button", { name: /^Add$/i }));

    expect(await screen.findByText("Could not add to cart")).toBeInTheDocument();
    expect(screen.getByText("Requested quantity exceeds available stock.")).toBeInTheDocument();
    expect(screen.queryByText("Added to cart")).not.toBeInTheDocument();
  });

  it("disables the Add button with a loading state and prevents repeated submissions while pending", async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        id: 10,
        username: "buyer1",
        email: "buyer1@example.com",
        user_type: "customer",
        first_name: "Alice",
        last_name: "Moyo",
      },
      isLoading: false,
      isAuthenticated: true,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: vi.fn(),
    });

    let resolvePatch!: () => void;
    const patchPromise = new Promise<void>((resolve) => {
      resolvePatch = resolve;
    });

    vi.mocked(apiClient.get)
      .mockResolvedValueOnce({ data: { items: [], total_amount: "0.00" } }) // initial load
      .mockResolvedValueOnce({ data: { items: [], total_amount: "0.00" } }) // sync pre-check
      .mockResolvedValueOnce({
        data: {
          items: [{ id: 1, product: sampleProduct, quantity: 1, price: "4.50", total_price: "4.50" }],
          total_amount: "4.50",
        },
      });
    vi.mocked(apiClient.patch).mockImplementation(() => patchPromise as Promise<unknown>);

    render(
      <CartProvider>
        <MemoryRouter initialEntries={["/marketplace"]}>
          <Navbar />
          <ProductCard product={sampleProduct} />
          <Toaster />
        </MemoryRouter>
      </CartProvider>,
    );

    await waitFor(() => expect(apiClient.get).toHaveBeenCalledTimes(1));

    const addBtn = screen.getByRole("button", { name: /^Add$/i });
    fireEvent.click(addBtn);

    // Button immediately switches to pending disabled state and blocks repeat click
    await waitFor(() => expect(screen.getByRole("button", { name: /Adding\.\.\./i })).toBeDisabled());
    fireEvent.click(screen.getByRole("button", { name: /Adding\.\.\./i }));

    await waitFor(() => expect(apiClient.patch).toHaveBeenCalledTimes(1));
    expect(screen.queryByText("Added to cart")).not.toBeInTheDocument();

    await act(async () => {
      resolvePatch();
      await patchPromise;
    });

    expect(await screen.findByText("Added to cart")).toBeInTheDocument();
    expect(apiClient.patch).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: /^Add$/i })).not.toBeDisabled();
  });

  it("displays success notification with View Cart navigation from ProductDetails", async () => {
    const detailsProduct: Product = {
      ...sampleProduct,
      id: 502,
      name: "Organic Strawberries",
      slug: "organic-strawberries",
    };
    vi.mocked(productService.getProductBySlug).mockResolvedValue(detailsProduct);
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={queryClient}>
        <CartProvider>
          <MemoryRouter initialEntries={["/product/organic-strawberries"]}>
            <Routes>
              <Route path="/product/:id" element={<ProductDetails />} />
              <Route path="/cart" element={<h1>Cart Destination</h1>} />
            </Routes>
            <Toaster />
          </MemoryRouter>
        </CartProvider>
      </QueryClientProvider>,
    );

    const addToCartBtn = await screen.findByRole("button", { name: /Add to Cart/i });
    fireEvent.click(addToCartBtn);

    expect(
      await screen.findByText(/Organic Strawberries has been added to your cart\./i),
    ).toBeInTheDocument();
    expect(screen.getByText("Added to cart")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /View Cart/i }));
    expect(await screen.findByText("Cart Destination")).toBeInTheDocument();
  });
});
