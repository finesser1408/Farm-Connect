import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import About from "@/pages/About";
import NewsletterConfirmPage from "@/pages/NewsletterConfirmPage";
import NewsletterUnsubscribePage from "@/pages/NewsletterUnsubscribePage";
import RouteCanonical from "@/components/RouteCanonical";
import { communicationsService } from "@/lib/services/communications-service";

const { mockToastSuccess } = vi.hoisted(() => ({
  mockToastSuccess: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: mockToastSuccess,
    error: vi.fn(),
  },
}));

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

vi.mock("@/lib/services/communications-service", () => ({
  communicationsService: {
    submitContactEnquiry: vi.fn(),
    subscribeNewsletter: vi.fn(),
    confirmNewsletterSubscription: vi.fn(),
    unsubscribeNewsletter: vi.fn(),
  },
}));

const mockedSubscribe = vi.mocked(communicationsService.subscribeNewsletter);
const mockedConfirm = vi.mocked(communicationsService.confirmNewsletterSubscription);
const mockedUnsubscribe = vi.mocked(communicationsService.unsubscribeNewsletter);

const NEUTRAL_API_MESSAGE =
  "If this email address is eligible to subscribe, a confirmation link has been sent to your inbox. Please check your email within 24 hours to confirm your subscription.";

function LocationProbe() {
  const location = useLocation();
  return (
    <div data-testid="location-probe">
      {location.pathname}
      {location.search}
    </div>
  );
}

function ClientNavigateTrigger({ to, label }: { to: string; label: string }) {
  const navigate = useNavigate();
  return (
    <button type="button" onClick={() => navigate(to)}>
      {label}
    </button>
  );
}

function makeAxiosError(statusCode: number, data: unknown): AxiosError {
  return new AxiosError("Request failed", "ERR_BAD_REQUEST", undefined, undefined, {
    status: statusCode,
    statusText: "Error",
    headers: {},
    config: { headers: new AxiosHeaders() },
    data,
  });
}

function renderAbout() {
  return render(
    <MemoryRouter initialEntries={["/about"]}>
      <About />
    </MemoryRouter>,
  );
}

function renderConfirmRoute(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <RouteCanonical />
      <Routes>
        <Route
          path="/newsletter/confirm"
          element={
            <>
              <NewsletterConfirmPage />
              <LocationProbe />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  );
}

function renderUnsubscribeRoute(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <RouteCanonical />
      <Routes>
        <Route
          path="/newsletter/unsubscribe"
          element={
            <>
              <NewsletterUnsubscribePage />
              <LocationProbe />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  );
}

describe("FC-032B4 Newsletter Subscription Form (About Us)", () => {
  beforeEach(() => {
    mockedSubscribe.mockReset();
    mockedConfirm.mockReset();
    mockedUnsubscribe.mockReset();
    mockToastSuccess.mockReset();
    window.history.replaceState({}, "", "/");
  });

  it("validates empty and invalid email addresses client-side without calling the API and preserves input", () => {
    renderAbout();

    const emailInput = screen.getByLabelText("Newsletter email address");
    const submitButton = screen.getByRole("button", { name: "Subscribe" });

    fireEvent.click(submitButton);
    expect(mockedSubscribe).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Please enter your email address.");
    expect(emailInput).toHaveAttribute("aria-invalid", "true");

    fireEvent.change(emailInput, { target: { value: "not-a-valid-email" } });
    fireEvent.click(submitButton);
    expect(mockedSubscribe).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Please enter a valid email address.");
    expect(emailInput).toHaveValue("not-a-valid-email");
  });

  it("shows loading state, prevents duplicate submissions, displays neutral success message, and clears input on success", async () => {
    let resolveSubscribe!: (value: { status: "pending_confirmation"; message: string }) => void;
    mockedSubscribe.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSubscribe = resolve;
        }),
    );

    renderAbout();

    const emailInput = screen.getByLabelText("Newsletter email address");
    const submitButton = screen.getByRole("button", { name: "Subscribe" });

    fireEvent.change(emailInput, { target: { value: "  Farmer.Buyer@Example.com  " } });
    fireEvent.click(submitButton);
    // Repeated click while request is in flight must not fire a second POST
    fireEvent.click(submitButton);

    expect(mockedSubscribe).toHaveBeenCalledTimes(1);
    expect(mockedSubscribe).toHaveBeenCalledWith({ email: "Farmer.Buyer@Example.com" });

    const loadingButton = screen.getByRole("button", { name: "Subscribing..." });
    expect(loadingButton).toBeDisabled();
    expect(loadingButton).toHaveAttribute("aria-busy", "true");
    expect(emailInput).toBeDisabled();

    resolveSubscribe({
      status: "pending_confirmation",
      message: NEUTRAL_API_MESSAGE,
    });

    await waitFor(() => {
      const statusBanner = screen.getByRole("status");
      expect(statusBanner).toHaveTextContent(NEUTRAL_API_MESSAGE);
    });

    expect(emailInput).toHaveValue("");
    expect(screen.getByRole("button", { name: "Subscribe" })).toBeEnabled();
  });

  it("displays backend validation error (400) and preserves entered email", async () => {
    mockedSubscribe.mockRejectedValueOnce(
      makeAxiosError(400, {
        email: ["Please enter a valid email address."],
      }),
    );

    renderAbout();

    const emailInput = screen.getByLabelText("Newsletter email address");
    fireEvent.change(emailInput, { target: { value: "customer@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Subscribe" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Please enter a valid email address.");
    });

    expect(emailInput).toHaveValue("customer@example.com");
    expect(emailInput).toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("displays clear errors on network/server failure (500) and rate-limit (429) while preserving entered email", async () => {
    mockedSubscribe.mockRejectedValueOnce(new Error("Network Error"));

    renderAbout();

    const emailInput = screen.getByLabelText("Newsletter email address");
    fireEvent.change(emailInput, { target: { value: "retry@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Subscribe" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "We could not process your subscription request right now. Please try again later.",
      );
    });
    expect(emailInput).toHaveValue("retry@example.com");

    mockedSubscribe.mockRejectedValueOnce(
      makeAxiosError(429, { detail: "Request was throttled." }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Subscribe" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Too many subscription requests recently. Please wait before trying again.",
      );
    });
    expect(emailInput).toHaveValue("retry@example.com");
  });
});

describe("FC-032B4 Newsletter Confirmation Page (/newsletter/confirm)", () => {
  beforeEach(() => {
    mockedConfirm.mockReset();
    mockToastSuccess.mockReset();
    window.history.replaceState({}, "", "/");
  });

  it("shows missing token state without calling the API when token is absent or blank", () => {
    renderConfirmRoute("/newsletter/confirm");

    expect(mockedConfirm).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: "Confirmation Link Incomplete" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Request a Confirmation Link" })).toHaveAttribute(
      "href",
      "/about#newsletter",
    );
    expect(document.head.querySelector('link[rel="canonical"]')).toBeNull();
  });

  it("captures token, strips it from the visible URL, never auto-POSTs on load, and confirms on explicit button click", async () => {
    const rawToken = "confirm_secret_token_987654321";
    window.history.replaceState({}, "", `/newsletter/confirm?token=${rawToken}`);

    let resolveConfirm!: (value: { status: "confirmed"; message: string }) => void;
    mockedConfirm.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveConfirm = resolve;
        }),
    );

    const { container } = renderConfirmRoute(`/newsletter/confirm?token=${rawToken}`);

    // Token stripped from both React Router location and browser URL
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/confirm");
      expect(screen.getByTestId("location-probe").textContent).not.toContain(rawToken);
      expect(window.location.search).toBe("");
    });

    // No automatic POST on load and no token exposed in rendered DOM
    expect(mockedConfirm).not.toHaveBeenCalled();
    expect(container.textContent).not.toContain(rawToken);

    const confirmBtn = screen.getByRole("button", { name: "Confirm Subscription" });
    fireEvent.click(confirmBtn);
    // Double-click prevention while in-flight
    fireEvent.click(confirmBtn);

    expect(mockedConfirm).toHaveBeenCalledTimes(1);
    expect(mockedConfirm).toHaveBeenCalledWith({ token: rawToken });
    expect(screen.getByRole("button", { name: "Confirming..." })).toBeDisabled();

    resolveConfirm({
      status: "confirmed",
      message: "Your FarmConnect newsletter subscription is now confirmed. Thank you for subscribing!",
    });

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Subscription Confirmed" })).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(
        "Your FarmConnect newsletter subscription is now confirmed. Thank you for subscribing!",
      );
    });
    expect(mockToastSuccess).toHaveBeenCalledTimes(1);
  });

  it("displays expired token state with link back to newsletter signup", async () => {
    mockedConfirm.mockRejectedValueOnce(
      makeAxiosError(400, {
        code: "token_expired",
        message:
          "This confirmation link has expired. Confirmation links are valid for 24 hours. Please enter your email address again to request a new confirmation link.",
      }),
    );

    renderConfirmRoute("/newsletter/confirm?token=expired_token_123");
    fireEvent.click(screen.getByRole("button", { name: "Confirm Subscription" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Confirmation Link Expired" })).toBeInTheDocument();
      expect(screen.getByRole("alert")).toHaveTextContent("valid for 24 hours");
    });
    expect(screen.getByRole("link", { name: "Request a New Confirmation Link" })).toHaveAttribute(
      "href",
      "/about#newsletter",
    );
  });

  it("displays invalid or already-used token state", async () => {
    mockedConfirm.mockRejectedValueOnce(
      makeAxiosError(400, {
        code: "token_invalid",
        message: "This confirmation link is invalid or has already been used.",
      }),
    );

    renderConfirmRoute("/newsletter/confirm?token=invalid_token_123");
    fireEvent.click(screen.getByRole("button", { name: "Confirm Subscription" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Invalid Confirmation Link" })).toBeInTheDocument();
      expect(screen.getByRole("alert")).toHaveTextContent(
        "This confirmation link is invalid or has already been used.",
      );
    });
  });

  it("handles network failure gracefully and allows retrying with the captured token", async () => {
    mockedConfirm
      .mockRejectedValueOnce(new Error("Network Error"))
      .mockResolvedValueOnce({
        status: "confirmed",
        message: "Your FarmConnect newsletter subscription is now confirmed. Thank you for subscribing!",
      });

    renderConfirmRoute("/newsletter/confirm?token=retry_confirm_token_456");

    fireEvent.click(screen.getByRole("button", { name: "Confirm Subscription" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "We could not confirm your subscription right now. Please try again.",
      );
    });

    // Captured token remains available for retry even though URL was already cleaned
    fireEvent.click(screen.getByRole("button", { name: "Confirm Subscription" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Subscription Confirmed" })).toBeInTheDocument();
    });
    expect(mockedConfirm).toHaveBeenCalledTimes(2);
    expect(mockedConfirm).toHaveBeenNthCalledWith(2, { token: "retry_confirm_token_456" });
  });

  it("resets to prompt and clears prior messages when client-side navigation delivers a different token without auto-POSTing", async () => {
    mockedConfirm
      .mockRejectedValueOnce(
        makeAxiosError(400, {
          code: "token_expired",
          message: "This confirmation link has expired.",
        }),
      )
      .mockRejectedValueOnce(new Error("Network Error"))
      .mockResolvedValueOnce({
        status: "confirmed",
        message: "Your FarmConnect newsletter subscription is now confirmed. Thank you for subscribing!",
      });

    const { container } = render(
      <MemoryRouter initialEntries={["/newsletter/confirm?token=confirm_token_A"]}>
        <Routes>
          <Route
            path="/newsletter/confirm"
            element={
              <>
                <NewsletterConfirmPage />
                <LocationProbe />
                <ClientNavigateTrigger
                  to="/newsletter/confirm?token=confirm_token_A"
                  label="Nav Same Confirm Token"
                />
                <ClientNavigateTrigger
                  to="/newsletter/confirm?token=confirm_token_B"
                  label="Nav Confirm Token B"
                />
                <ClientNavigateTrigger
                  to="/newsletter/confirm?token=confirm_token_C"
                  label="Nav Confirm Token C"
                />
              </>
            }
          />
        </Routes>
      </MemoryRouter>,
    );

    // 1. Trigger terminal expired state with token A
    fireEvent.click(screen.getByRole("button", { name: "Confirm Subscription" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Confirmation Link Expired" })).toBeInTheDocument();
      expect(screen.getByRole("alert")).toHaveTextContent("This confirmation link has expired.");
    });
    expect(mockedConfirm).toHaveBeenCalledTimes(1);

    // 2. Navigating again with the SAME token A must NOT unnecessarily reset state
    fireEvent.click(screen.getByRole("button", { name: "Nav Same Confirm Token" }));
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/confirm");
    });
    expect(screen.getByRole("heading", { name: "Confirmation Link Expired" })).toBeInTheDocument();
    expect(mockedConfirm).toHaveBeenCalledTimes(1);

    // 3. Navigating to a DIFFERENT token B resets to prompt, clears previous error, scrubs URL, no auto-POST
    fireEvent.click(screen.getByRole("button", { name: "Nav Confirm Token B" }));
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Confirm Your Newsletter Subscription" }),
      ).toBeInTheDocument();
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/confirm");
      expect(screen.getByTestId("location-probe").textContent).not.toContain("confirm_token_B");
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(container.textContent).not.toContain("confirm_token_B");
    expect(mockedConfirm).toHaveBeenCalledTimes(1);

    // 4. Trigger retryable network error on token B, then navigate to token C -> retryable error cleared
    fireEvent.click(screen.getByRole("button", { name: "Confirm Subscription" }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "We could not confirm your subscription right now. Please try again.",
      );
    });
    expect(mockedConfirm).toHaveBeenCalledTimes(2);
    expect(mockedConfirm).toHaveBeenNthCalledWith(2, { token: "confirm_token_B" });

    fireEvent.click(screen.getByRole("button", { name: "Nav Confirm Token C" }));
    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/confirm");
    });
    expect(mockedConfirm).toHaveBeenCalledTimes(2);

    // 5. Explicit user confirmation submits the new token C
    fireEvent.click(screen.getByRole("button", { name: "Confirm Subscription" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Subscription Confirmed" })).toBeInTheDocument();
    });
    expect(mockedConfirm).toHaveBeenCalledTimes(3);
    expect(mockedConfirm).toHaveBeenNthCalledWith(3, { token: "confirm_token_C" });
  });
});

describe("FC-032B4 Newsletter Unsubscribe Page (/newsletter/unsubscribe)", () => {
  beforeEach(() => {
    mockedUnsubscribe.mockReset();
    mockToastSuccess.mockReset();
    window.history.replaceState({}, "", "/");
  });

  it("shows missing token state without calling the API when token is absent", () => {
    renderUnsubscribeRoute("/newsletter/unsubscribe");

    expect(mockedUnsubscribe).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: "Unsubscribe Link Incomplete" })).toBeInTheDocument();
    expect(document.head.querySelector('link[rel="canonical"]')).toBeNull();
  });

  it("captures token, removes it from the visible URL, never auto-POSTs on load, and unsubscribes on explicit confirmation", async () => {
    const rawToken = "unsub_secret_token_987654321";
    window.history.replaceState({}, "", `/newsletter/unsubscribe?token=${rawToken}`);

    let resolveUnsubscribe!: (value: { status: "unsubscribed"; message: string }) => void;
    mockedUnsubscribe.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUnsubscribe = resolve;
        }),
    );

    const { container } = renderUnsubscribeRoute(`/newsletter/unsubscribe?token=${rawToken}`);

    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/unsubscribe");
      expect(screen.getByTestId("location-probe").textContent).not.toContain(rawToken);
      expect(window.location.search).toBe("");
    });

    expect(mockedUnsubscribe).not.toHaveBeenCalled();
    expect(container.textContent).not.toContain(rawToken);

    const unsubBtn = screen.getByRole("button", { name: "Confirm Unsubscribe" });
    fireEvent.click(unsubBtn);
    fireEvent.click(unsubBtn);

    expect(mockedUnsubscribe).toHaveBeenCalledTimes(1);
    expect(mockedUnsubscribe).toHaveBeenCalledWith({ token: rawToken });
    expect(screen.getByRole("button", { name: "Unsubscribing..." })).toBeDisabled();

    resolveUnsubscribe({
      status: "unsubscribed",
      message: "You have been unsubscribed from FarmConnect newsletter updates.",
    });

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "You Are Unsubscribed" })).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(
        "You have been unsubscribed from FarmConnect newsletter updates.",
      );
    });
    expect(mockToastSuccess).toHaveBeenCalledTimes(1);
  });

  it("displays invalid token state on 400 response", async () => {
    mockedUnsubscribe.mockRejectedValueOnce(
      makeAxiosError(400, {
        code: "token_invalid",
        message: "This unsubscribe link is invalid.",
      }),
    );

    renderUnsubscribeRoute("/newsletter/unsubscribe?token=bad_unsub_token");
    fireEvent.click(screen.getByRole("button", { name: "Confirm Unsubscribe" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Invalid Unsubscribe Link" })).toBeInTheDocument();
      expect(screen.getByRole("alert")).toHaveTextContent("This unsubscribe link is invalid.");
    });
  });

  it("handles network failure gracefully and allows retrying with the captured token", async () => {
    mockedUnsubscribe
      .mockRejectedValueOnce(new Error("Network Error"))
      .mockResolvedValueOnce({
        status: "unsubscribed",
        message: "You have been unsubscribed from FarmConnect newsletter updates.",
      });

    renderUnsubscribeRoute("/newsletter/unsubscribe?token=retry_unsub_token_789");
    fireEvent.click(screen.getByRole("button", { name: "Confirm Unsubscribe" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "We could not complete your unsubscribe request right now. Please try again.",
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm Unsubscribe" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "You Are Unsubscribed" })).toBeInTheDocument();
    });
    expect(mockedUnsubscribe).toHaveBeenCalledTimes(2);
    expect(mockedUnsubscribe).toHaveBeenNthCalledWith(2, { token: "retry_unsub_token_789" });
  });

  it("resets to prompt and clears prior messages when client-side navigation delivers a different token without auto-POSTing", async () => {
    mockedUnsubscribe
      .mockResolvedValueOnce({
        status: "unsubscribed",
        message: "You have been unsubscribed from FarmConnect newsletter updates.",
      })
      .mockRejectedValueOnce(new Error("Network Error"))
      .mockResolvedValueOnce({
        status: "unsubscribed",
        message: "You have been unsubscribed from FarmConnect newsletter updates.",
      });

    const { container } = render(
      <MemoryRouter initialEntries={["/newsletter/unsubscribe?token=unsub_token_A"]}>
        <Routes>
          <Route
            path="/newsletter/unsubscribe"
            element={
              <>
                <NewsletterUnsubscribePage />
                <LocationProbe />
                <ClientNavigateTrigger
                  to="/newsletter/unsubscribe?token=unsub_token_A"
                  label="Nav Same Unsub Token"
                />
                <ClientNavigateTrigger
                  to="/newsletter/unsubscribe?token=unsub_token_B"
                  label="Nav Unsub Token B"
                />
                <ClientNavigateTrigger
                  to="/newsletter/unsubscribe?token=unsub_token_C"
                  label="Nav Unsub Token C"
                />
              </>
            }
          />
        </Routes>
      </MemoryRouter>,
    );

    // 1. Complete unsubscribe with token A
    fireEvent.click(screen.getByRole("button", { name: "Confirm Unsubscribe" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "You Are Unsubscribed" })).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(
        "You have been unsubscribed from FarmConnect newsletter updates.",
      );
    });
    expect(mockedUnsubscribe).toHaveBeenCalledTimes(1);

    // 2. Navigating again with the SAME token A must NOT unnecessarily reset state
    fireEvent.click(screen.getByRole("button", { name: "Nav Same Unsub Token" }));
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/unsubscribe");
    });
    expect(screen.getByRole("heading", { name: "You Are Unsubscribed" })).toBeInTheDocument();
    expect(mockedUnsubscribe).toHaveBeenCalledTimes(1);

    // 3. Navigating to DIFFERENT token B resets to prompt, clears previous success, scrubs URL, no auto-POST
    fireEvent.click(screen.getByRole("button", { name: "Nav Unsub Token B" }));
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Unsubscribe from Newsletter Updates" }),
      ).toBeInTheDocument();
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/unsubscribe");
      expect(screen.getByTestId("location-probe").textContent).not.toContain("unsub_token_B");
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(container.textContent).not.toContain("unsub_token_B");
    expect(mockedUnsubscribe).toHaveBeenCalledTimes(1);

    // 4. Trigger retryable network error on token B, then navigate to token C -> retryable error cleared
    fireEvent.click(screen.getByRole("button", { name: "Confirm Unsubscribe" }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "We could not complete your unsubscribe request right now. Please try again.",
      );
    });
    expect(mockedUnsubscribe).toHaveBeenCalledTimes(2);
    expect(mockedUnsubscribe).toHaveBeenNthCalledWith(2, { token: "unsub_token_B" });

    fireEvent.click(screen.getByRole("button", { name: "Nav Unsub Token C" }));
    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/newsletter/unsubscribe");
    });
    expect(mockedUnsubscribe).toHaveBeenCalledTimes(2);

    // 5. Explicit user action submits new token C
    fireEvent.click(screen.getByRole("button", { name: "Confirm Unsubscribe" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "You Are Unsubscribed" })).toBeInTheDocument();
    });
    expect(mockedUnsubscribe).toHaveBeenCalledTimes(3);
    expect(mockedUnsubscribe).toHaveBeenNthCalledWith(3, { token: "unsub_token_C" });
  });
});
