"""
Verificación del acceso con Google (HU-E02-03, R-CTA-07).

El navegador obtiene un `access_token` con el cliente de tokens de Google Identity Services (botón propio,
con el estilo de la app). Aquí se comprueba con Google, y el token nunca se guarda ni se registra:

1. `tokeninfo`: que el token esté vigente y que lo haya emitido Google **para nuestro cliente** (`aud`).
   Sin esta comprobación, un token que otra aplicación obtuvo para la misma persona serviría para entrar aquí.
2. `userinfo`: el correo, si Google lo verificó, y el nombre. Debe ser la misma persona (`sub`) del paso 1.
"""
import requests
from django.conf import settings

TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
TIMEOUT = 5  # segundos por llamada


def verify_access_token(token: str) -> dict:
    """Devuelve `{email, email_verified, name}` de la cuenta de Google. ValueError si el token no sirve."""
    if not token or not settings.GOOGLE_CLIENT_ID:
        raise ValueError("google_not_configured")
    try:
        # POST y no GET: el token no viaja en la dirección, que puede quedar en registros.
        info = requests.post(TOKENINFO_URL, data={"access_token": token}, timeout=TIMEOUT)
        if info.status_code != 200:
            raise ValueError("invalid_token")
        claims = info.json()
        if claims.get("aud") != settings.GOOGLE_CLIENT_ID:
            raise ValueError("wrong_audience")
        if int(claims.get("expires_in") or 0) <= 0:
            raise ValueError("expired")
        user = requests.get(USERINFO_URL, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT)
        if user.status_code != 200:
            raise ValueError("invalid_token")
        profile = user.json()
    except requests.RequestException as e:  # Google no respondió: se trata como un token que no se pudo verificar
        raise ValueError("google_unreachable") from e
    if not claims.get("sub") or profile.get("sub") != claims.get("sub"):
        raise ValueError("subject_mismatch")
    return {"email": profile.get("email"), "email_verified": profile.get("email_verified"), "name": profile.get("name")}
