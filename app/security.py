# 2026 Mekarge OSS and Maintainers
# Licensed under the MIT License. See LICENSE file in the project root
# for full license information.

from typing import Any

from jose import jwt

from app.a3_client import A3Issuer


class InvalidToken(Exception):
    pass


def verify_token(
    token: str,
    issuer: A3Issuer,
    nonce: str | None,
    jwks: dict[str, Any],
    expected_aud: str,
) -> dict[str, Any]:
    def find_jwk(jwks: dict[str, Any], kid: str | None):
        for key in jwks.get("keys", []):
            if key.get("kid") == kid or kid is None:
                return key
        return None

    unverified_header = jwt.get_unverified_header(token)
    kid = unverified_header.get("kid")
    key = find_jwk(jwks, kid)
    if not key:
        raise InvalidToken("No matching JWK found")

    options = {
        "verify_signature": True,
        "verify_iss": True,
        "verify_exp": True,
        "verify_nbf": True,
        "verify_iat": True,
    }

    claims: dict[str, Any] = jwt.decode(
        token,
        key,
        algorithms=key.get("alg", "RS256") if key.get("alg") else "RS256",
        audience=expected_aud,
        issuer=issuer.issuer_url(),
        options=options,
    )

    claim_nonce = claims.get("nonce")
    if claim_nonce is not None and nonce is not None and claim_nonce != nonce:
        raise InvalidToken("Invalid nonce")

    return claims
