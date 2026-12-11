"""Google sign-in with OpenID Connect, through Authlib (DESIGN-M4 §2.2). The app asks only for the account ID.

Authlib keeps the state, the nonce, and the PKCE verifier of a sign-in in the session cookie. At the callback,
it checks the state, gets the ID token, and checks the token's signature, issuer, audience, expiry, and nonce.
"""

import httpx2
from authlib.common.errors import AuthlibBaseError
from authlib.integrations.starlette_client import OAuth
from joserfc.errors import JoseError
from starlette.requests import Request
from starlette.responses import Response

METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]  # Google uses both forms
TIMEOUT = 10.0


class SignInFailed(Exception):
    """Google did not give a valid account ID, or the visitor cancelled."""


class GoogleSignIn:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        metadata_url: str = METADATA_URL,
        transport: httpx2.AsyncBaseTransport | None = None,  # tests give a fake Google
    ):
        self.client_id = client_id
        # Authlib checks "aud" only with this option, so a token for a different client with our client as
        # "azp" would pass without it. OpenID Connect Core §3.1.3.7, item 3: "aud" must contain our client ID.
        self._claims_options = {
            "iss": {"essential": True, "values": ISSUERS},
            "aud": {"essential": True, "value": client_id},
        }
        # Scope "openid" only: Google gives the account ID, and no email or name.
        client_kwargs: dict = {"scope": "openid", "code_challenge_method": "S256", "timeout": TIMEOUT}
        if transport:
            client_kwargs["transport"] = transport
        self._google = OAuth().register(
            "google",
            client_id=client_id,
            client_secret=client_secret,
            server_metadata_url=metadata_url,
            client_kwargs=client_kwargs,
        )

    async def redirect(self, request: Request, redirect_uri: str) -> Response:
        """Send the browser to the Google page where the visitor chooses an account."""
        try:
            return await self._google.authorize_redirect(request, redirect_uri, prompt="select_account")
        except httpx2.HTTPError as e:  # the Google metadata did not load
            raise SignInFailed(f"metadata request failed: {type(e).__name__}") from e

    async def account_id(self, request: Request) -> str:
        """The Google account ID (the "sub" claim) from the callback request."""
        try:
            token = await self._google.authorize_access_token(request, claims_options=self._claims_options)
        except (AuthlibBaseError, JoseError) as e:
            raise SignInFailed(f"{type(e).__name__}: {e}") from e
        except httpx2.HTTPError as e:
            raise SignInFailed(f"request to Google failed: {type(e).__name__}") from e
        sub = (token.get("userinfo") or {}).get("sub")
        if not isinstance(sub, str) or not sub:
            raise SignInFailed("no account ID")
        return sub
