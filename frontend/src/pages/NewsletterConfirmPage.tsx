import { useEffect, useRef, useState } from "react";
import { isAxiosError } from "axios";
import { Link, useSearchParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Clock, Loader2, MailCheck } from "lucide-react";
import { toast } from "sonner";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import { Button } from "@/components/ui/button";
import { communicationsService } from "@/lib/services/communications-service";

type ConfirmPageState =
  | "missing"
  | "prompt"
  | "submitting"
  | "confirmed"
  | "expired"
  | "invalid";

interface ApiErrorShape {
  code?: string;
  message?: string;
}

const DEFAULT_CONFIRMED_MESSAGE =
  "Your FarmConnect newsletter subscription is now confirmed. Thank you for subscribing!";
const DEFAULT_EXPIRED_MESSAGE =
  "This confirmation link has expired. Confirmation links are valid for 24 hours. Please enter your email address again to request a new confirmation link.";
const DEFAULT_INVALID_MESSAGE =
  "This confirmation link is invalid or has already been used.";

function extractApiError(data: unknown): ApiErrorShape {
  if (!data || typeof data !== "object") {
    return {};
  }
  const record = data as Record<string, unknown>;
  return {
    code: typeof record.code === "string" ? record.code : undefined,
    message: typeof record.message === "string" ? record.message : undefined,
  };
}

export default function NewsletterConfirmPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [token, setToken] = useState<string>(() => (searchParams.get("token") ?? "").trim());
  const [pageState, setPageState] = useState<ConfirmPageState>(() =>
    (searchParams.get("token") ?? "").trim() ? "prompt" : "missing",
  );
  const [resultMessage, setResultMessage] = useState<string>("");
  const [retryableError, setRetryableError] = useState<string>("");
  const isSubmittingRef = useRef(false);
  const capturedTokenRef = useRef<string>(token);

  // Capture token once and strip it from the visible browser URL without adding history entries.
  // If client-side navigation delivers a different non-empty token while mounted, reset cleanly
  // to the initial prompt without triggering any automatic POST request.
  useEffect(() => {
    const queryToken = searchParams.get("token");
    if (queryToken !== null) {
      const trimmed = queryToken.trim();
      if (trimmed && trimmed !== capturedTokenRef.current) {
        capturedTokenRef.current = trimmed;
        isSubmittingRef.current = false;
        setToken(trimmed);
        setPageState("prompt");
        setResultMessage("");
        setRetryableError("");
      }
      const nextParams = new URLSearchParams(searchParams);
      nextParams.delete("token");
      setSearchParams(nextParams, { replace: true });
    }

    if (typeof window !== "undefined") {
      const browserParams = new URLSearchParams(window.location.search);
      if (browserParams.has("token")) {
        browserParams.delete("token");
        const nextSearch = browserParams.toString();
        const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ""}${window.location.hash}`;
        window.history.replaceState(window.history.state, "", nextUrl);
      }
    }
  }, [searchParams, setSearchParams]);

  const handleConfirm = async () => {
    const activeToken = token;
    if (!activeToken || isSubmittingRef.current) {
      return;
    }

    isSubmittingRef.current = true;
    setPageState("submitting");
    setRetryableError("");

    try {
      const response = await communicationsService.confirmNewsletterSubscription({ token: activeToken });
      if (capturedTokenRef.current !== activeToken) {
        return;
      }
      const message = response.message?.trim() || DEFAULT_CONFIRMED_MESSAGE;
      setResultMessage(message);
      setPageState("confirmed");
      toast.success("Newsletter subscription confirmed.");
    } catch (error) {
      if (capturedTokenRef.current !== activeToken) {
        return;
      }
      if (isAxiosError(error)) {
        const statusCode = error.response?.status;
        const apiError = extractApiError(error.response?.data);

        if (statusCode === 400 && apiError.code === "token_expired") {
          setResultMessage(apiError.message?.trim() || DEFAULT_EXPIRED_MESSAGE);
          setPageState("expired");
        } else if (statusCode === 400) {
          setResultMessage(apiError.message?.trim() || DEFAULT_INVALID_MESSAGE);
          setPageState("invalid");
        } else if (statusCode === 429) {
          setRetryableError("Too many requests recently. Please wait before trying again.");
          setPageState("prompt");
        } else {
          setRetryableError("We could not confirm your subscription right now. Please try again.");
          setPageState("prompt");
        }
      } else {
        setRetryableError("We could not confirm your subscription right now. Please try again.");
        setPageState("prompt");
      }
    } finally {
      if (capturedTokenRef.current === activeToken) {
        isSubmittingRef.current = false;
      }
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <Navbar />
      <main className="flex flex-1 items-center justify-center px-4 py-12">
        <section
          aria-labelledby="newsletter-confirm-heading"
          className="w-full max-w-md rounded-xl border border-border bg-card p-8 shadow-[var(--card-shadow)]"
        >
          {pageState === "missing" && (
            <div className="space-y-5 text-center" role="alert" aria-live="polite">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
                <AlertCircle className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-confirm-heading" className="font-display text-2xl text-foreground">
                  Confirmation Link Incomplete
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  This confirmation link is missing a valid confirmation token. Please open the full link from your email or request a new confirmation link.
                </p>
              </div>
              <div className="flex flex-col gap-3 pt-1">
                <Button asChild className="w-full">
                  <Link to="/about#newsletter">Request a Confirmation Link</Link>
                </Button>
                <Button asChild variant="outline" className="w-full">
                  <Link to="/marketplace">Browse Marketplace</Link>
                </Button>
              </div>
            </div>
          )}

          {(pageState === "prompt" || pageState === "submitting") && (
            <div className="space-y-5 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-green/10 text-brand-green dark:bg-brand-green dark:text-brand-green-foreground">
                <MailCheck className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-confirm-heading" className="font-display text-2xl text-foreground">
                  Confirm Your Newsletter Subscription
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  Click the button below to confirm your email address and complete your FarmConnect newsletter subscription. Confirmation requires your direct action so automated link previews do not subscribe you unintentionally.
                </p>
              </div>
              {retryableError && (
                <div
                  role="alert"
                  aria-live="assertive"
                  className="rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-left text-sm text-destructive"
                >
                  {retryableError}
                </div>
              )}
              <Button
                type="button"
                className="w-full"
                onClick={handleConfirm}
                disabled={pageState === "submitting"}
                aria-busy={pageState === "submitting"}
              >
                {pageState === "submitting" && (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                )}
                {pageState === "submitting" ? "Confirming..." : "Confirm Subscription"}
              </Button>
            </div>
          )}

          {pageState === "confirmed" && (
            <div className="space-y-5 text-center" role="status" aria-live="polite">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-green text-brand-green-foreground">
                <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-confirm-heading" className="font-display text-2xl text-foreground">
                  Subscription Confirmed
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">{resultMessage}</p>
              </div>
              <div className="flex flex-col gap-3 pt-1">
                <Button asChild className="w-full">
                  <Link to="/marketplace">Explore Marketplace</Link>
                </Button>
                <Button asChild variant="outline" className="w-full">
                  <Link to="/">Return to Home</Link>
                </Button>
              </div>
            </div>
          )}

          {pageState === "expired" && (
            <div className="space-y-5 text-center" role="alert" aria-live="polite">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                <Clock className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-confirm-heading" className="font-display text-2xl text-foreground">
                  Confirmation Link Expired
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">{resultMessage}</p>
              </div>
              <div className="flex flex-col gap-3 pt-1">
                <Button asChild className="w-full">
                  <Link to="/about#newsletter">Request a New Confirmation Link</Link>
                </Button>
                <Button asChild variant="outline" className="w-full">
                  <Link to="/">Return to Home</Link>
                </Button>
              </div>
            </div>
          )}

          {pageState === "invalid" && (
            <div className="space-y-5 text-center" role="alert" aria-live="polite">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
                <AlertCircle className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-confirm-heading" className="font-display text-2xl text-foreground">
                  Invalid Confirmation Link
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">{resultMessage}</p>
              </div>
              <div className="flex flex-col gap-3 pt-1">
                <Button asChild className="w-full">
                  <Link to="/about#newsletter">Subscribe Again</Link>
                </Button>
                <Button asChild variant="outline" className="w-full">
                  <Link to="/">Return to Home</Link>
                </Button>
              </div>
            </div>
          )}
        </section>
      </main>
      <Footer />
    </div>
  );
}
