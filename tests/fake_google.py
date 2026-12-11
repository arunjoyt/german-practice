"""A fake Google for sign-in tests: no call to Google (DESIGN-M4 §7).

The fake serves the OpenID discovery document, the signing keys, and the token endpoint through an httpx2 mock
transport, so the real Authlib client and its ID token checks run. The "Google page" is a redirect: the code
holds the account ID and the nonce, and the token endpoint puts them in a signed ID token.
"""

import time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx2
from joserfc import jwt
from joserfc.jwk import RSAKey
from starlette.requests import Request
from starlette.responses import RedirectResponse

from german_practice.web.google import GoogleSignIn

CLIENT_ID = "test-client.apps.googleusercontent.com"
ISSUER = "https://accounts.google.com"
METADATA_URL = f"{ISSUER}/.well-known/openid-configuration"
AUTHORIZE_URL = f"{ISSUER}/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - a public URL, not a password
KEYS_URL = "https://www.googleapis.com/oauth2/v3/certs"
KEY = RSAKey.generate_key(2048, parameters={"kid": "google-key"})
OTHER_KEY = RSAKey.generate_key(2048, parameters={"kid": "google-key"})  # same kid, wrong key


class FakeGoogle:
    def __init__(
        self,
        account: str = "stub-account",
        authorize_url: str = AUTHORIZE_URL,
        token_status: int = 200,
        claims: dict | None = None,
        signing_key: RSAKey = KEY,
        down: bool = False,
    ):
        self.account = account
        self.authorize_url = authorize_url
        self.token_status = token_status
        self.claims = claims or {}  # claims that replace the good ones, to test the ID token checks
        self.signing_key = signing_key
        self.down = down  # Google cannot be reached
        self.token_requests: list[dict] = []

    def client(self) -> GoogleSignIn:
        return GoogleSignIn(CLIENT_ID, "test-secret", METADATA_URL, httpx2.MockTransport(self._handle))

    def callback_url(self, authorize_location: str) -> str:
        """Where the Google page sends the browser after the visitor chooses the account."""
        query = {k: v[0] for k, v in parse_qs(urlsplit(authorize_location).query).items()}
        code = f"{self.account}|{query.get('nonce', '')}"
        return f"{query['redirect_uri']}?{urlencode({'code': code, 'state': query['state']})}"

    async def authorize_page(self, request: Request) -> RedirectResponse:
        """The Google page for a browser test: it chooses the account at once."""
        return RedirectResponse(self.callback_url(str(request.url)), 303)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        if self.down:
            raise httpx2.ConnectError("Google is down", request=request)
        url = str(request.url).split("?")[0]
        if url == METADATA_URL:
            return httpx2.Response(200, json=self._metadata())
        if url == KEYS_URL:
            return httpx2.Response(200, json={"keys": [KEY.as_dict(private=False)]})
        if url == TOKEN_URL and request.method == "POST":
            return self._token(request)
        return httpx2.Response(404)

    def _metadata(self) -> dict:
        return {
            "issuer": ISSUER,
            "authorization_endpoint": self.authorize_url,
            "token_endpoint": TOKEN_URL,
            "jwks_uri": KEYS_URL,
            "id_token_signing_alg_values_supported": ["RS256"],
        }

    def _token(self, request: httpx2.Request) -> httpx2.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.token_requests.append(form)
        if self.token_status != 200:
            return httpx2.Response(self.token_status, json={"error": "invalid_grant"})
        account, _, nonce = form["code"].partition("|")
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": CLIENT_ID, "sub": account, "iat": now, "exp": now + 3600, "nonce": nonce}
        token = jwt.encode({"alg": "RS256", "kid": "google-key"}, claims | self.claims, self.signing_key)
        return httpx2.Response(200, json={"access_token": "unused", "token_type": "Bearer", "id_token": token})
