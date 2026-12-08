"""Se corre una sola vez en tu computadora para obtener el refresh token de Google (Drive + Gmail + Hojas de cálculo para la bitácora).

Uso:
    python obtener_token_google.py client_secret.json
    python obtener_token_google.py            (toma client_id y client_secret de .env o .streamlit/secrets.toml)

Abre el navegador, inicias sesión con la cuenta que subirá los archivos y enviará el correo,
y al final imprime el bloque que debes pegar en Secrets de Streamlit o en el .env.
"""
import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/drive.file", "https://www.googleapis.com/auth/gmail.send",
          "https://www.googleapis.com/auth/spreadsheets"]


def credenciales_guardadas():
    """client_id y client_secret ya configurados en .env (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET) o en secrets.toml."""
    datos = {}
    try:
        with open(".env", encoding="utf-8") as f:
            for linea in f:
                if "=" in linea and not linea.lstrip().startswith("#"):
                    clave, valor = linea.strip().removeprefix("export ").split("=", 1)
                    datos[clave.strip()] = valor.strip().strip("\"'")
    except OSError:
        pass
    client_id, client_secret = datos.get("GOOGLE_CLIENT_ID"), datos.get("GOOGLE_CLIENT_SECRET")
    if not (client_id and client_secret):
        try:
            import toml
            oauth = toml.load(".streamlit/secrets.toml").get("google_oauth", {})
            client_id, client_secret = oauth.get("client_id"), oauth.get("client_secret")
        except Exception:
            pass
    return client_id, client_secret


if len(sys.argv) == 2:
    flujo = InstalledAppFlow.from_client_secrets_file(sys.argv[1], SCOPES)
elif len(sys.argv) == 1:
    client_id, client_secret = credenciales_guardadas()
    if not (client_id and client_secret):
        sys.exit("No se encontraron client_id y client_secret en .env ni en .streamlit/secrets.toml.\n\n" + __doc__)
    flujo = InstalledAppFlow.from_client_config(
        {"installed": {"client_id": client_id, "client_secret": client_secret,
                       "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token",
                       "redirect_uris": ["http://localhost"]}}, SCOPES)
else:
    sys.exit(__doc__)

creds = flujo.run_local_server(port=0, access_type="offline", prompt="consent")

print("\nPega esto en Secrets de Streamlit (completa las dos primeras líneas):\n")
print('correo_coordinador = "correo@del-coordinador.com"')
print('drive_carpeta_id = "ID_DE_LA_CARPETA_DE_DRIVE"')
print("\n[google_oauth]")
print(f"client_id = {json.dumps(creds.client_id)}")
print(f"client_secret = {json.dumps(creds.client_secret)}")
print(f"refresh_token = {json.dumps(creds.refresh_token)}")
print("\nO en el .env del servidor:\n")
print(f"GOOGLE_REFRESH_TOKEN={creds.refresh_token}")
