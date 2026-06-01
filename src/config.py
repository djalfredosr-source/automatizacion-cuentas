"""
╔══════════════════════════════════════════════════════════════╗
║           ⚙️  CONFIGURACIÓN CENTRALIZADA (SYSTEM_CONFIG)     ║
║        Automatización Outlook + World Travel Awards          ║
╚══════════════════════════════════════════════════════════════╝
"""

import os

# ═══════════════════════════════════════════════════════════════
# CONFIGURACIÓN GLOBAL DEL SISTEMA
# ═══════════════════════════════════════════════════════════════

SYSTEM_CONFIG = {
    # ─── Paralelismo ───────────────────────────────────────────
    "parallel_contexts": 3,

    # ─── URLs de destino ───────────────────────────────────────
    "outlook_url": "https://outlook.live.com/mail/?prompt=create_account",
    "wta_url": "https://www.worldtravelawards.com/register",

    # ─── Dominio de correo ─────────────────────────────────────
    "email_domain": "@outlook.com",

    # ─── Rango de edad para fecha de nacimiento aleatoria ──────
    "age_range": (20, 70),

    # ─── Navegador ─────────────────────────────────────────────
    "browser_headless": False,          # Visible para CAPTCHAs
    "browser_slow_mo": 50,              # ms entre acciones (más humano)
    "default_timeout": 30000,           # Timeout general 30s

    # ─── Modo de Creación de Outlook ───────────────────────────
    "outlook_modo_creacion": "automatico",  # "automatico" o "manual"

    # ─── Integración de Captcha (2Captcha / Arkose Labs) ────────
    "two_captcha_api_key": "",          # Llave de la API 2Captcha
    "captcha_use_proxy": False,         # Activar al pasar a Proxies Residenciales Estáticos
    "arkose_public_key": "B7D8911C-5CC8-A9A3-35B0-554ACEE604DA",  # PublicKey de Arkose para Microsoft Signup (fijo)
    "captcha_max_wait": 120,            # Segundos máximos esperando resolución de 2captcha
    "captcha_poll_interval": 5,         # Segundos entre cada polling a 2captcha
    "asocks_api_url": "",               # Enlace de la API de Asocks para descargar proxies JSON

    # ─── Ruta del Excel ────────────────────────────────────────
    "excel_path": os.path.join("data", "cuentas.xlsx"),
    "data_dir": "data",

    # ─── Mapeo de columnas del Excel ───────────────────────────
    "column_map": {
        "nombre": "nombre",
        "apellidos": "apellidos",
        "correo": "correo",
        "correo_separado": "correo_separado",
        "contraseña": "contraseña",
        "estado": "estado",
        "correo_creado": "correo_creado",
    },

    # ─── Servidores VPN (solo Europa) ──────────────────────────
    "vpn_servers_europe": [
        "France - Paris - 1",
        "Germany - Frankfurt - 1",
        "Netherlands - Amsterdam",
        "Spain - Barcelona",
        "UK - London",
        "Italy - Milan",
        "Sweden",
        "Switzerland",
        "Romania",
        "Belgium",
        "Poland",
        "Czech Republic",
        "Denmark",
        "Norway",
        "Austria",
        "Portugal",
        "Ireland",
        "Finland",
        "Hungary",
    ],
}


# ═══════════════════════════════════════════════════════════════
# MAPEO VPN → PAÍS (para el select de WTA)
# Los valores deben coincidir EXACTAMENTE con las opciones del
# <select> de Country/Territory en worldtravelawards.com/register
# ═══════════════════════════════════════════════════════════════

VPN_TO_COUNTRY = {
    # ─── Francia ───────────────────────────────────────────────
    "france - paris - 1":          "France",
    "france - paris - 2":          "France",
    "france":                      "France",
    # ─── Alemania ──────────────────────────────────────────────
    "germany - frankfurt - 1":     "Germany",
    "germany - frankfurt - 2":     "Germany",
    "germany":                     "Germany",
    # ─── Países Bajos ──────────────────────────────────────────
    "netherlands - amsterdam":     "Netherlands",
    "netherlands":                 "Netherlands",
    # ─── España ────────────────────────────────────────────────
    "spain - barcelona":           "Spain",
    "spain - madrid":              "Spain",
    "spain":                       "Spain",
    # ─── Reino Unido ───────────────────────────────────────────
    "uk - london":                 "United Kingdom",
    "uk - east london":            "United Kingdom",
    "uk - wembley":                "United Kingdom",
    "united kingdom":              "United Kingdom",
    # ─── Italia ────────────────────────────────────────────────
    "italy - milan":               "Italy",
    "italy - cosenza":             "Italy",
    "italy":                       "Italy",
    # ─── Suecia ────────────────────────────────────────────────
    "sweden":                      "Sweden",
    "sweden - 2":                  "Sweden",
    # ─── Suiza ─────────────────────────────────────────────────
    "switzerland":                 "Switzerland",
    "switzerland - 2":             "Switzerland",
    # ─── Rumanía ───────────────────────────────────────────────
    "romania":                     "Romania",
    # ─── Bélgica ───────────────────────────────────────────────
    "belgium":                     "Belgium",
    # ─── Polonia ───────────────────────────────────────────────
    "poland":                      "Poland",
    # ─── República Checa ───────────────────────────────────────
    "czech republic":              "Czech Republic",
    # ─── Dinamarca ─────────────────────────────────────────────
    "denmark":                     "Denmark",
    # ─── Noruega ───────────────────────────────────────────────
    "norway":                      "Norway",
    # ─── Austria ───────────────────────────────────────────────
    "austria":                     "Austria",
    # ─── Portugal ──────────────────────────────────────────────
    "portugal":                    "Portugal",
    # ─── Irlanda ───────────────────────────────────────────────
    "ireland":                     "Ireland",
    # ─── Finlandia ─────────────────────────────────────────────
    "finland":                     "Finland",
    # ─── Hungría ───────────────────────────────────────────────
    "hungary":                     "Hungary",
}


# ═══════════════════════════════════════════════════════════════
# COLORES PARA CONSOLA
# ═══════════════════════════════════════════════════════════════

COLORS = {
    "header":    "\033[95m",   # Magenta
    "info":      "\033[96m",   # Cyan
    "success":   "\033[92m",   # Verde
    "warning":   "\033[93m",   # Amarillo
    "error":     "\033[91m",   # Rojo
    "bold":      "\033[1m",
    "dim":       "\033[2m",
    "reset":     "\033[0m",
}


def colorize(text, color_key):
    """Aplica color ANSI a un texto."""
    return f"{COLORS.get(color_key, '')}{text}{COLORS['reset']}"


def print_banner():
    """Muestra el banner principal del sistema."""
    banner = f"""
{COLORS['header']}{COLORS['bold']}
    ╔══════════════════════════════════════════════════════════════╗
    ║                                                              ║
    ║     🛡️  AUTOMATIZACIÓN MASIVA — Outlook + WTA               ║
    ║         Undetected-ChromeDriver · 3 Contextos Paralelos      ║
    ║         Anti-Detección Total · ExpressVPN Europa             ║
    ║                                                              ║
    ╚══════════════════════════════════════════════════════════════╝
{COLORS['reset']}"""
    print(banner)


# ═══════════════════════════════════════════════════════════════
# SOPORTE PARA INTERFAZ GRÁFICA (GUI)
# ═══════════════════════════════════════════════════════════════
GUI_MODE = False
GUI_EVENTS = {}
CANCEL_REQUESTS = set()

def dismiss_prompt(ctx_id, step_name):
    """Resuelve programáticamente un prompt en curso (por ejemplo, al auto-completar)."""
    key = f"{ctx_id}_{step_name}"
    if key in GUI_EVENTS:
        GUI_EVENTS[key]["response"] = "auto_completed"
        GUI_EVENTS[key]["status"] = "resolved"
        if "event" in GUI_EVENTS[key]:
            GUI_EVENTS[key]["event"].set()

async def await_operator_confirmation(ctx_id, step_name, prompt_text):
    """
    Pausa la ejecución esperando confirmación del operador o cancelación.
    En modo CLI, usa input() en consola.
    En modo GUI, registra un evento y espera a que la interfaz web lo active o se cancele.
    """
    if GUI_MODE:
        import asyncio
        import threading
        
        # Verificar si ya se canceló este contexto
        if ctx_id in CANCEL_REQUESTS:
            return "cancel"
            
        event = threading.Event()
        key = f"{ctx_id}_{step_name}"
        GUI_EVENTS[key] = {
            "event": event,
            "status": "pending",
            "prompt": prompt_text,
            "response": None
        }
        
        # Esperar a que la GUI active el evento
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, event.wait)
        
        # Obtener respuesta y limpiar
        if key not in GUI_EVENTS:
            return "cancel"
            
        result = GUI_EVENTS[key]["response"]
        try:
            del GUI_EVENTS[key]
        except KeyError:
            pass
            
        if result == "cancel" or ctx_id in CANCEL_REQUESTS:
            return "cancel"
            
        return result
    else:
        import asyncio
        # En modo CLI, si se escribe 'cancel' o 'c', cancelamos
        loop = asyncio.get_event_loop()
        res = await loop.run_in_executor(None, lambda: input(prompt_text))
        if str(res).strip().lower() in ("cancel", "cancelar", "c"):
            return "cancel"
        return res

# Registro de navegadores en ejecución por Fila (row_idx -> {driver, proxy, detected_ip, ...})
RUNNING_BROWSERS = {}


def operator_confirmation_sync(ctx_id, step_name, prompt_text):
    """
    Versión SINCRÓNICA de await_operator_confirmation para uso en hilos de Selenium.
    Bloquea el hilo OS actual hasta que el operador responda o se cancele.
    Usa threading.Event en modo GUI, input() en modo CLI.
    """
    if GUI_MODE:
        import threading

        if ctx_id in CANCEL_REQUESTS:
            return "cancel"

        event = threading.Event()
        key = f"{ctx_id}_{step_name}"
        GUI_EVENTS[key] = {
            "event": event,
            "status": "pending",
            "prompt": prompt_text,
            "response": None
        }

        event.wait()  # Bloquea el hilo hasta que Flask resuelva el evento

        if key not in GUI_EVENTS:
            return "cancel"

        result = GUI_EVENTS[key]["response"]
        try:
            del GUI_EVENTS[key]
        except KeyError:
            pass

        if result == "cancel" or ctx_id in CANCEL_REQUESTS:
            return "cancel"

        return result
    else:
        res = input(prompt_text)
        if str(res).strip().lower() in ("cancel", "cancelar", "c"):
            return "cancel"
        return res

# Cargar settings.json dinámicamente si existe para persistir configuraciones
import json
SETTINGS_PATH = os.path.join("data", "settings.json")
if os.path.exists(SETTINGS_PATH):
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            saved_settings = json.load(f)
            for k, v in saved_settings.items():
                if k in SYSTEM_CONFIG:
                    SYSTEM_CONFIG[k] = v
    except Exception as e:
        print(f"Error al cargar settings.json: {e}")
