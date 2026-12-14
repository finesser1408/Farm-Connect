import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import About from "@/pages/About";
import Navbar from "@/components/Navbar";

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: null,
    isAuthenticated: false,
    isLoading: false,
    logout: vi.fn(),
  }),
}));

vi.mock("@/lib/cart-context", () => ({
  useCart: () => ({
    items: [],
    totalItems: 0,
    totalPrice: 0,
  }),
}));

describe("FC-029 About Us content accuracy and trust cleanup", () => {
  it("renders accurate About Us content with zero unsupported metrics, delivery claims, or fabricated testimonials", () => {
    render(
      <MemoryRouter initialEntries={["/about"]}>
        <About />
      </MemoryRouter>,
    );

    const main = screen.getByRole("main");
    const mainText = main.textContent || "";

    // Core accurate About Us content
    expect(screen.getByRole("heading", { name: "FarmConnect" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Who We Are" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "The Problem We Address" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "How FarmConnect Helps" })).toBeInTheDocument();

    // Actual 7 FarmConnect categories
    for (const category of [
      "Vegetables",
      "Fruits",
      "Grains and Cereals",
      "Legumes and Pulses",
      "Root and Tuber Crops",
      "Oilseeds",
      "Livestock and Poultry",
    ]) {
      expect(screen.getByRole("heading", { name: category })).toBeInTheDocument();
    }

    // Unsupported/fabricated metrics removed
    expect(mainText).not.toMatch(/50\+/i);
    expect(mainText).not.toMatch(/2,000\+/i);
    expect(mainText).not.toMatch(/10,000\+/i);
    expect(mainText).not.toMatch(/locally sourced/i);
    expect(mainText).not.toMatch(/started in 2018/i);
    expect(mainText).not.toMatch(/80 cents/i);
    expect(mainText).not.toMatch(/150 km/i);
    expect(mainText).not.toMatch(/within 24 hours/i);

    // Zero delivery-related claims anywhere in About main content
    expect(mainText).not.toMatch(/deliver/i);
    expect(mainText).not.toMatch(/shipping/i);
    expect(mainText).not.toMatch(/\$50/);
    expect(mainText).not.toMatch(/\$5\b/);

    // Fabricated testimonials removed
    expect(mainText).not.toMatch(/Thandiwe Ndlovu/i);
    expect(mainText).not.toMatch(/Kofi Mensah/i);
    expect(mainText).not.toMatch(/Aisha Mwamba/i);
    expect(mainText).not.toMatch(/What Our Customers Say/i);
  });

  it("renders consistent Lucide SVG icons with accessible labels and no raw emoji placeholders", () => {
    render(
      <MemoryRouter initialEntries={["/about"]}>
        <About />
      </MemoryRouter>,
    );

    const main = screen.getByRole("main");
    const mainText = main.textContent || "";

    // Lucide SVGs rendered across hero, about, purpose, 7 categories, capabilities, 8 FAQs, contact, and CTA
    const lucideIcons = main.querySelectorAll("svg.lucide");
    expect(lucideIcons.length).toBeGreaterThanOrEqual(25);

    // Accessible labels on standalone icon emblems and social links
    expect(screen.getByRole("img", { name: "FarmConnect Marketplace" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "FarmConnect on Facebook" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "FarmConnect on LinkedIn" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "FarmConnect on WhatsApp" })).toBeInTheDocument();

    // No legacy raw emojis left in About Us main content
    for (const emoji of ["🌾", "🌿", "🤝", "👨‍🌾", "💚", "🛒", "🏘️", "🥬", "🍎", "🫘", "🥔", "🌻", "🥚", "🔍", "📋", "📧", "📞", "📍", "🕐"]) {
      expect(mainText).not.toContain(emoji);
    }
  });

  it("renders factual FAQs matching implemented features and toggles aria-expanded cleanly", () => {
    render(
      <MemoryRouter initialEntries={["/about"]}>
        <About />
      </MemoryRouter>,
    );

    const faqQuestions = [
      "What is FarmConnect?",
      "Who can use the platform?",
      "How can customers browse agricultural products?",
      "How do farmers list their products?",
      "How does a customer add products to the cart?",
      "Does a customer need an account to place an order?",
      "How can customers view their orders?",
      "How can farmers manage their product listings and orders?",
    ];

    for (const question of faqQuestions) {
      const button = screen.getByRole("button", { name: new RegExp(question.replace("?", "\\?")) });
      expect(button).toHaveAttribute("aria-expanded", "false");
    }

    const firstFaq = screen.getByRole("button", { name: /What is FarmConnect\?/i });
    fireEvent.click(firstFaq);
    expect(firstFaq).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByText(/FarmConnect is an online agricultural marketplace that connects local farmers directly with customers/i),
    ).toBeInTheDocument();

    fireEvent.click(firstFaq);
    expect(firstFaq).toHaveAttribute("aria-expanded", "false");
  });

  it("preserves Navbar About Us navigation to /about", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<Navbar />} />
          <Route path="/about" element={<About />} />
        </Routes>
      </MemoryRouter>,
    );

    fireEvent.click(screen.getAllByRole("link", { name: "About Us" })[0]);
    expect(screen.getByRole("heading", { name: "Who We Are" })).toBeInTheDocument();
  });

  it("applies explicit light and dark theme-aware styling to all 7 Marketplace Categories cards", () => {
    const { container } = render(
      <MemoryRouter initialEntries={["/about"]}>
        <About />
      </MemoryRouter>,
    );

    const productsSection = container.querySelector("section#products.offer") as HTMLElement;
    expect(productsSection).toBeInTheDocument();

    const cards = productsSection.querySelectorAll(".offer-card");
    expect(cards).toHaveLength(7);

    const expectedCategories = [
      {
        title: "Vegetables",
        desc: /Seasonal leafy greens, tomatoes, onions/i,
      },
      {
        title: "Fruits",
        desc: /Orchard and seasonal fruits listed with clear selling units/i,
      },
      {
        title: "Grains and Cereals",
        desc: /Staple grains and cereals listed directly/i,
      },
      {
        title: "Legumes and Pulses",
        desc: /Beans, peas, and other dried or fresh legumes/i,
      },
      {
        title: "Root and Tuber Crops",
        desc: /Potatoes, sweet potatoes, and other root crops/i,
      },
      {
        title: "Oilseeds",
        desc: /Groundnuts, sunflower, and other oilseed crops/i,
      },
      {
        title: "Livestock and Poultry",
        desc: /Poultry, eggs, and livestock products offered/i,
      },
    ];

    cards.forEach((card, index) => {
      const titleEl = card.querySelector("h3.offer-card-title");
      const descEl = card.querySelector("p.offer-card-desc");
      const iconEl = card.querySelector(".offer-icon svg.lucide");
      expect(titleEl).toHaveTextContent(expectedCategories[index].title);
      expect(descEl?.textContent).toMatch(expectedCategories[index].desc);
      expect(iconEl).toBeInTheDocument();
    });

    // Verify embedded stylesheet defines light defaults and html.dark semantic overrides for category cards
    const styleText = container.querySelector("main style")?.textContent || "";
    expect(styleText).toContain(".offer { background: var(--white); }");
    expect(styleText).toContain(".offer-card-title {");
    expect(styleText).toContain("color: var(--gray-800);");
    expect(styleText).toContain(".offer-card-desc {");
    expect(styleText).toContain("color: var(--gray-600);");

    // Dark-mode overrides map to dark surfaces, readable foreground/muted-foreground, and fixed brand green
    expect(styleText).toContain("html.dark .offer { background: hsl(var(--background)); }");
    expect(styleText).toContain("html.dark .offer-card { background: hsl(var(--card)); border-color: hsl(var(--border));");
    expect(styleText).toContain("html.dark .offer-card-title { color: hsl(var(--foreground)); }");
    expect(styleText).toContain("html.dark .offer-card-desc { color: hsl(var(--muted-foreground)); }");
    expect(styleText).toContain(
      "html.dark .offer-icon { background: hsl(var(--brand-green)); border-color: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground)); }",
    );
  });
});
