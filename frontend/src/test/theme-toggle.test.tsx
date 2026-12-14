import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "next-themes";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ThemeToggle from "@/components/ThemeToggle";
import Navbar from "@/components/Navbar";
import FarmerLayout from "@/layouts/FarmerLayout";
import AdminLayout from "@/layouts/AdminLayout";
import { useAuth } from "@/lib/auth-context";
import { useCart } from "@/lib/cart-context";

vi.mock("@/lib/auth-context", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/cart-context", () => ({
  useCart: vi.fn(),
}));

function mockMatchMedia(prefersDark: boolean) {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query === "(prefers-color-scheme: dark)" ? prefersDark : false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
}

function renderWithTheme(ui: React.ReactElement) {
  return render(
    <ThemeProvider
      attribute="class"
      defaultTheme="system"
      enableSystem
      storageKey="farmconnect-theme"
      enableColorScheme
    >
      {ui}
    </ThemeProvider>,
  );
}

describe("FC-031B ThemeToggle component and navigation integration", () => {
  const logoutMock = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    document.documentElement.className = "";
    document.documentElement.style.colorScheme = "";
    mockMatchMedia(false);
    window.scrollTo = vi.fn();

    vi.mocked(useAuth).mockReturnValue({
      user: null,
      isLoading: false,
      isAuthenticated: false,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: logoutMock,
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

  afterEach(() => {
    localStorage.clear();
    document.documentElement.className = "";
    document.documentElement.style.colorScheme = "";
    mockMatchMedia(false);
  });

  it("renders a safe initial pre-mount fallback without crashing", () => {
    const html = renderToStaticMarkup(<ThemeToggle />);
    expect(html).toContain('aria-label="Toggle theme"');
    expect(html).toContain("disabled");
  });

  it("switches between light and dark themes with appropriate icons, labels, and persistence", async () => {
    renderWithTheme(<ThemeToggle />);

    const toDarkBtn = await screen.findByRole("button", { name: "Switch to dark theme" });
    expect(toDarkBtn).not.toBeDisabled();
    expect(toDarkBtn).toHaveAttribute("aria-pressed", "false");
    expect(toDarkBtn).toHaveAttribute("title", "Switch to dark theme");
    expect(toDarkBtn.querySelector("svg.lucide-moon")).not.toBeNull();

    await act(async () => {
      fireEvent.click(toDarkBtn);
    });

    await waitFor(() => {
      expect(document.documentElement.classList.contains("dark")).toBe(true);
      expect(localStorage.getItem("farmconnect-theme")).toBe("dark");
    });

    const toLightBtn = screen.getByRole("button", { name: "Switch to light theme" });
    expect(toLightBtn).toHaveAttribute("aria-pressed", "true");
    expect(toLightBtn).toHaveAttribute("title", "Switch to light theme");
    expect(toLightBtn.querySelector("svg.lucide-sun")).not.toBeNull();

    await act(async () => {
      fireEvent.click(toLightBtn);
    });

    await waitFor(() => {
      expect(document.documentElement.classList.contains("light")).toBe(true);
      expect(document.documentElement.classList.contains("dark")).toBe(false);
      expect(localStorage.getItem("farmconnect-theme")).toBe("light");
    });
  });

  it("works with system-derived dark theme by offering Switch to light theme", async () => {
    mockMatchMedia(true);
    renderWithTheme(<ThemeToggle />);

    const toLightBtn = await screen.findByRole("button", { name: "Switch to light theme" });
    expect(toLightBtn.querySelector("svg.lucide-sun")).not.toBeNull();

    await act(async () => {
      fireEvent.click(toLightBtn);
    });

    await waitFor(() => {
      expect(document.documentElement.classList.contains("light")).toBe(true);
      expect(localStorage.getItem("farmconnect-theme")).toBe("light");
    });
  });

  it("integrates ThemeToggle into Navbar before mobile menu toggle while preserving navigation", async () => {
    const { container } = renderWithTheme(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<Navbar />} />
          <Route path="/about" element={<h1>About Route</h1>} />
        </Routes>
      </MemoryRouter>,
    );

    const toggle = await screen.findByRole("button", { name: "Switch to dark theme" });
    const buttons = Array.from(container.querySelectorAll("button"));
    const mobileMenuButton = buttons[buttons.length - 1];
    expect(toggle).not.toBe(mobileMenuButton);
    expect(buttons.indexOf(toggle)).toBeLessThan(buttons.indexOf(mobileMenuButton));

    // Toggle theme from Navbar
    await act(async () => {
      fireEvent.click(toggle);
    });
    await waitFor(() => {
      expect(document.documentElement.classList.contains("dark")).toBe(true);
    });

    // Open mobile drawer using last button selector (matches homepage-navigation.test.tsx)
    fireEvent.click(mobileMenuButton);
    const aboutLinks = screen.getAllByRole("link", { name: "About Us" });
    expect(aboutLinks).toHaveLength(2);
    fireEvent.click(aboutLinks[1]);
    expect(screen.getByText("About Route")).toBeInTheDocument();
  });

  it("integrates ThemeToggle into FarmerLayout header while preserving sidebar and logout", async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        id: 7,
        email: "farmer@example.com",
        username: "farmer",
        first_name: "Tendai",
        last_name: "Moyo",
        user_type: "farmer",
        is_staff: false,
        is_superuser: false,
        is_active: true,
      },
      isLoading: false,
      isAuthenticated: true,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: logoutMock,
    });

    renderWithTheme(
      <MemoryRouter initialEntries={["/farmer"]}>
        <Routes>
          <Route path="/" element={<h1>Home Page</h1>} />
          <Route path="/farmer" element={<FarmerLayout />}>
            <Route index element={<div>Farmer Home Content</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    const toggle = await screen.findByRole("button", { name: "Switch to dark theme" });
    expect(screen.getByText("Farmer Home Content")).toBeInTheDocument();
    expect(screen.getByText("Farmer Panel")).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(toggle);
    });
    await waitFor(() => {
      expect(document.documentElement.classList.contains("dark")).toBe(true);
    });

    fireEvent.click(screen.getByRole("button", { name: "Logout" }));
    expect(logoutMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Home Page")).toBeInTheDocument();
  });

  it("integrates ThemeToggle into AdminLayout header while preserving navigation and logout", async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        id: 1,
        email: "admin@example.com",
        username: "admin",
        first_name: "Admin",
        last_name: "User",
        user_type: "admin",
        is_staff: true,
        is_superuser: true,
        is_active: true,
      },
      isLoading: false,
      isAuthenticated: true,
      login: vi.fn(),
      register: vi.fn(),
      updateProfile: vi.fn(),
      logout: logoutMock,
    });

    renderWithTheme(
      <MemoryRouter initialEntries={["/admin"]}>
        <Routes>
          <Route path="/" element={<h1>Home Page</h1>} />
          <Route path="/admin" element={<AdminLayout />}>
            <Route index element={<div>Admin Home Content</div>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    const toggle = await screen.findByRole("button", { name: "Switch to dark theme" });
    expect(screen.getByText("Admin Home Content")).toBeInTheDocument();
    expect(screen.getByText("Admin Panel")).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(toggle);
    });
    await waitFor(() => {
      expect(document.documentElement.classList.contains("dark")).toBe(true);
    });

    fireEvent.click(screen.getByRole("button", { name: "Logout" }));
    expect(logoutMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Home Page")).toBeInTheDocument();
  });
});
