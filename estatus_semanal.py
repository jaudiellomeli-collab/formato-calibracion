"""Actualizacion automatica de la hoja "Estatus Mantenimiento <anio>" de la bitacora SIMAJ.

Cada lunes (por omision a las 07:00, hora de Guadalajara):
  1. Toma de la bitacora los eventos nuevos y los agrega como comentario ("Jaudiel: ...") a la celda
     de la estacion y equipo, en el bloque del mes del evento.
  2. Revisa los datos de la pagina aire.jalisco de la semana (fotos diarias) y, en el bloque del mes
     actual, cambia el color segun la nomenclatura, siempre con la razon en el comentario:
       verde = funciona; amarillo = falla pero envia datos; rojo = no funciona o no transmite;
       negro = sin equipo (no se toca); gris = funciona pero no sale en la pagina (no se toca).
  3. Pone la fecha de actualizacion. El primer lunes de cada mes crea el bloque del mes copiando el
     anterior; en enero crea la pestana del anio nuevo.
  4. Llena el Semaforo vacio de la bitacora (falla = Rojo; trabajo en el equipo = Verde; en observacion o
     pendiente = Amarillo), pinta cada celda segun su valor y escribe en "Resumen <anio>" la lista de eventos
     amarillos y rojos del mes (las graficas del resumen salen del semaforo).
  5. Manda un correo con el resumen al coordinador y a ESTATUS_CORREOS.
Cada dia toma una "foto" de la pagina (solo guarda 48 h) para tener la semana completa.
El estado y las fotos viven en Drive (carpeta "Estatus"), asi el contenedor no guarda nada.

Uso:
  python estatus_semanal.py servicio                 # se queda corriendo (contenedor "estatus")
  python estatus_semanal.py foto                     # una foto de la pagina
  python estatus_semanal.py semanal [--simular] [--fecha AAAA-MM-DD]
  python estatus_semanal.py semaforo [--simular] [--anio AAAA]  # semaforo de toda la bitacora y textos del resumen
  python estatus_semanal.py conteos [--simular] [--anio AAAA]   # recalcula la fila de resumen de todos los meses
"""
import datetime
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
import base64
from email.message import EmailMessage

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

try:
    from zoneinfo import ZoneInfo
    ZONA = ZoneInfo("America/Mexico_City")
except Exception:  # sin tzdata: hora del sistema (el contenedor ya usa TZ=America/Mexico_City)
    ZONA = None

SCOPES = ["https://www.googleapis.com/auth/drive.file", "https://www.googleapis.com/auth/gmail.send",
          "https://www.googleapis.com/auth/spreadsheets"]
API_AIRE = "https://airejalisco.digital/api/v1"
FIRMA = "Jaudiel: "
CARPETA_ESTADO = "Estatus"
MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
RGB = {"verde": (0, 1, 0), "amarillo": (1, 1, 0), "rojo": (1, 0, 0)}


# ---------------------------------------------------------------- configuracion (como app.py: .env, entorno, secrets.toml)
def _leer_env(ruta=".env"):
    datos = {}
    try:
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if linea and not linea.startswith("#") and "=" in linea:
                    k, v = linea.removeprefix("export ").split("=", 1)
                    datos[k.strip()] = v.strip().strip("\"'")
    except OSError:
        pass
    return datos


def _leer_toml(ruta=".streamlit/secrets.toml"):
    try:
        import tomllib
        with open(ruta, "rb") as f:
            return tomllib.load(f)
    except Exception:
        try:
            import toml
            return toml.load(ruta)
        except Exception:
            return {}


_ENV, _TOML = _leer_env(), _leer_toml()
CONFIG = {  # nombre: (variable de entorno, ruta en secrets.toml)
    "client_id": ("GOOGLE_CLIENT_ID", ("google_oauth", "client_id")),
    "client_secret": ("GOOGLE_CLIENT_SECRET", ("google_oauth", "client_secret")),
    "refresh_token": ("GOOGLE_REFRESH_TOKEN", ("google_oauth", "refresh_token")),
    "drive_carpeta_id": ("DRIVE_CARPETA_ID", ("drive_carpeta_id",)),
    "correo_coordinador": ("CORREO_COORDINADOR", ("correo_coordinador",)),
    "bitacora_id": ("BITACORA_ID", ("bitacora_id",)),
    "bitacora_hoja": ("BITACORA_HOJA", ("bitacora_hoja",)),
    "estatus_correos": ("ESTATUS_CORREOS", ("estatus_correos",)),
    "estatus_hora": ("ESTATUS_HORA", ("estatus_hora",)),
}


def cfg(nombre, default=""):
    var, ruta = CONFIG[nombre]
    valor = (_ENV.get(var) or os.environ.get(var) or "").strip()
    if not valor:
        nodo = _TOML
        for p in ruta:
            nodo = nodo.get(p, {}) if isinstance(nodo, dict) else {}
        valor = str(nodo).strip() if nodo and not isinstance(nodo, dict) else ""
    return valor or default


def ahora():
    return datetime.datetime.now(ZONA) if ZONA else datetime.datetime.now()


def log(*a):
    print(ahora().strftime("%Y-%m-%d %H:%M"), *a, flush=True)


def servicios():
    cred = Credentials(None, refresh_token=cfg("refresh_token"), token_uri="https://oauth2.googleapis.com/token",
                       client_id=cfg("client_id"), client_secret=cfg("client_secret"), scopes=SCOPES)
    return (build("sheets", "v4", credentials=cred).spreadsheets(), build("drive", "v3", credentials=cred),
            build("gmail", "v1", credentials=cred))


def norm(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if unicodedata.category(c) != "Mn")).removeprefix("las")


# ---------------------------------------------------------------- estado y fotos en Drive
def _q(t):
    return t.replace("\\", "\\\\").replace("'", "\\'")


def carpeta_estado(drive):
    raiz = cfg("drive_carpeta_id")
    r = drive.files().list(q=f"'{raiz}' in parents and name='{CARPETA_ESTADO}' and mimeType='application/vnd.google-apps.folder' and trashed=false",
                           fields="files(id)").execute()
    if r["files"]:
        return r["files"][0]["id"]
    return drive.files().create(body={"name": CARPETA_ESTADO, "mimeType": "application/vnd.google-apps.folder", "parents": [raiz]},
                                fields="id").execute()["id"]


def leer_json(drive, nombre, vacio):
    carpeta = carpeta_estado(drive)
    r = drive.files().list(q=f"'{carpeta}' in parents and name='{_q(nombre)}' and trashed=false", fields="files(id)").execute()
    if not r["files"]:
        return None, vacio
    fid = r["files"][0]["id"]
    return fid, json.loads(drive.files().get_media(fileId=fid).execute().decode("utf-8"))


def escribir_json(drive, nombre, contenido, fid):
    media = MediaIoBaseUpload(io.BytesIO(json.dumps(contenido, ensure_ascii=False).encode("utf-8")), mimetype="application/json")
    if fid:
        drive.files().update(fileId=fid, media_body=media).execute()
    else:
        drive.files().create(body={"name": nombre, "parents": [carpeta_estado(drive)]}, media_body=media, fields="id").execute()


# ---------------------------------------------------------------- pagina aire.jalisco
def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "formato-calibracion SIMAJ (estatus semanal)"})
    return json.load(urllib.request.urlopen(req, timeout=60))


CONTAMINANTES = ["o3", "no2", "so2", "co", "pm10", "pm2_5"]


def aire_48h():
    """{estacion_normalizada: {hora_iso: {contaminante: valor}}} de las ultimas 48 h."""
    salida = {}
    for est in _get(f"{API_AIRE}/stations"):
        serie = _get(f"{API_AIRE}/timeseries/{est['name']}")
        salida[norm(est["displayName"])] = {h["date"][:13]: {c: h["unitStatus"].get(c) for c in CONTAMINANTES} for h in serie}
    return salida


def tomar_foto(drive):
    fid, fotos = leer_json(drive, "aire_horas.json", {})
    nuevas = aire_48h()
    limite = (ahora() - datetime.timedelta(days=45)).strftime("%Y-%m-%dT%H")
    for est, horas in nuevas.items():
        fotos.setdefault(est, {}).update(horas)
        fotos[est] = {h: v for h, v in fotos[est].items() if h >= limite}
    escribir_json(drive, "aire_horas.json", fotos, fid)
    log("Foto de la página guardada:", sum(len(v) for v in fotos.values()), "horas en total")
    return fotos


def resumen_datos(fotos, estacion, contaminante, desde, hasta):
    horas = fotos.get(norm(estacion), {})
    vals = [v.get(contaminante) for h, v in horas.items() if desde.strftime("%Y-%m-%dT%H") <= h < hasta.strftime("%Y-%m-%dT%H")]
    ok = [x for x in vals if x is not None]
    return {"horas": len(vals), "con_dato": len(ok), "negativos": sum(x < 0 for x in ok), "distintos": len(set(ok))}


# ---------------------------------------------------------------- reglas
COLUMNAS_HOJA = {"o3": "O3", "nox": "NOx", "so2": "SO2", "co": "CO", "pm10": "PM10", "pm25": "PM2.5", "infraestructura": "Infraestructura",
                 "aireacondicionado": "Aire Acondicionado", "datalogger": "Datalogger", "temperaturainterna": "Temperatura Interna",
                 "temperaturaexterna": "Temperatura Externa"}
CONT_DE = {"O3": "o3", "NOx": "no2", "SO2": "so2", "CO": "co", "PM10": "pm10", "PM2.5": "pm2_5"}
PATRON_CONT = {"O3": r"\bo3\b|ozono", "NOx": r"\bno[x2]\b|nitr", "SO2": r"\bso2\b|azufre", "CO": r"\bco\b|mon[oó]xido",
               "PM10": r"pm\s?10\b", "PM2.5": r"pm\s?2[.,]?5"}


def columnas_evento(equipo, descripcion):
    eq, desc = norm(equipo), str(descripcion or "").lower()
    directo = {"o3": "O3", "no2": "NOx", "nox": "NOx", "so2": "SO2", "co": "CO", "pm10": "PM10", "pm25": "PM2.5"}
    if eq in directo:
        return [directo[eq]]
    grupo = ["O3", "NOx", "SO2", "CO"] if eq == "equiposdegases" else ["PM10", "PM2.5"] if eq == "equiposdeparticulas" else None
    if grupo:
        return [c for c in grupo if re.search(PATRON_CONT[c], desc)] or grupo
    if eq.startswith("aireacondicionado"):
        return ["Aire Acondicionado"]
    if "datalogger" in eq or eq == "moduloadam":
        return ["Datalogger"]
    if eq == "sensortemperaturainterna":
        return ["Temperatura Interna"]
    if eq == "sensortemperaturaexterna":
        return ["Temperatura Externa"]
    return ["Infraestructura"]


def estado_evento(fecha, descripcion):
    """(color, razon) que implica un evento sobre el estado del equipo, o None."""
    dl = re.sub(r"\s+", " ", str(descripcion or "")).strip().lower()
    f = fecha.strftime("%d/%m/%Y")
    if re.search(r"se retira (el |la )?(monitor|analizador|equipo)(?! del? canal)|centro oficial|para su mantenimiento general", dl) and "se instala" not in dl:
        return "rojo", f"el {f} se retiró el equipo de la estación para su mantenimiento"
    m = re.search(r"(se retira|se quita|se saca)[^.]*?del? canal[^.]*?(por|para) ([^.]+)", dl)
    if m:
        return "rojo", f"el {f} se retiró del canal {m.group(2)} {m.group(3).strip()[:120]}"
    m = re.search(r"se deja fuera[^.]*?por ([^.,]+)", dl)
    if m:
        return "rojo", f"el {f} se dejó fuera del canal por {m.group(1).strip()[:120]}"
    if "se deja en mantenimiento" in dl:
        motivo = re.search(r"(debido a|por) ([^.]+)", dl)
        return "rojo", f"el {f} se dejó en mantenimiento" + (f" {motivo.group(0)[:120]}" if motivo else " para su observación")
    if re.search(r"se ingresa|se reingresa|ingresan", dl) and re.search(
            r"(buen|correcto) (funcionamiento|comportamiento)|datos consistentes|datos v[aá]lidos|a operaci[oó]n", dl):
        if "mantenimiento externo" in dl:
            return "verde", f"el {f}, tras el mantenimiento externo, se reingresó al canal con datos consistentes y sin alarmas"
        return "verde", f"el {f} se reingresó al canal por buen funcionamiento"
    return None


def nombre_color(bg):
    if not bg:
        return "sin color"
    r, g, b = (round(bg.get(k, 0), 2) for k in ("red", "green", "blue"))
    if (r, g, b) in ((0, 1, 0), (0.2, 0.8, 0.2)):
        return "verde"
    if (r, g, b) == (1, 1, 0):
        return "amarillo"
    if (r, g, b) == (1, 0, 0) or (r == 1 and 0.4 <= g <= 0.75 and b < 0.3):
        return "rojo"
    if r == g == b and r < 0.2:
        return "negro"
    if r == g == b and 0.6 <= r < 1:
        return "gris"
    return "sin color" if (r, g, b) == (1, 1, 1) else "otro"


# ---------------------------------------------------------------- bitacora
def leer_bitacora(hojas, libro, anio):
    titulos = [p["properties"]["title"] for p in hojas.get(spreadsheetId=libro, fields="sheets.properties.title").execute()["sheets"]]
    nombre = next((t for t in titulos if norm(t) == f"bitacora{anio}"), None)
    if not nombre:
        return []
    v = hojas.values().get(spreadsheetId=libro, range=f"'{nombre}'!A1:Z", valueRenderOption="UNFORMATTED_VALUE",
                           dateTimeRenderOption="SERIAL_NUMBER").execute().get("values", [])
    fe = next(i for i, f in enumerate(v[:10]) if "fecha" in [norm(x) for x in f])
    enc = [norm(x) for x in v[fe]]
    col = lambda *n: next((i for i, e in enumerate(enc) if e in n), None)
    i_f, i_t, i_e, i_d, i_q, i_tec = (col("fecha"), col("tipodeevento", "tipodemantenimiento"), col("estacion"),
                                      col("descripciondeeventoyobservaciones"), col("equipo"), col("tecnico"))
    eventos = []
    for n, f in enumerate(v[fe + 1:], start=fe + 2):
        f = list(f) + [""] * len(enc)
        if isinstance(f[i_f], (int, float)) and f[i_f] > 0:
            fecha = datetime.date(1899, 12, 30) + datetime.timedelta(days=int(f[i_f]))
            eventos.append({"renglon": n, "fecha": fecha, "tipo": str(f[i_t]).strip(), "estacion": str(f[i_e]).strip(),
                            "descripcion": re.sub(r"\s+", " ", str(f[i_d])).strip(), "equipo": str(f[i_q]).strip(),
                            "tecnico": str(f[i_tec]).strip() if i_tec is not None else ""})
    return eventos


def linea_evento(e):
    tec = f", {e['tecnico']}" if e["tecnico"] else ""
    return f"{FIRMA}{e['fecha']:%d/%m/%Y} {e['descripcion'][:220]} (bitácora: {e['tipo']}{tec})"


# ---------------------------------------------------------------- hoja de estatus
class Hoja:
    """Lectura de la pestana de estatus: bloques por mes, estaciones, columnas, notas y colores."""

    def __init__(self, hojas, libro, titulo):
        self.hojas, self.libro, self.titulo = hojas, libro, titulo
        props = hojas.get(spreadsheetId=libro, fields="sheets.properties(sheetId,title)").execute()["sheets"]
        self.gid = next(p["properties"]["sheetId"] for p in props if p["properties"]["title"] == titulo)
        self.recargar()

    def recargar(self):
        r = self.hojas.get(spreadsheetId=self.libro, ranges=[f"'{self.titulo}'!A1:AL"], includeGridData=True,
                           fields="sheets.data.rowData.values(formattedValue,note,userEnteredValue,userEnteredFormat.backgroundColor)").execute()
        filas = r["sheets"][0]["data"][0].get("rowData", [])
        self.c = {(i, j): v for i, f in enumerate(filas) for j, v in enumerate(f.get("values", []))}
        self.n_filas = len(filas)

    def texto(self, i, j):
        return (self.c.get((i, j)) or {}).get("formattedValue") or ""

    def nota(self, i, j):
        return (self.c.get((i, j)) or {}).get("note") or ""

    def color(self, i, j):
        return nombre_color(((self.c.get((i, j)) or {}).get("userEnteredFormat") or {}).get("backgroundColor"))

    def bloques(self):
        """[(fila_titulo, indice_mes)] en orden."""
        out = []
        for i in range(self.n_filas):
            for j in range(6, 16):
                t = norm(self.texto(i, j))
                if t in [norm(m) for m in MESES] and "fechadeactualiz" in "".join(norm(self.texto(i, k)) for k in range(j, j + 6)):
                    out.append((i, [norm(m) for m in MESES].index(t)))
                    break
        return out

    def bloque_de_mes(self, mes):
        candidatos = [f for f, m in self.bloques() if m == mes]
        return candidatos[-1] if candidatos else None

    def estructura(self, fila_titulo):
        """(estaciones {fila: nombre}, columnas {nombre_columna: col}, (fila, col) de la fecha)."""
        enc = fila_titulo + 1
        columnas = {}
        for j in range(0, 38):
            n = norm(self.texto(enc, j))
            if n in COLUMNAS_HOJA and COLUMNAS_HOJA[n] not in columnas:
                columnas[COLUMNAS_HOJA[n]] = j
        estaciones = {}
        for i in range(enc + 1, enc + 20):
            nombre = self.texto(i, 1).strip()
            if not nombre or norm(nombre).startswith("equiposoperando"):
                break
            estaciones[i] = nombre
        fecha = next(((fila_titulo, j + 1) for j in range(0, 38) if norm(self.texto(fila_titulo, j)).startswith("fechadeactualiz")), None)
        return estaciones, columnas, fecha

    def alto_bloque(self):
        b = [f for f, _ in self.bloques()]
        return b[-1] - b[-2] if len(b) > 1 else 26


def celda(gid, i, j, valor, campos):
    return {"updateCells": {"range": {"sheetId": gid, "startRowIndex": i, "endRowIndex": i + 1, "startColumnIndex": j, "endColumnIndex": j + 1},
                            "rows": [{"values": [valor]}], "fields": campos}}


def asegurar_pestana(hojas, libro, anio, simular):
    """Titulo de la pestana del anio; en enero la crea a partir de diciembre del anio anterior."""
    titulos = {p["properties"]["title"]: p["properties"]["sheetId"]
               for p in hojas.get(spreadsheetId=libro, fields="sheets.properties(sheetId,title)").execute()["sheets"]}
    buscar = lambda a: next((t for t in titulos if norm(t) == f"estatusmantenimiento{a}"), None)
    if buscar(anio):
        return buscar(anio), []
    anterior = buscar(anio - 1)
    if not anterior:
        raise RuntimeError(f"No existe la pestaña «Estatus Mantenimiento {anio - 1}» para crear la de {anio}.")
    nuevo = f"Estatus Mantenimiento {anio}"
    if simular:
        return anterior, [f"Se crearía la pestaña «{nuevo}» a partir de diciembre de {anio - 1}."]
    r = hojas.batchUpdate(spreadsheetId=libro, body={"requests": [{"duplicateSheet": {"sourceSheetId": titulos[anterior], "newSheetName": nuevo}}]}).execute()
    gid = r["replies"][0]["duplicateSheet"]["properties"]["sheetId"]
    h = Hoja(hojas, libro, nuevo)
    b = [f for f, _ in h.bloques()]
    reqs = []
    if len(b) > 1:  # deja solo el ultimo bloque (diciembre), que pasa a ser enero
        reqs.append({"deleteDimension": {"range": {"sheetId": gid, "dimension": "ROWS", "startIndex": b[0], "endIndex": b[-1]}}})
    hojas.batchUpdate(spreadsheetId=libro, body={"requests": reqs}).execute() if reqs else None
    h.recargar()
    fila = h.bloques()[0][0]
    col_mes = next(j for j in range(6, 16) if norm(h.texto(fila, j)) in [norm(m) for m in MESES])
    cambios = [celda(gid, fila, col_mes, {"userEnteredValue": {"stringValue": "Enero"}}, "userEnteredValue")]
    for (i, j), v in h.c.items():  # "Tabla de estatus <anio>"
        t = v.get("formattedValue") or ""
        if str(anio - 1) in t and "tabla de estatus" in t.lower():
            cambios.append(celda(gid, i, j, {"userEnteredValue": {"stringValue": t.replace(str(anio - 1), str(anio))}}, "userEnteredValue"))
    hojas.batchUpdate(spreadsheetId=libro, body={"requests": cambios}).execute()
    return nuevo, [f"Se creó la pestaña «{nuevo}» a partir de diciembre de {anio - 1}."]


def asegurar_bloque(h, mes, simular):
    """Fila del titulo del bloque del mes; si no existe lo crea copiando el ultimo bloque."""
    fila = h.bloque_de_mes(mes)
    if fila is not None:
        return fila, []
    ultimo = h.bloques()[-1][0]
    alto = h.alto_bloque()
    destino = ultimo + alto
    if simular:
        return ultimo, [f"Se crearía el bloque de {MESES[mes]} copiando el último bloque (sin escribir; la simulación usa el último)."]
    meta = h.hojas.get(spreadsheetId=h.libro, ranges=[f"'{h.titulo}'!A{ultimo + 1}:A{ultimo + alto}"], fields="sheets.data.rowMetadata.pixelSize").execute()
    altos = [m.get("pixelSize", 21) for m in meta["sheets"][0]["data"][0].get("rowMetadata", [])]
    reqs = [{"insertDimension": {"range": {"sheetId": h.gid, "dimension": "ROWS", "startIndex": destino, "endIndex": destino + alto}, "inheritFromBefore": True}},
            {"copyPaste": {"source": {"sheetId": h.gid, "startRowIndex": ultimo, "endRowIndex": ultimo + alto, "startColumnIndex": 0, "endColumnIndex": 38},
                           "destination": {"sheetId": h.gid, "startRowIndex": destino, "endRowIndex": destino + alto, "startColumnIndex": 0, "endColumnIndex": 38},
                           "pasteType": "PASTE_NORMAL"}}]
    reqs += [{"updateDimensionProperties": {"range": {"sheetId": h.gid, "dimension": "ROWS", "startIndex": destino + i, "endIndex": destino + i + 1},
                                            "properties": {"pixelSize": a, "hiddenByUser": False}, "fields": "pixelSize,hiddenByUser"}} for i, a in enumerate(altos)]
    h.hojas.batchUpdate(spreadsheetId=h.libro, body={"requests": reqs}).execute()
    h.recargar()
    col_mes = next(j for j in range(6, 16) if norm(h.texto(destino, j)) in [norm(m) for m in MESES])
    h.hojas.batchUpdate(spreadsheetId=h.libro, body={"requests": [
        celda(h.gid, destino, col_mes, {"userEnteredValue": {"stringValue": MESES[mes]}}, "userEnteredValue")]}).execute()
    h.recargar()
    return destino, [f"Se creó el bloque de {MESES[mes]} (copia de {MESES[(mes - 1) % 12]})."]


# ---------------------------------------------------------------- actualizacion semanal
def semanal(hoy=None, simular=False):
    hojas, drive, gmail = servicios()
    libro = cfg("bitacora_id")
    if not libro:
        raise RuntimeError("Falta BITACORA_ID en el .env (o bitacora_id en secrets.toml).")
    hoy = hoy or ahora().date()
    fid_estado, estado_todo = leer_json(drive, "estatus_estado.json", {})
    estado = estado_todo.get(libro, {})
    avisos = []

    titulo, av = asegurar_pestana(hojas, libro, hoy.year, simular); avisos += av
    h = Hoja(hojas, libro, titulo)
    fila_mes, av = asegurar_bloque(h, hoy.month - 1, simular); avisos += av
    estaciones, columnas, celda_fecha = h.estructura(fila_mes)

    # periodo: desde la corrida anterior (o la fecha de actualizacion del bloque, o una semana)
    desde = None
    if estado.get("ultima"):
        desde = datetime.date.fromisoformat(estado["ultima"])
    elif celda_fecha:
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", h.texto(*celda_fecha))
        if m:
            desde = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    desde = desde or hoy - datetime.timedelta(days=7)

    eventos = leer_bitacora(hojas, libro, hoy.year) + (leer_bitacora(hojas, libro, hoy.year - 1) if hoy.month == 1 else [])
    # ventana amplia (dos semanas antes) para recoger capturas atrasadas; las lineas repetidas no se vuelven a agregar
    ventana = [e for e in eventos if desde - datetime.timedelta(days=14) < e["fecha"] <= hoy]

    # fotos de la pagina de la semana; si aun no hay suficientes, se usa la consulta en vivo (48 h)
    _, fotos = leer_json(drive, "aire_horas.json", {})
    try:
        vivo = aire_48h()
        for est, horas in vivo.items():
            fotos.setdefault(est, {}).update(horas)
    except Exception as e:
        avisos.append(f"No se pudo consultar la página aire.jalisco: {e}")
    inicio_semana = datetime.datetime.combine(max(desde, hoy - datetime.timedelta(days=7)), datetime.time())
    fin_semana = datetime.datetime.combine(hoy, datetime.time())

    reqs, cambios, n_lineas, celdas_tocadas = [], [], 0, 0
    bloques = h.bloques()
    for mes_ev in sorted({(e["fecha"].year, e["fecha"].month) for e in ventana} | {(hoy.year, hoy.month)}):
        if mes_ev[0] != hoy.year:
            continue  # eventos de diciembre del anio anterior: ya no hay bloque en esta pestana
        fila_t = fila_mes if mes_ev[1] == hoy.month else next((f for f, m in reversed(bloques) if m == mes_ev[1] - 1), None)
        if fila_t is None:
            continue
        est_b, col_b, _ = h.estructura(fila_t)
        es_actual = fila_t == fila_mes
        evs_mes = [e for e in ventana if (e["fecha"].year, e["fecha"].month) == mes_ev]
        for i, estacion in est_b.items():
            for nombre_col, j in col_b.items():
                evs = sorted([e for e in evs_mes if norm(e["estacion"]) == norm(estacion) and nombre_col in columnas_evento(e["equipo"], e["descripcion"])],
                             key=lambda e: (e["fecha"], e["renglon"]))
                nota0 = h.nota(i, j).rstrip()
                lineas = [l for l in (linea_evento(e) for e in evs) if l not in nota0]
                color0 = h.color(i, j)
                color, razon = color0, ""
                con_equipo = bool(h.texto(i, j).strip()) and nombre_col in CONT_DE and color0 not in ("negro", "gris")
                if es_actual and con_equipo:
                    ultimo = None
                    for e in evs:
                        ultimo = estado_evento(e["fecha"], e["descripcion"]) or ultimo
                    if ultimo and ultimo[0] != color:
                        color, razon = ultimo[0], "porque " + ultimo[1]
                    d = resumen_datos(fotos, estacion, CONT_DE[nombre_col], inicio_semana, fin_semana)
                    if d["horas"] >= 24:
                        rango = f"del {inicio_semana:%d/%m} al {(fin_semana - datetime.timedelta(days=1)):%d/%m}"
                        fijo = d["con_dato"] > 3 and d["distintos"] == 1
                        if d["con_dato"] == 0:
                            lineas.append(f"{FIRMA}{hoy:%d/%m/%Y} Sin datos en la página aire.jalisco {rango}")
                            if color in ("verde", "amarillo"):
                                color, razon = "rojo", f"porque no transmite datos a la página aire.jalisco ({rango})"
                        elif d["con_dato"] / d["horas"] < 0.9 or d["negativos"] or fijo:
                            falla = ("intermitencia de datos" if d["con_dato"] / d["horas"] < 0.9 else
                                     "envío de datos negativos" if d["negativos"] else "valor estático en los datos")
                            lineas.append(f"{FIRMA}{hoy:%d/%m/%Y} En la página aire.jalisco presenta {falla} {rango} "
                                          f"({d['con_dato']} de {d['horas']} h con datos" + (f", {d['negativos']} negativos" if d["negativos"] else "") + ")")
                            if color == "verde":
                                color, razon = "amarillo", f"por {falla} ({d['con_dato']} de {d['horas']} h con datos en la página)"
                        elif color == "rojo" and color0 == "rojo" and evs and not (ultimo and ultimo[0] == "rojo"):
                            color, razon = "verde", f"porque envía datos completos a la página ({d['con_dato']} de {d['horas']} h) y la bitácora registra servicio"
                if color != color0:
                    lineas.append(f"{FIRMA}{hoy:%d/%m/%Y} Se cambia a {color} {razon}")
                    cambios.append((estacion, nombre_col, color0, color, razon))
                lineas = [l for l in lineas if l not in nota0]
                if not lineas:
                    continue
                valor, campos = {"note": nota0 + ("\n" if nota0 else "") + "\n".join(lineas)}, "note"
                if color != color0:
                    valor["userEnteredFormat"] = {"backgroundColor": dict(zip(("red", "green", "blue"), RGB[color]))}
                    campos += ",userEnteredFormat.backgroundColor"
                reqs.append(celda(h.gid, i, j, valor, campos))
                n_lineas += len(lineas); celdas_tocadas += 1

    if celda_fecha:
        reqs.append(celda(h.gid, celda_fecha[0], celda_fecha[1], {"userEnteredValue": {"stringValue": f"{hoy:%d/%m/%Y}"}}, "userEnteredValue"))

    resumen = {"hoy": str(hoy), "desde": str(desde), "pestana": titulo, "mes": MESES[hoy.month - 1], "fila": fila_mes + 1,
               "celdas": celdas_tocadas, "lineas": n_lineas, "cambios": cambios, "avisos": avisos, "simulado": simular}
    if simular:
        resumen["semaforos"] = actualizar_semaforos(hojas, libro, hoy.year, simular=True)
        log("SIMULACIÓN (no se escribió nada):", json.dumps({k: v for k, v in resumen.items() if k != "cambios"}, ensure_ascii=False))
        for c in cambios:
            log("  ", c)
        return resumen
    for k in range(0, len(reqs), 400):
        hojas.batchUpdate(spreadsheetId=libro, body={"requests": reqs[k:k + 400]}).execute()
    h.recargar()  # los conteos salen de los colores ya actualizados
    creqs, resumen["conteos"] = conteos(h, fila_mes)
    if creqs:
        hojas.batchUpdate(spreadsheetId=libro, body={"requests": creqs}).execute()
    try:  # semaforo de la bitacora y pestana "Resumen <anio>" (sus graficas salen del semaforo)
        resumen["semaforos"] = actualizar_semaforos(hojas, libro, hoy.year)
        meses_resumen = sorted({hoy.month} | ({hoy.month - 1} if hoy.month > 1 and hoy.day <= 7 else set()))
        resumen["resumen_meses"] = actualizar_resumen(hojas, libro, hoy.year, meses_resumen, estado)
    except Exception as e:
        avisos.append(f"No se pudo actualizar el semáforo o el resumen: {e}")
    estado_todo[libro] = {**estado, "ultima": str(hoy), "resumen": resumen}
    escribir_json(drive, "estatus_estado.json", estado_todo, fid_estado)
    enviar_resumen(gmail, libro, h.gid, resumen)
    log("Estatus actualizado:", celdas_tocadas, "celdas,", n_lineas, "comentarios,", len(cambios), "cambios de color")
    return resumen


# ---------------------------------------------------------------- semaforo de la bitacora y pestana de resumen
SEMAFORO_RGB = {"Verde": (0.2, 0.8, 0.2), "Amarillo": (1, 1, 0), "Rojo": (1, 0, 0)}
_OBSERVACION = (r"observaci|queda pendiente|pendiente|en espera|se monitorea|monitoreo|seguimiento|se deja en mantenimiento|"
                r"intermiten|revisar|por confirmar|se programa")
_FALLA = (r"no envi|no hay datos|sin datos|no se reciben|perdida de (datos|enlace|comunicacion)|se retira del canal|se quita (del|de) canal|"
          r"se saca de|se deja fuera|se apaga|dan(o|ado)|falla|alarma|bandera|negativ|no funciona|no enciende|no responde|"
          r"valores (altos|atipicos|erroneos)|invalid|invld|nodata|off ?scan|desconect")
_RESUELTO = (r"se realiz|se reemplaz|reemplazo|calibraci|verificaci|ajust|limpieza|se limpi|reinici|se restablec|restablecid|se estabiliz|"
             r"queda (funcionando|operando|en operacion)|quedando (funcionando|operando)|se ingres|se reingres|se corrig|se soluciona|"
             r"solucionad|se repar|reparad|respaldo|llenado de forma|se instala|instalacion|se configur|mantenimiento preventivo|se cambi|"
             r"se coloca|funciona correctamente|correcto funcionamiento|buen funcionamiento|datos consistentes")


def semaforo_evento(tipo, descripcion):
    """Regla del semaforo: en observacion o pendiente = Amarillo; falla sin trabajo que la resuelva = Rojo;
    trabajo en el equipo (calibracion, verificacion, ajuste, mantenimiento, etc.) = Verde."""
    sa = lambda t: "".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(c) != "Mn")
    t, d = sa(tipo), sa(descripcion)
    if re.search(_OBSERVACION, d):
        return "Amarillo"
    if (t.startswith("falla") or re.search(_FALLA, d)) and not re.search(_RESUELTO, d):
        return "Rojo"
    return "Verde"


def _pestana(hojas, libro, prefijo):
    props = hojas.get(spreadsheetId=libro, fields="sheets.properties(sheetId,title)").execute()["sheets"]
    return next(((p["properties"]["title"], p["properties"]["sheetId"]) for p in props if norm(p["properties"]["title"]) == prefijo), (None, None))


def actualizar_semaforos(hojas, libro, anio, simular=False):
    """Llena el Semaforo vacio de la bitacora del anio con la regla y pinta cada celda segun su valor.
    No cambia los valores que ya escribio alguien (ni las formulas)."""
    titulo, gid = _pestana(hojas, libro, f"bitacora{anio}")
    if not titulo:
        return {}
    r = hojas.get(spreadsheetId=libro, ranges=[f"'{titulo}'!A1:AA"], includeGridData=True,
                  fields="sheets.data(columnMetadata.pixelSize,rowMetadata.pixelSize,rowData.values(formattedValue,userEnteredValue,userEnteredFormat.backgroundColor))").execute()
    datos = r["sheets"][0]["data"][0]
    filas = datos.get("rowData", [])
    anchos = [m.get("pixelSize", 100) for m in datos.get("columnMetadata", [])]
    altos = [m.get("pixelSize", 21) for m in datos.get("rowMetadata", [])]
    val = lambda f, j: (f.get("values", []) + [{}] * 12)[j]
    enc = next(i for i, f in enumerate(filas[:10]) if "fecha" in [norm(val(f, j).get("formattedValue")) for j in range(12)])
    cols = {norm(val(filas[enc], j).get("formattedValue")): j for j in range(12)}
    j_sem, j_fecha = cols.get("semaforo"), cols.get("fecha")
    j_tipo = cols.get("tipodeevento", cols.get("tipodemantenimiento"))
    j_desc = cols.get("descripciondeeventoyobservaciones")
    if None in (j_sem, j_fecha, j_tipo, j_desc):
        return {}
    reqs, llenados, pintados = [], {"Verde": 0, "Amarillo": 0, "Rojo": 0}, 0
    for i in range(enc + 1, len(filas)):
        f = filas[i]
        if not (val(f, j_fecha).get("formattedValue") or "").strip():
            continue
        c = val(f, j_sem)
        actual = (c.get("formattedValue") or "").strip().capitalize()
        valor = {}
        if not actual and "formulaValue" not in (c.get("userEnteredValue") or {}):
            actual = semaforo_evento(val(f, j_tipo).get("formattedValue"), val(f, j_desc).get("formattedValue"))
            valor["userEnteredValue"] = {"stringValue": actual}
            llenados[actual] += 1
        if actual in SEMAFORO_RGB:
            objetivo = dict(zip(("red", "green", "blue"), SEMAFORO_RGB[actual]))
            bg = (c.get("userEnteredFormat") or {}).get("backgroundColor") or {}
            if any(abs(bg.get(k, 0) - objetivo[k]) > 0.02 for k in objetivo):
                valor["userEnteredFormat"] = {"backgroundColor": objetivo}
                pintados += 1
        if valor:
            campos = ",".join(["userEnteredValue"] * ("userEnteredValue" in valor) + ["userEnteredFormat.backgroundColor"] * ("userEnteredFormat" in valor))
            reqs.append(celda(gid, i, j_sem, valor, campos))
        # renglones con la altura por omision (los que agrega la app o se capturan a mano): altura segun su texto
        if i < len(altos) and altos[i] <= 21:
            lineas = 1
            for j, v in enumerate(f.get("values", [])):
                t = str(v.get("formattedValue") or "")
                if t.strip() and j < len(anchos):
                    por_linea = max(1, int((anchos[j] - 8) / 7.0))
                    lineas = max(lineas, sum(max(1, -(-len(p) // por_linea)) for p in t.splitlines() or [""]))
            reqs.append({"updateDimensionProperties": {"range": {"sheetId": gid, "dimension": "ROWS", "startIndex": i, "endIndex": i + 1},
                                                       "properties": {"pixelSize": max(24, 15 * lineas + 8)}, "fields": "pixelSize"}})
    if not simular:
        for k in range(0, len(reqs), 500):
            hojas.batchUpdate(spreadsheetId=libro, body={"requests": reqs[k:k + 500]}).execute()
    log(f"Semáforo {titulo}: llenados {llenados}, celdas pintadas {pintados}" + (" (simulación)" if simular else ""))
    return {"llenados": llenados, "pintados": pintados}


def actualizar_resumen(hojas, libro, anio, meses, estado):
    """En "Resumen <anio>" escribe, junto a Amarillo y Rojo de cada mes, la lista "Estacion — descripcion" de esos eventos.
    Solo escribe si la celda esta vacia o si tiene el texto que puso este script la vez anterior (estado["resumen_textos"])."""
    titulo, gid = _pestana(hojas, libro, f"resumen{anio}")
    b_titulo, _ = _pestana(hojas, libro, f"bitacora{anio}")
    if not titulo or not b_titulo:
        return []
    tabla = hojas.values().get(spreadsheetId=libro, range=f"'{titulo}'!A1:E80").execute().get("values", [])
    fila_mes = {norm(f[0]): i for i, f in enumerate(tabla) if f and norm(f[0]) in [norm(m) for m in MESES]}
    bit = hojas.values().get(spreadsheetId=libro, range=f"'{b_titulo}'!A1:L", valueRenderOption="UNFORMATTED_VALUE",
                             dateTimeRenderOption="SERIAL_NUMBER").execute().get("values", [])
    enc = next(i for i, f in enumerate(bit[:10]) if "fecha" in [norm(x) for x in f])
    cols = {norm(x): j for j, x in enumerate(bit[enc])}
    j_f, j_s, j_e, j_d = cols["fecha"], cols["semaforo"], cols["estacion"], cols["descripciondeeventoyobservaciones"]
    guardados = estado.setdefault("resumen_textos", {})
    escritos = []
    for mes in meses:
        i = fila_mes.get(norm(MESES[mes - 1]))
        if i is None:
            continue
        ini = (datetime.date(anio, mes, 1) - datetime.date(1899, 12, 30)).days
        fin = ((datetime.date(anio + (mes == 12), mes % 12 + 1, 1)) - datetime.date(1899, 12, 30)).days
        for desplazamiento, color in ((1, "Amarillo"), (2, "Rojo")):
            lineas = []
            for f in bit[enc + 1:]:
                f = list(f) + [""] * 12
                if isinstance(f[j_f], (int, float)) and ini <= f[j_f] < fin and str(f[j_s]).strip().capitalize() == color:
                    descripcion = re.sub(r"\s+", " ", str(f[j_d])).strip()[:180]
                    linea = f"{str(f[j_e]).strip()} — {descripcion}"
                    if linea not in lineas:
                        lineas.append(linea)
            texto = "\n".join(lineas)
            fila = i + desplazamiento
            actual = (tabla[fila] + [""] * 5)[4] if fila < len(tabla) else ""
            clave = f"{anio}-{mes}-{color}"
            if texto and (not str(actual).strip() or str(actual) == guardados.get(clave)) and str(actual) != texto:
                hojas.values().update(spreadsheetId=libro, range=f"'{titulo}'!E{fila + 1}", valueInputOption="RAW", body={"values": [[texto]]}).execute()
                escritos.append(f"{MESES[mes - 1]} {color}")
            if str(actual) == texto or not str(actual).strip() or str(actual) == guardados.get(clave):
                guardados[clave] = texto
    log(f"Resumen {titulo}: textos actualizados {escritos}")
    return escritos


def _letra(j):
    s = ""
    j += 1
    while j:
        j, r = divmod(j - 1, 26)
        s = chr(65 + r) + s
    return s


def conteos(h, fila_titulo):
    """Recalcula la fila "Equipos operando correctamente" del bloque a partir de los colores.
    Sheets no puede contar por color con formulas, asi que los conteos se escriben como numero y los
    porcentajes quedan como formula:
      - por estacion: "Equipos Operando" = verdes + amarillos (operan y envian datos) en O3..PM2.5;
        "Equipos que deberian operar" = celdas O3..PM2.5 con equipo que no estan en negro;
      - analizadores: verdes en O3..PM2.5 y % = verdes / total que deberian operar;
      - meteorologia: verdes en las columnas de sensores y % = verdes / "Meteorologia que deberia funcionar".
    Devuelve (requests, resumen)."""
    estaciones, _, _ = h.estructura(fila_titulo)
    if not estaciones:
        return [], {}
    enc = fila_titulo + 1
    cab = {norm(h.texto(enc, j)): j for j in range(0, 38) if h.texto(enc, j).strip()}
    analiz = [cab[k] for k in ("o3", "nox", "so2", "co", "pm10", "pm25") if k in cab]
    j_tint = cab.get("temperaturainterna")
    j_anio = next((j for k, j in cab.items() if k.startswith("anodeactualizacion")), None)
    meteo = list(range(j_tint, j_anio)) if j_tint is not None and j_anio else []
    j_op, j_deb = cab.get("equiposoperando"), cab.get("equiposquedeberianoperar")
    j_met = cab.get("meteorologiaquedeberiafuncionar")
    filas = sorted(estaciones)
    fila_res = next((i for i in range(filas[-1] + 1, filas[-1] + 4) if norm(h.texto(i, 1)).startswith("equiposoperando")), None)
    if fila_res is None or not analiz:
        return [], {}
    tiene = lambda i, j: bool(h.texto(i, j).strip()) and h.color(i, j) != "negro"
    reqs, verdes, deben, verdes_met = [], 0, 0, 0
    for i in filas:
        operando = sum(1 for j in analiz if tiene(i, j) and h.color(i, j) in ("verde", "amarillo"))
        debe = sum(1 for j in analiz if tiene(i, j))
        verdes += sum(1 for j in analiz if tiene(i, j) and h.color(i, j) == "verde")
        deben += debe
        v_met = sum(1 for j in meteo if h.color(i, j) == "verde")
        try:
            tope = int(float(h.texto(i, j_met))) if j_met is not None and h.texto(i, j_met).strip() else v_met
        except ValueError:
            tope = v_met
        verdes_met += min(v_met, tope)
        if j_op is not None:
            reqs.append(celda(h.gid, i, j_op, {"userEnteredValue": {"numberValue": operando}}, "userEnteredValue"))
        if j_deb is not None:
            reqs.append(celda(h.gid, i, j_deb, {"userEnteredValue": {"numberValue": debe}}, "userEnteredValue"))
    r1, rN, fr = filas[0] + 1, filas[-1] + 1, fila_res + 1
    numero = {"numberFormat": {"type": "NUMBER", "pattern": "0"}}
    porcentaje = {"numberFormat": {"type": "PERCENT", "pattern": "0.0%"}}
    a0 = analiz[0]
    reqs.append(celda(h.gid, fila_res, a0, {"userEnteredValue": {"numberValue": verdes}, "userEnteredFormat": numero},
                      "userEnteredValue,userEnteredFormat.numberFormat"))
    reqs.append(celda(h.gid, fila_res, a0 + 1, {"userEnteredValue": {"formulaValue": f"=IFERROR({_letra(a0)}{fr}/SUM({_letra(j_deb)}{r1}:{_letra(j_deb)}{rN}))" if j_deb is not None else f"=IFERROR({_letra(a0)}{fr}/{deben})"}, "userEnteredFormat": porcentaje},
                      "userEnteredValue,userEnteredFormat.numberFormat"))
    if len(meteo) > 1:
        m0 = meteo[1]  # misma posicion que ya usaba la hoja (segunda columna de meteorologia)
        den = f"SUM({_letra(j_met)}{r1}:{_letra(j_met)}{rN})" if j_met is not None else str(6 * len(filas))
        reqs.append(celda(h.gid, fila_res, m0, {"userEnteredValue": {"numberValue": verdes_met}, "userEnteredFormat": numero},
                          "userEnteredValue,userEnteredFormat.numberFormat"))
        reqs.append(celda(h.gid, fila_res, m0 + 1, {"userEnteredValue": {"formulaValue": f"=IFERROR({_letra(m0)}{fr}/{den})"}, "userEnteredFormat": porcentaje},
                          "userEnteredValue,userEnteredFormat.numberFormat"))
    if j_op is not None and j_deb is not None:
        for j in (j_op, j_deb):
            reqs.append(celda(h.gid, fila_res, j, {"userEnteredValue": {"formulaValue": f"=SUM({_letra(j)}{r1}:{_letra(j)}{rN})"}, "userEnteredFormat": numero},
                              "userEnteredValue,userEnteredFormat.numberFormat"))
        # % de operacion: se reescribe la formula que ya exista (Operando/Deberian); si no hay, va debajo de "Deberian operar"
        op, de = f"{_letra(j_op)}{fr}", f"{_letra(j_deb)}{fr}"
        pos = [(i, j) for i in (fila_res, fila_res + 1) for j in range(j_deb, j_deb + 3)
               if op in str(((h.c.get((i, j)) or {}).get("userEnteredValue") or {}).get("formulaValue", "")).replace("$", "")]
        for i, j in pos or [(fila_res + 1, j_deb)]:
            reqs.append(celda(h.gid, i, j, {"userEnteredValue": {"formulaValue": f"=IFERROR({op}/{de})"}, "userEnteredFormat": porcentaje},
                              "userEnteredValue,userEnteredFormat.numberFormat"))
        if not pos:
            reqs.append(celda(h.gid, fila_res + 1, j_deb + 1, {"userEnteredValue": {"stringValue": "% Operación"}}, "userEnteredValue"))
    reqs = [r for r in reqs if r]
    operando_total = sum(1 for i in filas for j in analiz if tiene(i, j) and h.color(i, j) in ("verde", "amarillo"))
    return reqs, {"verdes": verdes, "deben": deben, "pct_correctos": round(100 * verdes / deben, 1) if deben else 0,
                  "operando": operando_total, "pct_operacion": round(100 * operando_total / deben, 1) if deben else 0, "meteo_verdes": verdes_met}


def enviar_resumen(gmail, libro, gid, r):
    destinos = [c.strip() for c in ([cfg("correo_coordinador")] + cfg("estatus_correos").split(",")) if c.strip()]
    if not destinos:
        return
    enlace = f"https://docs.google.com/spreadsheets/d/{libro}/edit#gid={gid}&range=B{r['fila']}"
    cuerpo = [f"Buen día,", "", f"Se actualizó la hoja «{r['pestana']}», bloque de {r['mes']}, con la bitácora del {r['desde']} al {r['hoy']} "
              "y los datos de la página aire.jalisco de la semana.", "",
              f"- Celdas con comentario nuevo: {r['celdas']}", f"- Comentarios agregados: {r['lineas']}", f"- Cambios de color: {len(r['cambios'])}", ""]
    c = r.get("conteos") or {}
    if c:
        cuerpo += [f"Equipos operando correctamente (verde): {c['verdes']} de {c['deben']} ({c['pct_correctos']} %)",
                   f"Equipos operando (verde y amarillo): {c['operando']} de {c['deben']} ({c['pct_operacion']} %)", ""]
    sem = (r.get("semaforos") or {}).get("llenados") or {}
    if any(sem.values()):
        cuerpo += [f"Semáforo de la bitácora llenado en {sum(sem.values())} renglones nuevos: "
                   f"{sem.get('Verde', 0)} verde, {sem.get('Amarillo', 0)} amarillo, {sem.get('Rojo', 0)} rojo.", ""]
    if r["cambios"]:
        cuerpo.append("Cambios de color:")
        cuerpo += [f"  • {est} {col}: {c0} → {c1} {razon}" for est, col, c0, c1, razon in r["cambios"]]
        cuerpo.append("")
    if r["avisos"]:
        cuerpo += ["Avisos:"] + [f"  • {a}" for a in r["avisos"]] + [""]
    cuerpo += [f"Revisar: {enlace}", "", "Este correo se genera automáticamente cada lunes."]
    msg = EmailMessage()
    msg["To"] = ", ".join(destinos)
    msg["Subject"] = f"Estatus de mantenimiento actualizado - {r['mes']} - {r['hoy']}"
    msg.set_content("\n".join(cuerpo))
    gmail.users().messages().send(userId="me", body={"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}).execute()


# ---------------------------------------------------------------- servicio
def servicio():
    """Se queda corriendo: foto diaria de la pagina y actualizacion los lunes a ESTATUS_HORA (07:00)."""
    hora = datetime.time.fromisoformat(cfg("estatus_hora", "07:00"))
    log(f"Servicio de estatus iniciado: lunes a las {hora:%H:%M}, foto diaria de la página.")
    ultima_foto = None
    while True:
        try:
            faltan = [n for n in ("refresh_token", "client_id", "client_secret", "drive_carpeta_id", "bitacora_id") if not cfg(n)]
            if faltan:
                log("Falta configurar:", ", ".join(faltan), "- reintento en 1 hora.")
                time.sleep(3600)
                continue
            t = ahora()
            hojas, drive, _ = servicios()
            if ultima_foto != t.date():
                tomar_foto(drive)
                ultima_foto = t.date()
            if t.weekday() == 0 and t.time() >= hora:
                _, estado = leer_json(drive, "estatus_estado.json", {})
                if estado.get(cfg("bitacora_id"), {}).get("ultima") != str(t.date()):
                    semanal(t.date())
        except Exception as e:  # nunca se cae: lo reintenta en la siguiente vuelta
            log("Error:", e)
        time.sleep(900)


if __name__ == "__main__":
    accion = sys.argv[1] if len(sys.argv) > 1 else ""
    if accion == "servicio":
        servicio()
    elif accion == "semaforo":  # semaforo de toda la bitacora del anio y textos del resumen de todos los meses
        hojas_, drive_, _ = servicios()
        libro_ = cfg("bitacora_id")
        anio_ = int(sys.argv[sys.argv.index("--anio") + 1]) if "--anio" in sys.argv else ahora().year
        actualizar_semaforos(hojas_, libro_, anio_, simular="--simular" in sys.argv)
        if "--simular" not in sys.argv:
            fid_, estado_todo_ = leer_json(drive_, "estatus_estado.json", {})
            est_ = estado_todo_.setdefault(libro_, {})
            actualizar_resumen(hojas_, libro_, anio_, list(range(1, 13)), est_)
            escribir_json(drive_, "estatus_estado.json", estado_todo_, fid_)
    elif accion == "conteos":  # recalcula la fila de resumen de todos los bloques (--simular: solo muestra)
        hojas_ = servicios()[0]
        libro_ = cfg("bitacora_id")
        titulos_ = [p["properties"]["title"] for p in hojas_.get(spreadsheetId=libro_, fields="sheets.properties.title").execute()["sheets"]]
        anio_ = sys.argv[sys.argv.index("--anio") + 1] if "--anio" in sys.argv else str(ahora().year)
        for t_ in [t for t in titulos_ if norm(t) == f"estatusmantenimiento{anio_}"]:
            h_ = Hoja(hojas_, libro_, t_)
            todos_ = []
            for f_, m_ in h_.bloques():
                rq_, info_ = conteos(h_, f_)
                log(t_, MESES[m_], f"(renglón {f_ + 1}):", info_)
                todos_ += rq_
            if "--simular" not in sys.argv and todos_:
                for k_ in range(0, len(todos_), 400):
                    hojas_.batchUpdate(spreadsheetId=libro_, body={"requests": todos_[k_:k_ + 400]}).execute()
                log(t_, "actualizada:", len(todos_), "celdas")
    elif accion == "foto":
        tomar_foto(servicios()[1])
    elif accion == "semanal":
        fecha = None
        if "--fecha" in sys.argv:
            fecha = datetime.date.fromisoformat(sys.argv[sys.argv.index("--fecha") + 1])
        semanal(fecha, simular="--simular" in sys.argv)
    else:
        sys.exit(__doc__)
