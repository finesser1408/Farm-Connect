import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ThemeProvider, useTheme } from "next-themes";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Toaster as Sonner } from "@/components/ui/sonner";

const sonnerPropsSpy = vi.fn();

vi.mock("sonner", () => ({
  Toaster: (props: Record<string, unknown>) => {
    sonnerPropsSpy(props);
    return <div data-testid="mock-sonner" data-theme={String(props.theme ?? "")} />;
  },
  toast: vi.fn(),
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

function ThemeTestConsumer() {
  const { theme, resolvedTheme, systemTheme, setTheme } = useTheme();
  return (
    <div>
      <span data-testid="theme-value">{theme}</span>
      <span data-testid="resolved-theme">{resolvedTheme}</span>
      <span data-testid="system-theme">{systemTheme}</span>
      <button type="button" onClick={() => setTheme("dark")}>
        Set Dark
      </button>
      <button type="button" onClick={() => setTheme("light")}>
        Set Light
      </button>
      <button type="button" onClick={() => setTheme("system")}>
        Set System
      </button>
    </div>
  );
}

describe("FC-031A Core Theme Engine (next-themes)", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.className = "";
    document.documentElement.style.colorScheme = "";
    sonnerPropsSpy.mockClear();
    mockMatchMedia(false);
  });

  afterEach(() => {
    localStorage.clear();
    document.documentElement.className = "";
    document.documentElement.style.colorScheme = "";
    mockMatchMedia(false);
  });

  it("mounts ThemeProvider at the App root and applies default system theme", async () => {
    mockMatchMedia(true);
    const { default: App } = await import("@/App");

    render(<App />);

    await waitFor(() => {
      expect(document.documentElement.classList.contains("dark")).toBe(true);
    });
    expect(document.documentElement.style.colorScheme).toBe("dark");
    expect(screen.getByTestId("mock-sonner")).toHaveAttribute("data-theme", "system");
  });

  it("respects system light preference by default when no preference is stored", async () => {
    mockMatchMedia(false);

    render(
      <ThemeProvider
        attribute="class"
        defaultTheme="system"
        enableSystem
        storageKey="farmconnect-theme"
        enableColorScheme
      >
        <ThemeTestConsumer />
        <Sonner />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("theme-value")).toHaveTextContent("system");
      expect(screen.getByTestId("resolved-theme")).toHaveTextContent("light");
    });
    expect(document.documentElement.classList.contains("light")).toBe(true);
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(document.documentElement.style.colorScheme).toBe("light");
    expect(screen.getByTestId("mock-sonner")).toHaveAttribute("data-theme", "system");
  });

  it("applies explicit dark and light preferences, persists to farmconnect-theme, and updates Sonner", async () => {
    mockMatchMedia(false);

    render(
      <ThemeProvider
        attribute="class"
        defaultTheme="system"
        enableSystem
        storageKey="farmconnect-theme"
        enableColorScheme
      >
        <ThemeTestConsumer />
        <Sonner />
      </ThemeProvider>,
    );

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Set Dark" }));
    });

    await waitFor(() => {
      expect(screen.getByTestId("theme-value")).toHaveTextContent("dark");
      expect(screen.getByTestId("resolved-theme")).toHaveTextContent("dark");
      expect(document.documentElement.classList.contains("dark")).toBe(true);
      expect(document.documentElement.style.colorScheme).toBe("dark");
    });
    expect(localStorage.getItem("farmconnect-theme")).toBe("dark");
    expect(screen.getByTestId("mock-sonner")).toHaveAttribute("data-theme", "dark");

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Set Light" }));
    });

    await waitFor(() => {
      expect(screen.getByTestId("theme-value")).toHaveTextContent("light");
      expect(screen.getByTestId("resolved-theme")).toHaveTextContent("light");
      expect(document.documentElement.classList.contains("light")).toBe(true);
      expect(document.documentElement.classList.contains("dark")).toBe(false);
      expect(document.documentElement.style.colorScheme).toBe("light");
    });
    expect(localStorage.getItem("farmconnect-theme")).toBe("light");
    expect(screen.getByTestId("mock-sonner")).toHaveAttribute("data-theme", "light");
  });

  it("gives a previously saved explicit preference priority over OS preference on reload", async () => {
    // OS prefers dark, but user explicitly saved light
    mockMatchMedia(true);
    localStorage.setItem("farmconnect-theme", "light");

    render(
      <ThemeProvider
        attribute="class"
        defaultTheme="system"
        enableSystem
        storageKey="farmconnect-theme"
        enableColorScheme
      >
        <ThemeTestConsumer />
        <Sonner />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("theme-value")).toHaveTextContent("light");
      expect(screen.getByTestId("resolved-theme")).toHaveTextContent("light");
      expect(document.documentElement.classList.contains("light")).toBe(true);
      expect(document.documentElement.classList.contains("dark")).toBe(false);
    });
    expect(screen.getByTestId("mock-sonner")).toHaveAttribute("data-theme", "light");
  });
});
