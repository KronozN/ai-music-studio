import logging
import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from uuid import UUID

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError

from app.core.config import settings

logger = logging.getLogger(__name__)

# Asymmetric algorithms only. The shared-secret algorithm (HS256) is deliberately absent
# (ADR-0007). This list comes from our config and is never read from the token.
ALLOWED_ALGORITHMS = ["ES256", "RS256"]
CLOCK_LEEWAY_SECONDS = 30
REQUIRED_CLAIMS = ["exp", "iat", "sub", "iss", "aud"]


class AuthError(Exception):
    """The token is missing, malformed, expired or otherwise unacceptable (HTTP 401)."""


class AuthUnavailable(Exception):
    """The signing keys could not be fetched, so no token can be verified (HTTP 503)."""


@dataclass(frozen=True)
class AuthUser:
    id: UUID
    email: str | None
    
    @property
    def label(self)-> str:
        """Readable name stored beside the user ID in audit rows."""
        return (self.email or str(self.id))[:120]
        

# token -> signing key (a PyJWK in production, a public key object in tests)
KeyResolver = Callable[[str], Any]


class TokenVerifier:
    def __init__(self, key_resolver: KeyResolver, issuer: str, audience: str) -> None:
        self._key_resolver = key_resolver
        self._issuer = issuer
        self._audience = audience

    def verify(self, token: str) -> AuthUser:
        try:
            key = self._key_resolver(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                leeway=CLOCK_LEEWAY_SECONDS,
                options={"require": REQUIRED_CLAIMS},
            )
        except PyJWKClientConnectionError as exc:
            raise AuthUnavailable("signing keys could not be fetched") from exc
        except PyJWTError as exc:
            raise AuthError(type(exc).__name__) from exc

        if claims.get("role") != "authenticated" or claims.get("is_anonymous") is True:
            raise AuthError("not a signed-in user")

        try:
            user_id = UUID(str(claims["sub"]))
        except ValueError as exc:
            raise AuthError("invalid subject") from exc

        email = claims.get("email")
        return AuthUser(id=user_id, email=email if isinstance(email, str) and email else None)


def jwks_key_resolver(jwks_url: str) -> KeyResolver:
    """Resolve signing keys from the issuer's published key set, with a bounded cache."""

    def with_jitter(seconds: float) -> float:
        # Spread timers by +/-10% so several instances do not refresh at the same moment.
        return seconds * random.uniform(0.9, 1.1)

    client = PyJWKClient(
        jwks_url,
        headers={"User-Agent": "ai-music-studio-api/0.1"},
        lifespan=with_jitter(300),  # cached key set lifetime
        cooldown_duration=with_jitter(30),  # minimum gap between forced refetches
        timeout=5,  # fail fast if the endpoint hangs
        cache_keys=False,  # no per-key cache that never expires
    )
    return client.get_signing_key_from_jwt


@lru_cache
def get_token_verifier() -> TokenVerifier:
    issuer = settings.supabase_jwt_issuer
    if not issuer:
        raise RuntimeError(
            "Authentication is not configured. "
            "Set SUPABASE_JWT_ISSUER in services/api/.env, for example "
            "https://<project-ref>.supabase.co/auth/v1"
        )
    jwks_url = settings.supabase_jwks_url or f"{issuer.rstrip('/')}/.well-known/jwks.json"
    return TokenVerifier(
        key_resolver=jwks_key_resolver(jwks_url),
        issuer=issuer,
        audience=settings.supabase_jwt_audience,
    )