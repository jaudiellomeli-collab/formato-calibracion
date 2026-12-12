import streamlit as st
import datetime
import numpy as np
import plotly.graph_objects as go
import pandas as pd
import io
import os
import base64
import json
import re
import hashlib
import hmac
import time
import unicodedata
from PIL import Image, ImageOps
import streamlit.components.v1 as components
from email.message import EmailMessage
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
from pdf_formato import construir_pdf, Caja, Alerta, Neg
import asistente

_favicon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "favicon.png")  # "si" del logo SIMAJ
st.set_page_config(layout="wide", page_title="Calibración SIMAJ", page_icon=_favicon if os.path.exists(_favicon) else None)

# ==========================================
# CSS GLOBAL: CAPTURA EN PANTALLA E IMPRESIÓN DEL NAVEGADOR
# (el PDF descargable se genera aparte en pdf_formato.py; estas reglas solo afectan la página)
# ==========================================
st.markdown("""
<style>
    /* ---------- Pantalla (captura) ---------- */
    h1, h2, h3 { color: #00B2A9 !important; font-weight: 800 !important; }
    h4 { color: #5C6670 !important; margin-bottom: 2px !important; }
    hr { border-bottom: 3px solid #F37021 !important; margin: 1.5em 0 !important; }
    .stAlert { border-left: 5px solid #00B2A9 !important; background-color: #f0fdfa !important; }
    div[data-baseweb="select"] > div { border-color: #00B2A9 !important; }
    textarea { line-height: 1.35 !important; }

    .header-firma { background-color: #A6A6A6; color: black; font-weight: bold; text-align: center; padding: 5px; border: 1px solid #7a7a7a; margin-bottom: 10px; font-size: 16px; }
    .linea-firma { margin-top: 40px; border-bottom: 1px solid black; width: 100%; height: 25px; }
    .header-tabla { background-color: #e0e0e0; font-weight: bold; text-align: center; padding: 4px; border: 1px solid #ccc; margin-top: 10px; margin-bottom: 5px; }
    .resumen-servicio { display: none; }

    /* Fotografías: tarjetas del mismo tamaño en tres columnas */
    [class*="st-key-galeria_"] img { aspect-ratio: 1 / 1; object-fit: contain; background: #f5f5f5; border: 1px solid #ddd; border-radius: 4px; }

    /* ---------- Impresión del navegador ---------- */
    @media print {
        @page { size: letter portrait; margin: 1cm 0.8cm; }
        * { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
        header, footer, .stDeployButton, [data-testid="stSidebar"], #btn-imprimir, [data-testid="stFileUploaderDropzone"] { display: none !important; }
        /* Los selectores del encabezado se sustituyen por un resumen legible; los demás radios sí se imprimen */
        [class*="st-key-selector_"] { display: none !important; }
        .resumen-servicio { display: block !important; font-size: 12px; padding: 4px 6px; border-left: 4px solid #00B2A9; background: #f0fdfa; margin: 4px 0; }
        html, body { font-size: 11px !important; line-height: 1.3 !important; color: black !important; }
        p, label, li, span, input, textarea { font-size: 11px !important; }
        h1 { font-size: 16px !important; margin: 8px 0 4px 0 !important; padding: 0 !important; }
        h2, h3 { font-size: 13px !important; margin: 6px 0 3px 0 !important; padding: 0 !important; }
        h4 { font-size: 11.5px !important; margin: 6px 0 3px 0 !important; padding: 0 !important; font-weight: bold !important; }
        html, body, .stApp, div[data-testid="stAppViewContainer"], div[data-testid="stMain"] { height: auto !important; overflow: visible !important; position: static !important; }
        .main .block-container, [data-testid="stMainBlockContainer"] { max-width: 100% !important; padding: 0 10px !important; }
        [data-testid="stVerticalBlock"] { gap: 0.45rem !important; }
        div[data-testid="stHorizontalBlock"] { gap: 0.5rem !important; align-items: flex-start !important; break-inside: avoid; page-break-inside: avoid; }
        /* Campos: altura mínima legible y crecimiento según el contenido (nada se recorta) */
        input[type="text"], input[type="number"] { padding: 3px 6px !important; min-height: 26px !important; height: auto !important; }
        textarea { padding: 3px 6px !important; min-height: 26px !important; height: auto !important; field-sizing: content; overflow: visible !important; white-space: pre-wrap !important; }
        div[data-baseweb="textarea"], div[data-baseweb="input"], div[data-baseweb="base-input"] { height: auto !important; min-height: 26px !important; overflow: visible !important; }
        input, textarea, div[data-baseweb="select"] > div { border: 1px solid #a0a0a0 !important; }
        div[data-baseweb="select"] > div { min-height: 26px !important; height: auto !important; }
        .stSelectbox svg, .stExpander > details > summary > svg { display: none !important; }
        .stExpander { border: 1px solid #ddd !important; border-radius: 4px !important; margin-bottom: 8px !important; }
        .stExpander summary { padding: 4px 6px !important; min-height: 0 !important; background-color: #f7f7f7 !important; break-after: avoid; page-break-after: avoid; }
        details:not([open]) { display: none !important; }
        hr { margin: 6px 0 !important; border-color: #ddd !important; }
        .stAlert { padding: 3px 8px !important; border-width: 1px !important; margin-bottom: 2px !important; }
        .header-firma { font-size: 12px !important; padding: 3px !important; }
        [class*="st-key-galeria_"] [data-testid="stColumn"] { break-inside: avoid; page-break-inside: avoid; }
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# CÓDIGO DE GOOGLE Y SECRETOS
# ==========================================
SCOPES_GOOGLE = ["https://www.googleapis.com/auth/drive.file", "https://www.googleapis.com/auth/gmail.send"]
SECRETS_REQUERIDOS = ["google_oauth", "drive_carpeta_id", "correo_coordinador"]

# Los secretos se leen de variables de entorno (.env en el servidor Ubuntu) y, si no están, de .streamlit/secrets.toml.
# Cada dato: (variable de entorno, ruta dentro de secrets.toml). Un valor vacío cuenta como no configurado.
VARIABLES_SECRETOS = {
    "drive_carpeta_id": ("DRIVE_CARPETA_ID", ("drive_carpeta_id",)),
    "correo_coordinador": ("CORREO_COORDINADOR", ("correo_coordinador",)),
    "clave_coordinacion": ("CLAVE_COORDINACION", ("clave_coordinacion",)),
    "client_id": ("GOOGLE_CLIENT_ID", ("google_oauth", "client_id")),
    "client_secret": ("GOOGLE_CLIENT_SECRET", ("google_oauth", "client_secret")),
    "refresh_token": ("GOOGLE_REFRESH_TOKEN", ("google_oauth", "refresh_token")),
    # opcionales: hoja de cálculo de la bitácora y, si no se llama "Bitácora...", el nombre de su pestaña
    "bitacora_id": ("BITACORA_ID", ("bitacora_id",)),
    "bitacora_hoja": ("BITACORA_HOJA", ("bitacora_hoja",)),
}

def _leer_env(ruta=".env"):
    """Lee un .env (CLAVE=valor) a un diccionario. No se pasa a os.environ: Streamlit copia ahí las claves de
    secrets.toml y en Windows (sin distinguir mayúsculas) drive_carpeta_id pisaría a DRIVE_CARPETA_ID."""
    datos = {}
    try:
        with open(ruta, encoding="utf-8") as f:
            lineas = f.read().splitlines()
    except OSError:
        return datos
    for linea in lineas:
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.removeprefix("export ").split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        datos[clave.strip()] = valor
    return datos

_ENV_ARCHIVO = _leer_env()

def secreto(nombre, default=None):
    """Valor de un secreto: archivo .env, luego variable de entorno (Docker la pasa con env_file), luego secrets.toml."""
    variable, ruta = VARIABLES_SECRETOS[nombre]
    valor = (_ENV_ARCHIVO.get(variable) or os.environ.get(variable) or "").strip()
    if valor:
        return valor
    try:
        nodo = st.secrets
        for parte in ruta:
            nodo = nodo[parte]
        valor = str(nodo).strip()
    except Exception:  # sin secrets.toml o sin esa clave
        valor = ""
    return valor or default

def credenciales_google():
    return Credentials(None, refresh_token=secreto("refresh_token"), token_uri="https://oauth2.googleapis.com/token",
                       client_id=secreto("client_id"), client_secret=secreto("client_secret"), scopes=SCOPES_GOOGLE)

def secrets_faltantes():
    hay = {"google_oauth": all(secreto(k) for k in ("client_id", "client_secret", "refresh_token")),
           "drive_carpeta_id": bool(secreto("drive_carpeta_id")), "correo_coordinador": bool(secreto("correo_coordinador"))}
    return [s for s in SECRETS_REQUERIDOS if not hay[s]]

def subir_a_drive(servicio, nombre, datos, mimetype, carpeta_id):
    media = MediaIoBaseUpload(io.BytesIO(datos), mimetype=mimetype, resumable=True)
    # create siempre agrega un archivo nuevo: los reportes anteriores con el mismo nombre se conservan
    return servicio.files().create(body={"name": nombre, "parents": [carpeta_id]}, media_body=media, fields="id,webViewLink").execute(num_retries=3)

def enviar_correo(servicio, destinatario, asunto, cuerpo, adjuntos):
    mensaje = EmailMessage()
    mensaje["To"], mensaje["Subject"] = destinatario, asunto
    mensaje.set_content(cuerpo)
    for nombre, datos, mimetype in adjuntos:
        tipo, subtipo = mimetype.split("/")
        mensaje.add_attachment(datos, maintype=tipo, subtype=subtipo, filename=nombre)
    crudo = base64.urlsafe_b64encode(mensaje.as_bytes()).decode()
    servicio.users().messages().send(userId="me", body={"raw": crudo}).execute()

# ==========================================
# BITÁCORA (Google Sheets): una fila por cada formato respaldado y enviado
# ==========================================
# El permiso de hojas de cálculo va aparte de SCOPES_GOOGLE: con un token anterior (solo Drive y Gmail) pedirlo
# haría fallar también Drive y Gmail. Así, si falta autorizarlo, solo la bitácora queda pendiente.
SCOPE_HOJAS = "https://www.googleapis.com/auth/spreadsheets"

# Columnas de la bitácora que llena la app, buscadas por su encabezado (sin acentos, espacios ni signos).
# Técnico, descripciones, clima y demás columnas se dejan para que las llene el personal.
COLUMNAS_BITACORA = {"fecha": "fecha", "hora_ini": "horainicio", "hora_fin": "horafinal", "tipo": "tipodeevento",
                     "estacion": "estacion", "acudio": "seacudioaestacion", "equipo": "equipo",
                     "temp_ext": "temperaturaexterna", "temp_int": "temperaturainterna", "semaforo": "semaforo"}
# Nombres de la app que cambian en las listas de la bitácora
ESTACION_BITACORA = {"Pintas": "Las Pintas"}
EQUIPO_BITACORA = {"Ozono (O3)": "O3", "Óxidos de Nitrógeno (NOx)": "NO2", "Monóxido de Carbono (CO)": "CO", "Dióxido de Azufre (SO2)": "SO2"}
AIRE_BITACORA = {"Aire de mochila": "Aire Acondicionado Tipo Mochila", "Aire mini split": "Aire Acondicionado Tipo Minisplit"}

def _encabezado_bitacora(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in texto if c.isalpha() and unicodedata.category(c) != "Mn")

def _serial_fecha(fecha):
    """Fecha como número de serie de Sheets (días desde 1899-12-30), para comparar con las filas existentes."""
    return (fecha - datetime.date(1899, 12, 30)).days

def _serial_hora(hora):
    return round((hora.hour * 60 + hora.minute) / 1440, 6)

def registrar_bitacora(fecha, hora_ini, hora_fin, tipo_evento, estacion, acudio, equipo, temp_ext=None, temp_int=None, semaforo="Verde"):
    """Agrega una fila a la bitácora. Devuelve (estado, mensaje): estado es 'ok', 'repetida', 'omitida' o 'error'.
    Semáforo: Verde si se trabajó en el equipo y todo cumple; Amarillo si queda en observación."""
    hoja_id = secreto("bitacora_id")
    if not hoja_id:
        return "omitida", "La bitácora no está configurada (falta BITACORA_ID)."
    try:
        cred = Credentials(None, refresh_token=secreto("refresh_token"), token_uri="https://oauth2.googleapis.com/token",
                           client_id=secreto("client_id"), client_secret=secreto("client_secret"), scopes=SCOPES_GOOGLE + [SCOPE_HOJAS])
        hojas = build("sheets", "v4", credentials=cred).spreadsheets()
        pestañas = [p["properties"]["title"] for p in hojas.get(spreadsheetId=hoja_id, fields="sheets.properties.title").execute(num_retries=3)["sheets"]]
        nombre_pestaña = secreto("bitacora_hoja") or next((t for t in pestañas if _encabezado_bitacora(t).startswith("bitacora")), None)
        if nombre_pestaña not in pestañas:
            return "error", f"No se encontró la pestaña de la bitácora ({nombre_pestaña or 'Bitácora'})."
        rango = f"'{nombre_pestaña}'"
        filas = hojas.values().get(spreadsheetId=hoja_id, range=f"{rango}!A1:AZ", valueRenderOption="UNFORMATTED_VALUE",
                                   dateTimeRenderOption="SERIAL_NUMBER").execute(num_retries=3).get("values", [])
        # renglón de encabezados: el primero (de los 10 primeros) que tiene "Fecha" y "Tipo de Evento"
        fila_enc = next((i for i, f in enumerate(filas[:10]) if {"fecha", "tipodeevento"} <= {_encabezado_bitacora(c) for c in f}), None)
        if fila_enc is None:
            return "error", "No se encontraron los encabezados de la bitácora (Fecha, Tipo de Evento...)."
        encabezados = [_encabezado_bitacora(c) for c in filas[fila_enc]]
        columnas = {campo: encabezados.index(enc) for campo, enc in COLUMNAS_BITACORA.items() if enc in encabezados}
        faltan_col = [enc for campo, enc in COLUMNAS_BITACORA.items() if campo not in columnas]
        valores = {"fecha": fecha.isoformat() if fecha else "", "hora_ini": hora_ini.strftime("%H:%M") if hora_ini else "",
                   "hora_fin": hora_fin.strftime("%H:%M") if hora_fin else "", "tipo": tipo_evento, "estacion": estacion,
                   "acudio": acudio, "equipo": equipo,
                   "temp_ext": round(temp_ext, 1) if temp_ext is not None else "", "temp_int": round(temp_int, 1) if temp_int is not None else "",
                   "semaforo": semaforo}

        def celda(fila, campo):
            i = columnas.get(campo)
            return fila[i] if i is not None and i < len(fila) else ""

        # mismo formato enviado otra vez (misma fecha, hora de inicio, tipo, estación y equipo): no se repite la fila
        clave = (_serial_fecha(fecha) if fecha else "", _serial_hora(hora_ini) if hora_ini else "", tipo_evento, estacion, equipo)
        datos = filas[fila_enc + 1:]
        for f in datos:
            hora_f = celda(f, "hora_ini")
            if (celda(f, "fecha"), round(hora_f, 6) if isinstance(hora_f, (int, float)) else hora_f,
                    celda(f, "tipo"), celda(f, "estacion"), celda(f, "equipo")) == clave:
                return "repetida", "Este formato ya estaba registrado en la bitácora; no se agregó otra fila."
        # siguiente renglón después del último con fecha (las demás columnas pueden traer fórmulas o listas ya preparadas)
        ultimo = max((fila_enc + 1 + i for i, f in enumerate(datos) if str(celda(f, "fecha")).strip()), default=fila_enc)
        renglon = ultimo + 2  # índice de lista -> número de renglón de Sheets
        cambios = [{"range": f"{rango}!{_letra_columna(i)}{renglon}", "values": [[valores[c]]]} for c, i in columnas.items()]
        hojas.values().batchUpdate(spreadsheetId=hoja_id, body={"valueInputOption": "USER_ENTERED", "data": cambios}).execute(num_retries=3)
        aviso = f" (no se encontraron las columnas: {', '.join(faltan_col)})" if faltan_col else ""
        return "ok", f"Registrado en la bitácora, pestaña «{nombre_pestaña}», renglón {renglon}{aviso}."
    except Exception as e:
        texto = str(e)
        if "invalid_scope" in texto or "insufficient" in texto.lower() or "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in texto:
            return "error", "Falta autorizar el permiso de hojas de cálculo: vuelve a generar el token con obtener_token_google.py."
        if "has not been used" in texto or "SERVICE_DISABLED" in texto:
            return "error", "La API de Google Sheets no está habilitada en el proyecto de Google Cloud."
        return "error", f"No se pudo registrar en la bitácora: {error_google(e)}"

def _letra_columna(indice):
    letras = ""
    indice += 1
    while indice:
        indice, resto = divmod(indice - 1, 26)
        letras = chr(65 + resto) + letras
    return letras

def mostrar_bitacora(resultado):
    estado, mensaje = resultado
    {"ok": st.success, "repetida": st.info, "omitida": st.info}.get(estado, st.warning)(("📒 " if estado == "ok" else "⚠️ ") + mensaje)

def _segmento_archivo(texto, vacio):
    """Parte del nombre sin caracteres no válidos en Windows, Drive o adjuntos de correo."""
    limpio = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", str(texto)).strip(" .-")
    return limpio or vacio

def error_google(e):
    """Mensaje de error breve: tipo, código HTTP y motivo, sin la URL de la petición ni datos de las credenciales."""
    estado = getattr(getattr(e, "resp", None), "status", None)
    motivo = getattr(e, "reason", None) or (e.args[0] if e.args and isinstance(e.args[0], str) else "")
    return type(e).__name__ + (f" (HTTP {estado})" if estado else "") + (f": {str(motivo)[:200]}" if motivo else "")

# ==========================================
# BORRADORES: SERIALIZACIÓN Y LIMPIEZA DEL FORMULARIO
# ==========================================
CLAVES_SELECTOR = ["k_tipo", "k_gas", "k_pm", "k_est"]
# Diagnóstico de equipos que están fuera de estación (descompuestos, en laboratorio). Por ahora solo PM Thermo.
TIPO_DIAG = "Diagnóstico de equipo (sin estación)"
# Formatos de la estación (no de un analizador): limpieza de la caseta y mantenimiento del aire acondicionado
TIPO_LIMP = "Limpieza de estación"
TIPO_AA = "Mantenimiento de aire acondicionado"
EQUIPOS_DIAG = ["Ozono (O3)", "Óxidos de Nitrógeno (NOx)", "Monóxido de Carbono (CO)", "Dióxido de Azufre (SO2)", "PM BAM", "PM Thermo"]
CLAVES_SIN_BORRADOR = set(CLAVES_SELECTOR + ["correo_borrador", "FormSubmitter"])
MUL_TOL_PUNTO = 0.025  # desviación máxima de cada punto de la multipunto respecto al valor del calibrador
PREFIJOS_SIN_BORRADOR = ("_", "up_", "desc_fot_", "quitar_")  # las fotos y sus descripciones se guardan aparte, en "fotos"
VERSION_BORRADOR = 2
# Opciones de versiones anteriores del formato que cambiaron de texto
MIGRAR_OPCIONES = {"Sí 🟢": "Sí", "No 🔴": "No", "Bueno 🟢": "Bueno", "Malo 🔴": "Malo"}

def _a_json(v):
    if isinstance(v, datetime.date): return {"__fecha__": v.isoformat()}
    if isinstance(v, datetime.time): return {"__hora__": v.strftime("%H:%M:%S")}
    return v

def _de_json(k, v, legado):
    if isinstance(v, dict):
        if "__fecha__" in v: return datetime.date.fromisoformat(v["__fecha__"])
        if "__hora__" in v: return datetime.time.fromisoformat(v["__hora__"])
        return None
    if isinstance(v, str):
        if k.startswith(("est_", "limp_", "reemp_")): return MIGRAR_OPCIONES.get(v, v)
        if legado:  # los borradores anteriores guardaban fechas y horas como texto
            if re.match(r'^\d{4}-\d{2}-\d{2}$', v):
                try: return datetime.datetime.strptime(v, '%Y-%m-%d').date()
                except ValueError: pass
            elif re.match(r'^\d{2}:\d{2}(:\d{2})?$', v):
                try: return datetime.time.fromisoformat(v)
                except ValueError: pass
    return v

def datos_para_borrador():
    datos = {}
    for k, v in st.session_state.items():
        if k in CLAVES_SIN_BORRADOR or k.startswith(PREFIJOS_SIN_BORRADOR): continue
        if isinstance(v, (str, int, float, bool, type(None), datetime.date, datetime.time)): datos[k] = _a_json(v)
    return {"__version__": VERSION_BORRADOR, "datos": datos}

def restaurar_borrador(vista):
    legado = vista.get("__version__") != VERSION_BORRADOR
    datos = vista if legado else vista.get("datos", {})
    for k, v in datos.items():
        if k in CLAVES_SIN_BORRADOR or k.startswith(PREFIJOS_SIN_BORRADOR): continue
        st.session_state[k] = _de_json(k, v, legado)

def limpiar_formulario():
    """Al cambiar tipo de servicio, equipo o parámetro se inicia un formulario nuevo para no mezclar datos de otro formato."""
    conservar = set(CLAVES_SELECTOR + ["correo_borrador", "k_quien"])
    for k in list(st.session_state.keys()):
        if k not in conservar and not k.startswith("_"):
            del st.session_state[k]
    reiniciar_fotos({})

CARPETA_BORRADORES = "Borradores"
TIPO_CARPETA = "application/vnd.google-apps.folder"

def _q(texto):
    """Escapa un texto para usarlo entre comillas en una consulta de Drive."""
    return str(texto).replace("\\", "\\\\").replace("'", "\\'")

def carpeta_drive(servicio, raiz, ruta):
    """Id de la subcarpeta raiz/ruta[0]/ruta[1]/...; crea las que falten. Solo ve carpetas creadas por esta app (permiso drive.file)."""
    padre = raiz
    for nombre in ruta:
        res = servicio.files().list(q=f"name='{_q(nombre)}' and '{padre}' in parents and mimeType='{TIPO_CARPETA}' and trashed=false",
                                    fields="files(id)").execute(num_retries=3).get("files", [])
        padre = res[0]["id"] if res else servicio.files().create(body={"name": nombre, "mimeType": TIPO_CARPETA, "parents": [padre]},
                                                                  fields="id").execute(num_retries=3)["id"]
    return padre

def buscar_borrador(servicio, raiz, nombre):
    """Busca el borrador en la carpeta Borradores y, por compatibilidad, en la carpeta principal (donde se guardaban antes)."""
    carpeta_b = carpeta_drive(servicio, raiz, [CARPETA_BORRADORES])
    res = servicio.files().list(q=f"name='{_q(nombre)}' and ('{carpeta_b}' in parents or '{raiz}' in parents) and trashed=false",
                                fields="files(id)").execute(num_retries=3)
    archivos = res.get('files', [])
    if not archivos: return None, {}, carpeta_b
    archivo_id = archivos[0]['id']
    contenido = servicio.files().get_media(fileId=archivo_id).execute(num_retries=3)
    return archivo_id, json.loads(contenido.decode('utf-8')), carpeta_b

# ==========================================
# FOTOS GUARDADAS CON EL BORRADOR (Drive: <carpeta principal>/Borradores/Fotos)
# ==========================================
CARPETA_FOTOS = "Fotos"

LADO_FOTO = 600  # px de la miniatura cuadrada: suficiente para ver detalles en el PDF sin hacerlo pesado

@st.cache_data(max_entries=200, show_spinner=False)
def procesar_foto(datos):
    """Valida la imagen, corrige la orientación EXIF y devuelve una miniatura JPEG cuadrada: la foto completa
    centrada sobre fondo blanco, sin deformarla ni recortarla. Lanza una excepción si el archivo no es una imagen válida."""
    with Image.open(io.BytesIO(datos)) as img:
        img.verify()  # detecta archivos dañados o que no son imagen
    with Image.open(io.BytesIO(datos)) as img:
        img.draft("RGB", (LADO_FOTO * 2, LADO_FOTO * 2))  # JPEG grandes: decodifica a menor resolución y ahorra memoria
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            fondo = Image.new("RGB", img.size, "white")
            fondo.paste(img, mask=img.getchannel("A"))
            img = fondo
        img = img.convert("RGB")
        img.thumbnail((LADO_FOTO, LADO_FOTO), Image.Resampling.LANCZOS)
        cuadro = ImageOps.pad(img, (LADO_FOTO, LADO_FOTO), color="white")
    buf = io.BytesIO()
    cuadro.save(buf, "JPEG", quality=72, optimize=True)
    return buf.getvalue()

@st.cache_data(max_entries=300, show_spinner=False)
def descargar_foto(archivo_id):
    """Bytes JPEG de una foto guardada en Drive (se descarga una sola vez y queda en caché)."""
    return build("drive", "v3", credentials=credenciales_google()).files().get_media(fileId=archivo_id).execute(num_retries=3)

def reiniciar_fotos(guardadas):
    """Deja como fotos guardadas las indicadas y vacía los selectores de archivos (cambiándoles la clave) para no duplicarlas."""
    st.session_state["_fotos_guardadas"] = guardadas
    st.session_state["_fotos_quitadas"] = []
    st.session_state["_ver_fotos"] = st.session_state.get("_ver_fotos", 0) + 1
    for k in [k for k in st.session_state.keys() if k.startswith("desc_fot_g_")]:
        del st.session_state[k]

def clave_uploader(prefijo):
    return f"up_{prefijo}__{st.session_state.get('_ver_fotos', 0)}"

def fotos_en_uploaders():
    """[(sección, archivo, descripción)] de las fotos que están en los selectores de archivos en este momento."""
    sufijo = f"__{st.session_state.get('_ver_fotos', 0)}"
    salida = []
    for k in list(st.session_state.keys()):
        if not (k.startswith("up_") and k.endswith(sufijo)) or not st.session_state[k]: continue
        prefijo = k[3:-len(sufijo)]
        valor = st.session_state[k]
        for foto in (valor if isinstance(valor, list) else [valor]):
            ident = getattr(foto, "file_id", None) or f"{foto.name}_{foto.size}"
            salida.append((prefijo, foto, st.session_state.get(f"desc_fot_{prefijo}_{ident}") or ""))
    return salida

def guardar_fotos(servicio, carpeta_b, correo, previas):
    """Sube a Drive las fotos nuevas y devuelve {sección: [{"id", "sha", "desc"}]} para el borrador.
    Conserva las ya guardadas (también las del borrador anterior aunque no se haya pulsado Cargar), actualiza sus
    descripciones y manda a la papelera de Drive solo las que se quitaron con el botón Quitar."""
    quitadas = set(st.session_state.get("_fotos_quitadas", []))
    resultado, invalidas = {}, []
    for fuente in (previas or {}, st.session_state.get("_fotos_guardadas", {})):
        for prefijo, lista in fuente.items():
            destino = resultado.setdefault(prefijo, [])
            for f in lista:
                if f["id"] not in quitadas and not any(g["id"] == f["id"] for g in destino):
                    destino.append(dict(f))
    for prefijo, lista in resultado.items():
        for f in lista:
            f["desc"] = st.session_state.get(f"desc_fot_g_{prefijo}_{f['id']}", f.get("desc", ""))
    nuevas = fotos_en_uploaders()
    carpeta_f = carpeta_drive(servicio, carpeta_b, [CARPETA_FOTOS]) if nuevas else None
    for prefijo, foto, desc in nuevas:
        try:
            datos = procesar_foto(foto.getvalue())
        except Exception:
            invalidas.append(foto.name)
            continue
        sha = hashlib.sha1(datos).hexdigest()
        lista = resultado.setdefault(prefijo, [])
        if any(f.get("sha") == sha for f in lista): continue  # la misma foto no se sube dos veces
        nombre = f"{re.sub(r'[^0-9A-Za-z.@_-]', '_', correo)}_{prefijo}_{sha[:12]}.jpg"
        # si un guardado anterior falló a medias, la foto ya puede estar en Drive: se reutiliza en vez de duplicarla
        existente = servicio.files().list(q=f"name='{_q(nombre)}' and '{carpeta_f}' in parents and trashed=false",
                                          fields="files(id)").execute(num_retries=3).get("files", [])
        archivo = existente[0] if existente else servicio.files().create(
            body={"name": nombre, "parents": [carpeta_f]}, media_body=MediaIoBaseUpload(io.BytesIO(datos), mimetype="image/jpeg"),
            fields="id").execute(num_retries=3)
        lista.append({"id": archivo["id"], "sha": sha, "desc": desc})
    for archivo_id in quitadas:  # la papelera de Drive las conserva 30 días
        try: servicio.files().update(fileId=archivo_id, body={"trashed": True}).execute(num_retries=3)
        except Exception: pass
    return {p: l for p, l in resultado.items() if l}, invalidas

def hay_cambios_en_fotos():
    """True si hay fotos nuevas, quitadas o descripciones editadas que aún no están guardadas en el borrador."""
    if fotos_en_uploaders() or st.session_state.get("_fotos_quitadas"):
        return True
    for prefijo, lista in st.session_state.get("_fotos_guardadas", {}).items():
        for f in lista:
            clave = f"desc_fot_g_{prefijo}_{f['id']}"
            if clave in st.session_state and st.session_state[clave] != f.get("desc", ""):
                return True
    return False

def guardar_borrador(correo, vista):
    """Guarda en Drive el formulario y sus fotos para la vista actual. Devuelve (fotos guardadas, imágenes inválidas)."""
    servicio = build("drive", "v3", credentials=credenciales_google())
    nombre_borrador = f"borrador_{correo}.json"
    archivo_id, dict_global, carpeta_b = buscar_borrador(servicio, secreto("drive_carpeta_id"), nombre_borrador)
    vista_previa = dict_global.get(vista)
    previas = vista_previa.get("fotos", {}) if isinstance(vista_previa, dict) and "__version__" in vista_previa else {}
    fotos, invalidas = guardar_fotos(servicio, carpeta_b, correo, previas)
    dict_global[vista] = {**datos_para_borrador(), "fotos": fotos}
    media = MediaIoBaseUpload(io.BytesIO(json.dumps(dict_global).encode('utf-8')), mimetype='application/json', resumable=True)
    if archivo_id:
        servicio.files().update(fileId=archivo_id, media_body=media).execute(num_retries=3)
    else:
        servicio.files().create(body={'name': nombre_borrador, 'parents': [carpeta_b]}, media_body=media).execute(num_retries=3)
    reiniciar_fotos(fotos)  # lo subido pasa a la galería de fotos guardadas
    return fotos, invalidas

def avisar_invalidas(invalidas):
    for nombre in invalidas:
        st.sidebar.warning(f"«{nombre}» no es una imagen válida y no se guardó.")

def quitar_foto(prefijo, archivo_id):
    guardadas = st.session_state.get("_fotos_guardadas", {})
    guardadas[prefijo] = [f for f in guardadas.get(prefijo, []) if f["id"] != archivo_id]
    st.session_state.setdefault("_fotos_quitadas", []).append(archivo_id)

# ==========================================
# PANEL LATERAL: GUARDAR/CARGAR PROGRESO (CROSS-DEVICE)
# ==========================================
st.sidebar.markdown("### 💾 Progreso en la Nube")
st.sidebar.caption("¿Empezaste en el celular? Ingresa tu correo, guarda tu avance, y cárgalo en tu computadora para continuar.\n**Las fotos y sus descripciones también se guardan.**")
correo_borrador = st.sidebar.text_input("Tu Correo Electrónico:", key="correo_borrador", placeholder="tecnico@jalisco.gob.mx")

v_tipo = st.session_state.get('k_tipo', 'Selecciona una opción...')
v_est = st.session_state.get('k_est', 'Selecciona una opción...')
v_gas = st.session_state.get('k_gas', 'Ozono (O3)')
v_pm = st.session_state.get('k_pm', 'N/A')
# en un diagnóstico el equipo no tiene estación: el borrador se identifica por su número de serie
es_diag_vista = v_tipo == TIPO_DIAG
v_id = (st.session_state.get("dx_ns") or "").strip() if es_diag_vista else v_est
falta_id = not v_id if es_diag_vista else v_est == "Selecciona una opción..."
v_donde = f"el equipo N/S {v_id}" if es_diag_vista else v_est
aviso_id = "Escribe el N/S del equipo en la ventana principal primero." if es_diag_vista else "Selecciona una Estación en la ventana principal primero."
vista_actual = f"{v_tipo}_{v_id}_{v_gas}_{v_pm}"

col_btn1, col_btn2 = st.sidebar.columns(2)
if col_btn1.button("📥 Guardar", use_container_width=True):
    if not correo_borrador:
        st.sidebar.error("Ingresa un correo.")
    elif falta_id:
        st.sidebar.error(aviso_id)
    elif secrets_faltantes():
        st.sidebar.error("Faltan credenciales de Google en Secrets.")
    else:
        try:
            with st.spinner("Guardando vista actual..."):
                fotos_guardadas, invalidas = guardar_borrador(correo_borrador.strip(), vista_actual)
            avisar_invalidas(invalidas)
            total_fotos = sum(len(l) for l in fotos_guardadas.values())
            st.sidebar.success(f"✅ Guardado: {v_gas} en {v_donde}" + (f", con {total_fotos} foto(s)." if total_fotos else "."))
        except Exception as e:
            st.sidebar.error(f"Error al guardar: {error_google(e)}")

if col_btn2.button("📤 Cargar", use_container_width=True):
    if not correo_borrador:
        st.sidebar.error("Ingresa un correo.")
    elif falta_id:
        st.sidebar.error(aviso_id)
    elif secrets_faltantes():
        st.sidebar.error("Faltan credenciales de Google en Secrets.")
    else:
        dict_global = None
        try:
            with st.spinner("Cargando..."):
                servicio = build("drive", "v3", credentials=credenciales_google())
                archivo_id, dict_global, _ = buscar_borrador(servicio, secreto("drive_carpeta_id"), f"borrador_{correo_borrador.strip()}.json")
        except Exception as e:
            st.sidebar.error(f"Error al cargar: {error_google(e)}")
        if dict_global is not None:
            if not archivo_id:
                st.sidebar.warning("No se encontró ningún borrador para este correo.")
            elif vista_actual in dict_global:
                vista = dict_global[vista_actual]
                restaurar_borrador(vista)
                reiniciar_fotos(vista.get("fotos", {}) if "__version__" in vista else {})
                st.rerun()
            else:
                st.sidebar.warning(f"No hay datos guardados para {v_gas} en {v_donde}.")

# Guardado automático: al subir, quitar o describir una foto se guarda el borrador (con sus fotos) sin pulsar Guardar,
# para que no se pierdan si se recarga la página o se cierra la sesión. Tras un error espera un minuto antes de reintentar.
puede_autoguardar = bool((correo_borrador or "").strip()) and not falta_id and not secrets_faltantes()
if puede_autoguardar and time.time() - st.session_state.get("_fallo_autoguardado", 0) > 60 and hay_cambios_en_fotos():
    try:
        with st.spinner("Guardando fotos en tu borrador..."):
            fotos_auto, invalidas = guardar_borrador(correo_borrador.strip(), vista_actual)
        avisar_invalidas(invalidas)
        st.toast(f"📷 Fotos guardadas en tu borrador ({sum(len(l) for l in fotos_auto.values())}).")
    except Exception as e:
        st.session_state["_fallo_autoguardado"] = time.time()
        st.sidebar.warning(f"No se pudieron guardar las fotos automáticamente ({error_google(e)}). Pulsa 📥 Guardar para intentarlo de nuevo.")

# ==========================================
# ASISTENTE DE DUDAS (SISTEMA EXPERTO) Y PANEL DE COORDINACIÓN
# ==========================================
CARPETA_ASISTENTE = "Asistente"
ARCHIVO_CONOCIMIENTO = "conocimiento.json"  # lo que la coordinación agrega, edita o elimina de la base del asistente
ARCHIVO_PENDIENTES = "preguntas_pendientes.json"  # preguntas que el asistente no supo responder
CARPETAS_NO_REPORTES = {CARPETA_BORRADORES, CARPETA_ASISTENTE}
# Los reportes se separan por tipo de trabajo: <raíz>/Mantenimiento Externo <año>/<Estación>/<Equipo>,
# <raíz>/SIMAJ/<Estación>/<Equipo> (calibraciones, limpieza y aire acondicionado) y <raíz>/Diagnósticos/<Equipo>.
CARPETA_SIMAJ = "SIMAJ"
CARPETA_DIAGNOSTICOS = "Diagnósticos"

def carpeta_externo(año):
    return f"Mantenimiento Externo {año}"

def leer_json_drive(servicio, nombre, vacio):
    """(id, contenido) de un JSON de la carpeta Asistente; (None, vacio) si todavía no existe."""
    carpeta = carpeta_drive(servicio, secreto("drive_carpeta_id"), [CARPETA_ASISTENTE])
    res = servicio.files().list(q=f"name='{_q(nombre)}' and '{carpeta}' in parents and trashed=false",
                                fields="files(id)").execute(num_retries=3).get("files", [])
    if not res:
        return None, vacio
    return res[0]["id"], json.loads(servicio.files().get_media(fileId=res[0]["id"]).execute(num_retries=3).decode("utf-8"))

def escribir_json_drive(servicio, nombre, contenido, archivo_id):
    media = MediaIoBaseUpload(io.BytesIO(json.dumps(contenido, ensure_ascii=False).encode("utf-8")), mimetype="application/json")
    if archivo_id:
        servicio.files().update(fileId=archivo_id, media_body=media).execute(num_retries=3)
    else:
        carpeta = carpeta_drive(servicio, secreto("drive_carpeta_id"), [CARPETA_ASISTENTE])
        servicio.files().create(body={"name": nombre, "parents": [carpeta]}, media_body=media).execute(num_retries=3)

@st.cache_data(ttl=120, show_spinner=False)
def conocimiento_drive():
    try:
        return leer_json_drive(build("drive", "v3", credentials=credenciales_google()), ARCHIVO_CONOCIMIENTO, {})[1]
    except Exception:
        return {}  # sin Drive el asistente sigue respondiendo con la base inicial

def base_asistente():
    return asistente.combinar_base({} if secrets_faltantes() else conocimiento_drive())

def registrar_pendiente(pregunta, motivo, respuesta_mostrada=""):
    """Guarda en Drive una pregunta que el asistente no resolvió, para que la coordinación la conteste."""
    if secrets_faltantes():
        return False
    try:
        servicio = build("drive", "v3", credentials=credenciales_google())
        archivo_id, pendientes = leer_json_drive(servicio, ARCHIVO_PENDIENTES, [])
        if any(asistente.normalizar(p["pregunta"]) == asistente.normalizar(pregunta) for p in pendientes):
            return True  # ya estaba registrada
        pendientes.append({"pregunta": pregunta.strip(), "motivo": motivo, "respuesta_mostrada": respuesta_mostrada,
                           "fecha": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                           "correo": (st.session_state.get("correo_borrador") or "").strip()})
        escribir_json_drive(servicio, ARCHIVO_PENDIENTES, pendientes, archivo_id)
        return True
    except Exception:
        return False

st.sidebar.divider()
st.sidebar.markdown("### 💬 ¿Dudas con el formato?")
pregunta_asist = st.sidebar.text_input("Escribe tu pregunta", key="_asist_pregunta", placeholder="Ej. ¿Qué hago si sale NO CUMPLE?")
if (pregunta_asist or "").strip():
    resultados_asist = asistente.buscar(pregunta_asist, base_asistente())
    registradas = st.session_state.setdefault("_asist_registradas", [])
    if resultados_asist and resultados_asist[0][0] >= asistente.UMBRAL_CONFIANZA:
        mejor = resultados_asist[0][1]
        st.sidebar.markdown(f"**{mejor['pregunta']}**")
        st.sidebar.info(mejor["respuesta"])
        otras = [e for s, e in resultados_asist[1:] if s >= asistente.UMBRAL_CONFIANZA]
        if otras:
            st.sidebar.caption("También te puede servir: " + " · ".join(f"«{e['pregunta']}»" for e in otras))
        if st.sidebar.button("👎 No resolvió mi duda", key="_asist_no_sirvio"):
            ok_reg = pregunta_asist in registradas or registrar_pendiente(pregunta_asist, "No le sirvió la respuesta", mejor["id"])
            if ok_reg and pregunta_asist not in registradas:
                registradas.append(pregunta_asist)
            st.sidebar.success("Gracias. La coordinación revisará tu pregunta. Mientras, pregunta en el grupo de WhatsApp.")
    else:
        if pregunta_asist not in registradas and registrar_pendiente(pregunta_asist, "Sin respuesta"):
            registradas.append(pregunta_asist)
        st.sidebar.warning("Todavía no sé responder eso. Ya quedó registrada para que la coordinación agregue la respuesta. "
                           "Mientras, pregunta en el grupo de WhatsApp de Mantenimiento SIMAJ.")

# ---------- Panel de coordinación (protegido con la clave de los Secrets) ----------
def clave_valida(clave):
    try:
        esperada = secreto("clave_coordinacion")
    except Exception:
        esperada = None
    return bool(esperada) and hmac.compare_digest(str(clave), str(esperada))

st.sidebar.divider()
st.sidebar.markdown("### 🔒 Coordinación")
if not st.session_state.get("_coord_ok"):
    clave_coord = st.sidebar.text_input("Clave de coordinación", type="password", key="_coord_clave")
    if clave_coord:
        if clave_valida(clave_coord):
            st.session_state["_coord_ok"] = True
            st.rerun()
        else:
            st.sidebar.error("Clave incorrecta.")
else:
    def salir_coordinacion():
        st.session_state["_coord_ok"] = False
        st.session_state["_coord_panel"] = False

    st.sidebar.toggle("Abrir panel de coordinación", key="_coord_panel")
    st.sidebar.button("Cerrar sesión de coordinación", key="_coord_salir", on_click=salir_coordinacion)

@st.cache_data(ttl=300, show_spinner="Buscando reportes en Drive...")
def listar_reportes(raiz):
    """Reportes guardados por la app en cualquier subcarpeta: <raíz>/[Tipo]/<Estación o Diagnósticos>/<Equipo>/archivo."""
    servicio = build("drive", "v3", credentials=credenciales_google())

    def hijos(padre):
        salida, token = [], None
        while True:
            r = servicio.files().list(q=f"'{padre}' in parents and trashed=false", pageSize=1000, pageToken=token,
                                      fields="nextPageToken, files(id,name,mimeType,webViewLink,createdTime)").execute(num_retries=3)
            salida += r.get("files", [])
            token = r.get("nextPageToken")
            if not token:
                return salida

    reportes = []

    def recorrer(carpeta_id, ruta):
        for f in hijos(carpeta_id):
            if f["mimeType"] == TIPO_CARPETA:
                if ruta or f["name"] not in CARPETAS_NO_REPORTES:
                    recorrer(f["id"], ruta + [f["name"]])
            elif len(ruta) >= 2:  # los archivos sueltos en la raíz o en una carpeta de primer nivel no son reportes
                tipo = ruta[0] if len(ruta) >= 3 else (CARPETA_DIAGNOSTICOS if ruta[0] == CARPETA_DIAGNOSTICOS else "Sin clasificar")
                reportes.append({"Fecha": f["name"][:10].replace(".", "-") if re.match(r"^\d{4}\.\d{2}\.\d{2}", f["name"]) else "",
                                 "Tipo": tipo, "Estación / carpeta": ruta[-2], "Equipo": ruta[-1], "Archivo": f["name"],
                                 "Abrir": f.get("webViewLink", ""), "id": f["id"]})

    recorrer(raiz, [])
    return sorted(reportes, key=lambda r: (r["Fecha"], r["Archivo"]), reverse=True)

def descargar_archivo_drive(archivo_id):
    return build("drive", "v3", credentials=credenciales_google()).files().get_media(fileId=archivo_id).execute(num_retries=3)

def panel_coordinacion():
    st.title("Panel de coordinación")
    if secrets_faltantes():
        st.error("Faltan las credenciales de Google en Secrets; el panel necesita Drive.")
        return
    tab_hist, tab_asist = st.tabs(["📚 Historial de reportes", "🧠 Entrenar asistente"])

    with tab_hist:
        c_act, _ = st.columns([1, 4])
        if c_act.button("🔄 Actualizar lista", key="_coord_actualizar"):
            listar_reportes.clear()
        try:
            reportes = listar_reportes(secreto("drive_carpeta_id"))
        except Exception as e:
            st.error(f"No se pudo leer Drive: {error_google(e)}")
            reportes = []
        c0, c1, c2, c3 = st.columns(4)
        f_tipo = c0.selectbox("Tipo", ["Todos"] + sorted({r["Tipo"] for r in reportes}), key="_coord_f_tipo")
        de_tipo = [r for r in reportes if f_tipo in ("Todos", r["Tipo"])]
        carpetas = ["Todas"] + sorted({r["Estación / carpeta"] for r in de_tipo})
        f_carpeta = c1.selectbox("Estación / carpeta", carpetas, key="_coord_f_carpeta")
        equipos_h = ["Todos"] + sorted({r["Equipo"] for r in de_tipo if f_carpeta in ("Todas", r["Estación / carpeta"])})
        f_equipo = c2.selectbox("Equipo", equipos_h, key="_coord_f_equipo")
        f_texto = c3.text_input("Buscar en el nombre (N/S, fecha, PROV...)", key="_coord_f_texto")
        filtrados = [r for r in de_tipo if f_carpeta in ("Todas", r["Estación / carpeta"]) and f_equipo in ("Todos", r["Equipo"])
                     and asistente.normalizar(f_texto) in asistente.normalizar(r["Archivo"])]
        st.caption(f"{len(filtrados)} de {len(reportes)} reportes guardados por la app.")
        if filtrados:
            st.dataframe(pd.DataFrame(filtrados).drop(columns=["id"]), hide_index=True, use_container_width=True,
                         column_config={"Abrir": st.column_config.LinkColumn("Abrir", display_text="Abrir en Drive")})
            elegido = st.selectbox("Descargar un reporte", [r["Archivo"] for r in filtrados], key="_coord_descargar")
            r_sel = next(r for r in filtrados if r["Archivo"] == elegido)
            st.download_button("⬇️ Descargar", data=lambda fid=r_sel["id"]: descargar_archivo_drive(fid), file_name=r_sel["Archivo"],
                               mime="application/pdf" if r_sel["Archivo"].lower().endswith(".pdf") else None, on_click="ignore",
                               key="_coord_btn_descargar")

    with tab_asist:
        servicio = build("drive", "v3", credentials=credenciales_google())
        id_conoc, conoc = leer_json_drive(servicio, ARCHIVO_CONOCIMIENTO, {})
        conoc.setdefault("agregadas", []); conoc.setdefault("eliminadas", [])
        id_pend, pendientes = leer_json_drive(servicio, ARCHIVO_PENDIENTES, [])

        def guardar_conocimiento():
            escribir_json_drive(servicio, ARCHIVO_CONOCIMIENTO, conoc, id_conoc)
            conocimiento_drive.clear()

        def poner_entrada(entrada):
            conoc["agregadas"] = [e for e in conoc["agregadas"] if e["id"] != entrada["id"]] + [entrada]
            conoc["eliminadas"] = [i for i in conoc["eliminadas"] if i != entrada["id"]]

        st.subheader(f"Preguntas sin responder ({len(pendientes)})")
        if not pendientes:
            st.caption("No hay preguntas pendientes.")
        for i, p in enumerate(pendientes):
            with st.form(f"_coord_pend_{i}"):
                st.markdown(f"**«{p['pregunta']}»** · {p.get('fecha', '')} · {p.get('motivo', '')}" + (f" · {p['correo']}" if p.get("correo") else ""))
                resp = st.text_area("Respuesta", key=f"_coord_pend_resp_{i}")
                claves = st.text_input("Otras palabras con que lo preguntarían (opcional)", key=f"_coord_pend_claves_{i}")
                b1, b2 = st.columns(2)
                if b1.form_submit_button("💾 Guardar respuesta") and resp.strip():
                    poner_entrada({"id": f"c_{int(time.time() * 1000)}", "pregunta": p["pregunta"], "claves": claves, "respuesta": resp.strip()})
                    guardar_conocimiento()
                    escribir_json_drive(servicio, ARCHIVO_PENDIENTES, [x for j, x in enumerate(pendientes) if j != i], id_pend)
                    st.rerun()
                if b2.form_submit_button("🗑️ Descartar"):
                    escribir_json_drive(servicio, ARCHIVO_PENDIENTES, [x for j, x in enumerate(pendientes) if j != i], id_pend)
                    st.rerun()

        st.subheader("Agregar una pregunta nueva")
        with st.form("_coord_nueva", clear_on_submit=True):
            n_preg = st.text_input("Pregunta")
            n_claves = st.text_input("Otras palabras con que lo preguntarían (opcional)")
            n_resp = st.text_area("Respuesta")
            if st.form_submit_button("➕ Agregar") and n_preg.strip() and n_resp.strip():
                poner_entrada({"id": f"c_{int(time.time() * 1000)}", "pregunta": n_preg.strip(), "claves": n_claves, "respuesta": n_resp.strip()})
                guardar_conocimiento()
                st.rerun()

        base_actual = asistente.combinar_base(conoc)
        st.subheader(f"Base de conocimiento ({len(base_actual)} preguntas)")
        st.caption("Edita o elimina las respuestas. Los cambios aplican de inmediato para todos.")
        for e in base_actual:
            with st.expander(e["pregunta"]):
                with st.form(f"_coord_edit_{e['id']}"):
                    preg = st.text_input("Pregunta", value=e["pregunta"])
                    claves = st.text_input("Palabras clave", value=e.get("claves", ""))
                    resp = st.text_area("Respuesta", value=e["respuesta"], height=140)
                    b1, b2 = st.columns(2)
                    if b1.form_submit_button("💾 Guardar cambios"):
                        poner_entrada({"id": e["id"], "pregunta": preg.strip(), "claves": claves, "respuesta": resp.strip()})
                        guardar_conocimiento()
                        st.rerun()
                    if b2.form_submit_button("🗑️ Eliminar"):
                        conoc["agregadas"] = [x for x in conoc["agregadas"] if x["id"] != e["id"]]
                        conoc["eliminadas"] = sorted(set(conoc["eliminadas"]) | {e["id"]})
                        guardar_conocimiento()
                        st.rerun()

if st.session_state.get("_coord_ok") and st.session_state.get("_coord_panel"):
    panel_coordinacion()
    st.stop()  # mientras el panel está abierto no se muestra el formulario

# ==========================================
# BASES DE DATOS DE EQUIPOS Y SERIES
# ==========================================
# Inventario por estación tomado de la hoja «Estatus Mantenimiento» y de los movimientos registrados en la bitácora.
# Cada estación tiene todos los equipos; si no hay N/S registrado se deja vacío y el técnico lo escribe en el formato.
# Al instalar, retirar o mover un equipo entre estaciones hay que actualizar aquí su fila.
ESTACIONES = ["Pintas", "Santa Fe", "Miravalle", "Centro", "Country", "Atemajac", "Oblatos", "Santa Margarita",
              "Vallarta", "Loma Dorada", "Águilas", "Santa Anita", "Tlaquepaque"]

# Gases: estación -> (fabricante, modelo, N/S). Las estaciones que no aparecen usan el modelo genérico y N/S vacío.
INVENTARIO_GASES = {
    "Ozono (O3)": {e: ("ACOEM", "Serinus 10", ns) for e, ns in {
        "Pintas": "24-0305", "Santa Fe": "24-0307", "Miravalle": "24-0302", "Centro": "23-1564", "Country": "23-2319",
        "Atemajac": "24-0385", "Oblatos": "24-0766", "Santa Margarita": "24-0387", "Vallarta": "24-0388",
        "Loma Dorada": "24-0941", "Águilas": "24-0768", "Santa Anita": "24-0333", "Tlaquepaque": "24-0948"}.items()},
    "Óxidos de Nitrógeno (NOx)": {e: ("ACOEM", "Serinus 40", ns) for e, ns in {
        "Pintas": "24-0179", "Santa Fe": "24-0579", "Miravalle": "24-0587", "Centro": "24-0595", "Country": "23-2360",
        "Atemajac": "24-0705", "Oblatos": "24-0710", "Santa Margarita": "24-0570", "Vallarta": "24-0592",
        "Loma Dorada": "24-0709", "Águilas": "24-0594", "Santa Anita": "24-0182", "Tlaquepaque": "24-0700"}.items()},
    "Monóxido de Carbono (CO)": {
        "Pintas": ("ACOEM", "Serinus 30", "24-1119"), "Santa Fe": ("ACOEM", "Serinus 30", "24-1120"),
        "Miravalle": ("ACOEM", "Serinus 30", "24-0169"), "Centro": ("ACOEM", "Serinus 30", "24-0152"),
        "Country": ("ACOEM", "Serinus 30", "24-0151"), "Atemajac": ("ACOEM", "Serinus 30", "24-0146"),
        "Oblatos": ("ACOEM", "Serinus 30", "24-1121"), "Santa Margarita": ("ACOEM", "Serinus 30", "24-0399"),
        "Vallarta": ("ECOTECH", "Serinus 30", "17-1767"),  # retirado a COM el 15/07/2026 para reparación
        "Loma Dorada": ("ACOEM", "Serinus 30", "24-1122"), "Águilas": ("ACOEM", "ML9830", "155"),
        "Santa Anita": ("ACOEM", "Serinus 30", "24-0395"),
        "Tlaquepaque": ("ECOTECH", "", "12-1773")},  # retirado a COM el 29/07/2026
    "Dióxido de Azufre (SO2)": {
        "Pintas": ("ACOEM", "Serinus 50", "23-1538"),  # llegó de Miravalle el 22/10/2026
        "Santa Fe": ("ECOTECH", "EC9850B", "12-1774"),  # retirado el 28/07/2026
        "Miravalle": ("ECOTECH", "Serinus 50", "17-1764"),  # llegó de Pintas el 22/10/2026
        "Centro": ("ECOTECH", "Serinus 50", "17-1762"), "Country": ("ECOTECH", "", "08-1578"),
        "Oblatos": ("ECOTECH", "Serinus 50", "17-1765"),
        "Vallarta": ("ECOTECH", "ML9850", "229"),  # retirado a COM el 15/07/2026
        "Tlaquepaque": ("ECOTECH", "Serinus 50", "17-1763")},
}
# Partículas: estación -> (tipo de monitor, N/S)
INVENTARIO_PM = {
    "PM10": {"Pintas": ("PM Thermo", "CM17461024"), "Santa Fe": ("PM BAM", "DN16867"), "Miravalle": ("PM BAM", "DN16862"),
             "Centro": ("PM BAM", "DN17077"), "Country": ("PM BAM", "G3448"),
             "Atemajac": ("PM Thermo", ""),  # instalado el 11/11/2026, falta registrar su N/S
             "Oblatos": ("PM Thermo", "5014i203271301"),  # instalado el 11/11/2026
             "Santa Margarita": ("PM BAM", "EN12458"), "Vallarta": ("PM Thermo", "5014i203241211"),
             "Loma Dorada": ("PM Thermo", "5014i203171211"), "Águilas": ("PM BAM", "EN12457"),
             "Santa Anita": ("PM BAM", "EN12289"),
             "Tlaquepaque": ("PM Thermo", "CM18091003")},  # en COM por mantenimiento desde el 02/12/2026
    "PM2.5": {"Pintas": ("PM Thermo", "5014i203251211"), "Santa Fe": ("PM BAM", "DN17069"), "Miravalle": ("PM BAM", "DN17070"),
              "Centro": ("PM BAM", "DN16864"), "Country": ("PM BAM", "N14028"),
              "Atemajac": ("PM Thermo", "CM18091002"),  # reinstalado el 11/11/2026, verificar N/S
              "Oblatos": ("PM Thermo", "CM18091001"),  # instalado el 11/11/2026
              "Santa Margarita": ("PM BAM", "EN12282"),  # en COM desde el 16/07/2026
              "Vallarta": ("PM Thermo", "5014i203131210"), "Loma Dorada": ("PM Thermo", ""),
              "Águilas": ("PM BAM", "EN12462"), "Santa Anita": ("PM BAM", "EN12291"),
              "Tlaquepaque": ("PM Thermo", "5014i203301301")},  # en COM desde el 29/07/2026
}
FAB_PM = {"PM BAM": ("Met One", "BAM 1020"), "PM Thermo": ("Thermo Fisher", "5014i")}

def equipo_inventario(gas, pm, estacion):
    """(fabricante, modelo, N/S, nota) del equipo registrado en la estación; N/S vacío si no hay registro."""
    if gas in INVENTARIO_GASES:
        fab, mod, ns = INVENTARIO_GASES[gas].get(estacion, ("", "", ""))
        return fab, mod, ns, ""
    tipo, ns = INVENTARIO_PM.get(pm, {}).get(estacion, (gas, ""))
    fab, mod = FAB_PM.get(gas, ("", ""))
    if tipo != gas and ns:  # p. ej. se elige BAM pero en la estación está registrado un Thermo
        return fab, mod, "", (f"En el inventario esta estación tiene un {tipo.replace('PM ', '')} {pm} con N/S {ns}. "
                              "Escribe el N/S del equipo que calibras.")
    return fab, mod, ns, ""

ESTACIONES_TODAS = sorted(ESTACIONES)
ABREV_ESTACION = {
    "Pintas": "PIN", "Santa Fe": "SFE", "Miravalle": "MIR", "Centro": "CEN",
    "Country": "CTY", "Atemajac": "ATM", "Oblatos": "OBL", "Santa Margarita": "SGM",
    "Vallarta": "VAL", "Loma Dorada": "LDO", "Águilas": "AGU", "Santa Anita": "SAN",
    "Tlaquepaque": "TLA"
}

# ==========================================
# MENÚ SUPERIOR HORIZONTAL Y LOGO
# ==========================================
st.write("<br>", unsafe_allow_html=True)
# Los selectores van en contenedores con clave para ocultarlos al imprimir y mostrar en su lugar un resumen legible
with st.container(key="selector_servicio"):
    st.markdown("#### Selecciona el Tipo de Servicio:")
    tipo_servicio = st.radio("Selecciona el Tipo de Servicio:", ["Selecciona una opción...", "SIMAJ", "Mantenimiento Externo", TIPO_DIAG, TIPO_LIMP, TIPO_AA], horizontal=True,
                             key="k_tipo", label_visibility="collapsed", on_change=limpiar_formulario)
    es_externo = (tipo_servicio == "Mantenimiento Externo")
    es_diagnostico = (tipo_servicio == TIPO_DIAG)
    es_formato_estacion = tipo_servicio in (TIPO_LIMP, TIPO_AA)

    if tipo_servicio == "Selecciona una opción...":
        st.warning("⚠️ Selecciona el tipo de mantenimiento para habilitar el formato.")
        st.stop()

    # Quién realiza el mantenimiento externo o el diagnóstico (obligatorio); se agrega al nombre del archivo y al asunto del correo
    if es_externo or es_diagnostico:
        trabajo = "el diagnóstico" if es_diagnostico else "el mantenimiento"
        quien_externo = st.radio(f"¿Quién realiza {trabajo}?", ["Selecciona una opción...", "Proveedor", "SIMAJ"], horizontal=True, key="k_quien")
        if quien_externo == "Selecciona una opción...":
            st.warning(f"⚠️ Selecciona si {trabajo} lo realiza un Proveedor o SIMAJ para habilitar el formato.")
            st.stop()
        origen_archivo = "PROV" if quien_externo == "Proveedor" else "SIMAJ"
    else:
        quien_externo = "SIMAJ"
        origen_archivo = "SIMAJ"
    st.caption("Cambiar el tipo de servicio, el equipo o el parámetro inicia un formato nuevo. Guarda tu avance antes de cambiar.")
es_proveedor = (es_externo or es_diagnostico) and quien_externo == "Proveedor"
# fotos de evidencia: en mantenimiento externo y en diagnóstico
con_fotos = es_externo or es_diagnostico
# datos predeterminados de SIMAJ (calibradores, técnico, revisor): no se llenan cuando el trabajo es externo o de un proveedor
sin_predeterminados = es_externo or es_proveedor

st.divider()

col_logo, col_menu = st.columns([1, 2.5], gap="large")
with col_logo:
    if os.path.exists("simaj.png"): st.image("simaj.png", width=250)
    else: st.markdown("<h1 style='color:#00B2A9;'>SIMAJ</h1>", unsafe_allow_html=True)

if es_formato_estacion:
    gas_sel, pm_tipo = "", "N/A"
    st.markdown(f"<div class='resumen-servicio'><b>Tipo de formato:</b> {tipo_servicio}</div>", unsafe_allow_html=True)
else:
    with col_menu, st.container(key="selector_equipo"):
        opciones_equipo = EQUIPOS_DIAG if es_diagnostico else ["Ozono (O3)", "Óxidos de Nitrógeno (NOx)", "Monóxido de Carbono (CO)", "Dióxido de Azufre (SO2)", "PM BAM", "PM Thermo"]
        if st.session_state.get("k_gas") not in opciones_equipo:
            st.session_state["k_gas"] = opciones_equipo[0]
        st.markdown("#### Selecciona el Equipo a Diagnosticar:" if es_diagnostico else "#### Selecciona el Equipo a Calibrar:")
        gas_sel = st.radio("Selecciona el Equipo:", opciones_equipo,
                           horizontal=True, label_visibility="collapsed", key="k_gas", on_change=limpiar_formulario)
        pm_tipo = "N/A"
        if gas_sel in ["PM BAM", "PM Thermo"]:
            pm_tipo = st.radio("Selecciona el Parámetro de Partículas:", ["PM10", "PM2.5"], horizontal=True, key="k_pm", on_change=limpiar_formulario)

    texto_servicio = tipo_servicio + (f" (realizado por: {quien_externo})" if es_externo or es_diagnostico else "")
    texto_equipo = gas_sel if pm_tipo == "N/A" else f"{gas_sel} ({pm_tipo})"
    st.markdown(f"<div class='resumen-servicio'><b>Tipo de servicio:</b> {texto_servicio} &nbsp;|&nbsp; <b>Equipo:</b> {texto_equipo}</div>", unsafe_allow_html=True)

st.divider()
datos_resumen = {}
es_gas = gas_sel in ["Ozono (O3)", "Óxidos de Nitrógeno (NOx)", "Monóxido de Carbono (CO)", "Dióxido de Azufre (SO2)"]
es_bam = gas_sel == "PM BAM"
es_thermo = gas_sel == "PM Thermo"
es_particulas = es_bam or es_thermo

flujo_ideal_vol = 0 
flujo_rango = None  # (mínimo, máximo) en cc/min cuando el criterio es un rango y no ± % del ideal

if gas_sel == "Ozono (O3)": 
    modelo_analizador = "Serinus 10"
    flujo_ideal_vol = 500; flujo_tol = 0.025; cero_tol = 0.003; puntos_multipunto = [0.400, 0.300, 0.200, 0.100, 0.0]; span_gen_default = 0.400
elif gas_sel == "Óxidos de Nitrógeno (NOx)": 
    modelo_analizador = "Serinus 40"
    # Serinus 40: el flujo volumétrico debe quedar entre 600 y 700 cc/min (criterio SIMAJ)
    flujo_ideal_vol = 615; flujo_rango = (600.0, 700.0); flujo_tol = 0.05; cero_tol = 0.003; puntos_multipunto = [0.400, 0.300, 0.200, 0.100, 0.0]; span_gen_default = 0.400
elif gas_sel == "Monóxido de Carbono (CO)": 
    modelo_analizador = "Serinus 30"
    flujo_ideal_vol = 1000; flujo_tol = 0.025; cero_tol = 0.5; puntos_multipunto = [40.0, 30.0, 20.0, 10.0, 0.0]; span_gen_default = 40.0
elif gas_sel == "Dióxido de Azufre (SO2)": 
    modelo_analizador = "Serinus 50"
    flujo_ideal_vol = 700; 
    flujo_tol = 0.025; cero_tol = 0.003; puntos_multipunto = [0.400, 0.300, 0.200, 0.100, 0.0]; span_gen_default = 0.400
elif es_bam or es_thermo:
    modelo_analizador = "BAM 1020" if es_bam else "5014i"

# Valores por defecto para mantenimiento externo
fab_cal1_def = "" if sin_predeterminados else "Bios International Corp"
mod_cal1_def = "" if sin_predeterminados else "Definer 220 M"
lab_cal1_def = "" if sin_predeterminados else "COMEXSA"
tec_cal1_def = "" if sin_predeterminados else "Lizeth Morales"
cert_cal1_def = "" if sin_predeterminados else "E13496529 Flujo"
fab_cal2_def = "" if sin_predeterminados else "ACOEM"
mod_cal2_def = "" if sin_predeterminados else "Serinus Cal 3000"
lab_cal2_def = "" if sin_predeterminados else "INECC"
tec_cal2_def = "" if sin_predeterminados else "Humberto Bustamante"

tec_empresa_def = "" if sin_predeterminados else "Secretaría de Medio Ambiente y Desarrollo Territorial"
tec_nombre_def = "" if sin_predeterminados else "Jaudiel Alejandro Jaime Lomelí"
sup_nombre_def = "" if sin_predeterminados else "Beatriz Rodriguez Perez"
sup_empresa_def = "" if sin_predeterminados else "Desarrollo Territorial"
# Las fechas de certificado corresponden a los calibradores de SIMAJ; en mantenimiento externo se capturan
fecha_cal_pm_def = None if sin_predeterminados else datetime.date(2026, 1, 20)
fecha_cal1_def = None if sin_predeterminados else datetime.date(2026, 6, 20)
fecha_cal2_def = None if sin_predeterminados else datetime.date(2026, 8, 8)
# Solo un proveedor externo lleva "empresa"; si el servicio lo hace SIMAJ el dato es la institución
etq_empresa_tec = "Empresa proveedora" if es_proveedor else "Institución"

# ==========================================
# ENCABEZADO
# ==========================================
if tipo_servicio == TIPO_LIMP:
    titulo_formato, subtitulo_formato = "REPORTE DE LIMPIEZA DE ESTACIÓN", "Estación de monitoreo - Limpieza de caseta y exteriores"
elif tipo_servicio == TIPO_AA:
    titulo_formato, subtitulo_formato = "REPORTE DE MANTENIMIENTO PREVENTIVO DE AIRE ACONDICIONADO", "Estación de monitoreo - Equipo de aire acondicionado (F-GCA-019)"
elif es_diagnostico:
    titulo_formato = f"FORMATO DE DIAGNÓSTICO {gas_sel}" if es_gas else f"FORMATO DE DIAGNÓSTICO {gas_sel} ({pm_tipo})"
    subtitulo_formato = "Diagnóstico de equipo fuera de estación - Monitor de " + ("Gases" if es_gas else "Partículas")
else:
    titulo_formato = f"FORMATO DE CALIBRACIÓN {gas_sel}" if es_gas else f"FORMATO DE CALIBRACIÓN {gas_sel} ({pm_tipo})"
    subtitulo_formato = "Parámetros Generales - Monitor de " + ("Gases" if es_gas else "Partículas")
st.title(titulo_formato)
st.subheader(subtitulo_formato)

# ==========================================
# FUNCIONES AUXILIARES GLOBALES
# ==========================================
avisos_valores = []  # valores fuera de lo normal; se avisan junto al campo y antes de enviar, sin bloquear

def aviso_rango(valor, minimo, maximo, etiqueta, unidad):
    if valor is not None and not (minimo <= valor <= maximo):
        texto = f"{etiqueta}: {valor:.4f} {unidad} está fuera de lo normal ({minimo:g}–{maximo:g} {unidad}). Revisa que esté bien capturado."
        st.warning("⚠️ " + texto)
        avisos_valores.append(texto)
S_DAT = "Datos del analizador y condiciones ambientales"
S_HIS = "Histórico de mantenimientos"
S_PG = "Revisión de parámetros generales"
S_SENS = "Verificación y calibración de sensores y flujo"
S_MAS = "Calibración de masas (foils)"
S_FLU = "Verificación y ajuste de flujo"
S_LIM = "Limpieza, revisión y reemplazo"
S_CAL = "Datos del calibrador de gases"
S_CS = "Verificación cero-span"
S_MUL = "Calibración multipunto"
S_DET = "Revisión detallada de componentes"
S_RES = "Resumen y firmas finales"
S_DXF = "Falla reportada y diagnóstico"
S_PRU = "Pruebas realizadas para detectar el problema"
S_DXR = "Resultado del diagnóstico"

if es_diagnostico:
    # en gases el diagnóstico conserva flujo, calibrador, cero-span y multipunto para comprobar la reparación
    ORDEN_PDF = [S_DAT, S_DXF, S_PG, S_SENS, S_MAS, S_FLU, S_PRU, S_LIM, S_DET, S_CAL, S_CS, S_MUL, S_DXR, S_RES]
else:
    ORDEN_PDF = [S_DAT, S_HIS, S_PG, S_SENS, S_MAS, S_FLU, S_LIM]
    if es_externo: ORDEN_PDF.append(S_DET)
    ORDEN_PDF.extend([S_CAL, S_CS, S_MUL])
    if not es_externo: ORDEN_PDF.append(S_DET)
    ORDEN_PDF.append(S_RES)

pdf_secciones = {}
pdf_ctx = {"sec": "", "sub": ""}

def _sec(nombre):
    return pdf_secciones.setdefault(nombre, {"pares": [], "tablas": {}, "textos": [], "textos_final": [], "notas": [], "graficas": [], "fotos": []})

# Opciones de selección que significan "sin capturar": no son un dato definitivo del reporte
SIN_DATO = ("-", "Selecciona una opción...")

def valor_pdf(valor):
    return "" if isinstance(valor, str) and valor in SIN_DATO else valor

def kv(seccion, etiqueta, valor, grupo=""):
    _sec(seccion)["pares"].append((etiqueta, valor_pdf(valor), grupo))
    return valor

def tabla_pdf(seccion, nombre, encabezado, fila, pesos=None, barra=False):
    _sec(seccion)["tablas"].setdefault(nombre, {"enc": encabezado, "filas": [], "pesos": pesos, "barra": barra})["filas"].append(fila)

def nota_pdf(seccion, texto):
    _sec(seccion)["notas"].append(texto)

def _res(ok):
    if ok is None: return ""
    return Alerta({True: "Cumple", False: "NO CUMPLE"}.get(ok, ""), ok)

ENC_PG = ["Parámetro", "Unidades", "Ideal", "Inicial", "Comentarios", "Final", "Comentarios"]
PESOS_PG = [2, 1, 1, 1.5, 1.5, 1.5, 1.5]

def evaluar_y_mostrar(val, min_val, max_val):
    if val is None: st.write("")
    elif min_val <= val <= max_val: st.success("Cumple ✅"); return True
    else: st.error("NO CUMPLE ❌"); return False

def fila_regla(param, unit, ideal_str, min_val, max_val, key):
    c1, c2, c3, c4, c5, c6, c7 = st.columns([2, 1, 1, 1.5, 1.5, 1.5, 1.5])
    with c1: st.write(param)
    with c2: st.write(unit)
    with c3: st.write(ideal_str)
    with c4: val_ini = st.number_input("ini", format="%.4f", key=f"ini_{key}", label_visibility="collapsed", value=None)
    with c5: r_ini = evaluar_y_mostrar(val_ini, min_val, max_val)
    with c6: val_fin = st.number_input("fin", format="%.4f", key=f"fin_{key}", label_visibility="collapsed", value=None)
    with c7: r_fin = evaluar_y_mostrar(val_fin, min_val, max_val)
    tabla_pdf(S_PG, "", ENC_PG, [param, unit, ideal_str, Caja(val_ini), _res(r_ini), Caja(val_fin), _res(r_fin)], PESOS_PG)
    return r_ini, r_fin

def fila_registro(param, unit, key, ideal_str="-"):
    """Valor numérico que solo se registra: sin rango definido no se evalúa Cumple / NO CUMPLE."""
    c1, c2, c3, c4, c5, c6, c7 = st.columns([2, 1, 1, 1.5, 1.5, 1.5, 1.5])
    with c1: st.write(param)
    with c2: st.write(unit)
    with c3: st.write(ideal_str)
    with c4: v_ini = st.number_input("ini", format="%.4f", key=f"ini_{key}", label_visibility="collapsed", value=None)
    with c6: v_fin = st.number_input("fin", format="%.4f", key=f"fin_{key}", label_visibility="collapsed", value=None)
    tabla_pdf(S_PG, "", ENC_PG, [param, unit, ideal_str, Caja(v_ini), "", Caja(v_fin), ""], PESOS_PG)
    return None, None

def fila_libre(param, unit, ideal_str, key):
    c1, c2, c3, c4, c5, c6, c7 = st.columns([2, 1, 1, 1.5, 1.5, 1.5, 1.5])
    with c1: st.write(param)
    with c2: st.write(unit)
    with c3: st.write(ideal_str)
    with c4: v_ini = st.text_input("ini", key=f"ini_{key}", label_visibility="collapsed")
    with c6: v_fin = st.text_input("fin", key=f"fin_{key}", label_visibility="collapsed")
    # sin rango ideal no hay Cumple / NO CUMPLE: la columna de comentarios queda vacía
    tabla_pdf(S_PG, "", ENC_PG, [param, unit, ideal_str, Caja(v_ini), "", Caja(v_fin), ""], PESOS_PG)
    return None, None

# Estado / limpieza / reemplazo: el valor guardado es el texto; el ícono solo se agrega al mostrarlo.
# "No" no lleva indicador de color (no limpiar o no reemplazar no es una falla) y "-" significa sin capturar.
OPC_ESTADO = ["-", "Bueno", "Malo"]
OPC_SINO = ["-", "Sí", "No"]
ICONOS_OPCION = {"Bueno": "Bueno 🟢", "Malo": "Malo 🔴", "Sí": "Sí ✅"}

def _ver_opcion(v):
    return ICONOS_OPCION.get(v, v)

def indicador_pdf(v):
    if v in ("Bueno", "Sí"): return Alerta(v, True)
    if v == "Malo": return Alerta(v, False)
    return Caja(valor_pdf(v))

def fila_comp(nombre, key, placeholder="Especificar..."):
    c1, c2, c3, c4, c5 = st.columns([2.2, 1.1, 1.1, 1.1, 3], vertical_alignment="top")
    with c1: st.write(nombre)
    with c2: estado = st.selectbox("Estado", OPC_ESTADO, key=f"est_{key}", label_visibility="collapsed", format_func=_ver_opcion)
    with c3: limpieza = st.selectbox("Limpieza", OPC_SINO, key=f"limp_{key}", label_visibility="collapsed", format_func=_ver_opcion)
    with c4: reemplazo = st.selectbox("Reemplazo", OPC_SINO, key=f"reemp_{key}", label_visibility="collapsed", format_func=_ver_opcion)
    with c5: obs = st.text_area("Obs", placeholder=placeholder, key=f"obs_{key}", label_visibility="collapsed", height="content")
    tabla_pdf(pdf_ctx["sec"], "", ["Componente", "Estado", "Limpieza", "Reemplazo", "Observaciones"],
              [nombre, indicador_pdf(estado), indicador_pdf(limpieza), indicador_pdf(reemplazo), Caja(obs, placeholder)], [2.2, 1.1, 1.1, 1.1, 3])

def fila_simple(nombre, key, ph="No se realizó"):
    c1, c2 = st.columns([1, 2], vertical_alignment="top")
    with c1: st.write(nombre)
    with c2: obs = st.text_area("obs", key=key, label_visibility="collapsed", placeholder=ph, height="content")
    tabla_pdf(pdf_ctx["sec"], pdf_ctx["sub"], None, [nombre, Caja(obs, ph)], [1, 2], barra=True)

def renderizar_fotos_seccion(seccion_id, titulo, key_prefix, multiple=True, desc_default=""):
    """Dibuja el uploader de imágenes e incrusta las fotos directamente en la sección del PDF."""
    st.markdown(f"**{titulo}**")
    if not (st.session_state.get("correo_borrador") or "").strip():
        st.warning("Escribe tu correo en «💾 Progreso en la Nube» (panel lateral) para que las fotos se guarden solas. "
                   "Sin correo se pierden si se recarga la página.")
    guardadas = st.session_state.get("_fotos_guardadas", {}).get(key_prefix, [])
    if guardadas:
        st.caption(f"Fotos guardadas en tu borrador ({len(guardadas)}). Se incluyen en el reporte; puedes editar su descripción o quitarlas.")
        with st.container(key=f"galeria_g_{key_prefix}"):
            for inicio in range(0, len(guardadas), 3):
                cols = st.columns(3, gap="medium")
                for col, f in zip(cols, guardadas[inicio:inicio + 3]):
                    with col:
                        try:
                            datos = descargar_foto(f["id"])
                        except Exception:
                            st.warning("No se pudo descargar de Drive esta foto guardada.")
                            continue
                        st.image(datos, use_container_width=True)
                        desc_foto = st.text_area("Descripción:", value=f.get("desc", ""), key=f"desc_fot_g_{key_prefix}_{f['id']}", height="content")
                        st.button("🗑️ Quitar", key=f"quitar_{key_prefix}_{f['id']}", on_click=quitar_foto, args=(key_prefix, f["id"]))
                        _sec(seccion_id)["fotos"].append((datos, desc_foto))
    fotos_subidas = st.file_uploader("Agregar más imágenes" if guardadas else "Seleccionar Imágenes", type=['png', 'jpg', 'jpeg'],
                                     accept_multiple_files=multiple, key=clave_uploader(key_prefix))
    if not fotos_subidas: return
    lista_fotos = fotos_subidas if multiple else [fotos_subidas]
    with st.container(key=f"galeria_{key_prefix}"):
        # una fila de columnas por cada tres fotos: una descripción larga no se encima con las fotos de la fila siguiente
        for inicio in range(0, len(lista_fotos), 3):
            cols = st.columns(3, gap="medium")
            for col, foto in zip(cols, lista_fotos[inicio:inicio + 3]):
                with col:
                    try:
                        datos = procesar_foto(foto.getvalue())
                    except Exception:
                        st.warning(f"«{foto.name}» no es una imagen válida y no se incluirá en el reporte.")
                        continue
                    st.image(datos, use_container_width=True)
                    # la clave sigue al archivo (no a su posición) para que cada descripción se quede con su foto
                    ident = getattr(foto, "file_id", None) or f"{foto.name}_{foto.size}"
                    desc_foto = st.text_area("Descripción:", value=desc_default, key=f"desc_fot_{key_prefix}_{ident}",
                                             placeholder="Ej. Detalle...", height="content")
                    _sec(seccion_id)["fotos"].append((datos, desc_foto))

# ==========================================
# FORMATOS DE ESTACIÓN: LIMPIEZA DE ESTACIÓN Y MANTENIMIENTO DE AIRE ACONDICIONADO
# Usan el mismo PDF, firmas, fotos y respaldo en Drive que los formatos de calibración.
# ==========================================
S_LE_DAT = "Datos de la estación"
S_LE_ACT = "Actividades de limpieza"
S_AA_DAT = "Datos del equipo de aire acondicionado"
S_AA_LIM = "Limpieza del equipo"
S_AA_VER = "Verificación y ajustes"
S_AA_PAR = "Parámetros finales"
S_EV = "Evidencia fotográfica"
S_OBF = "Observaciones y firmas"

ACTIVIDADES_LIMPIEZA = [
    ("Dentro de la caseta", [("Sacudir y barrer", "le_barrer"), ("Manifold", "le_manifold"),
                             ("Mangueras de toma de muestra", "le_mangueras"), ("Mesa de trabajo", "le_mesa")]),
    ("Fuera de la caseta", [("Pluviómetro", "le_pluvio"), ("Cabezales", "le_cabezales"), ("Cortador", "le_cortador"),
                            ("Filtro del ventilador del aire acondicionado (mochila)", "le_filtro_aa")]),
]
LIMPIEZA_AA = [("Rejillas de inyección y retorno de aire", "aa_l_rejillas"), ("Controles eléctricos", "aa_l_controles"),
               ("Serpentines condensadores", "aa_l_condens"), ("Serpentines evaporadores", "aa_l_evapor"),
               ("Tableros de control", "aa_l_tableros"), ("Filtros lavables", "aa_l_filtros"),
               ("Gabinete interior", "aa_l_gab_int"), ("Gabinete exterior", "aa_l_gab_ext")]
VERIFICACION_AA = [("Tornillería", "aa_v_tornill"), ("Reapriete de conexiones eléctricas y tornillería", "aa_v_reapriete"),
                   ("Válvulas", "aa_v_valvulas"), ("Mangueras", "aa_v_mangueras"), ("Fugas", "aa_v_fugas"),
                   ("Aislamiento de tubería armaflex", "aa_v_armaflex"), ("Contactores", "aa_v_contact"),
                   ("Relevadores encapsulados", "aa_v_relev"), ("Interruptor termomagnético", "aa_v_termomag"),
                   ("Microprocesador / tarjeta procesadora", "aa_v_micro"), ("Transformadores", "aa_v_transf"),
                   ("Retardadores de tiempo", "aa_v_retard"), ("Termostato", "aa_v_termost"),
                   ("Lubricación de motores (chumaceras, baleros, flechas y eje)", "aa_v_lubric"),
                   ("Sistema de refrigeración", "aa_v_refrig"), ("Vibración del equipo", "aa_v_vibra"),
                   ("Peinado de serpentines de condensadoras (equipos paquete / mochila)", "aa_v_peinado"),
                   ("Revisión del sistema de control", "aa_v_control")]
TIPOS_AA = ["Aire de ventana", "Aire de mochila", "Aire mini split"]
# Equipos de aire acondicionado conocidos por estación: se precargan y se pueden corregir
EQUIPOS_AA = {"Santa Margarita": {"aa_marca": "Marvair", "aa_modelo": "SAA1024AA050N-21EAC31", "aa_ns": "P2407P103488", "aa_tipo": "Aire de mochila"}}
AA_TEMP_MIN, AA_TEMP_MAX = 22.0, 24.0  # confort ASHRAE en áreas acondicionadas
OPC_SNA = ["Sí", "No", "N/A"]
OPC_SN = ["Sí", "No"]

def _ver_sn(v):
    return {"Sí": "Sí ✅", "No": "No", "N/A": "N/A"}.get(v, v)

def fila_actividad(seccion, grupo, nombre, key, opciones=OPC_SNA, encabezado=("Actividad", "Realizada", "Observaciones")):
    """Actividad con respuesta obligatoria (Sí / No / N/A) y observaciones. Devuelve la respuesta (None si falta)."""
    c1, c2, c3 = st.columns([2.2, 1.7, 3], vertical_alignment="center")
    c1.write(nombre)
    resp = c2.radio(nombre, opciones, index=None, horizontal=True, key=key, label_visibility="collapsed", format_func=_ver_sn)
    obs = c3.text_input("Observaciones", key=f"obs_{key}", label_visibility="collapsed", placeholder="Observaciones...")
    tabla_pdf(seccion, grupo, list(encabezado), [nombre, indicador_pdf(resp or "-"), Caja(obs)], [2.2, 1, 3], barra=bool(grupo))
    return resp

def fila_verificacion(nombre, key):
    """Concepto del aire acondicionado: verificado (Sí/No), ajuste (Sí/No) y resultado o razón del ajuste."""
    c1, c2, c3, c4 = st.columns([2.2, 1.2, 1.2, 2.6], vertical_alignment="center")
    c1.write(nombre)
    verif = c2.radio("Verificado", OPC_SN, index=None, horizontal=True, key=f"{key}_ver", label_visibility="collapsed", format_func=_ver_sn)
    ajuste = c3.radio("Ajuste", OPC_SN, index=None, horizontal=True, key=f"{key}_aj", label_visibility="collapsed", format_func=_ver_sn)
    obs = c4.text_input("Observaciones", key=f"obs_{key}", label_visibility="collapsed", placeholder="Resultado del ajuste o razón...")
    tabla_pdf(S_AA_VER, "", ["Concepto", "Verificado", "Ajuste", "Observaciones"],
              [nombre, indicador_pdf(verif or "-"), Caja(ajuste or ""), Caja(obs)], [2.2, 1, 1, 2.6])
    return verif, ajuste

def fila_parametro(nombre, unidad, key, criterio="-", rango=None):
    """Lectura numérica; con rango se evalúa Cumple / NO CUMPLE."""
    c1, c2, c3, c4, c5 = st.columns([2.2, 0.8, 1.4, 1.4, 1.4], vertical_alignment="center")
    c1.write(nombre); c2.write(unidad); c3.write(criterio)
    with c4: val = st.number_input(nombre, format="%.2f", value=None, key=key, label_visibility="collapsed")
    with c5: ok = evaluar_y_mostrar(val, *rango) if rango else st.write("")
    tabla_pdf(S_AA_PAR, "", ["Parámetro", "Unidad", "Criterio", "Valor", "Resultado"],
              [nombre, unidad, criterio, Caja(val), _res(ok) if rango else ""], [2.2, 0.8, 1.4, 1.4, 1.4])
    return val

def firmas_estacion(grupos):
    """Bloque de firmas con el mismo estilo que los formatos de calibración. grupos: [(título, [(etiqueta, key, valor)])]."""
    _sec(S_OBF)["firmas"] = True
    cols = st.columns(len(grupos), gap="large")
    for col, (titulo, campos) in zip(cols, grupos):
        with col:
            st.markdown(f"<div class='header-firma'>{titulo}</div>", unsafe_allow_html=True)
            for etiqueta, k, valor in campos:
                if etiqueta == "Fecha":
                    v = st.date_input(etiqueta, datetime.date.today(), key=k)
                else:
                    v = st.text_input(etiqueta, value=valor, key=k)
                kv(S_OBF, etiqueta, v, titulo)
            st.markdown("""<div style="display: flex; align-items: flex-end; margin-top: 30px;"><span style="font-weight: bold; margin-right: 15px;">Firma:</span><div class="linea-firma"></div></div>""", unsafe_allow_html=True)

def precargar_aire():
    """Al elegir la estación, precarga los datos del aire acondicionado conocido (solo en campos vacíos)."""
    for k, v in EQUIPOS_AA.get(st.session_state.get("k_est"), {}).items():
        if not st.session_state.get(k): st.session_state[k] = v

def formato_estacion():
    es_aire = tipo_servicio == TIPO_AA
    faltan_resp = []

    # --- Datos generales ---
    sec_dat = S_AA_DAT if es_aire else S_LE_DAT
    with st.expander("🏠 " + sec_dat.upper(), expanded=True):
        estaciones = ["Selecciona una opción..."] + ESTACIONES_TODAS
        if st.session_state.get("k_est") not in estaciones: st.session_state["k_est"] = estaciones[0]
        c1, c2 = st.columns(2)
        with c1:
            estacion = kv(sec_dat, "Estación", st.selectbox("Estación:", estaciones, key="k_est", on_change=precargar_aire if es_aire else None))
            fecha = kv(sec_dat, "Fecha", st.date_input("Fecha", datetime.date.today(), max_value=datetime.date.today(), key="es_fecha"))
        with c2:
            hora_ini = kv(sec_dat, "Hora de inicio", st.time_input("Hora de inicio", value=None, key="es_hora_ini", step=300))
            hora_fin = kv(sec_dat, "Hora final", st.time_input("Hora final", value=None, key="es_hora_fin", step=300))
        if hora_ini and hora_fin and hora_fin < hora_ini:
            st.warning("⚠️ La hora final es anterior a la hora de inicio.")
        if es_aire:
            c1, c2, c3 = st.columns(3)
            kv(sec_dat, "Marca", c1.text_input("Marca", key="aa_marca"))
            kv(sec_dat, "Modelo", c2.text_input("Modelo", key="aa_modelo"))
            num_serie = kv(sec_dat, "Número de serie", c3.text_input("Número de serie", key="aa_ns")).strip()
            tipo_aa = st.radio("Tipo de aire acondicionado:", TIPOS_AA, index=None, horizontal=True, key="aa_tipo")
            kv(sec_dat, "Tipo de aire acondicionado", tipo_aa or "")
            if not tipo_aa: faltan_resp.append("Tipo de aire acondicionado")

    if es_aire:
        # --- Limpieza del equipo ---
        with st.expander("🧽 LIMPIEZA DEL EQUIPO", expanded=True):
            c1, c2, c3 = st.columns([2.2, 1.7, 3]); c1.write("**Componente**"); c2.write("**Limpieza**"); c3.write("**Observaciones**")
            for nombre, k in LIMPIEZA_AA:
                if fila_actividad(S_AA_LIM, "", nombre, k, OPC_SNA, ("Componente", "Limpieza", "Observaciones")) is None:
                    faltan_resp.append(f"Limpieza: {nombre}")

        # --- Verificación y ajustes ---
        with st.expander("🔧 VERIFICACIÓN Y AJUSTES", expanded=True):
            st.caption("Marca si se verificó cada concepto y si requirió ajuste; anota el resultado del ajuste o la razón por la que no se realizó.")
            c1, c2, c3, c4 = st.columns([2.2, 1.2, 1.2, 2.6])
            c1.write("**Concepto**"); c2.write("**Verificado**"); c3.write("**Ajuste**"); c4.write("**Observaciones**")
            for nombre, k in VERIFICACION_AA:
                verif, ajuste = fila_verificacion(nombre, k)
                if verif is None or ajuste is None: faltan_resp.append(f"Verificación: {nombre}")

        # --- Parámetros finales ---
        with st.expander("🌡️ PARÁMETROS FINALES", expanded=True):
            c1, c2, c3, c4, c5 = st.columns([2.2, 0.8, 1.4, 1.4, 1.4])
            for c, t in zip((c1, c2, c3, c4, c5), ("Parámetro", "Unidad", "Criterio", "Valor", "Resultado")): c.write(f"**{t}**")
            fila_parametro("Temperatura del área acondicionada", "°C", "aa_p_temp", f"{AA_TEMP_MIN:g} - {AA_TEMP_MAX:g} (ASHRAE)", (AA_TEMP_MIN, AA_TEMP_MAX))
            fila_parametro("Termómetro externo", "°C", "aa_p_text")
            fila_parametro("Sistema de control", "°C", "aa_p_tctrl")
            fila_parametro("Presión alta", "psi", "aa_p_palta")
            fila_parametro("Presión baja", "psi", "aa_p_pbaja")
            fila_parametro("Corriente de arranque", "A", "aa_p_iarr")
            fila_parametro("Corriente de trabajo", "A", "aa_p_itrab")
            fila_parametro("Voltaje de línea", "V", "aa_p_volt")
            st.divider()
            c1, c2 = st.columns(2)
            recarga = c1.radio("¿Se realizó recarga de gas?", OPC_SN, index=None, horizontal=True, key="aa_recarga", format_func=_ver_sn)
            kg_gas = c2.number_input("Cantidad de gas (kg)", format="%.2f", value=None, key="aa_gas_kg", disabled=recarga != "Sí")
            encendido = st.radio("¿El aire acondicionado queda encendido?", OPC_SN, index=None, horizontal=True, key="aa_encendido", format_func=_ver_sn)
            kv(S_AA_PAR, "¿Se realizó recarga de gas?", recarga or "")
            kv(S_AA_PAR, "Cantidad de gas (kg)", kg_gas if recarga == "Sí" else "")
            kv(S_AA_PAR, "¿El aire acondicionado queda encendido?", Alerta(encendido, encendido == "Sí") if encendido else "")
            if recarga is None: faltan_resp.append("¿Se realizó recarga de gas?")
            if encendido is None: faltan_resp.append("¿El aire acondicionado queda encendido?")
            nota = "El cambio de alguna banda dañada y la recarga de gas forman parte de este mantenimiento y no se cobran por separado. Equipo de 1 a 5 T.R.: considerar 1 kg de gas."
            st.caption(nota); nota_pdf(S_AA_PAR, nota)
    else:
        # --- Actividades de limpieza de la estación ---
        with st.expander("🧹 ACTIVIDADES DE LIMPIEZA", expanded=True):
            for grupo, actividades in ACTIVIDADES_LIMPIEZA:
                st.markdown(f"<div class='header-tabla'>{grupo}</div>", unsafe_allow_html=True)
                for nombre, k in actividades:
                    if fila_actividad(S_LE_ACT, grupo, nombre, k) is None: faltan_resp.append(f"{grupo}: {nombre}")

    # --- Evidencia fotográfica ---
    with st.expander("📷 EVIDENCIA FOTOGRÁFICA", expanded=True):
        renderizar_fotos_seccion(S_EV, "Fotos de la estación (antes y después)" if not es_aire else "Fotos del equipo de aire acondicionado",
                                 "fot_aa" if es_aire else "fot_le", multiple=True)

    # --- Observaciones y firmas ---
    with st.expander("✍ OBSERVACIONES Y FIRMAS", expanded=True):
        st.markdown("**Observaciones generales**")
        obs_gen = st.text_area("Observaciones generales", key="es_obs", label_visibility="collapsed", height="content",
                               placeholder="Anomalías, faltantes o requerimientos (p. ej. filtro lavable, manifold dañado)...")
        _sec(S_OBF)["textos"] = [("Observaciones generales", obs_gen, "Sin observaciones")]
        st.write("<br>", unsafe_allow_html=True)
        grupos = [("Realizó (SIMAJ)", [("Institución", "es_inst", "SEMADET"), ("Nombre", "es_n_simaj", ""), ("Fecha", "es_f_simaj", None)])]
        if es_aire:
            grupos.append(("Proveedor", [("Empresa", "es_emp_prov", ""), ("Nombre", "es_n_prov", ""), ("Fecha", "es_f_prov", None)]))
        grupos.append(("Supervisor SEMADET", [("Cargo", "es_c_sema", "Coordinador Especializado"),
                                              ("Nombre", "es_n_sema", "Beatriz Rodriguez Perez"), ("Fecha", "es_f_sema", None)]))
        firmas_estacion(grupos)

    st.divider()

    # --- Validación, nombre del archivo y exportación ---
    obligatorios = [("es_n_simaj", "Nombre de quien realiza (SIMAJ)"), ("es_n_sema", "Nombre del Supervisor SEMADET")]
    if es_aire: obligatorios.insert(1, ("es_n_prov", "Nombre del proveedor"))
    faltantes_est = [et for k, et in obligatorios if not str(st.session_state.get(k) or "").strip()]
    faltantes_est += faltan_resp
    sin_est = estacion == "Selecciona una opción..."
    bloqueo = sin_est or bool(faltantes_est)
    motivo = "Selecciona la Estación" if sin_est else ("Completa: " + ", ".join(faltantes_est[:6]) + ("..." if len(faltantes_est) > 6 else "")) if faltantes_est else None
    if faltantes_est and not sin_est:
        st.warning("⚠️ Para descargar o enviar el formato completa:\n\n" + "\n".join(f"- {f}" for f in faltantes_est))

    codigo = "AA" if es_aire else "LE"
    est_cod = ABREV_ESTACION.get(estacion, "XXX")
    partes = [fecha.strftime("%Y.%m.%d"), codigo, est_cod] + ([_segmento_archivo(num_serie, "SIN-NS")] if es_aire else []) + ["SIMAJ"]
    nombre_archivo = "_".join(partes) + ".pdf"
    carpeta = [CARPETA_SIMAJ, estacion, "Aire_acondicionado" if es_aire else "Limpieza_estacion"]
    que = "el reporte de mantenimiento preventivo de aire acondicionado" if es_aire else "el reporte de limpieza"
    orden = [S_AA_DAT, S_AA_LIM, S_AA_VER, S_AA_PAR, S_EV, S_OBF] if es_aire else [S_LE_DAT, S_LE_ACT, S_EV, S_OBF]
    secciones = [(s, pdf_secciones[s]) for s in orden if s in pdf_secciones]

    def pdf():
        return construir_pdf(titulo_formato, subtitulo_formato, secciones, os.path.join(os.path.dirname(os.path.abspath(__file__)), "simaj.png"))

    col_pdf, col_drive = st.columns(2, vertical_alignment="center")
    with col_pdf:
        st.download_button("📄 Descargar PDF del formato", data=b"" if bloqueo else pdf, file_name=nombre_archivo, mime="application/pdf",
                           use_container_width=True, disabled=bloqueo, on_click="ignore", help=motivo)
    with col_drive:
        enviar = st.button("☁️ Respaldar en Drive y enviar al coordinador", use_container_width=True, disabled=bloqueo, help=motivo)
    if enviar:
        faltan = secrets_faltantes()
        if faltan:
            st.error(f"⚠️ Faltan datos en Secrets: {', '.join(faltan)}")
            return
        pdf_bytes, enlace = pdf(), ""
        with st.spinner("Subiendo el reporte a Google Drive..."):
            try:
                servicio_drive = build("drive", "v3", credentials=credenciales_google())
                destino = carpeta_drive(servicio_drive, secreto("drive_carpeta_id"), carpeta)
                enlace = subir_a_drive(servicio_drive, nombre_archivo, pdf_bytes, "application/pdf", destino).get("webViewLink", "")
                st.success(f"✅ PDF guardado en Drive en {' / '.join(carpeta)} como: {nombre_archivo}")
            except Exception as e:
                st.error(f"❌ No se pudo guardar en Drive: {error_google(e)}")
        with st.spinner("Enviando el PDF al coordinador..."):
            try:
                servicio_gmail = build("gmail", "v1", credentials=credenciales_google())
                cuerpo = (f"Buen día,\n\nSe adjunta {que} de la estación {estacion}, con fecha {fecha}.\n"
                          + (f"\nTambién está respaldado en Drive: {enlace}\n" if enlace else "") + "\nSaludos.")
                asunto = f"{'Mantenimiento de aire acondicionado' if es_aire else 'Limpieza de estación'} - {estacion} - {fecha}"
                enviar_correo(servicio_gmail, secreto("correo_coordinador"), asunto, cuerpo, [(nombre_archivo, pdf_bytes, "application/pdf")])
                st.success("✅ Correo enviado al coordinador.")
            except Exception as e:
                st.error(f"❌ No se pudo enviar el correo: {error_google(e)}")
        if enlace:  # solo lo que quedó respaldado en Drive se registra en la bitácora
            with st.spinner("Registrando en la bitácora..."):
                equipo_bit = AIRE_BITACORA.get(tipo_aa, "Otros (Especifique)") if es_aire else "Caseta"
                mostrar_bitacora(registrar_bitacora(fecha, hora_ini, hora_fin, "Mantenimiento preventivo", ESTACION_BITACORA.get(estacion, estacion),
                                                    "Si", equipo_bit, *((st.session_state.get("aa_p_text"), st.session_state.get("aa_p_temp")) if es_aire else ())))

if es_formato_estacion:
    formato_estacion()
    st.stop()

# ==========================================
# 1. DATOS DEL ANALIZADOR
# ==========================================
with st.expander("🛠 DATOS DEL ANALIZADOR Y CONDICIONES AMBIENTALES", expanded=True):
    col_izq, col_der = st.columns([1, 1.2])
    with col_izq:
        kv(S_DAT, "Tipo de servicio", texto_servicio)
        if es_diagnostico:
            # el equipo está fuera de estación: se identifica por su número de serie
            estacion_sel = "Sin estación"
            num_serie_val = st.text_input("N/S del equipo *", key="dx_ns", placeholder="Ej. 23-1564 o 5014i203241211").strip()
            kv(S_DAT, "N/S del equipo", num_serie_val)
            kv(S_DAT, "Ubicación actual del equipo", st.text_input("Ubicación actual del equipo", key="dx_ubic", placeholder="Ej. Laboratorio SIMAJ"))
            kv(S_DAT, "Estación de procedencia", st.selectbox("Estación de procedencia (si aplica)", ["No aplica"] + ESTACIONES_TODAS, key="dx_est_origen"))
        else:
            estaciones = ["Selecciona una opción..."] + ESTACIONES
            if st.session_state.get("k_est") not in estaciones:  # p. ej. al cambiar a un equipo que no existe en esa estación
                st.session_state["k_est"] = estaciones[0]
            estacion_sel = kv(S_DAT, "Estación:", st.selectbox("Estación:", estaciones, key="k_est"))
        
        inv_fab, inv_mod, inv_ns, inv_nota = ("", "", "", "") if es_diagnostico else equipo_inventario(gas_sel, pm_tipo, estacion_sel)
        fab_final = inv_fab or ("ACOEM" if es_gas else ("Met One" if es_bam else "Thermo Fisher"))
        mod_final = inv_mod or modelo_analizador

        fab_capturado = st.text_input("Fabricante", value=fab_final)
        kv(S_DAT, "Fabricante", fab_capturado)

        mod_capturado = st.text_input("Modelo", value=mod_final)
        kv(S_DAT, "Modelo", mod_capturado)

        if not es_diagnostico:
            # el N/S viene del inventario de la estación pero se puede corregir (equipos que se mueven entre estaciones)
            num_serie_val = st.text_input("N/S del equipo", value=inv_ns, key=f"eq_ns_{gas_sel}_{pm_tipo}_{estacion_sel}",
                                          placeholder="Sin N/S registrado: escríbelo",
                                          help="Se llena con el inventario de la estación. Corrígelo si el equipo instalado es otro.").strip()
            if inv_nota: st.caption(f"ℹ️ {inv_nota}")
            elif not inv_ns and estacion_sel != "Selecciona una opción...": st.caption("ℹ️ No hay N/S registrado para este equipo en la estación.")
            elif num_serie_val and num_serie_val != inv_ns: st.caption(f"ℹ️ En el inventario está registrado el N/S {inv_ns}.")
            kv(S_DAT, "N/S", num_serie_val)

        presion_amb = kv(S_DAT, "Presión ambiental ÚNICA (Torr)", st.number_input("Presión ambiental ÚNICA (Torr)", format="%.4f", value=634.0, key="presion_unica"))
        aviso_rango(presion_amb, 600, 680, "Presión ambiental", "Torr")
        
        falla = kv(S_DAT, "El analizador presenta Falla o Alarma", st.selectbox("El analizador presenta Falla o Alarma", ["-", "No 🟢", "Sí 🔴"], key="falla_alarma"))
        if falla == "Sí 🔴":
            desc_falla = st.text_area("Descripción de Falla o Alarma", key="desc_falla", height="content")
            _sec(S_DAT)["textos_final"].append(("Descripción de falla o alarma", desc_falla, ""))

        datos_resumen["Estación"] = estacion_sel
        datos_resumen["Gas Calibrado"] = gas_sel if es_gas else f"{gas_sel} ({pm_tipo})"
        
        if gas_sel == "Dióxido de Azufre (SO2)":
            marca_check = f"{fab_capturado} {mod_capturado}".upper()  # el ML9850 se reconoce por el modelo
            if "ML" in marca_check: flujo_ideal_vol = 500
            elif "ECOTECH" in marca_check: flujo_ideal_vol = 700
            elif "ACOEM" in marca_check: flujo_ideal_vol = 750

    with col_der:
        st.markdown("#### ")
        col_ini, col_fin = st.columns(2)
        with col_ini:
            st.markdown("### Inicial")
            fecha_ref = kv(S_DAT, "Fecha (Inicial)", st.date_input("Fecha (Inicial)", datetime.date.today(), max_value=datetime.date.today(), key="fecha_ini"), "Inicial")
            hora_ini = kv(S_DAT, "Hora (Inicial)", st.time_input("Hora (Inicial)", value=None, key="hora_ini"), "Inicial")
            aviso_rango(kv(S_DAT, "Temp exterior (C°) - Ini", st.number_input("Temp exterior (C°) - Ini", format="%.4f", value=None, key="temp_ext_ini"), "Inicial"),
                        0, 45, "Temperatura exterior inicial", "°C")
            aviso_rango(kv(S_DAT, "Temp interior (C°) - Ini", st.number_input("Temp interior (C°) - Ini", format="%.4f", value=None, key="temp_int_ini"), "Inicial"),
                        10, 40, "Temperatura interior inicial", "°C")
            datos_resumen["Fecha de Servicio"] = str(fecha_ref)
            año_f, mes_f, dia_f = fecha_ref.strftime("%Y"), fecha_ref.strftime("%m"), fecha_ref.strftime("%d")
            
        with col_fin:
            st.markdown("### Final")
            fecha_fin = kv(S_DAT, "Fecha (Final)", st.date_input("Fecha (Final)", datetime.date.today(), max_value=datetime.date.today(), key="fecha_fin"), "Final")
            hora_fin = kv(S_DAT, "Hora (Final)", st.time_input("Hora (Final)", value=None, key="hora_fin"), "Final")
            aviso_rango(kv(S_DAT, "Temp exterior (C°) - Fin", st.number_input("Temp exterior (C°) - Fin", format="%.4f", value=None, key="temp_ext_fin"), "Final"),
                        0, 45, "Temperatura exterior final", "°C")
            aviso_rango(kv(S_DAT, "Temp interior (C°) - Fin", st.number_input("Temp interior (C°) - Fin", format="%.4f", value=None, key="temp_int_fin"), "Final"),
                        10, 40, "Temperatura interior final", "°C")

    # fechas y horas: el final no puede ser antes del inicio
    if fecha_ref and fecha_fin and fecha_fin < fecha_ref:
        texto = "La fecha final es anterior a la fecha inicial. Revisa las fechas."
        st.warning("⚠️ " + texto); avisos_valores.append(texto)
    elif fecha_ref and fecha_fin == fecha_ref and hora_ini and hora_fin and hora_fin < hora_ini:
        texto = "La hora final es anterior a la hora inicial del mismo día. Revisa las horas."
        st.warning("⚠️ " + texto); avisos_valores.append(texto)

# ==========================================
# 2. HISTÓRICO (SE OCULTA EN MANTENIMIENTO EXTERNO)
# ==========================================
req_basico = req_cs = req_comp = True
if not es_externo and not es_diagnostico:
    with st.expander("📅 HISTÓRICO DE MANTENIMIENTOS", expanded=True):
        h1, h2, h3, h4 = st.columns([2, 1.5, 1, 1.5])
        with h1: st.write("**Mantenimiento**")
        with h2: st.write("**Fecha de último registro**")
        with h3: st.write("**Periodicidad (Mes)**")
        with h4: st.write("**Mantenimiento Requerido**")

        def fila_historico(nombre_mant, key_fecha, fecha_default, periodicidad_meses):
            c1, c2, c3, c4 = st.columns([2, 1.5, 1, 1.5])
            with c1: st.write(nombre_mant)
            with c2: fecha_ult = st.date_input(f"Fecha {key_fecha}", value=fecha_default, max_value=datetime.date.today(), label_visibility="collapsed", key=f"hist_{key_fecha}")
            with c3: st.write(str(periodicidad_meses))
            with c4:
                es_req = (fecha_ref - fecha_ult).days > (periodicidad_meses * 30)
                tabla_pdf(S_HIS, "", ["Mantenimiento", "Fecha de último registro", "Periodicidad (Mes)", "Mantenimiento Requerido"],
                          [nombre_mant, Caja(fecha_ult), periodicidad_meses, Alerta("Requerido" if es_req else "No Requerido", not es_req)], [2, 1.5, 1, 1.5])
                if es_req: st.error("Requerido")
                else: st.success("No Requerido")
                return es_req

        req_basico = fila_historico("Mantenimiento Básico", "basico", datetime.date(2026, 5, 10), 1)
        req_cs = fila_historico("Verificación Cero-Span", "cero_span", datetime.date(2026, 1, 1), 3)
        req_comp = fila_historico("Mantenimiento Completo", "completo", datetime.date(2025, 1, 1), 6)

if es_diagnostico: nomenclatura_tipo = "DX"
elif es_gas: nomenclatura_tipo = "CM" if req_comp else ("CS" if req_cs else "VA")
else: nomenclatura_tipo = "CM" if req_comp else "VC"

# ==========================================
# DIAGNÓSTICO: FALLA REPORTADA Y ENCONTRADA
# ==========================================
if es_diagnostico:
    with st.expander("🩺 FALLA REPORTADA Y DIAGNÓSTICO", expanded=True):
        for etiqueta, k, ph in [("Falla reportada *", "dx_falla_rep", "¿Qué problema se reportó? Ej. no registra datos, alarma de flujo, error de comunicación..."),
                                ("Falla encontrada / síntomas observados *", "dx_falla_enc", "Lo que se observó al revisar el equipo..."),
                                ("Causa probable", "dx_causa", "Causa más probable según las pruebas realizadas...")]:
            st.markdown(f"**{etiqueta}**")
            valor = st.text_area(etiqueta, key=k, placeholder=ph, label_visibility="collapsed", height="content")
            _sec(S_DXF)["textos"].append((etiqueta.rstrip(" *"), valor, ""))
        st.divider()
        renderizar_fotos_seccion(S_DXF, "📷 Evidencia de la falla", "fot_dxf", multiple=True)

# ==========================================
# 3. PARÁMETROS GENERALES
# ==========================================
with st.expander("📊 REVISIÓN DE PARÁMETROS GENERALES", expanded=req_basico):
    h1, h2, h3, h4, h5, h6, h7 = st.columns([2, 1, 1, 1.5, 1.5, 1.5, 1.5])
    with h1: st.write("**Parámetro**")
    with h2: st.write("**Unidades**")
    with h3: st.write("**Ideal**")
    with h4: st.write("**Inicial**")
    with h5: st.write("**Comentarios**")
    with h6: st.write("**Final**")
    with h7: st.write("**Comentarios**")

    resultados_pg = []
    def procesar_resultado(r_ini, r_fin):
        if r_fin is not None: resultados_pg.append(r_fin)
        elif r_ini is not None: resultados_pg.append(r_ini)

    if gas_sel == "Ozono (O3)":
        fila_libre("Flujo Estándar", "scc/min", "500", "o3_f_est")
        procesar_resultado(*fila_regla("Flujo Volumétrico", "cc/min", "500", 487.5, 512.5, "o3_f_vol"))
        procesar_resultado(*fila_regla("Presión de gas", "Torr", "629", 615.0, 640.0, "o3_p_gas"))
        procesar_resultado(*fila_regla("Voltaje de referencia", "Volts", "1.4 - 4", 1.4, 4.0, "o3_v_ref"))
        procesar_resultado(*fila_regla("Corriente de la lámpara", "mA", "9.5 - 10.5", 9.5, 10.5, "o3_c_lamp"))
        procesar_resultado(*fila_regla("Temperatura de la lámpara", "°C", "45 - 55", 45.0, 55.0, "o3_t_lamp"))
        procesar_resultado(*fila_regla("Pot de la lámpara UV", "N/A", "255", 255.0, 255.0, "o3_pot"))
        procesar_resultado(*fila_regla("Temperatura del Chassis", "°C", "0 - 50", 0.0, 50.0, "o3_t_chas"))
        procesar_resultado(*fila_regla("Temperatura del flujo", "°C", "10 - 90", 10.0, 90.0, "o3_t_flujo"))
        procesar_resultado(*fila_regla("INPUT (Pots)", "N/A", "50-200", 50.0, 200.0, "o3_in"))
        fila_libre("Ganancia", "N/A", "N/A", "o3_gan")
        
    elif gas_sel == "Óxidos de Nitrógeno (NOx)":
        fila_libre("Flujo Estándar", "scc/min", "650", "nox_f_est")
        procesar_resultado(*fila_regla("Flujo Volumétrico", "cc/min", "600 - 700", 600.0, 700.0, "nox_f_vol"))
        procesar_resultado(*fila_regla("Presión de gas", "Torr", "80-300", 80.0, 300.0, "nox_p_gas"))
        procesar_resultado(*fila_regla("Temp. celda de reaccion", "°C", "50 ±10%", 45.0, 55.0, "nox_t_celda"))
        procesar_resultado(*fila_regla("Temp. del convertidor", "°C", "250-335", 250.0, 335.0, "nox_t_conv"))
        procesar_resultado(*fila_regla("Temperatura del Chassis", "°C", "0-50", 0.0, 50.0, "nox_t_chas"))
        procesar_resultado(*fila_regla("Temperatura de Manifold", "°C", "50", 45.0, 55.0, "nox_t_man"))
        procesar_resultado(*fila_regla("Temperatura de Cooler", "°C", "13 ±10%", 11.7, 14.3, "nox_t_cool"))
        procesar_resultado(*fila_regla("Alto voltaje", "Volt", "640-670", 640.0, 670.0, "nox_alto_v"))
        procesar_resultado(*fila_regla("Flujo de vacio", "torr", "50-200", 50.0, 200.0, "nox_f_vacio"))
        fila_libre("Ganancia", "N/A", "N/A", "nox_gan")
        
    elif gas_sel == "Monóxido de Carbono (CO)":
        fila_libre("Flujo Estándar", "scc/min", "1000", "co_f_est")
        procesar_resultado(*fila_regla("Flujo Volumétrico", "cc/min", "1000", 975.0, 1025.0, "co_f_vol"))
        fila_libre("Presión de celda", "Torr", "631.7", "co_p_celda") 
        procesar_resultado(*fila_regla("IR Source", "Volt", "5 ± 0.5", 4.5, 5.5, "co_ir"))
        procesar_resultado(*fila_regla("Temp. de Scrubber", "°C", "90 ± 10", 80.0, 100.0, "co_t_scrub"))
        procesar_resultado(*fila_regla("Voltaje de referencia", "Volt", "3.6 - 4.4", 3.6, 4.4, "co_v_ref"))
        procesar_resultado(*fila_regla("Voltaje de concentración", "Volt", "0 - 3.1", 0.0, 3.1, "co_v_conc"))
        procesar_resultado(*fila_regla("Temp. celda de reaccion", "°C", "50", 45.0, 55.0, "co_t_celda"))
        procesar_resultado(*fila_regla("Temperatura del Chassis", "°C", "0-50", 0.0, 50.0, "co_t_chas"))
        procesar_resultado(*fila_regla("Temperatura de flujo", "°C", "50", 45.0, 55.0, "co_t_flujo"))
        procesar_resultado(*fila_regla("Temperatura del espejo", "°C", "50 ± 10", 40.0, 60.0, "co_t_esp"))
        procesar_resultado(*fila_regla("INPUT (Pots)", "N/A", "180-230", 180.0, 230.0, "co_in"))
        fila_libre("Ganancia", "N/A", "N/A", "co_gan")
        
    elif gas_sel == "Dióxido de Azufre (SO2)":
        fila_libre("Flujo Estándar", "scc/min", str(flujo_ideal_vol), "so2_f_vol")
        fila_libre("Presión de gas", "Torr", "-", "so2_p_gas")
        procesar_resultado(*fila_regla("Voltaje de referencia", "Volts", "1.5 - 3.5", 1.5, 3.5, "so2_v_ref"))
        procesar_resultado(*fila_regla("Corriente de la lámpara", "mA", "34 - 36", 34.0, 36.0, "so2_c_lamp"))
        procesar_resultado(*fila_regla("Alto voltaje", "Volts", "690 - 715", 690.0, 715.0, "so2_alto_v"))
        procesar_resultado(*fila_regla("Temperatura del Chassis", "°C", "0 - 50", 0.0, 50.0, "so2_t_chas"))
        procesar_resultado(*fila_regla("Temperatura de celda", "°C", "47-53", 47.0, 53.0, "so2_t_celda"))
        procesar_resultado(*fila_regla("Temperatura del Cooler", "°C", "11.7-14.3", 11.7, 14.3, "so2_t_cool"))
        procesar_resultado(*fila_regla("Temperatura del bloque", "°C", "50", 45.0, 55.0, "so2_t_bloq"))
        fila_libre("Valor de la ganancia", "-", "-", "so2_gan")
        procesar_resultado(*fila_regla("Valor de ajuste POT lámpara", "-", "10-100", 10.0, 100.0, "so2_pot"))

    elif es_bam:
        fila_libre("Reloj Horario/fecha", "N/A", "N/A", "bam_reloj")
        fila_libre("RS232", "N/A", "N/A", "bam_rs232")
        fila_libre("Rango de operación", "mg", "0 - 1,000", "bam_rango")
        fila_libre("BAM Sample", "min", "50", "bam_bsamp")
        fila_libre("MET Sample", "min", "60", "bam_msamp")
        fila_libre("Offset", "mg", "0", "bam_off")
        c_time = "4" if pm_tipo == "PM10" else "8"
        fila_libre("Count time", "min", c_time, "bam_ctime")
        fila_libre("CONC type", "N/A", "ACTUAL", "bam_conc")
        procesar_resultado(*fila_regla("Flujo Nominal", "L/min", "16.28 - 17.11", 16.28, 17.11, "bam_fnom"))
        procesar_resultado(*fila_regla("Temperatura de flujo", "°C", "5 - 60", 5.0, 60.0, "bam_tflujo"))
        procesar_resultado(*fila_regla("Temperatura Ambiental", "°C", "4 - 50", 4.0, 50.0, "bam_tamb"))
        procesar_resultado(*fila_regla("Presión sobre filtro (AP)", "mmHg", "0 - 500", 0.0, 500.0, "bam_pfilt"))
        procesar_resultado(*fila_regla("Presión Barométrica", "mmHg", "400 - 800", 400.0, 800.0, "bam_pbaro"))
        procesar_resultado(*fila_regla("Presión de vacío de la muestra", "mmHg", "-5 a 250", -5.0, 250.0, "bam_pvac"))
        procesar_resultado(*fila_regla("Traza (Heater)", "°C", "1 - 99", 1.0, 99.0, "bam_traza"))
        fila_libre("Control de Humedad Relativa", "N/A", "SI", "bam_chum")
        procesar_resultado(*fila_regla("Humedad relativa de la muestra", "%", "20 - 45", 20.0, 45.0, "bam_hrmues"))
        procesar_resultado(*fila_regla("Humedad relativa ambiental", "%", "5 - 95", 5.0, 95.0, "bam_hramb"))

    elif es_thermo:
        fila_libre("Rango de operación", "ug/m3", "0 - 1000", "th_rango")
        fila_libre("Tiempo de integración", "Minutos", "20", "th_tint")
        procesar_resultado(*fila_regla("Flujo Nominal", "L/min", "16.67", 16.00, 17.34, "th_fnom"))
        # El manual del 5014i no fija rango para Beta Raw (límites de alarma del usuario) ni para Beta Zero (salida de 0 a 65,000):
        # se registran sin evaluar Cumple / NO CUMPLE
        fila_registro("Braw", "N/A", "th_braw")
        fila_registro("Bzero", "N/A", "th_bzero")
        procesar_resultado(*fila_regla("Alpha", "N/A", "0 - 100", 0.0, 100.0, "th_alpha"))
        procesar_resultado(*fila_regla("Temperatura Ambiental", "°C", "4 - 50", 4.0, 50.0, "th_tamb"))
        procesar_resultado(*fila_regla("Presión Barométrica", "mmHg", "400 - 800", 400.0, 800.0, "th_pbaro"))
        procesar_resultado(*fila_regla("Humedad relativa ambiental", "%", "5 - 95", 5.0, 95.0, "th_hr_amb"))
        procesar_resultado(*fila_regla("Humedad relativa de la muestra", "%", "5 - 95", 5.0, 95.0, "th_hr_mues"))
        procesar_resultado(*fila_regla("Presión de vacío de la muestra", "mmHg", "-5 a 250", -5.0, 250.0, "th_pvac"))
        procesar_resultado(*fila_regla("Temperatura de flujo", "°C", "5 - 60", 5.0, 60.0, "th_tflujo"))
        procesar_resultado(*fila_regla("Temperatura de la tarjeta", "°C", "5 - 60", 5.0, 60.0, "th_ttarj"))

    if len(resultados_pg) > 0:
        datos_resumen["Parámetros Generales"] = "Cumple" if all(resultados_pg) else "NO CUMPLE"
    else:
        datos_resumen["Parámetros Generales"] = "Sin datos calculables"

# ==========================================
# 4. VERIFICACIÓN Y CALIBRACIÓN DE SENSORES Y FLUJO (PM)
# ==========================================
if es_particulas:
    with st.expander("🛠 VERIFICACIÓN Y CALIBRACIÓN DE SENSORES Y FLUJO", expanded=req_comp):
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            st.markdown("**Calibrador (Sensores y Flujo)**")
            st.text_input("Marca", value="Mesa Labs" if not sin_predeterminados else "", key="pm_cal_mca")
            st.text_input("Modelo", value="DeltaCal DC1" if not sin_predeterminados else "", key="pm_cal_mod")
            st.text_input("N/S", value="152892" if not sin_predeterminados else "", key="pm_cal_ns")
        with col_c2:
            st.markdown("**Certificación**")
            st.text_input("Laboratorio", value="Comexsa" if not sin_predeterminados else "", key="pm_cal_lab")
            st.date_input("Fecha de calibración/certificado", fecha_cal_pm_def, key="pm_cal_fecha")
            st.text_input("No de certificado", value="E252677468" if not sin_predeterminados else "", key="pm_cal_cert")
        for etiqueta, k, grupo in [("Marca", "pm_cal_mca", "Calibrador (Sensores y Flujo)"), ("Modelo", "pm_cal_mod", "Calibrador (Sensores y Flujo)"),
                                   ("N/S", "pm_cal_ns", "Calibrador (Sensores y Flujo)"), ("Laboratorio", "pm_cal_lab", "Certificación"),
                                   ("Fecha de calibración/certificado", "pm_cal_fecha", "Certificación"), ("No de certificado", "pm_cal_cert", "Certificación")]:
            kv(S_SENS, etiqueta, st.session_state.get(k), grupo)

        st.divider()

        def resultado(columna, ok):
            """Columna de comentarios: solo Cumple / NO CUMPLE."""
            if ok is None: columna.write("-")
            elif ok: columna.success("Cumple ✅")
            else: columna.error("NO CUMPLE ❌")

        if es_thermo:
            # Mismo orden que el formato en papel: tabla de lecturas a la izquierda y, a la derecha,
            # si el sensor requirió calibración/ajuste y los comentarios de lo que se hizo.
            def fmt(v, dec=2):
                return f"{v:.{dec}f}" if v is not None else ""

            def ajuste_sensor(titulo, key, accion="calibración", ph="Describe el ajuste y el valor en que quedó el sensor..."):
                """«El sensor requirió calibración/ajuste» (Sí / No) y comentarios. Devuelve la respuesta (None si no se marcó)."""
                st.markdown(f"**El sensor requirió {accion}**")
                resp = st.radio(f"{titulo}: requirió {accion}", ["Sí", "No"], index=None, horizontal=True,
                                key=f"{key}_req", label_visibility="collapsed")
                st.markdown("**Comentarios**")
                com = st.text_area(f"Comentarios {titulo}", key=f"{key}_com", label_visibility="collapsed",
                                   placeholder=ph, height="content")
                tabla_pdf(S_SENS, f"{titulo} · Ajuste", [f"El sensor requirió {accion}", "Comentarios"],
                          [Neg(resp or ""), Caja(com, "Sin comentarios")], [1.2, 3])
                return resp

            def sensor_3p(titulo, unidad, limite_dif, key):
                """Tres lecturas calibrador/monitor, promedio y diferencia (Calibrador - Monitor) como en el formato en papel."""
                pesos = [0.9, 1, 1, 1.1]
                enc, pesos_pdf = ["", "Calibrador", "Monitor", "Diferencia", "Resultado"], [0.9, 1, 1, 1.1, 1.1]
                st.markdown(f"#### {titulo} ({unidad})")
                izq, der = st.columns([3, 2], gap="large")
                with izq:
                    c1, c2, c3, c4 = st.columns(pesos)
                    c2.write("**Calibrador**"); c3.write("**Monitor**"); c4.write("**Diferencia**")
                    cal_v, mon_v = [], []
                    for i in range(1, 4):
                        c1, c2, c3, c4 = st.columns(pesos, vertical_alignment="center")
                        c1.write(f"**{i}**")
                        # se conservan las claves anteriores ({titulo}_c1...) para no perder borradores guardados
                        c_val = c2.number_input(f"{titulo} calibrador {i}", format="%.2f", key=f"{titulo}_c{i}", label_visibility="collapsed", value=None)
                        m_val = c3.number_input(f"{titulo} monitor {i}", format="%.2f", key=f"{titulo}_m{i}", label_visibility="collapsed", value=None)
                        tabla_pdf(S_SENS, f"{titulo} ({unidad})", enc, [str(i), Caja(fmt(c_val)), Caja(fmt(m_val)), "", ""], pesos_pdf)
                        if c_val is not None: cal_v.append(c_val)
                        if m_val is not None: mon_v.append(m_val)

                    prom_c = sum(cal_v) / len(cal_v) if cal_v else None
                    prom_m = sum(mon_v) / len(mon_v) if mon_v else None
                    dif = prom_c - prom_m if prom_c is not None and prom_m is not None else None
                    ok = None if dif is None else abs(dif) < limite_dif
                    c1, c2, c3, c4 = st.columns(pesos, vertical_alignment="center")
                    c1.write("**Promedio**"); c2.write(f"**{fmt(prom_c) or '-'}**"); c3.write(f"**{fmt(prom_m) or '-'}**")
                    c4.write(f"**{fmt(dif) or '-'}**")
                    if ok is not None:
                        (st.success if ok else st.error)(f"Diferencia {fmt(dif)} {unidad}: {'Cumple ✅' if ok else 'NO CUMPLE ❌ (calibrar sensor)'}")
                    st.caption(f"La diferencia debe ser menor a ± {limite_dif:g} {unidad}. En caso de que esté fuera de límites, calibrar sensor.")
                    tabla_pdf(S_SENS, f"{titulo} ({unidad})", enc,
                              [Neg("Promedio"), Neg(fmt(prom_c)), Neg(fmt(prom_m)), Neg(fmt(dif)), _res(ok)], pesos_pdf)
                with der:
                    resp = ajuste_sensor(titulo, key)
                    if resp == "Sí":
                        final = st.number_input(f"Monitor después del ajuste ({unidad})", format="%.2f", value=None, key=f"{key}_final",
                                                help="Lectura del monitor al terminar la calibración del sensor.")
                        if final is not None and prom_c is not None:
                            dif_f = prom_c - final
                            ok_f = abs(dif_f) < limite_dif
                            (st.success if ok_f else st.error)(f"Después del ajuste: diferencia {fmt(dif_f)} {unidad} - {'Cumple' if ok_f else 'NO CUMPLE'}")
                            tabla_pdf(S_SENS, f"{titulo} · Después del ajuste", ["Calibrador (promedio)", "Monitor después del ajuste", "Diferencia", "Resultado"],
                                      [Caja(fmt(prom_c)), Caja(fmt(final)), fmt(dif_f), _res(ok_f)], [1, 1, 1, 1])
                nota_pdf(S_SENS, f"{titulo}: la diferencia (Calibrador - Monitor) debe ser menor a ± {limite_dif:g} {unidad}.")
                st.divider()

            sensor_3p("Temperatura Ambiente", "°C", 2.0, "th_s_tamb")
            sensor_3p("Humedad Relativa", "%", 2.0, "th_s_hr")
            sensor_3p("Temperatura de flujo", "°C", 2.0, "th_s_tflujo")

            # --- Presión barométrica: lectura (± 10 mmHg) y calibración (± 2 mmHg); diferencia Monitor - Calibrador ---
            pesos_baro = [1.1, 1, 1, 1.1]
            enc_baro = ["", "Calibrador", "Monitor", "Diferencia", "Resultado"]
            st.markdown("#### Presión Barométrica (mmHg)")
            izq, der = st.columns([3, 2], gap="large")
            with izq:
                for fila_baro, k_cal, k_mon, limite in [("Lectura", "C_bar_l", "M_bar_l", 10), ("Calibración", "C_bar_c", "M_bar_c", 2)]:
                    c1, c2, c3, c4 = st.columns(pesos_baro)
                    c2.write("**Calibrador**"); c3.write("**Monitor**"); c4.write("**Diferencia**")
                    c1, c2, c3, c4 = st.columns(pesos_baro, vertical_alignment="center")
                    c1.write(f"**{fila_baro}**")
                    c_bar = c2.number_input(f"Calibrador {fila_baro}", format="%.1f", label_visibility="collapsed", value=None, key=k_cal)
                    m_bar = c3.number_input(f"Monitor {fila_baro}", format="%.1f", label_visibility="collapsed", value=None, key=k_mon)
                    dif_bar = m_bar - c_bar if c_bar is not None and m_bar is not None else None
                    ok_bar = None if dif_bar is None else abs(dif_bar) < limite
                    if ok_bar is None: c4.write("-")
                    else: (c4.success if ok_bar else c4.error)(f"{dif_bar:.1f}")
                    st.caption(f"La diferencia debe ser menor a ± {limite} mmHg. En caso de que esté fuera de límites, calibrar sensor.")
                    tabla_pdf(S_SENS, f"Presión Barométrica · {fila_baro} (mmHg)", enc_baro,
                              [Neg(fila_baro), Caja(fmt(c_bar, 1)), Caja(fmt(m_bar, 1)), "" if dif_bar is None else f"{dif_bar:.1f}", _res(ok_bar)], pesos_baro + [1.1])
            with der:
                ajuste_sensor("Presión Barométrica", "th_s_pbaro")
            nota_pdf(S_SENS, "Presión barométrica: diferencia menor a ± 10 mmHg en la lectura y menor a ± 2 mmHg después de la calibración.")
            st.divider()

            # --- Vacío de la bomba (PVac) y presión de flujo de span (Pf): manómetro certificado contra monitor inicial y final ---
            def presion_manometro(titulo, unidad, nombre_man, k_man, k_ini, k_fin, key, ph):
                pesos_p = [0.9, 1.3, 1, 1]
                enc_p = ["", nombre_man, "Monitor inicial", "Monitor final"]
                st.markdown(f"#### {titulo} ({unidad})")
                izq, der = st.columns([3, 2], gap="large")
                with izq:
                    c1, c2, c3, c4 = st.columns(pesos_p)
                    c2.write(f"**{nombre_man}**"); c3.write("**Monitor inicial**"); c4.write("**Monitor final**")
                    c1, c2, c3, c4 = st.columns(pesos_p, vertical_alignment="center")
                    c1.write("**Lectura**")
                    v_man = c2.number_input(f"{titulo} {nombre_man}", format="%.1f", label_visibility="collapsed", value=None, key=k_man)
                    v_ini = c3.number_input(f"{titulo} monitor inicial", format="%.1f", label_visibility="collapsed", value=None, key=k_ini)
                    v_fin = c4.number_input(f"{titulo} monitor final", format="%.1f", label_visibility="collapsed", value=None, key=k_fin)
                    if v_man is not None and v_fin is not None:
                        st.caption(f"Diferencia final (Monitor - Manómetro): {v_fin - v_man:.1f} {unidad}")
                    tabla_pdf(S_SENS, f"{titulo} ({unidad})", enc_p, [Neg("Lectura"), Caja(fmt(v_man, 1)), Caja(fmt(v_ini, 1)), Caja(fmt(v_fin, 1))], pesos_p)
                with der:
                    ajuste_sensor(titulo, key, accion="ajuste", ph=ph)
                st.divider()

            presion_manometro("Vacío de la Bomba (PVac)", "mmHg", "Manómetro Certificado", "th_pvac_man", "th_pvac_ini", "th_pvac_fin", "th_s_pvac",
                              "Ej. No se ajustó el valor, ya que estaba dentro de rango...")
            # se conservan las claves anteriores (pfs_man, pfs_mini, pfs_mfin)
            presion_manometro("Presión de Flujo de span (Pf)", "mmHg", "Manómetro Diferencial Certificado", "pfs_man", "pfs_mini", "pfs_mfin", "th_s_pf",
                              "Ej. Se ajusta la presión quedando operando con el valor de 24.9...")

            # --- Flujo automático y manual: el flujo debe quedar entre 16.00 y 17.34 Lpm ---
            def render_flujo_thermo(titulo, key_prefix, con_requerimiento, ph):
                pesos_flujo = [0.9, 1, 1, 1.2]
                st.markdown(f"#### {titulo} (Lpm)")
                izq, der = st.columns([3, 2], gap="large")
                with izq:
                    c1, c2, c3, c4 = st.columns(pesos_flujo)
                    c2.write("**Calibrador**"); c3.write("**Monitor**"); c4.write("**% Desviación**")
                    c1, c2, c3, c4 = st.columns(pesos_flujo, vertical_alignment="center")
                    c1.write("**Lectura**")
                    f_cal = c2.number_input(f"{titulo} calibrador", format="%.2f", label_visibility="collapsed", value=None, key=f"{key_prefix}_cal")
                    f_mon = c3.number_input(f"{titulo} monitor", format="%.2f", label_visibility="collapsed", value=None, key=f"{key_prefix}_mon")
                    # el criterio se evalúa con el flujo del calibrador (flujo real); si falta, con el del monitor
                    ref = f_cal if f_cal is not None else f_mon
                    ok_flujo = None if ref is None else 16.00 <= ref <= 17.34
                    desv_str = f"{(f_mon - f_cal) / f_cal * 100:.2f} %" if f_cal and f_mon is not None else ""
                    if ok_flujo is None or not desv_str: c4.write(desv_str or "-")
                    else: (c4.success if ok_flujo else c4.error)(desv_str)
                    if ok_flujo is not None:
                        (st.success if ok_flujo else st.error)(f"Flujo {ref:.2f} Lpm: {'Cumple ✅' if ok_flujo else 'NO CUMPLE ❌ (calibrar flujo)'}")
                    st.caption("El valor del flujo promedio debe estar entre 16.00 y 17.34 Lpm. En caso de que esté fuera de límites, calibrar sensor.")
                    tabla_pdf(S_SENS, f"{titulo} (Lpm)", ["", "Calibrador", "Monitor", "Porcentaje / Desviación", "Resultado"],
                              [Neg("Lectura"), Caja(fmt(f_cal)), Caja(fmt(f_mon)), desv_str, _res(ok_flujo)], pesos_flujo + [1])
                with der:
                    if con_requerimiento:
                        ajuste_sensor(titulo, f"th_s_{key_prefix}", ph=ph)
                    else:
                        st.markdown("**Comentarios**")
                        com = st.text_area(f"Comentarios {titulo}", key=f"th_s_{key_prefix}_com", label_visibility="collapsed", height="content", placeholder=ph)
                        tabla_pdf(S_SENS, f"{titulo} · Comentarios", ["Comentarios"], [Caja(com, "Sin comentarios")], [1])
                st.divider()

            render_flujo_thermo("Flujo Automático", "fauto", True,
                                "Ej. No se ajustó automáticamente el flujo, por lo que se procede al ajuste manual...")
            render_flujo_thermo("Flujo Manual", "fman", False,
                                "Ej. Se ajustó manualmente el flujo quedando dentro de los límites, con valor promedio de 16.80 Lpm...")
            nota_pdf(S_SENS, "Flujo: el valor promedio debe estar entre 16.00 y 17.34 Lpm. Si sale de límites, calibrar sensor.")

        elif es_bam:
            # Criterio existente del formato: el flujo debe ser 16.67 ± 0.67 lpm (16.00 a 17.34)
            FLUJO_BAM_NOMINAL, FLUJO_BAM_MIN, FLUJO_BAM_MAX = 16.67, 16.00, 17.34

            # --- Etapa 1: verificación en el punto nominal ---
            pesos_verif = [1, 1, 1.2]
            st.markdown("#### Verificación de flujo (lpm)")
            c1, c2, c3 = st.columns(pesos_verif)
            c1.write("**Calibrador (lpm)**"); c2.write("**Monitor (lpm)**"); c3.write("**Resultado**")
            c1, c2, c3 = st.columns(pesos_verif, vertical_alignment="top")
            c1.number_input("Calibrador verificación", format="%.4f", value=FLUJO_BAM_NOMINAL, disabled=True, label_visibility="collapsed", key=f"bam_fv_cal_{pm_tipo}")
            verif_mon = c2.number_input("Monitor verificación", format="%.4f", value=None, label_visibility="collapsed", key=f"bam_fv_mon_{pm_tipo}")
            cumple_verif = None if verif_mon is None else FLUJO_BAM_MIN <= verif_mon <= FLUJO_BAM_MAX
            with c3: evaluar_y_mostrar(verif_mon, FLUJO_BAM_MIN, FLUJO_BAM_MAX)
            tabla_pdf(S_SENS, "Verificación de flujo (lpm)", ["Calibrador (lpm)", "Monitor (lpm)", "Resultado"],
                      [Caja(FLUJO_BAM_NOMINAL), Caja(verif_mon), _res(cumple_verif)], pesos_verif)
            st.write("<small>El valor del flujo debe ser 16.67 ±0.67 lpm</small>", unsafe_allow_html=True)

            # --- Etapa 2: ajuste en tres puntos, solo si la verificación no cumple ---
            cumple_final_bam = cumple_verif
            if cumple_verif is None:
                st.info("Captura la lectura del monitor para saber si se requiere ajuste de flujo.")
            else:
                st.markdown(f"#### ¿Requiere ajuste de flujo?: **{'No' if cumple_verif else 'SÍ'}**")
                nota_pdf(S_SENS, f"¿Requiere ajuste de flujo?: {'No' if cumple_verif else 'SÍ'}")

            if cumple_verif is False:
                pesos_ajuste = [1, 1, 1.2]
                enc_ajuste = ["Calibrador (lpm)", "Monitor (lpm)", "Resultado"]
                st.markdown("#### Ajuste de flujo (lpm)")
                c1, c2, c3 = st.columns(pesos_ajuste)
                c1.write("**Calibrador (lpm)**"); c2.write("**Monitor (lpm)**"); c3.write("")

                cal_targets = [15.0, 18.43, 16.67]
                monitor_vals = []
                for idx, target in enumerate(cal_targets):
                    c1, c2, c3 = st.columns(pesos_ajuste)
                    c1.number_input(f"Target {idx}", format="%.4f", value=target, disabled=True, label_visibility="collapsed", key=f"bam_ft_{idx}_{pm_tipo}")
                    m_val = c2.number_input(f"Monitor {idx}", format="%.4f", value=None, label_visibility="collapsed", key=f"bam_fm_{idx}_{pm_tipo}")
                    if m_val is not None: monitor_vals.append(m_val)
                    tabla_pdf(S_SENS, "Ajuste de flujo (lpm)", enc_ajuste, [Caja(target), Caja(m_val), ""], pesos_ajuste)

                # el promedio se evalúa cuando están las tres lecturas del ajuste
                promedio_bam = sum(monitor_vals) / len(monitor_vals) if len(monitor_vals) == len(cal_targets) else None
                c1, c2, c3 = st.columns(pesos_ajuste)
                c1.write("**Promedio:**")
                cumple_final_bam = None
                if promedio_bam is not None:
                    c2.write(f"**{promedio_bam:.4f}**")
                    with c3: cumple_final_bam = evaluar_y_mostrar(promedio_bam, FLUJO_BAM_MIN, FLUJO_BAM_MAX)
                    tabla_pdf(S_SENS, "Ajuste de flujo (lpm)", enc_ajuste, [Neg("Promedio"), Neg(f"{promedio_bam:.4f}"), _res(cumple_final_bam)], pesos_ajuste)
                else:
                    c2.write("-")
                    c3.caption("Captura las tres lecturas del monitor.")

                st.markdown("**Observaciones del ajuste**")
                obs_ajuste = st.text_area("Observaciones del ajuste", key=f"bam_f_obs_{pm_tipo}", label_visibility="collapsed",
                                          placeholder="Comentarios...", height="content")
                tabla_pdf(S_SENS, "Observaciones del ajuste", None, [Caja(obs_ajuste, "Comentarios...")], [1])

            if cumple_final_bam is not None:
                texto_final = "Cumple" if cumple_final_bam else "NO CUMPLE"
                if cumple_verif is False: texto_final += " (después del ajuste)"
                (st.success if cumple_final_bam else st.error)(f"Resultado final del flujo: {texto_final}")
                nota_pdf(S_SENS, f"Resultado final del flujo: {texto_final}")
            nota_pdf(S_SENS, "El valor del flujo debe ser 16.67 ±0.67 lpm")

        if con_fotos:
            st.divider()
            renderizar_fotos_seccion(S_SENS, "📷 Evidencias de Sensores y Flujo", "fot_sens", multiple=True)

    with st.expander("⚖️ CALIBRACIÓN DE MASAS (FOILS)", expanded=req_comp):
        if es_bam:
            # BAM-1020 (manual Met One, 3.4.7 "Span Membrane" y 6.9 "Zero Filter Background Test"):
            # se compara la masa medida de la membrana span contra su valor de fábrica; criterio < ±5 %.
            ERROR_SPAN_MAX = 5.0
            st.markdown("#### Membrana Span")
            pesos_mas = [1.2, 1, 1.4]
            c1, c2, c3 = st.columns(pesos_mas)
            with c1: st.write("**Lectura**")
            with c2: st.write("**Valor Ideal**")
            with c3: st.write("**Lectura del equipo**")

            c1, c2, c3 = st.columns(pesos_mas)
            with c1: st.write("Zero Count (I1)")
            with c2: st.write("N/A")
            with c3: i1 = st.number_input("Zero Count (I1)", value=None, min_value=0, step=1, format="%d", key="cm_i1", label_visibility="collapsed",
                                          help="Valores típicos entre 600,000 y 2,200,000.")

            c1, c2, c3 = st.columns(pesos_mas)
            with c1: st.write("Span Count (I2)")
            with c2: st.write("N/A")
            with c3: i2 = st.number_input("Span Count (I2)", value=None, min_value=0, step=1, format="%d", key="cm_i2", label_visibility="collapsed")

            c1, c2, c3 = st.columns(pesos_mas)
            with c1: st.write("Measured Mass (mg/cm²)")
            # el valor ideal es la masa de la membrana span de fábrica (certificado del BAM, usualmente 0.800)
            with c2: span_esperado = st.number_input("Expected Span Membrane (mg/cm²)", value=0.8, format="%.4f", step=0.0001, key="cm_span_esp",
                                                     label_visibility="collapsed",
                                                     help="Expected Span Membrane del certificado de fábrica del BAM (usualmente cerca de 0.800).")
            with c3: masa_medida = st.number_input("Measured Mass (mg/cm²)", value=None, format="%.4f", step=0.0001, key="cm_masa_med",
                                                   label_visibility="collapsed")

            # % Error = ((Measured Mass - Expected Span Membrane) / Expected Span Membrane) * 100
            error_span = cumple_span = None
            if masa_medida is not None and span_esperado:
                error_span = (masa_medida - span_esperado) / span_esperado * 100
                cumple_span = abs(error_span) <= ERROR_SPAN_MAX
            c1, c2, c3 = st.columns(pesos_mas)
            with c1: st.write("**% Error**")
            with c2: st.write(f"< ±{ERROR_SPAN_MAX:g}%")
            with c3:
                if error_span is None: st.write("-")
                elif cumple_span: st.success(f"{error_span:.2f}% — Cumple ✅")
                else: st.error(f"{error_span:.2f}% — NO CUMPLE ❌")

            def _cuatro(v): return f"{v:.4f}" if v is not None else None
            enc_masas = ["Lectura", "Valor Ideal", "Lectura del equipo"]
            tabla_pdf(S_MAS, "", enc_masas, ["Zero Count (I1)", "N/A", Caja(i1)], pesos_mas)
            tabla_pdf(S_MAS, "", enc_masas, ["Span Count (I2)", "N/A", Caja(i2)], pesos_mas)
            tabla_pdf(S_MAS, "", enc_masas, ["Measured Mass (mg/cm²)", _cuatro(span_esperado), Caja(_cuatro(masa_medida))], pesos_mas)
            tabla_pdf(S_MAS, "", enc_masas, [Neg("% Error"), f"< ±{ERROR_SPAN_MAX:g}%",
                                             Alerta(f"{error_span:.2f}% - " + ("Cumple" if cumple_span else "NO CUMPLE"), cumple_span) if error_span is not None else ""], pesos_mas)
            nota_pdf(S_MAS, "% Error = ((Measured Mass - Expected Span Membrane) / Expected Span Membrane) x 100. Criterio de aceptación: < ±5%.")
        else:
            st.markdown("#### Ingreso de datos de Foils de Calibración")
            col_cm1, col_cm2 = st.columns(2)
            with col_cm1:
                st.text_input("Equipo de Calibración (Foils)", placeholder="Ej. Foil Set CM3534", key="cm_eq")
                st.text_input("Reference No. / Certificado", placeholder="Ej. FH125C14", key="cm_ref")
            with col_cm2:
                # Sin fecha ni coeficiente predeterminados: dependen del juego de foils y del equipo. Se capturan o se
                # recuperan con el borrador de esta estación/equipo (botón Cargar).
                st.date_input("Fecha de Certificación de Foils", value=None, key="cm_fecha", format="YYYY/MM/DD")
                st.number_input("Mass Coefficient Inicial", format="%.4f", value=None, key="cm_mass_ini", placeholder="Valor actual del equipo",
                                help="Es propio de cada equipo: captúralo de la pantalla del monitor o de su registro anterior.")

            # Thermo 5014i (manual, cap. 4 "Mass Calibration" / "Auto Mass Coefficient", pags. 4-9 a 4-12):
            # 1) se captura el valor del foil SPAN (ug, del certificado); 2) con el foil NULL el equipo promedia ~270 s
            # el conteo beta (1/s); 3) con el foil SPAN promedia otra vez; 4) el equipo calcula el Mass Coef nuevo y la
            # diferencia contra el anterior; se acepta o se rechaza. Relacion del equipo:
            #     masa (ug) = Mass Coef x ln(Beta null / Beta span)  ->  Mass Coef = Foil Value / ln(Beta null / Beta span)
            # Ejemplo del manual: 1328 / ln(12022 / 9911) = 6878.7; contra 7000 -> -1.7 %.
            # Exactitud de masa del manual (Tabla 1-1): +-5 % con foils trazables a NIST.
            TOL_MASA = 5.0
            st.markdown("---")
            st.caption("Procedimiento del manual: Service > Mass Calibration > Mass Coefficient > Auto. Captura el valor del foil "
                       "SPAN, inserta el foil NULL (espera ~270 s), luego el foil SPAN (~270 s) y anota los Beta Avg y el Mass Coef nuevo.")
            pesos_f = [1.4, 1.1, 1.3]
            c1, c2, c3 = st.columns(pesos_f)
            with c1: st.write("**Paso**")
            with c2: st.write("**Valor de referencia**")
            with c3: st.write("**Lectura del equipo**")

            c1, c2, c3 = st.columns(pesos_f)
            with c1: st.write("Foil Value (foil SPAN, µg)")
            with c2: st.number_input("Foil Value (µg)", format="%.1f", value=None, min_value=0.0, key="cm_span_ideal", label_visibility="collapsed",
                                     placeholder="Del certificado",
                                     help="Masa certificada del foil SPAN en µg (p. ej. 1328). Se toma del certificado del juego de foils.")
            with c3: st.write("Se captura en el equipo")

            c1, c2, c3 = st.columns(pesos_f)
            with c1: st.write("Beta Avg con foil NULL (1/s)")
            with c2: st.write("N/A")
            with c3: st.number_input("Beta Avg NULL", format="%.0f", value=None, min_value=0.0, key="cm_beta_cero", label_visibility="collapsed",
                                     help="Beta Avg que muestra el equipo al terminar el cero con el foil NULL (p. ej. 12022).")

            c1, c2, c3 = st.columns(pesos_f)
            with c1: st.write("Beta Avg con foil SPAN (1/s)")
            with c2: st.write("Menor que el NULL")
            with c3: st.number_input("Beta Avg SPAN", format="%.0f", value=None, min_value=0.0, key="cm_beta_span", label_visibility="collapsed",
                                     help="Beta Avg que muestra el equipo al terminar con el foil SPAN (p. ej. 9911).")

            c1, c2, c3 = st.columns(pesos_f)
            with c1: st.write("Mass Coef nuevo (pantalla)")
            with c2: st.write("Se calcula abajo")
            with c3: st.number_input("Mass Coef nuevo", format="%.1f", value=None, min_value=0.0, key="cm_mass_fin", label_visibility="collapsed",
                                     help="MASS COEF que muestra el equipo al terminar el span (p. ej. 6878.7).")
            st.radio("¿Se aceptó el Mass Coef nuevo en el equipo?", ["Sí", "No (se conservó el anterior)"], index=None, horizontal=True, key="cm_acepta")

            foil = st.session_state.get("cm_span_ideal"); b_null = st.session_state.get("cm_beta_cero")
            b_span = st.session_state.get("cm_beta_span"); coef_ini = st.session_state.get("cm_mass_ini")
            coef_fin = st.session_state.get("cm_mass_fin")
            coef_calc = masa_inicial = err_inicial = dif_coef = dif_equipo = orden_ok = None
            if b_null and b_span:
                orden_ok = b_span < b_null
                if orden_ok:
                    ln_ratio = float(np.log(b_null / b_span))
                    if foil: coef_calc = foil / ln_ratio
                    if coef_ini and foil:
                        masa_inicial = coef_ini * ln_ratio                 # lo que medía el equipo antes de calibrar
                        err_inicial = (masa_inicial - foil) / foil * 100
            if coef_ini and coef_fin:
                dif_coef = (coef_fin - coef_ini) / coef_ini * 100          # "difference" que muestra el equipo
            if coef_calc and coef_fin:
                dif_equipo = (coef_fin - coef_calc) / coef_calc * 100

            st.markdown("##### Resultados")
            def _res_fila(titulo, valor, criterio, ok):
                c1, c2, c3 = st.columns(pesos_f)
                with c1: st.write(titulo)
                with c2: st.write(criterio)
                with c3:
                    if valor is None: st.write("-")
                    elif ok is None: st.write(valor)
                    elif ok: st.success(f"{valor} — Cumple ✅")
                    else: st.error(f"{valor} — NO CUMPLE ❌")
            if orden_ok is False:
                st.error("El Beta Avg con foil SPAN debe ser MENOR que con el foil NULL (el foil span atenúa más). Revisa que no estén invertidos.")
            ok_ini = abs(err_inicial) <= TOL_MASA if err_inicial is not None else None
            ok_dif = abs(dif_coef) <= TOL_MASA if dif_coef is not None else None
            ok_eq = abs(dif_equipo) <= 0.5 if dif_equipo is not None else None
            _res_fila("Mass Coef calculado", f"{coef_calc:.1f}" if coef_calc else None, "Foil / ln(NULL/SPAN)", None)
            _res_fila("Coincidencia con el equipo", f"{dif_equipo:+.2f}%" if dif_equipo is not None else None, "±0.5 %", ok_eq)
            _res_fila("Masa medida con coef. inicial (µg)", f"{masa_inicial:.1f}" if masa_inicial else None, "Coef. inicial × ln(NULL/SPAN)", None)
            _res_fila("Error de masa inicial (as found)", f"{err_inicial:+.2f}%" if err_inicial is not None else None, f"±{TOL_MASA:g} %", ok_ini)
            _res_fila("Diferencia Mass Coef (nuevo vs inicial)", f"{dif_coef:+.2f}%" if dif_coef is not None else None, f"±{TOL_MASA:g} %", ok_dif)
            if ok_eq is False:
                st.warning("El Mass Coef del equipo no coincide con el calculado: revisa el Foil Value capturado y los Beta Avg.")
            if ok_dif is False:
                st.warning("La diferencia es mayor a ±5 %: revisa que el foil no esté dañado o sucio, que el calentador esté apagado y "
                           "la temperatura estable (nota del manual, pág. 4-9) y repite la calibración antes de aceptar.")

            for etiqueta, k in [("Equipo de calibración (foils)", "cm_eq"), ("Reference No. / Certificado", "cm_ref"),
                                ("Fecha de certificación de foils", "cm_fecha"), ("Mass Coefficient inicial", "cm_mass_ini")]:
                kv(S_MAS, etiqueta, st.session_state.get(k))
            enc_masas = ["Paso", "Valor de referencia", "Lectura del equipo"]
            def _f(v, d=1): return f"{v:.{d}f}" if v is not None else None
            def _al(v, ok): return Alerta(f"{v} - " + ("Cumple" if ok else "NO CUMPLE"), ok) if v is not None and ok is not None else ""
            tabla_pdf(S_MAS, "", enc_masas, ["Foil Value (foil SPAN, µg)", Caja(_f(foil)), "Capturado en el equipo"], pesos_f)
            tabla_pdf(S_MAS, "", enc_masas, ["Beta Avg con foil NULL (1/s)", "N/A", Caja(_f(b_null, 0))], pesos_f)
            tabla_pdf(S_MAS, "", enc_masas, ["Beta Avg con foil SPAN (1/s)", "Menor que el NULL", Caja(_f(b_span, 0))], pesos_f)
            tabla_pdf(S_MAS, "", enc_masas, ["Mass Coef nuevo (calculado / equipo)", Caja(_f(coef_calc)), Caja(_f(coef_fin))], pesos_f)
            tabla_pdf(S_MAS, "", enc_masas, [Neg("Error de masa inicial (as found)"), f"±{TOL_MASA:g} %",
                                             _al(f"{err_inicial:+.2f}%" if err_inicial is not None else None, ok_ini)], pesos_f)
            tabla_pdf(S_MAS, "", enc_masas, [Neg("Diferencia Mass Coef (nuevo vs inicial)"), f"±{TOL_MASA:g} %",
                                             _al(f"{dif_coef:+.2f}%" if dif_coef is not None else None, ok_dif)], pesos_f)
            kv(S_MAS, "¿Se aceptó el Mass Coef nuevo?", st.session_state.get("cm_acepta"))
            nota_pdf(S_MAS, "Manual Thermo 5014i, cap. 4 (Auto Mass Coefficient): Mass Coef = Foil Value / ln(Beta NULL / Beta SPAN). "
                            "Error inicial = (Coef. inicial x ln(NULL/SPAN) - Foil Value) / Foil Value x 100. "
                            "Diferencia = (Coef. nuevo - Coef. inicial) / Coef. inicial x 100. Criterio: ±5 % (exactitud de masa con foils NIST).")
            if err_inicial is not None or dif_coef is not None:
                datos_resumen["Calibración de masas (foils)"] = (
                    "Cumple" if all(o is not False for o in (ok_ini, ok_dif, ok_eq, orden_ok)) else "NO CUMPLE")

        if con_fotos:
            st.divider()
            renderizar_fotos_seccion(S_MAS, "📷 Evidencia de Calibración de Masas", "fot_mas", multiple=True)

# ==========================================
# 5. VERIFICACIÓN Y AJUSTE DE FLUJO (SÓLO GASES)
# ==========================================
if es_gas:
    with st.expander("💨 VERIFICACIÓN Y AJUSTE DE FLUJO", expanded=req_basico):
        col_cal1, col_cal2 = st.columns(2)
        with col_cal1:
            st.markdown("**Calibrador de Flujo**")
            st.text_input("Fabricante", value=fab_cal1_def, key="fab_cal1")
            st.text_input("Modelo", value=mod_cal1_def, key="mod_cal1")
            st.text_input("N/S Calibrador de Flujo", key="ns_cal1")

        with col_cal2:
            st.markdown("**Certificación**")
            st.text_input("Laboratorio", value=lab_cal1_def, key="lab_cal1")
            st.text_input("Técnico", value=tec_cal1_def, key="tec_cal1")
            st.date_input("Fecha de calibración/certificado", fecha_cal1_def, key="vig_cal1")
            st.text_input("No de certificado", value=cert_cal1_def, key="cert_cal1")

        for etiqueta, k, grupo in [("Fabricante", "fab_cal1", "Calibrador de Flujo"), ("Modelo", "mod_cal1", "Calibrador de Flujo"),
                                   ("N/S Calibrador de Flujo", "ns_cal1", "Calibrador de Flujo"), ("Laboratorio", "lab_cal1", "Certificación"),
                                   ("Técnico", "tec_cal1", "Certificación"), ("Fecha de calibración/certificado", "vig_cal1", "Certificación"),
                                   ("No de certificado", "cert_cal1", "Certificación")]:
            kv(S_FLU, etiqueta, st.session_state.get(k), grupo)

        def render_tabla_flujo_gases(titulo, key_prefix):
            """Devuelve (lectura volumétrica, cumple). Sin lectura no hay evaluación (None)."""
            pesos_flujo = [2, 1, 1.5, 1.5, 1.5]
            enc_flujo = ["Parámetro", "Ideal", "Medición", "% Desviación", "Resultado"]
            st.markdown(f"#### {titulo}")
            c1, c2, c3, c4, c5 = st.columns(pesos_flujo)
            with c1: st.write("Flujo Estandar (scc/min)")
            with c2: st.write("-")
            with c3: val_est = st.number_input("val_est", format="%.4f", key=f"{key_prefix}_est", label_visibility="collapsed", value=None)
            with c4: st.write("-")
            with c5: st.write("-")

            ideal_txt = f"{flujo_rango[0]:g} - {flujo_rango[1]:g}" if flujo_rango else str(flujo_ideal_vol)
            c1, c2, c3, c4, c5 = st.columns(pesos_flujo)
            with c1: st.write("Flujo Volumétrico (cc/min)")
            with c2: st.write(ideal_txt)
            with c3: val = st.number_input("val_vol", format="%.4f", key=f"{key_prefix}_vol", label_visibility="collapsed", value=None)

            resultado_cumple, desv_txt = None, ""
            if val is not None:
                desv = (val - flujo_ideal_vol) / flujo_ideal_vol
                resultado_cumple = (flujo_rango[0] <= val <= flujo_rango[1]) if flujo_rango else abs(desv) <= flujo_tol
                desv_txt = f"{desv * 100:.2f}%"
            with c4: st.write(desv_txt or "-")
            with c5:
                if resultado_cumple is not None:
                    if resultado_cumple: st.success("Cumple ✅")
                    else: st.error("NO CUMPLE ❌")
                else: st.write("-")

            tabla_pdf(S_FLU, titulo, enc_flujo, ["Flujo Estandar (scc/min)", "-", Caja(val_est), "", ""], pesos_flujo)
            tabla_pdf(S_FLU, titulo, enc_flujo, ["Flujo Volumétrico (cc/min)", ideal_txt, Caja(val), desv_txt, _res(resultado_cumple)], pesos_flujo)
            return val, resultado_cumple

        if flujo_rango:
            st.caption(f"Rango aceptable del flujo volumétrico: {flujo_rango[0]:g} a {flujo_rango[1]:g} cc/min "
                       f"(la desviación se muestra respecto a {flujo_ideal_vol} cc/min, el centro del rango).")
        else:
            st.caption(f"Tolerancia del flujo volumétrico: ± {flujo_tol * 100:g}% respecto a {flujo_ideal_vol} cc/min.")
        _, cumple_verif_gas = render_tabla_flujo_gases("Verificación", "verif")
        if cumple_verif_gas is None:
            st.info("Captura el flujo volumétrico para saber si se requiere ajuste.")
        else:
            req_ajuste_final = "No" if cumple_verif_gas else "SÍ"
            st.markdown(f"#### ¿Requiere ajuste volumétrico?: **{req_ajuste_final}**")
            nota_pdf(S_FLU, f"¿Requiere ajuste volumétrico?: {req_ajuste_final}")

        # El ajuste solo se muestra (y solo llega al PDF) cuando la verificación no cumple
        if cumple_verif_gas is False:
            _, cumple_ajuste_gas = render_tabla_flujo_gases("Ajuste", "ajus")
            if cumple_ajuste_gas is not None:
                nota_pdf(S_FLU, f"Resultado final del flujo: {'Cumple' if cumple_ajuste_gas else 'NO CUMPLE'} (después del ajuste)")

# ==========================================
# DEFINICIÓN FUNCIÓN DE REVISIÓN DETALLADA
# ==========================================
def encabezado_componentes():
    c1, c2, c3, c4, c5 = st.columns([2.2, 1.1, 1.1, 1.1, 3])
    with c1: st.write("**Componente**")
    with c2: st.write("**Estado**")
    with c3: st.markdown("<b>Limpieza</b>", unsafe_allow_html=True)
    with c4: st.markdown("<b>Reemplazo</b>", unsafe_allow_html=True)
    with c5: st.write("**Observaciones**")

# BAM: limpieza, revisión, reemplazo y revisión detallada van juntos en una sola tabla de componentes.
# "Bomba" y "Bomba de Vacío" se unen en una fila; "O-rings" se une con "Sistema neumático y O-rings".
COMPONENTES_BAM = [("Gabinete", "bam_c_gab"), ("Tubo de la traza", "bam_c_tub"), ("Cabezal", "bam_c_cab"),
                   ("Tarjetas electrónicas", "bam_c_tarj"), ("Ventilador", "bam_c_vent"), ("Celda de medición", "bam_c_celd"),
                   ("Display", "bam_c_disp"), ("Calefactor de la traza", "bam_c_calf"), ("Traza", "bam_c_traza"),
                   ("Fugas", "bam_c_fugas"), ("Fuente de voltaje", "bam_c_fvolt"), ("Cinta de vidrio / filtro", "bam_c_cinta"),
                   ("Bomba de vacío", "bam_c_bomba"), ("Sistema neumático y O-rings", "d_orings_pm"),
                   ("Sensores de humedad / temperatura", "d_sensores")]
# Thermo 5014i: la misma tabla única que el BAM (antes eran filas de texto de Limpieza de / Revisión de / Reemplazo de)
COMPONENTES_THERMO = [("Gabinete", "th_c_gab"), ("Tubo de la traza", "th_c_tub"), ("Cabezal", "th_c_cab"),
                      ("Cortador de partículas", "th_c_cort"), ("Tarjetas electrónicas", "th_c_tarj"), ("Ventiladores", "th_c_vent"),
                      ("Celda de medición", "th_c_celd"), ("Display", "th_c_disp"), ("Calefactor de la traza", "th_c_calf"),
                      ("Traza", "th_c_traza"), ("Fugas", "th_c_fugas"), ("Fuente de voltaje", "th_c_fvolt"),
                      ("Ventilador de fuente", "th_c_vfuente"), ("Cinta de vidrio / filtro", "th_c_cinta"),
                      ("Rodamiento de celda", "th_c_rod"), ("Bomba de vacío", "th_c_bomba"),
                      ("Sistema neumático y O-rings", "d_orings_pm"), ("Sensores de humedad / temperatura", "d_sensores")]

def bloque_revision_detallada():
    """Función para encapsular la sección Detallada y moverla dinámicamente."""
    with st.expander("🔍 REVISIÓN DETALLADA DE COMPONENTES", expanded=req_comp):
        pdf_ctx["sec"], pdf_ctx["sub"] = S_DET, ""
        
        if con_fotos:
            renderizar_fotos_seccion(S_DET, "📷 Evidencias de Mantenimiento y Componentes", "fot_lim", multiple=True)
            st.divider()

        encabezado_componentes()

        if es_gas:
            if gas_sel in ["Ozono (O3)", "Monóxido de Carbono (CO)"]:
                fila_comp("Bomba de Vacío externa", "d_bomba")
                fila_comp("Tubería", "d_tub")
                fila_comp("Filtro interno de 47 mm", "d_fil_i")
                fila_comp("Bomba de Vacío Interna", "d_bomba_i")
                fila_comp("O-rings de celda de reacción", "d_orings")
                fila_comp("Filtros sinterizados", "d_fsint")
                fila_comp("Orificios críticos", "d_orit")
                fila_comp("Ventilador de fuente", "d_vent")
                fila_comp("Tubo de celda de reacción", "d_tubo")
                fila_comp("Filtro óptico", "d_fopt")
                fila_comp("Tarjetas electrónicas", "d_tarj")
                fila_comp("Fuente de voltaje", "d_fvolt")
            else: 
                fila_comp("Bomba de Vacío externa", "d_bomba_gn")
                fila_comp("Generador de Ozono", "d_gen_gn")
                fila_comp("Permapure", "d_perm_gn")
        elif es_particulas:
            fila_comp("Sensores de humedad / temperatura", "d_sensores")
            fila_comp("Sistema neumático y O-rings", "d_orings_pm")

# ==========================================
# DIAGNÓSTICO: PRUEBAS REALIZADAS PARA DETECTAR EL PROBLEMA
# ==========================================
def agregar_prueba():
    st.session_state["dx_n_pruebas"] = st.session_state.get("dx_n_pruebas", 3) + 1

if es_diagnostico:
    with st.expander("🧪 PRUEBAS REALIZADAS PARA DETECTAR EL PROBLEMA", expanded=True):
        st.caption("Registra cada prueba que hiciste y lo que obtuviste. Ejemplos: prueba de fugas, voltajes de la fuente, "
                   "vacío de la bomba, comunicación, lecturas de sensores, conteos beta, voltaje de la lámpara UV o del PMT, "
                   "temperatura del convertidor.")
        pesos_pru = [2, 2, 1.1, 2.4]
        enc_pru = ["Prueba realizada", "Resultado obtenido", "Estado", "Observaciones"]
        c1, c2, c3, c4 = st.columns(pesos_pru)
        c1.write("**Prueba realizada**"); c2.write("**Resultado obtenido**"); c3.write("**Estado**"); c4.write("**Observaciones**")
        filas_pdf = 0
        for i in range(st.session_state.get("dx_n_pruebas", 3)):
            c1, c2, c3, c4 = st.columns(pesos_pru, vertical_alignment="top")
            nombre_pr = c1.text_input("Prueba", key=f"dx_pr_{i}_nom", label_visibility="collapsed", placeholder="Ej. Prueba de fugas" if i == 0 else "")
            res_pr = c2.text_input("Resultado", key=f"dx_pr_{i}_res", label_visibility="collapsed", placeholder="Ej. 2 mmHg en 5 min" if i == 0 else "")
            est_pr = c3.selectbox("Estado", ["-", "Normal", "Anormal"], key=f"dx_pr_{i}_est", label_visibility="collapsed",
                                  format_func=lambda v: {"Normal": "Normal 🟢", "Anormal": "Anormal 🔴"}.get(v, v))
            obs_pr = c4.text_area("Observaciones", key=f"dx_pr_{i}_obs", label_visibility="collapsed", height="content")
            if (nombre_pr or "").strip() or (res_pr or "").strip() or est_pr != "-" or (obs_pr or "").strip():
                estado_pdf = Alerta(est_pr, est_pr == "Normal") if est_pr != "-" else Caja("")
                tabla_pdf(S_PRU, "", enc_pru, [Caja(nombre_pr), Caja(res_pr), estado_pdf, Caja(obs_pr)], pesos_pru)
                filas_pdf += 1
        st.button("➕ Agregar otra prueba", on_click=agregar_prueba)
        if not filas_pdf:
            nota_pdf(S_PRU, "No se registraron pruebas.")
        st.divider()
        renderizar_fotos_seccion(S_PRU, "📷 Evidencias de las pruebas", "fot_pru", multiple=True)

# ==========================================
# 6. LIMPIEZA, REVISIÓN Y REEMPLAZO
# ==========================================
with st.expander("🔍 LIMPIEZA, REVISIÓN Y REEMPLAZO", expanded=req_basico):
    pdf_ctx["sec"], pdf_ctx["sub"] = S_LIM, ""
    if es_gas:
        encabezado_componentes()

        if gas_sel == "Ozono (O3)":
            fila_comp("Lámpara UV (revisión electrónica)", "b_lamp")
            fila_comp("Mangueras", "b_mang")
            fila_comp("Válvulas de calibración", "b_valv")
            fila_comp("Filtro externo de 47 mm", "b_fil")
        elif gas_sel == "Óxidos de Nitrógeno (NOx)":
            fila_comp("Tubería", "b_tub")
            fila_comp("Mangueras", "b_mang_nox")
            fila_comp("Generador de Ozono", "b_gen")
        elif gas_sel == "Monóxido de Carbono (CO)":
            fila_comp("Tubería", "b_tub_co")
            fila_comp("Mangueras", "b_mang_co")
            fila_comp("Filtro externo de 47 mm", "b_fil_co")
        elif gas_sel == "Dióxido de Azufre (SO2)":
            fila_comp("Tubería", "b_tub_so2")
            fila_comp("Mangueras", "b_mang_so2")
            fila_comp("Lámpara UV", "b_lamp_so2")
    
    elif es_particulas:  # BAM y Thermo: limpieza, revisión, reemplazo y revisión detallada en una sola tabla
        if con_fotos:
            renderizar_fotos_seccion(S_LIM, "📷 Evidencias de Mantenimiento y Componentes", "fot_lim", multiple=True)
            st.divider()
        encabezado_componentes()
        for nombre_comp, key_comp in (COMPONENTES_BAM if es_bam else COMPONENTES_THERMO):
            fila_comp(nombre_comp, key_comp)

# (!!!) LÓGICA CONDICIONAL DE LA SECCIÓN DETALLADA
if es_externo and not es_particulas:  # en BAM y Thermo la revisión detallada va dentro de Limpieza, revisión y reemplazo
    bloque_revision_detallada()

# ==========================================
# BLOQUES ESPECÍFICOS PARA GASES (CERO-SPAN Y MULTIPUNTO)
# ==========================================
if es_gas:
    with st.expander("📑 DATOS DEL CALIBRADOR DE GASES", expanded=req_cs):
        col_cal3, col_cal4 = st.columns(2)
        with col_cal3:
            st.text_input("Fabricante", value=fab_cal2_def, key="fab_calib2")
            st.text_input("Modelo", value=mod_cal2_def, key="mod_calib2")
            st.text_input("N/S Calibrador de Gases", key="ns_calib2")
        with col_cal4:
            st.markdown("**Certificación**")
            st.text_input("Laboratorio", value=lab_cal2_def, key="lab_calib2")
            st.text_input("Técnico", value=tec_cal2_def, key="tec_calib2")
            st.date_input("Fecha de calibración/certificado", fecha_cal2_def, key="vig_calib2")
        for etiqueta, k, grupo in [("Fabricante", "fab_calib2", ""), ("Modelo", "mod_calib2", ""), ("N/S Calibrador de Gases", "ns_calib2", ""),
                                   ("Laboratorio", "lab_calib2", "Certificación"), ("Técnico", "tec_calib2", "Certificación"),
                                   ("Fecha de calibración/certificado", "vig_calib2", "Certificación")]:
            kv(S_CAL, etiqueta, st.session_state.get(k), grupo)

    with st.expander("⚖️ VERIFICACIÓN CERO-SPAN", expanded=req_cs):
        col_cs_izq, col_cs_der = st.columns(2)
        with col_cs_izq:
            c1, c2, c3 = st.columns([2, 1, 1])
            with c1: st.write("")
            with c2: st.write("**Inicial**")
            with c3: st.write("**Final**")
            
            if gas_sel in ["Ozono (O3)", "Monóxido de Carbono (CO)", "Dióxido de Azufre (SO2)"]:
                c1, c2, c3 = st.columns([2, 1, 1])
                with c1: st.write("Ganancia")
                with c2: st.number_input("ini", format="%.4f", key="cs_g_i", label_visibility="collapsed", value=None)
                with c3: st.number_input("fin", format="%.4f", key="cs_g_f", label_visibility="collapsed", value=None)
                c1, c2, c3 = st.columns([2, 1, 1])
                with c1: st.write("Zero Offset (ppb/ppm)")
                with c2: st.number_input("ini", format="%.4f", key="cs_z_i", label_visibility="collapsed", value=None)
                with c3: st.number_input("fin", format="%.4f", key="cs_z_f", label_visibility="collapsed", value=None)
                for param, kp in [("Ganancia", "cs_g_"), ("Zero Offset (ppb/ppm)", "cs_z_")]:
                    tabla_pdf(S_CS, "", ["", "Inicial", "Final"], [param, Caja(st.session_state.get(f"{kp}i")), Caja(st.session_state.get(f"{kp}f"))], [2, 1, 1])
            else:
                for param, kp in [("Ganancia NO", "cs_gn_"), ("Ganancia Aux (NOx)", "cs_gax_"), ("Zero Offset NO", "cs_zno_"), ("Zero Offset NO2", "cs_zno2_")]:
                    c1, c2, c3 = st.columns([2, 1, 1])
                    with c1: st.write(param)
                    with c2: st.number_input("ini", format="%.4f", key=f"{kp}i", label_visibility="collapsed", value=None)
                    with c3: st.number_input("fin", format="%.4f", key=f"{kp}f", label_visibility="collapsed", value=None)
                    tabla_pdf(S_CS, "", ["", "Inicial", "Final"], [param, Caja(st.session_state.get(f"{kp}i")), Caja(st.session_state.get(f"{kp}f"))], [2, 1, 1])

        with col_cs_der:
            st.markdown("**Tiempo de respuesta al suministrar gas**")
            for gas, kp in [("Cero", "tr_c"), ("Span", "tr_s")]:
                c1, c2, c3 = st.columns([1, 2, 1])
                with c1: st.write(gas)
                with c2: st.number_input("val", format="%.4f", key=kp, label_visibility="collapsed", value=None)
                with c3: st.write("min")
                tabla_pdf(S_CS, "Tiempo de respuesta al suministrar gas", None, [gas, Caja(st.session_state.get(kp)), "min"], [1, 2, 1])

        col_cs_cero, col_cs_span = st.columns(2)
        dif_c = desv_s = None
        
        with col_cs_cero:
            st.markdown("#### Concentración Cero")
            c1, c2, c3 = st.columns(3)
            val_cg_ideal = 0.0
            with c1: val_cg = st.number_input("Cero Gen", format="%.4f", value=val_cg_ideal, disabled=True, key="vcg")
            with c2: resp_c = st.number_input("Resp Cero", value=None, format="%.4f", key="rac")
            with c3:
                if resp_c is not None:
                    dif_c = resp_c - val_cg
                    st.write(f"Dif: **{dif_c:.4f}**")
                    if -cero_tol <= dif_c <= cero_tol: st.success("Cumple ✅")
                    else: st.error("NO CUMPLE ❌")
        with col_cs_span:
            st.markdown("#### Concentración Span")
            c1, c2, c3 = st.columns(3)
            # Editable: con una mezcla multigas el span de cada gas es el que indica el calibrador (p. ej. ~37.6 ppm de CO)
            with c1: val_sg = st.number_input("Span Gen", format="%.4f", value=span_gen_default, min_value=0.0, key=f"vsg_{gas_sel}")
            with c2: resp_s = st.number_input("Resp Span", value=None, format="%.4f", key="ras")
            with c3:
                if resp_s is not None and val_sg:
                    desv_s = (resp_s - val_sg) / val_sg
                    st.write(f"% desv: **{desv_s * 100:.2f}%**")
                    if -0.03 <= desv_s <= 0.03: st.success("Cumple ✅")
                    else: st.error("NO CUMPLE ❌")

        tabla_pdf(S_CS, "Concentración Cero", ["Cero Gen", "Resp Cero", "Diferencia", "Resultado"],
                  [Caja(val_cg), Caja(resp_c), f"{dif_c:.4f}" if dif_c is not None else "",
                   _res(-cero_tol <= dif_c <= cero_tol if dif_c is not None else None)])
        tabla_pdf(S_CS, "Concentración Span", ["Span Gen", "Resp Span", "% desv", "Resultado"],
                  [Caja(val_sg), Caja(resp_s), f"{desv_s * 100:.2f}%" if desv_s is not None else "",
                   _res(-0.03 <= desv_s <= 0.03 if desv_s is not None else None)])
                   
        if con_fotos:
            st.divider()
            renderizar_fotos_seccion(S_CS, "📷 Evidencia de Cero-Span", "fot_cs", multiple=True, desc_default="Pantalla Cero-Span")

    with st.expander("📈 CALIBRACIÓN MULTIPUNTO", expanded=req_comp):
        col_pts, col_res = st.columns([1.5, 1])
        with col_pts:
            # Los valores del calibrador son editables: en una mezcla multigas (NO, SO2 y CO del mismo cilindro)
            # cada gas recibe una concentración distinta de la nominal, p. ej. 0.400 ppm de NO con ~35 ppm de CO.
            st.caption(f"Valores del calibrador editables. Cada punto debe quedar dentro de ±{MUL_TOL_PUNTO * 100:.1f} % "
                       f"del valor generado (el cero, dentro de ±{cero_tol:g}).")
            c1, c2, c3, c4 = st.columns(4)
            for col, titulo in zip((c1, c2, c3, c4), ("Calibrador", "Analizador", "Diferencia", "% Desv.")):
                with col: st.markdown(f"**{titulo}**")
            x_vals, y_vals, desviaciones, puntos_ok = [], [], [], []
            for i, cal_def in enumerate(puntos_multipunto):
                c1, c2, c3, c4 = st.columns(4)
                with c1: cal_val = st.number_input("cal", format="%.4f", value=cal_def, min_value=0.0, key=f"mc_{i}_{gas_sel}", label_visibility="collapsed")
                with c2: ana_val = st.number_input("ana", value=None, key=f"ma_{i}_{gas_sel}", format="%.4f", label_visibility="collapsed")
                ok_punto = dif = desv = None
                if ana_val is not None and cal_val is not None:
                    dif = ana_val - cal_val
                    if cal_val != 0:
                        desv = dif / cal_val
                        desviaciones.append(desv)
                        ok_punto = abs(desv) <= MUL_TOL_PUNTO + 1e-9
                    else:
                        ok_punto = abs(dif) <= cero_tol + 1e-9
                    puntos_ok.append(ok_punto)
                    x_vals.append(cal_val); y_vals.append(ana_val)
                with c3:
                    if dif is not None: st.write(f"**{dif:.4f}**")
                with c4:
                    if ok_punto is not None:
                        st.write(f"{'✅' if ok_punto else '❌'} {desv * 100:.2f}%" if desv is not None else ("✅ Cero" if ok_punto else "❌ Cero"))
                tabla_pdf(S_MUL, "", ["Calibrador", "Analizador", "Diferencia", "% Desviación", "Resultado"],
                          [Caja(cal_val), Caja(ana_val), f"{dif:.4f}" if dif is not None else "",
                           f"{desv * 100:.2f}%" if desv is not None else "", _res(ok_punto)])

        m = b = r2 = promedio = None
        if len(x_vals) > 1:
            try:
                m, b = np.polyfit(np.array(x_vals), np.array(y_vals), 1)
                r_matrix = np.corrcoef(x_vals, y_vals)
                r2 = r_matrix[0,1]**2
                if desviaciones: promedio = sum(desviaciones) / len(desviaciones)
            except: pass

        with col_res:
            if m is not None:
                lim_b = 2.0 if gas_sel == "Monóxido de Carbono (CO)" else 0.02
                
                cond_m = 0.98 <= m <= 1.02
                cond_b = -lim_b <= b <= lim_b
                cond_r2 = r2 > 0.99
                
                st.write("**Pendiente (m)**")
                c1, c2 = st.columns([1, 4])
                with c1: st.write("✅" if cond_m else "❌")
                with c2: st.markdown(f"#### {m:.5f}")
                
                st.write("**Intercepto (b)**")
                c1, c2 = st.columns([1, 4])
                with c1: st.write("✅" if cond_b else "❌")
                with c2: st.markdown(f"#### {b:.5f}")
                
                st.write("**R²**")
                c1, c2 = st.columns([1, 4])
                with c1: st.write("✅" if cond_r2 else "❌")
                with c2: st.markdown(f"#### {r2:.6f}")
                
                cond_puntos = all(puntos_ok)
                st.write(f"**Puntos dentro de ±{MUL_TOL_PUNTO * 100:.1f} %**")
                c1, c2 = st.columns([1, 4])
                with c1: st.write("✅" if cond_puntos else "❌")
                with c2: st.markdown(f"#### {sum(puntos_ok)} de {len(puntos_ok)}")

                aprobado = cond_m and cond_b and cond_r2 and cond_puntos

                for etiqueta, valor in [("Pendiente (m)", f"{m:.5f}"), ("Intercepto (b)", f"{b:.5f}"), ("R2", f"{r2:.6f}"),
                                        (f"Puntos dentro de ±{MUL_TOL_PUNTO * 100:.1f} %", f"{sum(puntos_ok)} de {len(puntos_ok)}")]:
                    tabla_pdf(S_MUL, "Regresión", None, [etiqueta, Caja(valor)], [1, 1])
                tabla_pdf(S_MUL, "Regresión", None, ["Resultado", Alerta("MULTIPUNTO APROBADO" if aprobado else "MULTIPUNTO RECHAZADO", aprobado)], [1, 1])
                if aprobado: st.success("✅ MULTIPUNTO APROBADO")
                else: st.error("❌ MULTIPUNTO RECHAZADO")

            else:
                st.info("Ingresa los datos para regresión.")

        if m is not None:
            st.divider()
            col_graf, col_ley = st.columns([1.5, 1], gap="medium")
            
            with col_ley:
                st.write("<br>", unsafe_allow_html=True)
                st.markdown("""
                <div style='background-color:#f0f2f6; padding:15px; border-radius:5px; border:1px solid #ccc;'>
                    <b style='font-size: 16px;'>Análisis de resultados y criterios de aceptación</b><br>
                    <span style='font-size: 14px;'>
                    <br>La calibración será aceptada sí: <i>(Depende de la marca y modelo de equipo estos criterios)</i><br><br>
                    • El gradiente (m) se encuentra entre los valores de 0.98 y 1.02<br>
                    • La intercepción (b) esté entre - 2 a + 2<br>
                    • La correlación (R²) es mayor que 0.99.<br>
                    • Cada punto queda dentro de ±2.5 % del valor del calibrador (el cero, dentro de su tolerancia).<br><br>
                    <b>Rechazar la calibración si el criterio de arriba no se obtiene. La calibración puede fallar por fugas o por el depurador.</b>
                    </span>
                </div>
                """, unsafe_allow_html=True)

            with col_graf:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=x_vals, y=y_vals, mode='markers', name='Datos', marker=dict(color='#00B2A9', size=10)))
                x_line = np.linspace(min(x_vals), max(x_vals), 100)
                y_line = m * x_line + b
                fig.add_trace(go.Scatter(x=x_line, y=y_line, mode='lines', name='Ajuste Lineal', line=dict(color='#F37021')))
                fig.update_layout(title="Regresión Lineal: Calibrador vs Analizador", xaxis_title="Calibrador", yaxis_title="Analizador", 
                                  height=350, margin=dict(l=20, r=20, t=40, b=20))
                st.plotly_chart(fig, use_container_width=True)

            # La gráfica del PDF se dibuja con reportlab a partir de los mismos datos (no depende de kaleido ni de un navegador)
            _sec(S_MUL)["regresion"] = {"x": list(x_vals), "y": list(y_vals), "m": float(m), "b": float(b)}

        if con_fotos:
            st.divider()
            renderizar_fotos_seccion(S_MUL, "📷 Gráfica de Calibración Multipunto (Envidas y analizador)", "fot_mul", multiple=True, desc_default="Gráfica Multipunto Envidas")

# (!!!) LÓGICA CONDICIONAL DE LA SECCIÓN DETALLADA
if not es_externo and not es_particulas:
    bloque_revision_detallada()

# ==========================================
# DIAGNÓSTICO: RESULTADO
# ==========================================
OPC_FUNCIONA = ["Selecciona una opción...", "Sí", "No", "Parcialmente"]
if es_diagnostico:
    with st.expander("✅ RESULTADO DEL DIAGNÓSTICO", expanded=True):
        st.markdown("**¿El equipo queda funcionando? \\***")
        funciona = st.radio("¿El equipo queda funcionando?", OPC_FUNCIONA, horizontal=True, key="dx_funciona", label_visibility="collapsed")
        if funciona == "Sí": st.success("El equipo queda funcionando ✅")
        elif funciona == "No": st.error("El equipo NO queda funcionando ❌")
        elif funciona == "Parcialmente": st.warning("El equipo queda funcionando parcialmente ⚠️")
        st.markdown("**Motivo / justificación \\***")
        motivo = st.text_area("Motivo", key="dx_motivo", label_visibility="collapsed", height="content",
                              placeholder="Explica por qué el equipo queda (o no) funcionando y en qué condiciones...")
        st.markdown("**Refacciones o acciones requeridas**")
        refacciones = st.text_area("Refacciones", key="dx_refacc", label_visibility="collapsed", height="content",
                                   placeholder="Piezas a reemplazar, número de parte, servicio pendiente...")
        kv(S_DXR, "¿El equipo queda funcionando?",
           Alerta(funciona, funciona == "Sí") if funciona in ("Sí", "No", "Parcialmente") else "")
        _sec(S_DXR)["textos_final"] += [("Motivo / justificación", motivo, ""), ("Refacciones o acciones requeridas", refacciones, "")]

# ==========================================
# 10. RESUMEN Y FIRMAS
# ==========================================
with st.expander("✍ RESUMEN Y FIRMAS FINALES", expanded=True):
    st.markdown("**Observaciones Generales**")
    obs_gen = st.text_area("Obs Gen", placeholder="Mencionar anomalías...", label_visibility="collapsed", key="res_obs", height="content")
    st.markdown("**Conclusiones**")
    conclusiones = st.text_area("Conclusiones", placeholder="Mencionar conclusiones...", label_visibility="collapsed", key="res_conc", height="content")

    st.write("<br>", unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        st.markdown("<div class='header-firma'>Técnico / Operador</div>", unsafe_allow_html=True)
        st.text_input(etq_empresa_tec, value=tec_empresa_def, key="e_tec")
        st.text_input("Nombre", value=tec_nombre_def, key="n_tec")
        st.date_input("Fecha", datetime.date.today(), key="f_tec")
        st.markdown("""<div style="display: flex; align-items: flex-end; margin-top: 30px;"><span style="font-weight: bold; margin-right: 15px;">Firma:</span><div class="linea-firma"></div></div>""", unsafe_allow_html=True)

    with c2:
        st.markdown("<div class='header-firma'>Supervisado / Revisado por</div>", unsafe_allow_html=True)
        st.text_input("Institución", value="SEMADET", disabled=sin_predeterminados, key="e_sup")
        st.text_input("Nombre", value=sup_nombre_def if not sin_predeterminados else "", key="n_sup")
        st.date_input("Fecha", datetime.date.today(), key="f_sup")
        st.markdown("""<div style="display: flex; align-items: flex-end; margin-top: 30px;"><span style="font-weight: bold; margin-right: 15px;">Firma:</span><div class="linea-firma"></div></div>""", unsafe_allow_html=True)

    with c3:
        st.markdown("<div class='header-firma'>Supervisor SEMADET</div>", unsafe_allow_html=True)
        st.text_input("Cargo", value="Coordinador Especializado", key="c_sema")
        st.text_input("Nombre", value="Beatriz Rodriguez Perez", key="n_sema", placeholder="Nombre del supervisor...")
        st.date_input("Fecha", datetime.date.today(), key="f_sema")
        st.markdown("""<div style="display: flex; align-items: flex-end; margin-top: 30px;"><span style="font-weight: bold; margin-right: 15px;">Firma:</span><div class="linea-firma"></div></div>""", unsafe_allow_html=True)

st.divider()

# ==========================================
# ENVÍO DE DATOS A GOOGLE DRIVE Y PDF
# ==========================================
def preparar_resumen():
    """Agrega a pdf_secciones el resumen y las firmas con los valores capturados en esta ejecución."""
    pdf_secciones.pop(S_RES, None)
    _sec(S_RES)["firmas"] = True
    _sec(S_RES)["textos"] = [("Observaciones Generales", st.session_state.get("res_obs"), "Mencionar anomalías..."),
                             ("Conclusiones", st.session_state.get("res_conc"), "Mencionar conclusiones...")]

    for grupo, campos in [("Técnico / Operador", [(etq_empresa_tec, "e_tec"), ("Nombre", "n_tec"), ("Fecha", "f_tec")]),
                          ("Supervisado / Revisado por", [("Institución", "e_sup"), ("Nombre", "n_sup"), ("Fecha", "f_sup")]),
                          ("Supervisor SEMADET", [("Cargo", "c_sema"), ("Nombre", "n_sema"), ("Fecha", "f_sema")])]:
        for etiqueta, k in campos: kv(S_RES, etiqueta, st.session_state.get(k), grupo)

preparar_resumen()
# Fotografía de los datos de esta ejecución: el PDF descargado y el enviado se construyen con exactamente lo mismo
_titulo_pdf, _subtitulo_pdf = titulo_formato, subtitulo_formato
_logo_pdf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "simaj.png")
_secciones_pdf = [(s, pdf_secciones[s]) for s in ORDEN_PDF if s in pdf_secciones]

def generar_pdf():
    return construir_pdf(_titulo_pdf, _subtitulo_pdf, _secciones_pdf, _logo_pdf)

def codigo_equipo():
    """Código del equipo usado en el nombre del archivo y en la carpeta de Drive (O3, NOx, CO, SO2, PM10_BAM, PM2.5_Thermo...)."""
    if es_gas: return {"Ozono (O3)": "O3", "Óxidos de Nitrógeno (NOx)": "NOx", "Monóxido de Carbono (CO)": "CO", "Dióxido de Azufre (SO2)": "SO2"}.get(gas_sel, "")
    return f"{pm_tipo}_{'BAM' if es_bam else 'Thermo'}"

def nombre_base_archivo():
    est_cod = ABREV_ESTACION.get(estacion_sel, "XXX")
    gas_cod = codigo_equipo()

    # estaciones sin número de serie registrado: se marca en lugar de dejar un segmento vacío ("__")
    serie = _segmento_archivo(num_serie_val, "SIN-NS")
    if es_diagnostico:  # sin estación: fecha, DX, equipo y número de serie
        return f"{año_f}.{mes_f}.{dia_f}_{nomenclatura_tipo}_{gas_cod}_{serie}_{origen_archivo}"
    return f"{año_f}.{mes_f}.{dia_f}_{nomenclatura_tipo}_{gas_cod}_{est_cod}_{serie}_{origen_archivo}"

def nombre_pdf(): return f"{nombre_base_archivo()}.pdf"

# Campos que deben estar llenos para descargar o enviar el formato (no se aceptan solo espacios)
CAMPOS_OBLIGATORIOS = [("n_tec", "Nombre del Técnico / Operador"), ("n_sup", "Nombre de quien supervisa / revisa"),
                       ("n_sema", "Nombre del Supervisor SEMADET"), ("res_obs", "Observaciones Generales"), ("res_conc", "Conclusiones")]
if es_diagnostico:
    CAMPOS_OBLIGATORIOS = [("dx_ns", "N/S del equipo"), ("dx_falla_rep", "Falla reportada"), ("dx_falla_enc", "Falla encontrada"),
                           ("dx_motivo", "Motivo del resultado del diagnóstico")] + CAMPOS_OBLIGATORIOS
faltantes = [etiqueta for k, etiqueta in CAMPOS_OBLIGATORIOS if not str(st.session_state.get(k) or "").strip()]
if es_diagnostico and st.session_state.get("dx_funciona") not in OPC_FUNCIONA[1:]:
    faltantes.insert(4, "¿El equipo queda funcionando?")
sin_estacion = estacion_sel == "Selecciona una opción..."
bloqueado = sin_estacion or bool(faltantes)
motivo_bloqueo = ("Selecciona la Estación para habilitar la descarga" if sin_estacion
                  else "Completa: " + ", ".join(faltantes) if faltantes else None)
if faltantes and not sin_estacion:
    st.warning("⚠️ Para descargar o enviar el formato completa:\n\n"
               + "\n".join(f"- {f}" for f in faltantes))

if avisos_valores:
    st.info("🔎 Antes de enviar, revisa estos valores (no impiden enviar):\n\n" + "\n".join(f"- {a}" for a in avisos_valores))

col_imprimir, col_pdf, col_drive = st.columns(3, vertical_alignment="center")
mensajes = st.columns(3)[2].container()

with col_imprimir:
    # "Guardar PDF Visual" también entrega el formato, así que sigue el mismo bloqueo que la descarga
    estilo_imprimir = ("background-color: #A6A6A6; cursor: not-allowed;" if bloqueado else "background-color: #00B2A9; cursor: pointer;")
    accion_imprimir = "" if bloqueado else 'onclick="window.parent.print()"'
    components.html(
        f"""
        <style>body {{ margin: 0; }}</style>
        <div style="display: flex; align-items: center; justify-content: center; height: 80px;" id="btn-imprimir">
            <button {accion_imprimir} {"disabled" if bloqueado else ""} title="{motivo_bloqueo or ''}" style="padding: 14px 28px; font-size: 16px; font-weight: bold; {estilo_imprimir} color: white; border: none; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.2);">
                🖨️ Imprimir / Guardar PDF Visual
            </button>
        </div>
        """, height=80
    )

with col_pdf:
    # El PDF se construye al pulsar el botón (no en cada cambio del formulario) con los datos de esta ejecución
    st.download_button("📄 Descargar PDF del formato", data=b"" if bloqueado else generar_pdf, file_name=nombre_pdf(),
                       mime="application/pdf", use_container_width=True, disabled=bloqueado, on_click="ignore",
                       help=motivo_bloqueo)

with col_drive:
    if st.button("☁️ Respaldar en Drive y enviar al coordinador", use_container_width=True, disabled=bloqueado, help=motivo_bloqueo):
        faltan = secrets_faltantes()
        if sin_estacion:
            mensajes.error("⚠️ Falla: Selecciona la Estación de Monitoreo al inicio del formato.")
        elif faltantes:  # respaldo por si el botón se pulsa antes de que se actualice el estado
            mensajes.error("⚠️ Falta completar: " + ", ".join(faltantes))
        elif faltan:
            mensajes.error(f"⚠️ Faltan datos en Secrets: {', '.join(faltan)}")
        else:
            # un solo PDF para Drive y para el correo: ambos reciben exactamente los mismos bytes y el mismo nombre
            pdf_bytes, nombre_del_pdf = generar_pdf(), nombre_pdf()
            enlace = ""
            with mensajes, st.spinner("Subiendo el reporte a Google Drive..."):
                try:
                    servicio_drive = build("drive", "v3", credentials=credenciales_google())
                    # Mantenimiento Externo <año>/Estación/Equipo, SIMAJ/Estación/Equipo o Diagnósticos/Equipo
                    if es_diagnostico: ruta_drive = [CARPETA_DIAGNOSTICOS, codigo_equipo()]
                    elif es_externo: ruta_drive = [carpeta_externo(año_f), estacion_sel, codigo_equipo()]
                    else: ruta_drive = [CARPETA_SIMAJ, estacion_sel, codigo_equipo()]
                    carpeta_reporte = carpeta_drive(servicio_drive, secreto("drive_carpeta_id"), ruta_drive)
                    pdf_subido = subir_a_drive(servicio_drive, nombre_del_pdf, pdf_bytes, "application/pdf", carpeta_reporte)
                    enlace = pdf_subido.get("webViewLink", "")
                    st.success(f"✅ PDF guardado en Drive en {' / '.join(ruta_drive)} como: {nombre_del_pdf}")
                except Exception as e:
                    st.error(f"❌ No se pudo guardar en Drive: {error_google(e)}")
            with mensajes, st.spinner("Enviando el PDF al coordinador..."):
                try:
                    servicio_gmail = build("gmail", "v1", credentials=credenciales_google())
                    gas_txt = gas_sel if es_gas else f"{gas_sel} ({pm_tipo})"
                    que = (f"el formato de diagnóstico del equipo {gas_txt} con N/S {num_serie_val}" if es_diagnostico
                           else f"el formato de calibración de {gas_txt} de la estación {estacion_sel}")
                    cuerpo = (f"Buen día,\n\nSe adjunta {que}, "
                              f"con fecha de servicio {fecha_ref}.\n"
                              + (f"\nTambién está respaldado en Drive: {enlace}\n" if enlace else "")
                              + "\nSaludos.")
                    enviar_correo(servicio_gmail, secreto("correo_coordinador"),
                                  (f"Diagnóstico de equipo {gas_txt} - N/S {num_serie_val} - {fecha_ref} - {origen_archivo}" if es_diagnostico
                                   else f"Formato de calibración {gas_txt} - {estacion_sel} - {fecha_ref} - {origen_archivo}"), cuerpo,
                                  [(nombre_del_pdf, pdf_bytes, "application/pdf")])
                    st.success("✅ Correo enviado al coordinador.")
                except Exception as e:
                    st.error(f"❌ No se pudo enviar el correo: {error_google(e)}")
            if enlace:  # solo lo que quedó respaldado en Drive se registra en la bitácora
                with mensajes, st.spinner("Registrando en la bitácora..."):
                    est_origen = st.session_state.get("dx_est_origen") if es_diagnostico else estacion_sel
                    est_bit = "" if est_origen in (None, "No aplica") else ESTACION_BITACORA.get(est_origen, est_origen)
                    mostrar_bitacora(registrar_bitacora(
                        fecha_ref, hora_ini, hora_fin, ("Mantenimiento correctivo" if es_diagnostico else "Mantenimiento Externo" if es_externo else "Mantenimiento preventivo"), est_bit,
                        "No" if es_diagnostico else "Si", EQUIPO_BITACORA.get(gas_sel, pm_tipo),
                        st.session_state.get("temp_ext_fin"), st.session_state.get("temp_int_fin"),
                        # Verde: se calibró o verificó y todo cumple; Amarillo: algo no cumple o es diagnóstico (queda en observación)
                        semaforo="Amarillo" if es_diagnostico or any("NO CUMPLE" in str(v) for v in datos_resumen.values()) else "Verde"))
