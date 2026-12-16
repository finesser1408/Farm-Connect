import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import About from "@/pages/About";
import { communicationsService } from "@/lib/services/communications-service";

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
  },
}));

const mockedSubmit = vi.mocked(communicationsService.submitContactEnquiry);

function renderAbout() {
  return render(
    <MemoryRouter initialEntries={["/about"]}>
      <About />
    </MemoryRouter>,
  );
}

function fillValidContactForm() {
  fireEvent.change(screen.getByLabelText("Name"), {
    target: { value: "Tariro Moyo" },
  });
  fireEvent.change(screen.getByLabelText("Email"), {
    target: { value: "tariro@example.com" },
  });
  fireEvent.change(screen.getByLabelText("Subject"), {
    target: { value: "Wholesale vegetable enquiry" },
  });
  fireEvent.change(screen.getByLabelText("Message"), {
    target: { value: "Hello FarmConnect, I would like information on bulk produce orders." },
  });
}

describe("FC-032A Contact Enquiry form on About Us", () => {
  beforeEach(() => {
    mockedSubmit.mockReset();
  });

  it("renders all four required contact form fields and submit button", () => {
    renderAbout();

    expect(screen.getByLabelText("Name")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Subject")).toBeInTheDocument();
    expect(screen.getByLabelText("Message")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send Message" })).toBeInTheDocument();
  });

  it("validates required fields and email format before calling the API", () => {
    renderAbout();

    fireEvent.click(screen.getByRole("button", { name: "Send Message" }));

    expect(mockedSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Please enter your name.")).toBeInTheDocument();
    expect(screen.getByText("Please enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Please enter a subject.")).toBeInTheDocument();
    expect(screen.getByText("Please enter your message.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Please correct the highlighted fields and try again.",
    );

    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Tariro" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "invalid-email" } });
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "Question" } });
    fireEvent.change(screen.getByLabelText("Message"), {
      target: { value: "Short" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send Message" }));

    expect(mockedSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Please enter a valid email address.")).toBeInTheDocument();
    expect(
      screen.getByText("Message must be at least 10 characters long."),
    ).toBeInTheDocument();
  });

  it("shows loading state, prevents duplicate submissions, displays refined success without visible reference number, and clears fields", async () => {
    let resolveSubmission!: (value: {
      id: number;
      status: "new";
      created_at: string;
      acknowledgement_email_sent: boolean;
      message: string;
    }) => void;

    mockedSubmit.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSubmission = resolve;
        }),
    );

    renderAbout();
    fillValidContactForm();

    const submitButton = screen.getByRole("button", { name: "Send Message" });
    fireEvent.click(submitButton);
    // Repeated click while request is in flight must not trigger a second API call
    fireEvent.click(submitButton);

    expect(mockedSubmit).toHaveBeenCalledTimes(1);
    expect(mockedSubmit).toHaveBeenCalledWith({
      name: "Tariro Moyo",
      email: "tariro@example.com",
      subject: "Wholesale vegetable enquiry",
      message: "Hello FarmConnect, I would like information on bulk produce orders.",
    });

    const loadingButton = screen.getByRole("button", { name: "Sending Message..." });
    expect(loadingButton).toBeDisabled();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    resolveSubmission({
      id: 42,
      status: "new",
      created_at: "2026-12-14T13:15:00Z",
      acknowledgement_email_sent: true,
      message:
        "Thank you for contacting FarmConnect. Your enquiry has been received, and a confirmation email has been sent to your email address.",
    });

    await waitFor(() => {
      const statusBanner = screen.getByRole("status");
      expect(statusBanner).toHaveTextContent(
        "Thank you for contacting FarmConnect! Your enquiry has been received successfully. A confirmation email has been sent to your email inbox. Please check your inbox.",
      );
      expect(statusBanner).not.toHaveTextContent(/Enquiry Reference/i);
      expect(statusBanner).not.toHaveTextContent("#42");
      expect(statusBanner).not.toHaveTextContent("42");
      expect(statusBanner).toHaveAttribute("data-feedback-variant", "success");
      expect(statusBanner).toHaveClass("contact-feedback--success");
    });

    expect(screen.getByLabelText("Name")).toHaveValue("");
    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.getByLabelText("Subject")).toHaveValue("");
    expect(screen.getByLabelText("Message")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Send Message" })).toBeEnabled();
  });

  it("displays a distinct warning banner confirming receipt without claiming email delivery or leaking SMTP details when acknowledgement fails", async () => {
    mockedSubmit.mockResolvedValueOnce({
      id: 43,
      status: "new",
      created_at: "2026-12-14T13:20:00Z",
      acknowledgement_email_sent: false,
      message:
        "Thank you for contacting FarmConnect. Your enquiry has been received and saved, though we could not send a confirmation email right now.",
    });

    renderAbout();
    fillValidContactForm();

    fireEvent.click(screen.getByRole("button", { name: "Send Message" }));

    await waitFor(() => {
      const statusBanner = screen.getByRole("status");
      expect(statusBanner).toHaveAttribute("data-feedback-variant", "warning");
      expect(statusBanner).toHaveClass("contact-feedback--warning");
      expect(statusBanner).not.toHaveClass("contact-feedback--success");
      expect(statusBanner).toHaveTextContent(
        "Thank you for contacting FarmConnect! Your enquiry has been received, though we could not send a confirmation email right now.",
      );
      expect(statusBanner).not.toHaveTextContent("confirmation email has been sent");
      expect(statusBanner).not.toHaveTextContent("Please check your inbox");
      expect(statusBanner).not.toHaveTextContent(/Enquiry Reference/i);
      expect(statusBanner).not.toHaveTextContent("#43");
      expect(statusBanner).not.toHaveTextContent(/smtp/i);
    });

    // Enquiry was saved in PostgreSQL, so form inputs clear
    expect(screen.getByLabelText("Name")).toHaveValue("");
    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.getByLabelText("Subject")).toHaveValue("");
    expect(screen.getByLabelText("Message")).toHaveValue("");
  });

  it("displays an error and preserves entered values when the API request fails", async () => {
    const serverError = new AxiosError(
      "Server Error",
      "ERR_BAD_RESPONSE",
      undefined,
      undefined,
      {
        status: 500,
        statusText: "Internal Server Error",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { status: "error", message: "Internal Server Error" },
      },
    );
    mockedSubmit.mockRejectedValueOnce(serverError);

    renderAbout();
    fillValidContactForm();

    fireEvent.click(screen.getByRole("button", { name: "Send Message" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "We could not submit your enquiry right now. Please try again later.",
      );
    });

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveValue("Tariro Moyo");
    expect(screen.getByLabelText("Email")).toHaveValue("tariro@example.com");
    expect(screen.getByLabelText("Subject")).toHaveValue("Wholesale vegetable enquiry");
    expect(screen.getByLabelText("Message")).toHaveValue(
      "Hello FarmConnect, I would like information on bulk produce orders.",
    );
  });

  it("surfaces backend field validation errors and rate-limit errors while preserving inputs", async () => {
    const validationError = new AxiosError(
      "Bad Request",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 400,
        statusText: "Bad Request",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          subject: ["Subject contains invalid line-break or control characters."],
        },
      },
    );
    mockedSubmit.mockRejectedValueOnce(validationError);

    renderAbout();
    fillValidContactForm();
    fireEvent.click(screen.getByRole("button", { name: "Send Message" }));

    await waitFor(() => {
      expect(
        screen.getByText("Subject contains invalid line-break or control characters."),
      ).toBeInTheDocument();
    });
    expect(screen.getByLabelText("Subject")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Subject")).toHaveValue("Wholesale vegetable enquiry");

    const throttleError = new AxiosError(
      "Too Many Requests",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 429,
        statusText: "Too Many Requests",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { status: "error", message: "Request was throttled." },
      },
    );
    mockedSubmit.mockRejectedValueOnce(throttleError);
    fireEvent.click(screen.getByRole("button", { name: "Send Message" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Too many enquiries submitted recently. Please wait before trying again.",
      );
    });
  });

  it("includes readable light and dark theme styling rules for the Contact Us section and form", () => {
    const { container } = renderAbout();
    const styleText = container.querySelector("main style")?.textContent || "";

    // Light-mode defaults
    expect(styleText).toContain(".contact { background: var(--gray-100); }");
    expect(styleText).toContain(".contact-form-wrap { background: var(--white);");
    expect(styleText).toContain(".contact-submit-btn { width: 100%; background: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground));");

    // Dark-mode semantic overrides for readable surfaces, labels, inputs, and feedback banners
    expect(styleText).toContain("html.dark .contact { background: hsl(var(--background)); color: hsl(var(--foreground)); }");
    expect(styleText).toContain("html.dark .contact-form-wrap { background: hsl(var(--card)); border-color: hsl(var(--border));");
    expect(styleText).toContain("html.dark .form-group label { color: hsl(var(--foreground)); }");
    expect(styleText).toContain("html.dark .form-group input, html.dark .form-group textarea { background: hsl(var(--background)); border-color: hsl(var(--input)); color: hsl(var(--foreground)); }");
    expect(styleText).toContain("html.dark .contact-feedback--success");
    expect(styleText).toContain("html.dark .contact-feedback--warning");
    expect(styleText).toContain("html.dark .contact-feedback--error");
    expect(styleText).toContain(".contact-feedback--warning");
  });
});
