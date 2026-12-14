import { Leaf } from "lucide-react";
import { Link } from "react-router-dom";

const footerLinkClass =
  "w-fit rounded-sm text-sm text-footer-muted transition-colors hover:text-footer-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-footer";

export default function Footer() {
  return (
    <footer className="border-t border-footer-border bg-footer text-footer-foreground">
      <div className="container py-12 md:py-14">
        <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-3">
            <Link
              to="/"
              className="inline-flex items-center gap-2 rounded-sm font-display text-xl text-footer-foreground transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-footer"
            >
              <Leaf className="h-5 w-5 text-footer-foreground" aria-hidden="true" />
              <span>Farm Connect</span>
            </Link>
            <p className="max-w-xs text-sm leading-relaxed text-footer-muted">
              A marketplace where customers discover produce and connect with the farmers who grow it.
            </p>
          </div>

          <div>
            <h4 className="mb-4 font-sans text-xs font-semibold uppercase tracking-wider text-footer-foreground">
              Quick Links
            </h4>
            <nav aria-label="Quick Links" className="flex flex-col gap-2.5">
              <Link to="/" className={footerLinkClass}>Home</Link>
              <Link to="/marketplace" className={footerLinkClass}>Marketplace</Link>
              <Link to="/cart" className={footerLinkClass}>Cart</Link>
              <Link to="/about" className={footerLinkClass}>About Us</Link>
            </nav>
          </div>

          <div>
            <h4 className="mb-4 font-sans text-xs font-semibold uppercase tracking-wider text-footer-foreground">
              For Farmers
            </h4>
            <nav aria-label="For Farmers" className="flex flex-col gap-2.5">
              <Link to="/register" className={footerLinkClass}>Register as Farmer</Link>
              <Link to="/login" className={footerLinkClass}>Farmer Login</Link>
            </nav>
          </div>

          <div>
            <h4 className="mb-4 font-sans text-xs font-semibold uppercase tracking-wider text-footer-foreground">
              Contact
            </h4>
            <div className="flex flex-col gap-2.5 text-sm text-footer-muted">
              <span>info@farmconnect.co.zw</span>
              <span>+263 77 123 4567</span>
              <span>Harare, Zimbabwe</span>
            </div>
          </div>
        </div>

        <div className="mt-10 border-t border-footer-border pt-6 text-center text-xs text-footer-muted">
          © 2026 Farm Connect. All rights reserved.
        </div>
      </div>
    </footer>
  );
}
