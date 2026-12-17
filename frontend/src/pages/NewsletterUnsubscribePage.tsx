import { useEffect, useRef, useState } from "react";
import { isAxiosError } from "axios";
import { Link, useSearchParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Loader2, MailMinus } from "lucide-react";
import { toast } from "sonner";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import { Button } from "@/components/ui/button";
import { communicationsService } from "@/lib/services/communications-service";

type UnsubscribePageState =
  | "missing"
  | "prompt"
  | "submitting"
  | "unsubscribed"
  | "invalid";

const DEFAULT_UNSUBSCRIBED_MESSAGE =
  "You have been unsubscribed from FarmConnect newsletter updates.";
const DEFAULT_INVALID_MESSAGE = "This unsubscribe link is invalid.";

function extractApiMessage(data: unknown): string | undefined {
  if (!data || typeof data !== "object") {
    return undefined;
  }
  const record = data as Record<string, unknown>;
  return typeof record.message === "string" && record.message.trim()
    ? record.message.trim()
    : undefined;
}

export default function NewsletterUnsubscribePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [token, setToken] = useState<string>(() => (searchParams.get("token") ?? "").trim());
  const [pageState, setPageState] = useState<UnsubscribePageState>(() =>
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

  const handleUnsubscribe = async () => {
    const activeToken = token;
    if (!activeToken || isSubmittingRef.current) {
      return;
    }

    isSubmittingRef.current = true;
    setPageState("submitting");
    setRetryableError("");

    try {
      const response = await communicationsService.unsubscribeNewsletter({ token: activeToken });
      if (capturedTokenRef.current !== activeToken) {
        return;
      }
      const message = response.message?.trim() || DEFAULT_UNSUBSCRIBED_MESSAGE;
      setResultMessage(message);
      setPageState("unsubscribed");
      toast.success("You have been unsubscribed from FarmConnect updates.");
    } catch (error) {
      if (capturedTokenRef.current !== activeToken) {
        return;
      }
      if (isAxiosError(error)) {
        const statusCode = error.response?.status;
        if (statusCode === 400) {
          setResultMessage(extractApiMessage(error.response?.data) || DEFAULT_INVALID_MESSAGE);
          setPageState("invalid");
        } else if (statusCode === 429) {
          setRetryableError("Too many requests recently. Please wait before trying again.");
          setPageState("prompt");
        } else {
          setRetryableError("We could not complete your unsubscribe request right now. Please try again.");
          setPageState("prompt");
        }
      } else {
        setRetryableError("We could not complete your unsubscribe request right now. Please try again.");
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
          aria-labelledby="newsletter-unsubscribe-heading"
          className="w-full max-w-md rounded-xl border border-border bg-card p-8 shadow-[var(--card-shadow)]"
        >
          {pageState === "missing" && (
            <div className="space-y-5 text-center" role="alert" aria-live="polite">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
                <AlertCircle className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-unsubscribe-heading" className="font-display text-2xl text-foreground">
                  Unsubscribe Link Incomplete
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  This unsubscribe link is missing a valid token. Please use the full unsubscribe link from your FarmConnect email or contact our team for assistance.
                </p>
              </div>
              <div className="flex flex-col gap-3 pt-1">
                <Button asChild className="w-full">
                  <Link to="/about#contact">Contact FarmConnect</Link>
                </Button>
                <Button asChild variant="outline" className="w-full">
                  <Link to="/">Return to Home</Link>
                </Button>
              </div>
            </div>
          )}

          {(pageState === "prompt" || pageState === "submitting") && (
            <div className="space-y-5 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-green/10 text-brand-green dark:bg-brand-green dark:text-brand-green-foreground">
                <MailMinus className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-unsubscribe-heading" className="font-display text-2xl text-foreground">
                  Unsubscribe from Newsletter Updates
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  You are about to unsubscribe from FarmConnect newsletter updates. Click the button below to confirm your request.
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
                onClick={handleUnsubscribe}
                disabled={pageState === "submitting"}
                aria-busy={pageState === "submitting"}
              >
                {pageState === "submitting" && (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                )}
                {pageState === "submitting" ? "Unsubscribing..." : "Confirm Unsubscribe"}
              </Button>
            </div>
          )}

          {pageState === "unsubscribed" && (
            <div className="space-y-5 text-center" role="status" aria-live="polite">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-green text-brand-green-foreground">
                <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-unsubscribe-heading" className="font-display text-2xl text-foreground">
                  You Are Unsubscribed
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">{resultMessage}</p>
                <p className="text-xs leading-relaxed text-muted-foreground">
                  If you change your mind later, you can sign up again on the{" "}
                  <Link to="/about#newsletter" className="font-medium text-primary underline underline-offset-4">
                    About page
                  </Link>{" "}
                  and complete a fresh email confirmation.
                </p>
              </div>
              <Button asChild variant="outline" className="w-full">
                <Link to="/">Return to Home</Link>
              </Button>
            </div>
          )}

          {pageState === "invalid" && (
            <div className="space-y-5 text-center" role="alert" aria-live="polite">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
                <AlertCircle className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-2">
                <h1 id="newsletter-unsubscribe-heading" className="font-display text-2xl text-foreground">
                  Invalid Unsubscribe Link
                </h1>
                <p className="text-sm leading-relaxed text-muted-foreground">{resultMessage}</p>
              </div>
              <div className="flex flex-col gap-3 pt-1">
                <Button asChild className="w-full">
                  <Link to="/about#contact">Contact FarmConnect</Link>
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
