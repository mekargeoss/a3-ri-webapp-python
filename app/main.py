# 2026 Mekarge OSS and Maintainers
# Licensed under the MIT License. See LICENSE file in the project root
# for full license information.

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.a3_client import A3Client, A3Issuer
from app.generators import gen_nonce, gen_pkce_challenge, gen_state
from app.middleware import add_middlewares
from app.security import InvalidToken, verify_token
from app.settings import settings

app = FastAPI(title="Demo Web Application using Mekarge A3")
add_middlewares(app)
templates = Jinja2Templates(directory="app/templates")
a3_issuer = A3Issuer(settings.issuer_path)
a3_client = A3Client(a3_issuer, settings.client_id, settings.client_secret)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    user = request.session.get("user")
    error = request.session.get("error")
    access_token = request.session.get("access_token")
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "user": user,
            "error": error,
            "access_token": access_token,
        },
    )


@app.get("/login")
async def login(request: Request) -> RedirectResponse:
    claim_locales = request.query_params.get("claim_locales")
    ui_locales = request.query_params.get("ui_locales")

    state = gen_state()
    nonce = gen_nonce()
    verifier, challenge = gen_pkce_challenge()

    request.session.update(
        {"state": state, "nonce": nonce, "verifier": verifier, "error": None}
    )
    auth_url = await a3_client.build_authorize_url(
        redirect_uri=settings.redirect_uri,
        scope="openid profile email",
        state=state,
        code_challenge=challenge,
        code_challenge_method="S256",
        nonce=nonce,
        claim_locales=claim_locales,
        ui_locales=ui_locales,
    )
    return RedirectResponse(auth_url)


@app.get("/callback")
async def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    if error is not None:
        request.session["error"] = f"Received error from Mekarege A3 ({error})"
        return RedirectResponse("/")

    if code is None or state is None or state != request.session.get("state"):
        request.session["error"] = "State and/or PKCE test has failed!"
        return RedirectResponse("/")

    tokens = await a3_client.request_access_token(
        code=code,
        redirect_uri=settings.redirect_uri,
        code_verifier=request.session["verifier"],
        state=state,
    )

    try:
        access_claims = await verify_token_async(
            token=tokens["access_token"],
            nonce=None,
            expected_aud=settings.resource_uri,
        )
        request.session["access_token"] = access_claims
    except InvalidToken as e:
        request.session["error"] = f"Access Token validation has failed ({e})"
        return RedirectResponse("/")

    if tokens.get("id_token") is None:
        request.session["user"] = dict()
        return RedirectResponse("/me")

    try:
        id_claims = await verify_token_async(
            token=tokens["id_token"],
            nonce=request.session["nonce"],
            expected_aud=settings.client_id,
        )
        request.session["user"] = id_claims
    except InvalidToken as e:
        request.session["error"] = f"ID Token validation has failed ({e})"
        return RedirectResponse("/")

    return RedirectResponse("/me")


async def verify_token_async(
    token: str, nonce: str | None, expected_aud: str
) -> dict[str, Any]:
    jwks = await a3_client.get_jwks()
    claims = verify_token(
        token=token,
        issuer=a3_issuer,
        nonce=nonce,
        jwks=jwks,
        expected_aud=expected_aud,
    )
    return claims


@app.get("/me", response_class=HTMLResponse)
async def me(request: Request) -> HTMLResponse:
    user = request.session.get("user")
    return templates.TemplateResponse(
        "profile.html", {"request": request, "user": user}
    )


@app.get("/logout")
async def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/")
