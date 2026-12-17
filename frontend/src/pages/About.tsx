// src/pages/About.tsx
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { isAxiosError } from "axios";
import {
  Apple,
  ArrowRight,
  Bean,
  Carrot,
  ClipboardList,
  Clock,
  Egg,
  Flower2,
  Handshake,
  Loader2,
  Mail,
  MapPin,
  Phone,
  Plus,
  Search,
  ShieldCheck,
  ShoppingCart,
  Sprout,
  Store,
  Tag,
  Users,
  Wheat,
  type LucideIcon,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import { communicationsService } from "@/lib/services/communications-service";

interface CategoryHighlight {
  icon: LucideIcon;
  title: string;
  description: string;
}

const MARKETPLACE_CATEGORIES: CategoryHighlight[] = [
  {
    icon: Carrot,
    title: "Vegetables",
    description: "Seasonal leafy greens, tomatoes, onions, and other fresh field vegetables listed by local growers.",
  },
  {
    icon: Apple,
    title: "Fruits",
    description: "Orchard and seasonal fruits listed with clear selling units and available quantities.",
  },
  {
    icon: Wheat,
    title: "Grains and Cereals",
    description: "Staple grains and cereals listed directly by agricultural producers.",
  },
  {
    icon: Bean,
    title: "Legumes and Pulses",
    description: "Beans, peas, and other dried or fresh legumes from local farms.",
  },
  {
    icon: Sprout,
    title: "Root and Tuber Crops",
    description: "Potatoes, sweet potatoes, and other root crops with transparent unit pricing.",
  },
  {
    icon: Flower2,
    title: "Oilseeds",
    description: "Groundnuts, sunflower, and other oilseed crops listed by participating farmers.",
  },
  {
    icon: Egg,
    title: "Livestock and Poultry",
    description: "Poultry, eggs, and livestock products offered by approved farm accounts.",
  },
];

const FAQ_ITEMS = [
  {
    question: "What is FarmConnect?",
    answer:
      "FarmConnect is an online agricultural marketplace that connects local farmers directly with customers. Farmers can publish produce listings with selling units, prices, and available stock, and buyers can browse and place orders online.",
  },
  {
    question: "Who can use the platform?",
    answer:
      "Anyone can browse the Homepage, Marketplace, and product detail pages without signing in. Buyers can register a Customer account to place and view orders, while agricultural producers can register a Farmer account with their farm name and town, city, or district location.",
  },
  {
    question: "How can customers browse agricultural products?",
    answer:
      "You can explore featured items and categories on the Homepage or open the Marketplace to search by keyword, filter across FarmConnect's seven agricultural categories, sort by newest or price, and open any listing to view its unit price, available stock, minimum order quantity, and farmer location.",
  },
  {
    question: "How do farmers list their products?",
    answer:
      "After registering as a Farmer and receiving administrator approval, farmers can open the Farmer Dashboard to add new products with a category, selling unit, package details where applicable, price per unit, available stock, minimum order quantity, description, and product image.",
  },
  {
    question: "How does a customer add products to the cart?",
    answer:
      "From a product card or product details page, choose a valid quantity within the product's minimum order quantity and available stock, then click Add to Cart. Guests can add items to their cart before signing in, and the cart badge in the navigation bar updates automatically.",
  },
  {
    question: "Does a customer need an account to place an order?",
    answer:
      "Yes. You can browse products and build a cart as a guest, but completing checkout requires signing in with a Customer account. If you are not signed in when proceeding to checkout, you are redirected to sign in and your cart items are restored afterward.",
  },
  {
    question: "How can customers view their orders?",
    answer:
      "Signed-in customers can open the Customer Dashboard and My Orders page to review their placed orders, item quantities, prices, and current statuses, and select an individual order to view detailed status updates.",
  },
  {
    question: "How can farmers manage their product listings and orders?",
    answer:
      "From the Farmer Dashboard, farmers can edit product details and stock levels, remove listings, update their farm profile information, and review incoming order items to accept or reject them.",
  },
];

interface ContactFormState {
  name: string;
  email: string;
  subject: string;
  message: string;
}

type ContactFieldName = keyof ContactFormState;
type ContactFieldErrors = Partial<Record<ContactFieldName, string>>;

interface ContactFeedbackState {
  type: "idle" | "success" | "warning" | "error";
  message: string;
}

const CONTACT_SUCCESS_MESSAGE =
  "Thank you for contacting FarmConnect! Your enquiry has been received successfully. A confirmation email has been sent to your email inbox. Please check your inbox.";

const CONTACT_PARTIAL_SUCCESS_MESSAGE =
  "Thank you for contacting FarmConnect! Your enquiry has been received, though we could not send a confirmation email right now.";

const NEWSLETTER_DEFAULT_NEUTRAL_MESSAGE =
  "If this email address is eligible to subscribe, a confirmation link has been sent to your inbox. Please check your email within 24 hours to confirm your subscription.";

const INITIAL_CONTACT_FORM: ContactFormState = {
  name: "",
  email: "",
  subject: "",
  message: "",
};

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const HEADER_INJECTION_PATTERN = /[\r\n\0]/;

interface NewsletterFeedbackState {
  type: "idle" | "success" | "error";
  message: string;
}

function validateNewsletterEmail(rawEmail: string): string | null {
  if (HEADER_INJECTION_PATTERN.test(rawEmail)) {
    return "Please enter a valid email address.";
  }
  const email = rawEmail.trim();
  if (!email) {
    return "Please enter your email address.";
  }
  if (email.length > 254) {
    return "Email address must be 254 characters or fewer.";
  }
  if (!EMAIL_PATTERN.test(email)) {
    return "Please enter a valid email address.";
  }
  return null;
}

function extractNewsletterBackendError(data: unknown): string | null {
  if (!data || typeof data !== "object") {
    return null;
  }
  const source =
    "errors" in data && data.errors && typeof data.errors === "object"
      ? (data.errors as Record<string, unknown>)
      : (data as Record<string, unknown>);

  const emailError = source.email;
  if (Array.isArray(emailError) && typeof emailError[0] === "string" && emailError[0].trim()) {
    return emailError[0].trim();
  }
  if (typeof emailError === "string" && emailError.trim()) {
    return emailError.trim();
  }
  return null;
}

function validateContactForm(values: ContactFormState): ContactFieldErrors {
  const errors: ContactFieldErrors = {};
  const name = values.name.trim();
  const email = values.email.trim();
  const subject = values.subject.trim();
  const message = values.message.trim();

  if (!name) {
    errors.name = "Please enter your name.";
  } else if (name.length < 2) {
    errors.name = "Name must be at least 2 characters long.";
  } else if (name.length > 120) {
    errors.name = "Name must be 120 characters or fewer.";
  }

  if (!email) {
    errors.email = "Please enter your email address.";
  } else if (!EMAIL_PATTERN.test(email)) {
    errors.email = "Please enter a valid email address.";
  } else if (email.length > 254) {
    errors.email = "Email address must be 254 characters or fewer.";
  }

  if (!subject) {
    errors.subject = "Please enter a subject.";
  } else if (subject.length < 3) {
    errors.subject = "Subject must be at least 3 characters long.";
  } else if (subject.length > 160) {
    errors.subject = "Subject must be 160 characters or fewer.";
  }

  if (!message) {
    errors.message = "Please enter your message.";
  } else if (message.length < 10) {
    errors.message = "Message must be at least 10 characters long.";
  } else if (message.length > 4000) {
    errors.message = "Message must be 4000 characters or fewer.";
  }

  return errors;
}

function extractBackendFieldErrors(data: unknown): ContactFieldErrors {
  if (!data || typeof data !== "object") {
    return {};
  }
  const source =
    "errors" in data && data.errors && typeof data.errors === "object"
      ? (data.errors as Record<string, unknown>)
      : (data as Record<string, unknown>);

  const fieldErrors: ContactFieldErrors = {};
  const fields: ContactFieldName[] = ["name", "email", "subject", "message"];
  for (const field of fields) {
    const value = source[field];
    if (Array.isArray(value) && typeof value[0] === "string") {
      fieldErrors[field] = value[0];
    } else if (typeof value === "string") {
      fieldErrors[field] = value;
    }
  }
  return fieldErrors;
}

export default function About() {
  const location = useLocation();
  const [openFaqs, setOpenFaqs] = useState<Record<number, boolean>>({});
  const [contactForm, setContactForm] = useState<ContactFormState>(INITIAL_CONTACT_FORM);
  const [contactErrors, setContactErrors] = useState<ContactFieldErrors>({});
  const [contactFeedback, setContactFeedback] = useState<ContactFeedbackState>({
    type: "idle",
    message: "",
  });
  const [isSubmittingContact, setIsSubmittingContact] = useState(false);
  const isSubmittingContactRef = useRef(false);
  const [newsletterEmail, setNewsletterEmail] = useState("");
  const [newsletterError, setNewsletterError] = useState("");
  const [newsletterFeedback, setNewsletterFeedback] = useState<NewsletterFeedbackState>({
    type: "idle",
    message: "",
  });
  const [isSubmittingNewsletter, setIsSubmittingNewsletter] = useState(false);
  const isSubmittingNewsletterRef = useRef(false);
  const previousHashRef = useRef(location.hash);

  const toggleFaq = (index: number) => {
    setOpenFaqs((current) => ({ ...current, [index]: !current[index] }));
  };

  const handleNewsletterEmailChange = (value: string) => {
    setNewsletterEmail(value);
    if (newsletterError) {
      setNewsletterError("");
    }
    if (newsletterFeedback.type !== "idle") {
      setNewsletterFeedback({ type: "idle", message: "" });
    }
  };

  // Newsletter subscription (FC-032B4)
  const subscribeNewsletter = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (isSubmittingNewsletterRef.current) {
      return;
    }

    const validationError = validateNewsletterEmail(newsletterEmail);
    if (validationError) {
      setNewsletterError(validationError);
      setNewsletterFeedback({ type: "error", message: validationError });
      return;
    }

    isSubmittingNewsletterRef.current = true;
    setIsSubmittingNewsletter(true);
    setNewsletterError("");
    setNewsletterFeedback({ type: "idle", message: "" });

    try {
      const response = await communicationsService.subscribeNewsletter({
        email: newsletterEmail.trim(),
      });
      setNewsletterEmail("");
      setNewsletterError("");
      setNewsletterFeedback({
        type: "success",
        message: response.message?.trim() || NEWSLETTER_DEFAULT_NEUTRAL_MESSAGE,
      });
    } catch (error) {
      if (isAxiosError(error)) {
        const statusCode = error.response?.status;
        if (statusCode === 429) {
          setNewsletterFeedback({
            type: "error",
            message: "Too many subscription requests recently. Please wait before trying again.",
          });
        } else if (statusCode === 400) {
          const backendError =
            extractNewsletterBackendError(error.response?.data) ||
            "Please enter a valid email address.";
          setNewsletterError(backendError);
          setNewsletterFeedback({
            type: "error",
            message: backendError,
          });
        } else {
          setNewsletterFeedback({
            type: "error",
            message: "We could not process your subscription request right now. Please try again later.",
          });
        }
      } else {
        setNewsletterFeedback({
          type: "error",
          message: "We could not process your subscription request right now. Please try again later.",
        });
      }
    } finally {
      isSubmittingNewsletterRef.current = false;
      setIsSubmittingNewsletter(false);
    }
  };

  const handleContactFieldChange = (field: ContactFieldName, value: string) => {
    setContactForm((current) => ({ ...current, [field]: value }));
    if (contactErrors[field]) {
      setContactErrors((current) => {
        const next = { ...current };
        delete next[field];
        return next;
      });
    }
    if (contactFeedback.type !== "idle") {
      setContactFeedback({ type: "idle", message: "" });
    }
  };

  // Contact form
  const submitContact = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (isSubmittingContactRef.current) {
      return;
    }

    const validationErrors = validateContactForm(contactForm);
    if (Object.keys(validationErrors).length > 0) {
      setContactErrors(validationErrors);
      setContactFeedback({
        type: "error",
        message: "Please correct the highlighted fields and try again.",
      });
      return;
    }

    isSubmittingContactRef.current = true;
    setIsSubmittingContact(true);
    setContactErrors({});
    setContactFeedback({ type: "idle", message: "" });

    try {
      const response = await communicationsService.submitContactEnquiry({
        name: contactForm.name.trim(),
        email: contactForm.email.trim(),
        subject: contactForm.subject.trim(),
        message: contactForm.message.trim(),
      });

      const acknowledgementSent = response.acknowledgement_email_sent === true;
      setContactForm(INITIAL_CONTACT_FORM);
      setContactErrors({});
      setContactFeedback({
        type: acknowledgementSent ? "success" : "warning",
        message: acknowledgementSent
          ? CONTACT_SUCCESS_MESSAGE
          : CONTACT_PARTIAL_SUCCESS_MESSAGE,
      });
    } catch (error) {
      if (isAxiosError(error)) {
        const statusCode = error.response?.status;
        if (statusCode === 429) {
          setContactFeedback({
            type: "error",
            message: "Too many enquiries submitted recently. Please wait before trying again.",
          });
        } else if (statusCode === 400) {
          const backendErrors = extractBackendFieldErrors(error.response?.data);
          if (Object.keys(backendErrors).length > 0) {
            setContactErrors(backendErrors);
            setContactFeedback({
              type: "error",
              message: "Please review the highlighted fields and try again.",
            });
          } else {
            setContactFeedback({
              type: "error",
              message: "Please check your enquiry details and try again.",
            });
          }
        } else {
          setContactFeedback({
            type: "error",
            message: "We could not submit your enquiry right now. Please try again later.",
          });
        }
      } else {
        setContactFeedback({
          type: "error",
          message: "We could not submit your enquiry right now. Please try again later.",
        });
      }
    } finally {
      isSubmittingContactRef.current = false;
      setIsSubmittingContact(false);
    }
  };

  // Anchor scrolling for /about#contact (supports cross-page lazy mount, same-page click, direct URL & back/forward)
  useEffect(() => {
    const prevHash = previousHashRef.current;
    previousHashRef.current = location.hash;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const behavior: ScrollBehavior = prefersReducedMotion ? "auto" : "smooth";

    if (location.hash === "#contact" || location.hash === "#newsletter") {
      const targetId = location.hash.slice(1);
      const scrollToTarget = () => {
        const targetSection = document.getElementById(targetId);
        if (targetSection && typeof targetSection.scrollIntoView === "function") {
          targetSection.scrollIntoView({ behavior, block: "start" });
        }
      };

      if (typeof window !== "undefined" && typeof window.requestAnimationFrame === "function") {
        const frameId = window.requestAnimationFrame(scrollToTarget);
        return () => window.cancelAnimationFrame(frameId);
      }
      scrollToTarget();
      return;
    }

    if (
      (prevHash === "#contact" || prevHash === "#newsletter") &&
      location.hash === "" &&
      typeof window !== "undefined" &&
      typeof window.scrollTo === "function"
    ) {
      try {
        window.scrollTo({ top: 0, behavior });
      } catch {
        // Ignore non-browser environments where scrollTo is unimplemented
      }
    }
  }, [location.hash, location.key]);

  // Scroll animations
  useEffect(() => {
    const elements = document.querySelectorAll(".animate");
    if (typeof IntersectionObserver === "undefined") {
      elements.forEach((el) => el.classList.add("visible"));
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 },
    );
    elements.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />

      <main className="flex-1">
        <style>{`
          :root {
            --green-50: #f0faf0;
            --green-100: #d4edda;
            --green-200: #a8d9b3;
            --green-400: #4caf50;
            --green-500: #3d9440;
            --green-600: #2e7a32;
            --green-700: #1e5220;
            --green-800: #133516;
            --amber-400: #f9a825;
            --amber-500: #e65100;
            --gray-50: #fafafa;
            --gray-100: #f5f5f5;
            --gray-200: #eeeeee;
            --gray-400: #9e9e9e;
            --gray-600: #616161;
            --gray-800: #212121;
            --white: #ffffff;
            --shadow-sm: 0 1px 4px rgba(0,0,0,0.08);
            --shadow-md: 0 4px 16px rgba(0,0,0,0.10);
            --shadow-lg: 0 8px 32px rgba(0,0,0,0.12);
            --radius-sm: 6px;
            --radius-md: 10px;
            --radius-lg: 16px;
            --transition: 0.25s ease;
            --font: 'Segoe UI', Arial, Helvetica, sans-serif;
          }
          .container { max-width: 1100px; margin: 0 auto; padding: 0 20px; }
          .section { padding: 72px 0; }
          .section-title { font-size: clamp(1.6rem, 3vw, 2.2rem); font-weight: 700; color: var(--green-700); margin-bottom: 12px; }
          .section-sub { font-size: 1.05rem; color: var(--gray-600); max-width: 620px; margin-bottom: 48px; }
          .badge { display: inline-flex; align-items: center; gap: 7px; background: var(--green-50); color: var(--green-600); font-size: 0.78rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; padding: 5px 14px; border-radius: 99px; border: 1px solid var(--green-200); margin-bottom: 14px; }
          .btn { display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 14px 32px; border-radius: var(--radius-md); font-weight: 600; font-size: 0.95rem; cursor: pointer; transition: all var(--transition); border: 2px solid transparent; text-decoration: none; }
          .btn-primary { background: var(--green-400); color: var(--white); }
          .btn-primary:hover { background: var(--green-600); transform: translateY(-2px); box-shadow: var(--shadow-md); }
          .btn-outline { background: transparent; color: var(--green-400); border-color: var(--green-400); }
          .btn-outline:hover { background: var(--green-400); color: var(--white); transform: translateY(-2px); }
          .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 24px; }
          .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 24px; }
          .card { background: var(--white); border-radius: var(--radius-lg); padding: 28px 24px; box-shadow: var(--shadow-sm); border: 1px solid var(--gray-200); transition: box-shadow var(--transition), transform var(--transition); }
          .card:hover { box-shadow: var(--shadow-md); transform: translateY(-3px); }
          .about-card-icon { width: 48px; height: 48px; border-radius: 12px; background: var(--green-50); border: 1px solid var(--green-100); color: var(--green-600); display: inline-flex; align-items: center; justify-content: center; margin-bottom: 16px; transition: background var(--transition), color var(--transition), transform var(--transition); }
          .card:hover .about-card-icon { background: var(--green-600); color: var(--white); transform: scale(1.04); }
          .hero { background: linear-gradient(135deg, rgba(30,82,32,0.88) 0%, rgba(19,53,22,0.82) 100%), url('https://images.unsplash.com/photo-1500937386664-56d1dfef3854?w=1400&q=80') center/cover no-repeat; color: var(--white); padding: 112px 20px; text-align: center; }
          .hero-badge { background: rgba(255,255,255,0.18); color: var(--white); border-color: rgba(255,255,255,0.35); }
          .hero h1 { font-size: clamp(2.2rem, 5vw, 3.6rem); font-weight: 800; line-height: 1.18; margin-bottom: 20px; text-shadow: 0 2px 8px rgba(0,0,0,0.2); }
          .hero p { font-size: clamp(1rem, 2vw, 1.22rem); max-width: 600px; margin: 0 auto 36px; opacity: 0.92; }
          .hero-actions { display: flex; gap: 14px; justify-content: center; flex-wrap: wrap; }
          .mission { background: var(--white); }
          .mission-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 28px; }
          .mission-card { text-align: center; padding: 32px 20px; border-radius: var(--radius-lg); background: var(--green-50); border: 1px solid var(--green-100); transition: all var(--transition); }
          .mission-card:hover { background: var(--green-400); color: var(--white); transform: translateY(-4px); }
          .mission-card:hover .mission-icon { background: rgba(255,255,255,0.2); color: var(--white); transform: scale(1.05); }
          .mission-card:hover .mission-title { color: var(--white); }
          .mission-card:hover .mission-text { color: rgba(255,255,255,0.85); }
          .mission-icon { width: 58px; height: 58px; background: var(--green-100); color: var(--green-700); border-radius: 50%; display: flex; align-items: center; justify-content: center; margin: 0 auto 16px; transition: background var(--transition), color var(--transition), transform var(--transition); }
          .mission-title { font-size: 1rem; font-weight: 700; color: var(--green-700); margin-bottom: 8px; transition: color var(--transition); }
          .mission-text { font-size: 0.88rem; color: var(--gray-600); line-height: 1.6; transition: color var(--transition); }
          .gallery { background: var(--gray-100); }
          .gallery-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; }
          .gallery-item { border-radius: var(--radius-md); overflow: hidden; aspect-ratio: 4/3; position: relative; cursor: pointer; }
          .gallery-item img { width: 100%; height: 100%; object-fit: cover; transition: transform 0.4s ease; }
          .gallery-item:hover img { transform: scale(1.07); }
          .gallery-caption { position: absolute; bottom: 0; left: 0; right: 0; background: linear-gradient(transparent, rgba(0,0,0,0.6)); color: var(--white); padding: 24px 14px 12px; font-size: 0.85rem; font-weight: 600; transform: translateY(100%); transition: transform var(--transition); }
          .gallery-item:hover .gallery-caption { transform: translateY(0); }
          .offer { background: var(--white); }
          .offer-card { text-align: center; }
          .offer-card:focus-within { outline: 2px solid hsl(var(--ring)); outline-offset: 2px; }
          .offer-card-title { font-size: 1.05rem; font-weight: 700; color: var(--gray-800); margin-bottom: 8px; }
          .offer-card-desc { font-size: 0.9rem; color: var(--gray-600); line-height: 1.6; }
          .offer-icon { width: 52px; height: 52px; border-radius: 50%; background: var(--green-50); border: 1px solid var(--green-100); color: hsl(var(--brand-green)); display: inline-flex; align-items: center; justify-content: center; margin: 0 auto 16px; transition: background var(--transition), border-color var(--transition), color var(--transition), transform var(--transition); }
          .offer-card:hover .offer-icon { background: hsl(var(--brand-green)); border-color: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground)); transform: scale(1.05); }
          html.dark .offer { background: hsl(var(--background)); }
          html.dark .offer .badge { background: hsl(var(--secondary)); color: hsl(var(--secondary-foreground)); border-color: hsl(var(--border)); }
          html.dark .offer .section-title { color: hsl(var(--foreground)); }
          html.dark .offer .section-sub { color: hsl(var(--muted-foreground)); }
          html.dark .offer-card { background: hsl(var(--card)); border-color: hsl(var(--border)); box-shadow: var(--card-shadow); }
          html.dark .offer-card:hover { border-color: hsl(var(--ring)); box-shadow: var(--card-shadow-hover); }
          html.dark .offer-card-title { color: hsl(var(--foreground)); }
          html.dark .offer-card-desc { color: hsl(var(--muted-foreground)); }
          html.dark .offer-icon { background: hsl(var(--brand-green)); border-color: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground)); }
          html.dark .offer-card:hover .offer-icon { background: hsl(var(--brand-green)); border-color: hsl(var(--ring)); color: hsl(var(--brand-green-foreground)); }
          .why { background: var(--green-700); color: var(--white); }
          .why .section-title { color: var(--white); }
          .why .section-sub { color: rgba(255,255,255,0.8); }
          .why-card { background: rgba(255,255,255,0.1); border: 1px solid rgba(255,255,255,0.15); border-radius: var(--radius-lg); padding: 24px 20px; transition: all var(--transition); }
          .why-card:hover { background: rgba(255,255,255,0.18); transform: translateY(-3px); }
          .why-icon { width: 48px; height: 48px; background: rgba(255,255,255,0.15); color: var(--white); border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; margin-bottom: 14px; transition: background var(--transition), transform var(--transition); }
          .why-card:hover .why-icon { background: rgba(255,255,255,0.24); transform: scale(1.05); }
          .why-card h3 { font-size: 0.95rem; font-weight: 700; margin-bottom: 6px; }
          .why-card p { font-size: 0.85rem; opacity: 0.85; line-height: 1.55; }
          .faq { background: var(--white); }
          .faq-list { max-width: 720px; margin: 0 auto; }
          .faq-item { border-bottom: 1px solid var(--gray-200); }
          .faq-question { width: 100%; text-align: left; background: none; border: none; padding: 20px 0; font-size: 0.97rem; font-weight: 600; color: var(--gray-800); cursor: pointer; display: flex; justify-content: space-between; align-items: center; gap: 12px; transition: color var(--transition); font-family: var(--font); }
          .faq-question:hover { color: var(--green-600); }
          .faq-icon { flex-shrink: 0; width: 28px; height: 28px; border-radius: 50%; background: var(--green-50); color: var(--green-600); display: inline-flex; align-items: center; justify-content: center; transition: transform var(--transition), background var(--transition), color var(--transition); }
          .faq-question:hover .faq-icon { background: var(--green-100); }
          .faq-answer { max-height: 0; overflow: hidden; transition: max-height 0.35s ease, padding 0.25s ease; }
          .faq-answer p { padding-bottom: 18px; font-size: 0.92rem; color: var(--gray-600); line-height: 1.7; }
          .faq-item.open .faq-answer { max-height: 360px; }
          .faq-item.open .faq-icon { transform: rotate(45deg); background: var(--green-600); color: var(--white); }
          .newsletter { background: linear-gradient(135deg, hsl(var(--brand-green)) 0%, #193b28 100%); color: hsl(var(--brand-green-foreground)); padding: 72px 20px; text-align: center; }
          #newsletter { scroll-margin-top: 80px; }
          .newsletter h2 { font-size: clamp(1.5rem, 3vw, 2rem); font-weight: 800; margin-bottom: 10px; color: hsl(var(--brand-green-foreground)); }
          .newsletter-lead { font-size: 1rem; opacity: 0.94; margin: 0 auto 24px; max-width: 560px; }
          .newsletter-form { display: flex; gap: 12px; max-width: 500px; margin: 0 auto; flex-wrap: wrap; justify-content: center; }
          .newsletter-form input { flex: 1; min-width: 220px; padding: 13px 18px; border-radius: var(--radius-md); border: 2px solid transparent; font-size: 0.95rem; outline: none; font-family: var(--font); transition: border-color var(--transition), box-shadow var(--transition); background: var(--white); color: var(--gray-800); }
          .newsletter-form input::placeholder { color: var(--gray-600); }
          .newsletter-form input:focus-visible { border-color: #f9a825; box-shadow: 0 0 0 3px rgba(249, 168, 37, 0.32); }
          .newsletter-form input[aria-invalid="true"] { border-color: #fca5a5; }
          .newsletter-form input:disabled { opacity: 0.78; cursor: not-allowed; }
          .newsletter-form .newsletter-submit-btn { flex-shrink: 0; background: var(--white); color: hsl(var(--brand-green)); font-weight: 700; border-color: var(--white); }
          .newsletter-form .newsletter-submit-btn:hover:not(:disabled) { background: var(--green-50); transform: translateY(-1px); }
          .newsletter-form .newsletter-submit-btn:focus-visible { outline: 2px solid #f9a825; outline-offset: 2px; }
          .newsletter-form .newsletter-submit-btn:disabled { opacity: 0.78; cursor: not-allowed; transform: none; }
          .newsletter-helper { margin: 14px auto 0; max-width: 500px; font-size: 0.85rem; line-height: 1.5; color: rgba(251, 249, 245, 0.88); }
          .newsletter-feedback { margin: 16px auto 0; max-width: 520px; padding: 12px 16px; border-radius: var(--radius-sm); font-size: 0.9rem; line-height: 1.5; text-align: left; }
          .newsletter-feedback--success { background: #fbf9f5; border: 1px solid #b7dfb9; color: #163b26; }
          .newsletter-feedback--error { background: #fdecea; border: 1px solid #f5c2c7; color: #7f1d1d; }
          html.dark .newsletter { background: linear-gradient(135deg, hsl(146 34% 20%) 0%, hsl(150 28% 12%) 100%); border-top: 1px solid hsl(var(--border)); border-bottom: 1px solid hsl(var(--border)); }
          html.dark .newsletter-form input { background: hsl(var(--background)); border-color: hsl(var(--border)); color: hsl(var(--foreground)); }
          html.dark .newsletter-form input::placeholder { color: hsl(var(--muted-foreground)); }
          html.dark .newsletter-form input:focus-visible { border-color: hsl(var(--ring)); box-shadow: 0 0 0 3px hsl(var(--ring) / 0.3); }
          html.dark .newsletter-form .newsletter-submit-btn { background: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground)); border-color: hsl(var(--ring)); }
          html.dark .newsletter-form .newsletter-submit-btn:hover:not(:disabled) { opacity: 0.92; background: hsl(var(--brand-green)); }
          html.dark .newsletter-feedback--success { background: hsl(var(--card)); border-color: hsl(146 32% 32%); color: hsl(var(--foreground)); }
          html.dark .newsletter-feedback--error { background: hsl(0 45% 18%); border-color: hsl(0 50% 34%); color: #fecaca; }
          .contact { background: var(--gray-100); }
          #contact { scroll-margin-top: 80px; }
          .contact-inner { display: grid; grid-template-columns: 1fr 1fr; gap: 40px; }
          @media (max-width: 680px) { .contact-inner { grid-template-columns: 1fr; } }
          .contact-info h3 { font-size: 1.1rem; font-weight: 700; color: var(--green-700); margin-bottom: 20px; }
          .contact-item { display: flex; align-items: flex-start; gap: 14px; margin-bottom: 18px; }
          .contact-item-icon { width: 40px; height: 40px; background: var(--green-50); color: var(--green-600); border-radius: var(--radius-sm); display: flex; align-items: center; justify-content: center; flex-shrink: 0; border: 1px solid var(--green-100); }
          .contact-item-text a { color: var(--green-600); transition: color var(--transition); }
          .contact-item-text a:hover { color: var(--green-800); text-decoration: underline; }
          .contact-item-text strong { display: block; font-size: 0.82rem; color: var(--gray-400); text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 2px; }
          .social-links { display: flex; gap: 10px; margin-top: 24px; }
          .social-btn { width: 42px; height: 42px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 1rem; transition: all var(--transition); border: 1px solid var(--gray-200); background: var(--white); text-decoration: none; color: var(--gray-600); }
          .social-btn:hover { background: var(--green-400); color: var(--white); border-color: var(--green-400); transform: translateY(-2px); }
          .contact-form-wrap { background: var(--white); border-radius: var(--radius-lg); padding: 28px; box-shadow: var(--shadow-sm); border: 1px solid var(--gray-200); }
          .contact-form-title { font-size: 1rem; font-weight: 700; color: var(--green-700); margin-bottom: 20px; }
          .form-group { margin-bottom: 16px; }
          .form-group label { display: block; font-size: 0.82rem; font-weight: 600; color: var(--gray-600); margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.05em; }
          .form-group input, .form-group textarea { width: 100%; padding: 11px 14px; border: 1.5px solid var(--gray-200); border-radius: var(--radius-sm); font-size: 0.92rem; font-family: var(--font); outline: none; transition: border-color var(--transition), box-shadow var(--transition); background: var(--white); color: var(--gray-800); }
          .form-group input::placeholder, .form-group textarea::placeholder { color: var(--gray-400); }
          .form-group input:focus, .form-group textarea:focus { border-color: var(--green-400); box-shadow: 0 0 0 2px rgba(76, 175, 80, 0.2); }
          .form-group input[aria-invalid="true"], .form-group textarea[aria-invalid="true"] { border-color: #c62828; }
          .form-group textarea { resize: vertical; min-height: 110px; }
          .contact-field-error { margin-top: 5px; font-size: 0.8rem; color: #b71c1c; }
          .contact-submit-btn { width: 100%; background: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground)); border-color: hsl(var(--brand-green)); }
          .contact-submit-btn:hover:not(:disabled) { opacity: 0.92; background: hsl(var(--brand-green)); transform: translateY(-1px); box-shadow: var(--shadow-md); }
          .contact-submit-btn:disabled { opacity: 0.7; cursor: not-allowed; transform: none; box-shadow: none; }
          .contact-feedback { margin-top: 14px; padding: 12px 14px; border-radius: var(--radius-sm); font-size: 0.88rem; line-height: 1.5; }
          .contact-feedback--success { background: #edf7ed; border: 1px solid #b7dfb9; color: #1b5e20; }
          .contact-feedback--warning { background: #fff8e1; border: 1px solid #ffe082; color: #7a4f01; }
          .contact-feedback--error { background: #fdecea; border: 1px solid #f5c2c7; color: #842029; }
          html.dark .contact { background: hsl(var(--background)); color: hsl(var(--foreground)); }
          html.dark .contact .badge { background: hsl(var(--secondary)); color: hsl(var(--secondary-foreground)); border-color: hsl(var(--border)); }
          html.dark .contact .section-title { color: hsl(var(--foreground)); }
          html.dark .contact .section-sub { color: hsl(var(--muted-foreground)); }
          html.dark .contact-info h3 { color: hsl(var(--foreground)); }
          html.dark .contact-item-icon { background: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground)); border-color: hsl(var(--brand-green)); }
          html.dark .contact-item-text strong { color: hsl(var(--muted-foreground)); }
          html.dark .contact-item-text span { color: hsl(var(--foreground)); }
          html.dark .contact-item-text a { color: hsl(var(--primary)); }
          html.dark .contact-item-text a:hover { color: hsl(var(--foreground)); }
          html.dark .social-btn { background: hsl(var(--card)); border-color: hsl(var(--border)); color: hsl(var(--foreground)); }
          html.dark .social-btn:hover { background: hsl(var(--brand-green)); border-color: hsl(var(--brand-green)); color: hsl(var(--brand-green-foreground)); }
          html.dark .contact-form-wrap { background: hsl(var(--card)); border-color: hsl(var(--border)); box-shadow: var(--card-shadow); }
          html.dark .contact-form-title { color: hsl(var(--foreground)); }
          html.dark .form-group label { color: hsl(var(--foreground)); }
          html.dark .form-group input, html.dark .form-group textarea { background: hsl(var(--background)); border-color: hsl(var(--input)); color: hsl(var(--foreground)); }
          html.dark .form-group input::placeholder, html.dark .form-group textarea::placeholder { color: hsl(var(--muted-foreground)); }
          html.dark .form-group input:focus, html.dark .form-group textarea:focus { border-color: hsl(var(--ring)); box-shadow: 0 0 0 2px hsl(var(--ring) / 0.25); }
          html.dark .form-group input[aria-invalid="true"], html.dark .form-group textarea[aria-invalid="true"] { border-color: hsl(var(--destructive)); }
          html.dark .contact-field-error { color: #fca5a5; }
          html.dark .contact-feedback--success { background: hsl(146 32% 16%); border-color: hsl(146 32% 28%); color: hsl(140 35% 88%); }
          html.dark .contact-feedback--warning { background: hsl(38 45% 16%); border-color: hsl(38 55% 32%); color: #fde68a; }
          html.dark .contact-feedback--error { background: hsl(0 45% 18%); border-color: hsl(0 50% 34%); color: #fecaca; }
          .map-section iframe { display: block; width: 100%; height: 360px; border: none; }
          .cta-section { background: linear-gradient(135deg, var(--green-50) 0%, var(--green-100) 100%); padding: 88px 20px; text-align: center; }
          .cta-section h2 { font-size: clamp(1.8rem, 4vw, 2.6rem); font-weight: 800; color: var(--green-700); margin-bottom: 16px; }
          .cta-section p { font-size: 1.05rem; color: var(--gray-600); max-width: 520px; margin: 0 auto 36px; }
          .cta-icon-wrap { width: 64px; height: 64px; border-radius: 50%; background: var(--white); border: 1px solid var(--green-200); color: var(--green-600); box-shadow: var(--shadow-sm); display: inline-flex; align-items: center; justify-content: center; margin: 0 auto 20px; }
          @keyframes fadeUp { from { opacity: 0; transform: translateY(24px); } to { opacity: 1; transform: translateY(0); } }
          .animate { opacity: 0; }
          .animate.visible { animation: fadeUp 0.6s ease forwards; }
        `}</style>

        {/* Hero */}
        <header className="hero" id="hero">
          <div className="badge hero-badge">
            <Sprout size={15} strokeWidth={2} aria-hidden="true" />
            <span>Local Agricultural Marketplace</span>
          </div>
          <h1>FarmConnect</h1>
          <p>Connecting local farmers directly with customers through a transparent online produce marketplace.</p>
          <div className="hero-actions">
            <Link to="/marketplace" className="btn btn-primary">
              <span>Browse Marketplace</span>
              <ArrowRight size={16} strokeWidth={2} aria-hidden="true" />
            </Link>
            <a href="#about" className="btn btn-outline" style={{ color: "white", borderColor: "rgba(255,255,255,0.6)" }}>Learn More</a>
          </div>
        </header>

        {/* About */}
        <section className="section" id="about" style={{ background: "var(--white)" }}>
          <div className="container">
            <div className="badge">About Us</div>
            <h2 className="section-title">Who We Are</h2>
            <p className="section-sub">
              FarmConnect is an online agricultural marketplace built to connect local farmers directly with customers, households, and local buyers. Our focus is making farm produce easier to discover, price clearly, and order online.
            </p>
            <div className="grid-2">
              <div className="card animate">
                <div className="about-card-icon">
                  <Sprout size={24} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <h3 style={{ color: "var(--green-700)", fontSize: "1rem", fontWeight: 700, marginBottom: "8px" }}>The Problem We Address</h3>
                <p style={{ fontSize: "0.9rem", color: "var(--gray-600)" }}>
                  Traditional agricultural supply chains often rely on multiple intermediaries, making it harder for farmers to reach buyers directly and harder for customers to see where produce originates and how it is priced.
                </p>
              </div>
              <div className="card animate" style={{ animationDelay: "0.1s" }}>
                <div className="about-card-icon">
                  <Handshake size={24} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <h3 style={{ color: "var(--green-700)", fontSize: "1rem", fontWeight: 700, marginBottom: "8px" }}>How FarmConnect Helps</h3>
                <p style={{ fontSize: "0.9rem", color: "var(--gray-600)" }}>
                  FarmConnect gives approved farmers a structured digital storefront to list produce with clear selling units, prices, available stock, and public town or city location, while giving customers a single marketplace to browse and place orders.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Mission */}
        <section className="section mission" id="mission">
          <div className="container">
            <div className="badge">Our Purpose</div>
            <h2 className="section-title">What Guides FarmConnect</h2>
            <p className="section-sub">
              Practical principles focused on clear listings, transparent pricing, and direct connections between farmers and buyers.
            </p>
            <div className="mission-grid">
              <div className="mission-card animate">
                <div className="mission-icon">
                  <Users size={26} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <div className="mission-title">Direct Farmer Access</div>
                <div className="mission-text">Give farmers a direct digital channel to publish produce listings, farm details, and public town or city locations.</div>
              </div>
              <div className="mission-card animate" style={{ animationDelay: "0.1s" }}>
                <div className="mission-icon">
                  <Tag size={26} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <div className="mission-title">Clear Units &amp; Pricing</div>
                <div className="mission-text">Show prices per selling unit, package details, minimum order quantities, and live available stock on each listing.</div>
              </div>
              <div className="mission-card animate" style={{ animationDelay: "0.2s" }}>
                <div className="mission-icon">
                  <ShoppingCart size={26} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <div className="mission-title">Straightforward Ordering</div>
                <div className="mission-text">Let customers search by category, manage a shopping cart, place orders from their account, and follow order statuses.</div>
              </div>
              <div className="mission-card animate" style={{ animationDelay: "0.3s" }}>
                <div className="mission-icon">
                  <ShieldCheck size={26} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <div className="mission-title">Accountable Marketplace</div>
                <div className="mission-text">Support farmer account approval, product moderation, and order item review so marketplace information stays reliable.</div>
              </div>
            </div>
          </div>
        </section>

        {/* Gallery */}
        <section className="section gallery">
          <div className="container">
            <div className="badge">From Local Farms</div>
            <h2 className="section-title">Local Agriculture in Focus</h2>
            <p className="section-sub">Highlighting seasonal harvests and the agricultural communities FarmConnect is built to serve.</p>
            <div className="gallery-grid">
              <div className="gallery-item animate">
                <img src="https://images.unsplash.com/photo-1542838132-92c53300491e?w=600&q=75" alt="Fresh vegetables" loading="lazy" />
                <div className="gallery-caption">Fresh Vegetables</div>
              </div>
              <div className="gallery-item animate" style={{ animationDelay: "0.1s" }}>
                <img src="https://images.stockcake.com/public/a/4/7/a47b4392-872b-4e5e-a522-a916d7832939_large/sustainable-harvest-collaboration-stockcake.jpg" alt="Farmers harvesting" loading="lazy" />
                <div className="gallery-caption">Harvest Season</div>
              </div>
              <div className="gallery-item animate" style={{ animationDelay: "0.2s" }}>
                <img src="https://images.unsplash.com/photo-1533062618053-d51e617307ec?w=600&q=75" alt="Local produce" loading="lazy" />
                <div className="gallery-caption">Local Produce</div>
              </div>
              <div className="gallery-item animate" style={{ animationDelay: "0.3s" }}>
                <img src="https://images.unsplash.com/photo-1500076656116-558758c991c1?w=600&q=75" alt="Farm landscape" loading="lazy" />
                <div className="gallery-caption">Farm Landscapes</div>
              </div>
            </div>
          </div>
        </section>

        {/* Marketplace Categories */}
        <section className="section offer" id="products">
          <div className="container">
            <div className="badge">Marketplace Categories</div>
            <h2 className="section-title">What You Can Browse</h2>
            <p className="section-sub">FarmConnect organizes active farmer listings across seven agricultural product categories.</p>
            <div className="grid-3">
              {MARKETPLACE_CATEGORIES.map((category, index) => {
                const Icon = category.icon;
                return (
                  <div
                    key={category.title}
                    className="card offer-card animate"
                    style={{ animationDelay: `${index * 0.08}s` }}
                  >
                    <div className="offer-icon">
                      <Icon size={24} strokeWidth={1.75} aria-hidden="true" />
                    </div>
                    <h3 className="offer-card-title">{category.title}</h3>
                    <p className="offer-card-desc">{category.description}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Platform Capabilities */}
        <section className="section why">
          <div className="container">
            <div className="badge" style={{ background: "rgba(255,255,255,0.15)", color: "white", borderColor: "rgba(255,255,255,0.3)" }}>Platform Overview</div>
            <h2 className="section-title">What You Can Do on FarmConnect</h2>
            <p className="section-sub">Core marketplace tools currently available to customers and farmers.</p>
            <div className="grid-2">
              <div className="why-card animate">
                <div className="why-icon">
                  <Search size={22} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <h3>Search &amp; Category Browsing</h3>
                <p>Search listings by name, filter across seven agricultural categories, and sort products by newest or price.</p>
              </div>
              <div className="why-card animate" style={{ animationDelay: "0.1s" }}>
                <div className="why-icon">
                  <ClipboardList size={22} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <h3>Clear Product Specifications</h3>
                <p>View each product's selling unit, package size where applicable, available stock, minimum order quantity, and farmer location.</p>
              </div>
              <div className="why-card animate" style={{ animationDelay: "0.2s" }}>
                <div className="why-icon">
                  <ShoppingCart size={22} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <h3>Cart &amp; Order Tracking</h3>
                <p>Add products to your cart, review quantities and item subtotals at checkout, and track order statuses in your customer dashboard.</p>
              </div>
              <div className="why-card animate" style={{ animationDelay: "0.3s" }}>
                <div className="why-icon">
                  <Store size={22} strokeWidth={1.75} aria-hidden="true" />
                </div>
                <h3>Farmer Listing &amp; Order Tools</h3>
                <p>Approved farmers can publish and edit listings, manage available stock, update farm details, and accept or reject incoming order items.</p>
              </div>
            </div>
          </div>
        </section>

        {/* FAQ */}
        <section className="section faq" id="faq">
          <div className="container">
            <div style={{ textAlign: "center" }}>
              <div className="badge">FAQ</div>
              <h2 className="section-title">Frequently Asked Questions</h2>
              <p className="section-sub" style={{ margin: "0 auto 40px" }}>Answers based on how FarmConnect currently works.</p>
            </div>
            <div className="faq-list">
              {FAQ_ITEMS.map((item, index) => {
                const isOpen = Boolean(openFaqs[index]);
                return (
                  <div key={item.question} className={`faq-item${isOpen ? " open" : ""}`}>
                    <button
                      type="button"
                      className="faq-question"
                      aria-expanded={isOpen}
                      onClick={() => toggleFaq(index)}
                    >
                      <span>{item.question}</span>
                      <span className="faq-icon" aria-hidden="true">
                        <Plus size={16} strokeWidth={2} />
                      </span>
                    </button>
                    <div className="faq-answer">
                      <p>{item.answer}</p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Newsletter */}
        <section className="newsletter" id="newsletter" aria-labelledby="newsletter-heading">
          <div className="container">
            <div className="badge" style={{ background: "rgba(255,255,255,0.16)", color: "white", borderColor: "rgba(255,255,255,0.3)" }}>Stay in the Loop</div>
            <h2 id="newsletter-heading">Marketplace Updates</h2>
            <p className="newsletter-lead">Stay informed about seasonal produce and FarmConnect platform updates.</p>
            <form className="newsletter-form" onSubmit={subscribeNewsletter} noValidate>
              <label htmlFor="nl-email" className="sr-only">
                Newsletter email address
              </label>
              <input
                id="nl-email"
                name="newsletterEmail"
                type="email"
                autoComplete="email"
                placeholder="Your email address"
                maxLength={254}
                required
                aria-required="true"
                aria-invalid={Boolean(newsletterError)}
                aria-describedby={newsletterFeedback.type === "error" ? "nl-desc nl-msg" : "nl-desc"}
                value={newsletterEmail}
                disabled={isSubmittingNewsletter}
                onChange={(e) => handleNewsletterEmailChange(e.target.value)}
              />
              <button
                type="submit"
                className="btn newsletter-submit-btn"
                disabled={isSubmittingNewsletter}
                aria-busy={isSubmittingNewsletter}
              >
                {isSubmittingNewsletter && (
                  <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                )}
                <span>{isSubmittingNewsletter ? "Subscribing..." : "Subscribe"}</span>
              </button>
            </form>
            <p id="nl-desc" className="newsletter-helper">
              Enter your email address to receive a confirmation link for FarmConnect updates. You can unsubscribe at any time.
            </p>
            {newsletterFeedback.type === "success" && (
              <div
                id="nl-msg"
                role="status"
                aria-live="polite"
                className="newsletter-feedback newsletter-feedback--success"
              >
                {newsletterFeedback.message}
              </div>
            )}
            {newsletterFeedback.type === "error" && (
              <div
                id="nl-msg"
                role="alert"
                aria-live="assertive"
                className="newsletter-feedback newsletter-feedback--error"
              >
                {newsletterFeedback.message}
              </div>
            )}
          </div>
        </section>

        {/* Contact */}
        <section className="section contact" id="contact">
          <div className="container">
            <div className="badge">Contact Us</div>
            <h2 className="section-title">Get in Touch</h2>
            <p className="section-sub">We'd love to hear from you — whether you're a customer, a farmer, or just curious.</p>
            <div className="contact-inner">
              <div className="contact-info">
                <h3>Contact Information</h3>
                <div className="contact-item">
                  <div className="contact-item-icon">
                    <Mail size={18} strokeWidth={1.75} aria-hidden="true" />
                  </div>
                  <div className="contact-item-text"><strong>Email</strong><a href="mailto:info@farmconnect.co.zw">info@farmconnect.co.zw</a></div>
                </div>
                <div className="contact-item">
                  <div className="contact-item-icon">
                    <Phone size={18} strokeWidth={1.75} aria-hidden="true" />
                  </div>
                  <div className="contact-item-text"><strong>Phone</strong><a href="tel:0771234567">077 123 4567</a></div>
                </div>
                <div className="contact-item">
                  <div className="contact-item-icon">
                    <MapPin size={18} strokeWidth={1.75} aria-hidden="true" />
                  </div>
                  <div className="contact-item-text"><strong>Address</strong><span>123 Farm Road, Freshville</span></div>
                </div>
                <div className="contact-item">
                  <div className="contact-item-icon">
                    <Clock size={18} strokeWidth={1.75} aria-hidden="true" />
                  </div>
                  <div className="contact-item-text"><strong>Hours</strong><span>Mon–Sat, 7 am – 6 pm</span></div>
                </div>
                <div className="social-links">
                  <a href="#" className="social-btn" aria-label="FarmConnect on Facebook">f</a>
                  <a href="#" className="social-btn" style={{ fontStyle: "italic" }} aria-label="FarmConnect on LinkedIn">in</a>
                  <a href="#" className="social-btn" aria-label="FarmConnect on WhatsApp">W</a>
                </div>
              </div>
              <div className="contact-form-wrap">
                <h3 className="contact-form-title">Send Us a Message</h3>
                <form onSubmit={submitContact} noValidate>
                  <div className="form-group">
                    <label htmlFor="cf-name">Name</label>
                    <input
                      type="text"
                      id="cf-name"
                      name="name"
                      autoComplete="name"
                      placeholder="Your full name"
                      maxLength={120}
                      required
                      aria-required="true"
                      aria-invalid={Boolean(contactErrors.name)}
                      aria-describedby={contactErrors.name ? "cf-name-error" : undefined}
                      value={contactForm.name}
                      disabled={isSubmittingContact}
                      onChange={(e) => handleContactFieldChange("name", e.target.value)}
                    />
                    {contactErrors.name && (
                      <p id="cf-name-error" className="contact-field-error">
                        {contactErrors.name}
                      </p>
                    )}
                  </div>
                  <div className="form-group">
                    <label htmlFor="cf-email">Email</label>
                    <input
                      type="email"
                      id="cf-email"
                      name="email"
                      autoComplete="email"
                      placeholder="your@email.com"
                      maxLength={254}
                      required
                      aria-required="true"
                      aria-invalid={Boolean(contactErrors.email)}
                      aria-describedby={contactErrors.email ? "cf-email-error" : undefined}
                      value={contactForm.email}
                      disabled={isSubmittingContact}
                      onChange={(e) => handleContactFieldChange("email", e.target.value)}
                    />
                    {contactErrors.email && (
                      <p id="cf-email-error" className="contact-field-error">
                        {contactErrors.email}
                      </p>
                    )}
                  </div>
                  <div className="form-group">
                    <label htmlFor="cf-subject">Subject</label>
                    <input
                      type="text"
                      id="cf-subject"
                      name="subject"
                      placeholder="What is your enquiry about?"
                      maxLength={160}
                      required
                      aria-required="true"
                      aria-invalid={Boolean(contactErrors.subject)}
                      aria-describedby={contactErrors.subject ? "cf-subject-error" : undefined}
                      value={contactForm.subject}
                      disabled={isSubmittingContact}
                      onChange={(e) => handleContactFieldChange("subject", e.target.value)}
                    />
                    {contactErrors.subject && (
                      <p id="cf-subject-error" className="contact-field-error">
                        {contactErrors.subject}
                      </p>
                    )}
                  </div>
                  <div className="form-group">
                    <label htmlFor="cf-message">Message</label>
                    <textarea
                      id="cf-message"
                      name="message"
                      placeholder="How can we help you?"
                      maxLength={4000}
                      required
                      aria-required="true"
                      aria-invalid={Boolean(contactErrors.message)}
                      aria-describedby={contactErrors.message ? "cf-message-error" : undefined}
                      value={contactForm.message}
                      disabled={isSubmittingContact}
                      onChange={(e) => handleContactFieldChange("message", e.target.value)}
                    ></textarea>
                    {contactErrors.message && (
                      <p id="cf-message-error" className="contact-field-error">
                        {contactErrors.message}
                      </p>
                    )}
                  </div>
                  <button
                    type="submit"
                    className="btn contact-submit-btn"
                    disabled={isSubmittingContact}
                    aria-busy={isSubmittingContact}
                  >
                    {isSubmittingContact && (
                      <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                    )}
                    <span>{isSubmittingContact ? "Sending Message..." : "Send Message"}</span>
                  </button>
                  {(contactFeedback.type === "success" || contactFeedback.type === "warning") && (
                    <div
                      id="cf-msg"
                      role="status"
                      aria-live="polite"
                      data-feedback-variant={contactFeedback.type}
                      className={`contact-feedback contact-feedback--${contactFeedback.type}`}
                    >
                      <p style={{ margin: 0 }}>{contactFeedback.message}</p>
                    </div>
                  )}
                  {contactFeedback.type === "error" && (
                    <div
                      id="cf-msg"
                      role="alert"
                      aria-live="assertive"
                      className="contact-feedback contact-feedback--error"
                    >
                      {contactFeedback.message}
                    </div>
                  )}
                </form>
              </div>
            </div>
          </div>
        </section>

        {/* Map */}
        <div className="map-section">
          <iframe
            src="https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d3800.0!2d31.0522!3d-17.8252!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x0%3A0x0!2zMTfCsDQ5JzMwLjciUyAzMcKwMDMnMDguMCJF!5e0!3m2!1sen!2szw!4v1600000000000!5m2!1sen!2szw"
            title="FarmConnect location map"
            loading="lazy"
            allowFullScreen
            referrerPolicy="no-referrer-when-downgrade"
          ></iframe>
        </div>

        {/* CTA */}
        <section className="cta-section">
          <div className="cta-icon-wrap" role="img" aria-label="FarmConnect Marketplace">
            <Store size={28} strokeWidth={1.75} aria-hidden="true" />
          </div>
          <h2>Explore Local Produce</h2>
          <p>Browse available agricultural products listed directly by local farmers in the FarmConnect Marketplace.</p>
          <Link to="/marketplace" className="btn btn-primary" style={{ fontSize: "1.05rem", padding: "16px 40px" }}>
            <span>Browse Marketplace</span>
            <ArrowRight size={18} strokeWidth={2} aria-hidden="true" />
          </Link>
        </section>
      </main>

      <Footer />
    </div>
  );
}
