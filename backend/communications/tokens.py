"""
Cryptographic token generation, domain-separated hashing, and verification
utilities for the FarmConnect double opt-in newsletter workflow (FC-032B).

Raw tokens are never stored in PostgreSQL or written to logs; only their
domain-separated SHA-256 hex digests are persisted.
"""
from datetime import timedelta
import hashlib
import hmac
import secrets

from django.utils import timezone


NEWSLETTER_CONFIRMATION_TTL = timedelta(hours=24)

TOKEN_PURPOSE_CONFIRM = 'confirm'
TOKEN_PURPOSE_UNSUBSCRIBE = 'unsubscribe'
ALLOWED_TOKEN_PURPOSES = frozenset({TOKEN_PURPOSE_CONFIRM, TOKEN_PURPOSE_UNSUBSCRIBE})

TOKEN_RAW_MIN_LENGTH = 16
TOKEN_RAW_MAX_LENGTH = 128
UNSAFE_TOKEN_CHARS = ('\r', '\n', '\x00', ' ', '\t')


def _validate_purpose(purpose):
    if purpose not in ALLOWED_TOKEN_PURPOSES:
        raise ValueError(f"Unsupported newsletter token purpose: {purpose!r}")


def is_well_formed_raw_token(raw_token):
    """Return True if raw_token is a bounded, control-char-free non-empty string."""
    if not isinstance(raw_token, str):
        return False
    if not (TOKEN_RAW_MIN_LENGTH <= len(raw_token) <= TOKEN_RAW_MAX_LENGTH):
        return False
    if any(ch in raw_token for ch in UNSAFE_TOKEN_CHARS):
        return False
    return True


def generate_raw_token():
    """Generate a 256-bit cryptographically secure URL-safe token."""
    return secrets.token_urlsafe(32)


def hash_newsletter_token(raw_token, purpose):
    """
    Compute the domain-separated SHA-256 hex digest for a newsletter token.
    Purpose separation ensures a confirmation token can never validate as an
    unsubscribe token and vice versa.
    """
    _validate_purpose(purpose)
    if not is_well_formed_raw_token(raw_token):
        raise ValueError('Invalid newsletter token format.')
    payload = f'farmconnect:newsletter:{purpose}:{raw_token}'.encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def hash_confirmation_token(raw_token):
    return hash_newsletter_token(raw_token, TOKEN_PURPOSE_CONFIRM)


def hash_unsubscribe_token(raw_token):
    return hash_newsletter_token(raw_token, TOKEN_PURPOSE_UNSUBSCRIBE)


def verify_newsletter_token(stored_hash, raw_token, purpose):
    """
    Constant-time verification of a candidate raw token against a stored
    domain-separated SHA-256 hex digest.
    """
    _validate_purpose(purpose)
    if not isinstance(stored_hash, str) or len(stored_hash) != 64:
        return False
    if not is_well_formed_raw_token(raw_token):
        return False
    candidate_hash = hash_newsletter_token(raw_token, purpose)
    return hmac.compare_digest(stored_hash, candidate_hash)


def issue_confirmation_token(now=None):
    """Issue a new (raw_token, token_hash, expires_at) tuple with 24-hour TTL."""
    issued_at = now or timezone.now()
    raw_token = generate_raw_token()
    token_hash = hash_confirmation_token(raw_token)
    expires_at = issued_at + NEWSLETTER_CONFIRMATION_TTL
    return raw_token, token_hash, expires_at


def issue_unsubscribe_token():
    """Issue a new (raw_token, token_hash) tuple dedicated to unsubscription."""
    raw_token = generate_raw_token()
    token_hash = hash_unsubscribe_token(raw_token)
    return raw_token, token_hash


def is_confirmation_expired(expires_at, now=None):
    """Return True if the confirmation expiry timestamp is missing or reached."""
    if expires_at is None:
        return True
    current_time = now or timezone.now()
    return current_time >= expires_at
