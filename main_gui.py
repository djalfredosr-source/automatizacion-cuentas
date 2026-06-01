"""
╔══════════════════════════════════════════════════════════════╗
║          🕵️  MAIN_GUI — INTERFAZ GRÁFICA DEL SISTEMA         ║
║     Web Dashboard Local · undetected-chromedriver + Selenium ║
║     Anti-Detección Total · 3 contextos paralelos · ExpressVPN ║
╚══════════════════════════════════════════════════════════════╝
"""

import io
import os
import sys
import json
import asyncio
import threading
import webbrowser
import re
import shutil
import logging
from datetime import datetime
from flask import Flask, jsonify, request, render_template_string

# Forzar encoding UTF-8 en consola Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# Asegurar que el directorio raíz esté en el path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config import SYSTEM_CONFIG, COLORS, colorize, GUI_EVENTS
import src.config as config
from src.excel_manager import ExcelManager
from src.orchestrator import Orchestrator, run_outlook_phase_for_row, run_wta_phase_for_row, terminate_browser_for_row, run_vote_phase_for_row
from src.vpn_manager import VPNManager

# Activar modo GUI en la configuración global
config.GUI_MODE = True

app = Flask(__name__)

# Instancias globales
excel = ExcelManager()
vpn = VPNManager()

# ═══════════════════════════════════════════════════════════════
# REDIRECCIÓN DE STDOUT PARA CAPTURAR LOGS EN LA INTERFAZ
# ═══════════════════════════════════════════════════════════════

class GuiLogBuffer:
    """Buffer de logs con interfaz completa de TextIO para compatibilidad con Flask/Python 3.14."""
    
    def __init__(self):
        self.logs = []
        self.max_logs = 1000
        self.encoding = "utf-8"
        self.errors = "replace"

    def write(self, text):
        # Manejar tanto str como bytes (Flask puede enviar ambos)
        if isinstance(text, bytes):
            try:
                text = text.decode("utf-8", errors="replace")
            except Exception:
                text = repr(text)
        
        if text and text.strip():
            clean_text = self.strip_ansi(str(text))
            timestamp = datetime.now().strftime("%H:%M:%S")
            log_entry = {
                "time": timestamp,
                "text": clean_text,
                "level": self.detect_level(clean_text)
            }
            self.logs.append(log_entry)
            if len(self.logs) > self.max_logs:
                self.logs.pop(0)
        try:
            sys.__stdout__.write(str(text))
        except Exception:
            pass
        return len(text) if text else 0

    def flush(self):
        try:
            sys.__stdout__.flush()
        except Exception:
            pass

    def isatty(self):
        return False

    def fileno(self):
        raise io.UnsupportedOperation("fileno")

    def readable(self):
        return False

    def writable(self):
        return True

    def seekable(self):
        return False

    def strip_ansi(self, text):
        # Patron seguro sin conjuntos anidados
        ansi_escape = re.compile(r'\x1B\[[0-?]*[ -/]*[@-~]|\x1B[@-Z\\-_]')
        return ansi_escape.sub('', text)

    def detect_level(self, text):
        lower = text.lower()
        if "error" in lower or "❌" in lower or "fatal" in lower:
            return "error"
        if "warning" in lower or "⚠" in lower or "alerta" in lower or "saltado" in lower:
            return "warning"
        if "exitoso" in lower or "✅" in lower or "completado" in lower or "✔" in lower:
            return "success"
        if "conectado" in lower or "🔌" in lower or "iniciando" in lower or "🚀" in lower:
            return "info"
        return "dim"

# Crear y activar el buffer de logs (solo stdout, NO stderr)
gui_logger = GuiLogBuffer()
sys.stdout = gui_logger

# ═══════════════════════════════════════════════════════════════
# ESTADO DE LA AUTOMATIZACIÓN EN SEGUNDO PLANO
# ═══════════════════════════════════════════════════════════════

class AutomationState:
    def __init__(self):
        self.is_running = False
        self.current_thread = None
        self.selected_rows = []
        self.browser_type = "chrome"
        self.parallel_contexts = 3
        self.active_contexts = {}

    def run_in_background(self, batch):
        if self.is_running:
            return False
        
        self.is_running = True
        self.current_thread = threading.Thread(
            target=self._execution_thread,
            args=(batch,),
            daemon=True
        )
        self.current_thread.start()
        return True

    def _execution_thread(self, batch):
        print(colorize(f"🚀 Iniciando Fase 1 (Outlook) con UC para {len(batch)} registros...", "info"))

        from src.config import CANCEL_REQUESTS
        CANCEL_REQUESTS.clear()

        self.active_contexts = {
            idx + 1: {
                "row_idx": record["row_idx"],
                "nombre": record["nombre"],
                "apellidos": record["apellidos"],
                "correo": record["correo"]
            }
            for idx, record in enumerate(batch)
        }

        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            # run_outlook_phase_for_row es async y lanza drivers UC en executors.
            # gather los ejecuta en paralelo; cada uno puede bloquearse en
            # operator_confirmation_sync (threading.Event) sin congelar el loop.
            tasks = [
                run_outlook_phase_for_row(record["row_idx"], self.browser_type, record)
                for record in batch
            ]
            results = loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))

            # Loguear errores individuales
            for i, res in enumerate(results):
                if isinstance(res, Exception):
                    print(colorize(f"  ⚠ Contexto {i+1} terminó con error: {res}", "warning"))

            # Guardar correos finales (correo_creado) en el Excel
            if excel._sheet and excel._column_map and excel._workbook:
                for record in batch:
                    row_idx = record["row_idx"]
                    correo_final = record.get("correo_creado") or record.get("correo", "")
                    if not correo_final:
                        continue
                    # Columna correo
                    col = excel._column_map.get("correo")
                    if col:
                        excel._sheet.cell(row=row_idx, column=col, value=correo_final)
                    # Columna correo_creado
                    col_c = excel._column_map.get("correo_creado")
                    if col_c:
                        excel._sheet.cell(row=row_idx, column=col_c, value=correo_final)
                    # Columna correo_separado
                    col_s = excel._column_map.get("correo_separado")
                    if col_s:
                        local = correo_final.split("@")[0] if "@" in correo_final else correo_final
                        excel._sheet.cell(row=row_idx, column=col_s, value=local)

                excel._workbook.save(excel._file_path)

            excel.reload()
            excel.analyze()
            print(colorize("✅ Fase 1 (Outlook/UC) finalizada.", "success"))
            print(colorize("🔑 Los navegadores siguen abiertos. Usa 'Rellenar WTA' cuando estén listos.", "info"))
        except Exception as e:
            print(colorize(f"❌ Error en hilo de automatización: {e}", "error"))
        finally:
            self.is_running = False
            self.active_contexts = {}

auto_state = AutomationState()

# ═══════════════════════════════════════════════════════════════
# MANEJADOR GLOBAL DE ERRORES
# ═══════════════════════════════════════════════════════════════

import traceback as _traceback

@app.errorhandler(Exception)
def handle_exception(e):
    tb = _traceback.format_exc()
    sys.__stderr__.write(f"[FLASK ERROR] {tb}\n")
    sys.__stderr__.flush()
    gui_logger.write(f"❌ Error interno del servidor: {e}")
    return jsonify({"error": str(e), "traceback": tb}), 500

# ═══════════════════════════════════════════════════════════════
# RUTAS DE LA API FLASK
# ═══════════════════════════════════════════════════════════════

@app.route("/")
def index():
    return render_template_string(HTML_DASHBOARD)

@app.route("/api/status")
def get_status():
    """Retorna la lista de usuarios y estado general del Excel."""
    try:
        rows = []
        excel_loaded = False
        filename = "Ninguno"

        if excel._file_path and os.path.exists(str(excel._file_path)):
            excel_loaded = True
            filename = os.path.basename(excel._file_path)
            
            # Leer filas del excel para mostrarlas en la cuadrícula interactiva
            if excel._sheet and excel._column_map:
                try:
                    for idx in range(2, excel._sheet.max_row + 1):
                        nombre = excel._sheet.cell(row=idx, column=excel._column_map.get("nombre", 1)).value
                        apellidos = excel._sheet.cell(row=idx, column=excel._column_map.get("apellidos", 2)).value
                        correo = excel._sheet.cell(row=idx, column=excel._column_map.get("correo", 3)).value
                        correo_creado = excel._sheet.cell(row=idx, column=excel._column_map.get("correo_creado")).value if "correo_creado" in excel._column_map else ""
                        contraseña = excel._sheet.cell(row=idx, column=excel._column_map.get("contraseña", 4)).value
                        estado = excel._sheet.cell(row=idx, column=excel._column_map.get("estado", 5)).value

                        if nombre or apellidos or correo:
                            rows.append({
                                "row_idx": idx,
                                "nombre": str(nombre or ""),
                                "apellidos": str(apellidos or ""),
                                "correo": str(correo or ""),
                                "correo_creado": str(correo_creado or ""),
                                "contraseña": str(contraseña or ""),
                                "estado": str(estado or "pendiente").strip().lower()
                            })
                except Exception as sheet_err:
                    sys.__stderr__.write(f"[get_status sheet error] {sheet_err}\n")
                    sys.__stderr__.flush()

        try:
            pending_count = excel.get_pending_count() if (excel_loaded and excel._sheet) else 0
        except Exception:
            pending_count = 0

        running_browsers_info = {}
        for row_k, row_v in list(config.RUNNING_BROWSERS.items()):
            running_browsers_info[str(row_k)] = {
                "ip": row_v.get("detected_ip", "Verificando..."),
                "country": row_v.get("detected_country", "Verificando...")
            }

        return jsonify({
            "excel_loaded": excel_loaded,
            "excel_name": filename,
            "pending_count": pending_count,
            "rows": rows,
            "is_running": auto_state.is_running,
            "active_contexts": auto_state.active_contexts,
            "running_browsers": list(config.RUNNING_BROWSERS.keys()),
            "running_browsers_info": running_browsers_info
        })
    except Exception as e:
        tb = _traceback.format_exc()
        sys.__stderr__.write(f"[get_status FATAL] {tb}\n")
        sys.__stderr__.flush()
        return jsonify({"excel_loaded": False, "excel_name": "Error", "pending_count": 0, "rows": [], "is_running": False, "error": str(e)}), 200

@app.route("/api/upload", methods=["POST"])
def upload_excel_file():
    """Recibe un archivo Excel desde el navegador web, lo guarda localmente y lo analiza."""
    if 'file' not in request.files:
        return jsonify({"success": False, "message": "No se envió ningún archivo"})
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "message": "Nombre de archivo vacío"})
    
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        return jsonify({"success": False, "message": "El archivo debe ser un archivo Excel (.xlsx o .xls)"})
    
    try:
        # Asegurar que exista la carpeta de datos
        data_dir = SYSTEM_CONFIG["data_dir"]
        os.makedirs(data_dir, exist_ok=True)
        
        # Guardar temporalmente en disco
        saved_path = os.path.join(data_dir, file.filename)
        file.save(saved_path)
        
        # Cargar y analizar el archivo directamente
        if excel.load_file(saved_path):
            excel.analyze()
            print(colorize(f"📥 Excel subido y analizado con éxito vía web: {file.filename}", "success"))
            return jsonify({"success": True, "filename": file.filename})
        else:
            return jsonify({"success": False, "message": "Error al cargar el archivo de Excel subido"})
    except Exception as e:
        return jsonify({"success": False, "message": f"Error en el servidor al subir el archivo: {e}"})

@app.route("/api/update_row_status", methods=["POST"])
def update_row_status():
    """Actualiza manualmente el estado de un usuario y cierra su navegador si estaba corriendo."""
    data = request.json
    row_idx = int(data.get("row_idx"))
    status = str(data.get("status")).strip().lower()

    if not excel._sheet or not excel._column_map:
        return jsonify({"success": False, "message": "Excel no cargado o no analizado"})

    col_idx = excel._column_map.get("estado")
    if col_idx:
        excel._sheet.cell(row=row_idx, column=col_idx, value=status)
        excel._workbook.save(excel._file_path)
        excel.analyze()
        print(colorize(f"📝 Registro {row_idx} marcado manualmente como: {status}", "info"))
        
        # Cerrar el navegador de esta fila de forma segura si seguía abierto
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(terminate_browser_for_row(row_idx))
        except Exception as err:
            sys.__stderr__.write(f"[terminate_browser_for_row error] {err}\n")
            sys.__stderr__.flush()
            
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "Columna 'estado' no mapeada"})

@app.route("/api/vpn/ip")
def get_ip():
    """Obtiene la IP pública actual."""
    ip = vpn.get_current_ip()
    return jsonify({"ip": ip or "No disponible"})

@app.route("/api/vpn/rotate", methods=["POST"])
def rotate_vpn():
    """Inicia la rotación de VPN manual."""
    vpn.rotate()
    return jsonify({"success": True, "server": vpn.current_server})

@app.route("/api/logs")
def get_logs():
    """Retorna los logs acumulados para la interfaz."""
    return jsonify({"logs": gui_logger.logs})

@app.route("/api/settings", methods=["GET", "POST"])
def manage_settings():
    """Obtiene o actualiza las configuraciones persistentes (settings.json)."""
    settings_file = os.path.join("data", "settings.json")
    
    if request.method == "POST":
        try:
            data = request.json
            api_key = str(data.get("two_captcha_api_key", "")).strip()
            use_proxy = bool(data.get("captcha_use_proxy", False))
            asocks_url = str(data.get("asocks_api_url", "")).strip()
            outlook_modo_creacion = str(data.get("outlook_modo_creacion", "automatico")).strip()
            
            # Actualizar en memoria
            SYSTEM_CONFIG["two_captcha_api_key"] = api_key
            SYSTEM_CONFIG["captcha_use_proxy"] = use_proxy
            SYSTEM_CONFIG["asocks_api_url"] = asocks_url
            SYSTEM_CONFIG["outlook_modo_creacion"] = outlook_modo_creacion
            
            # Guardar en disco persistente
            os.makedirs("data", exist_ok=True)
            with open(settings_file, "w", encoding="utf-8") as f:
                json.dump({
                    "two_captcha_api_key": api_key,
                    "captcha_use_proxy": use_proxy,
                    "asocks_api_url": asocks_url,
                    "outlook_modo_creacion": outlook_modo_creacion
                }, f, indent=4)
                
            print(colorize(f"⚙️ Configuración del Lanzador actualizada. Asocks: {bool(asocks_url)}", "success"))
            return jsonify({"success": True})
        except Exception as e:
            return jsonify({"success": False, "message": str(e)})
            
    # GET: Retornar estado actual
    return jsonify({
        "two_captcha_api_key": SYSTEM_CONFIG.get("two_captcha_api_key", ""),
        "captcha_use_proxy": SYSTEM_CONFIG.get("captcha_use_proxy", False),
        "asocks_api_url": SYSTEM_CONFIG.get("asocks_api_url", ""),
        "outlook_modo_creacion": SYSTEM_CONFIG.get("outlook_modo_creacion", "automatico")
    })

@app.route("/api/prompts")
def get_prompts():
    """Retorna los eventos pausados del backend (CAPTCHAs, manual, etc.)."""
    active_prompts = []
    for key, val in list(config.GUI_EVENTS.items()):
        if val["status"] == "pending":
            ctx_id, step = key.split("_", 1)
            active_prompts.append({
                "key": key,
                "ctx_id": ctx_id,
                "step": step,
                "prompt": val["prompt"]
            })
    return jsonify({"prompts": active_prompts})

@app.route("/api/prompts/resolve", methods=["POST"])
def resolve_prompt():
    """Resuelve un prompt pendiente reanudando el hilo de ejecución."""
    data = request.json
    key = data.get("key")
    response = data.get("response", "")

    if key in config.GUI_EVENTS:
        config.GUI_EVENTS[key]["response"] = response
        config.GUI_EVENTS[key]["status"] = "resolved"
        config.GUI_EVENTS[key]["event"].set() # Reanudar el Evento de Threading
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "Evento no encontrado"})

@app.route("/api/cancel_context", methods=["POST"])
def cancel_context():
    """Registra una cancelación activa para un contexto y despierta sus prompts."""
    data = request.json
    ctx_id = int(data.get("ctx_id"))
    
    from src.config import CANCEL_REQUESTS
    CANCEL_REQUESTS.add(ctx_id)
    
    # Despertar cualquier prompt de este contexto con la respuesta 'cancel'
    for key, val in list(config.GUI_EVENTS.items()):
        if key.startswith(f"{ctx_id}_"):
            config.GUI_EVENTS[key]["response"] = "cancel"
            config.GUI_EVENTS[key]["status"] = "resolved"
            if "event" in config.GUI_EVENTS[key]:
                config.GUI_EVENTS[key]["event"].set()
                
    print(colorize(f"🛑 Solicitud de cancelación recibida para Contexto {ctx_id}", "warning"))
    return jsonify({"success": True})

@app.route("/api/close_browser", methods=["POST"])
def close_browser_endpoint():
    """Cierra manualmente el navegador activo de una fila específica."""
    data = request.json
    row_idx = int(data.get("row_idx"))
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(terminate_browser_for_row(row_idx))
        print(colorize(f"🔒 Navegador cerrado manualmente para Fila #{row_idx}", "dim"))
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)})

@app.route("/api/automate", methods=["POST"])
def start_automation():
    """Inicia el proceso para las filas seleccionadas."""
    if auto_state.is_running:
        return jsonify({"success": False, "message": "Ya hay una automatización en curso"})

    data = request.json
    row_indices = data.get("row_indices", [])
    browser_type = data.get("browser_type", "chrome")
    outlook_modo_creacion = data.get("outlook_modo_creacion", "automatico")

    if not row_indices:
        return jsonify({"success": False, "message": "Debes seleccionar al menos un usuario"})

    # Guardar en memoria
    SYSTEM_CONFIG["outlook_modo_creacion"] = outlook_modo_creacion

    # Construir batch de registros específicos a partir de row_indices
    batch = []
    if excel._sheet and excel._column_map:
        for idx in row_indices:
            record = {}
            for col_name, col_idx in excel._column_map.items():
                val = excel._sheet.cell(row=idx, column=col_idx).value
                record[col_name] = str(val) if val is not None else ""
            record["row_idx"] = idx
            batch.append(record)

    if not batch:
        return jsonify({"success": False, "message": "No se encontraron registros válidos"})

    auto_state.browser_type = browser_type
    if auto_state.run_in_background(batch):
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "No se pudo iniciar el subproceso"})

@app.route("/api/wta", methods=["POST"])
def start_wta_phase():
    """Inicia la Fase 2 (WTA) en segundo plano para un registro específico."""
    data = request.json
    row_idx = int(data.get("row_idx"))
    
    # Obtener el registro del Excel
    record = {}
    if excel._sheet and excel._column_map:
        for col_name, col_idx in excel._column_map.items():
            val = excel._sheet.cell(row=row_idx, column=col_idx).value
            record[col_name] = str(val) if val is not None else ""
        record["row_idx"] = row_idx
        
    if not record:
        return jsonify({"success": False, "message": "Fila de registro no válida o no encontrada"})
        
    # Ejecutar en segundo plano
    def run_wta_thread():
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(run_wta_phase_for_row(row_idx, record, excel_manager=excel))
            print(colorize(f"✅ Auto-rellenado WTA finalizado para Fila #{row_idx}.", "success"))
        except Exception as e:
            print(colorize(f"❌ Error en Fase 2 (WTA) para Fila #{row_idx}: {e}", "error"))
            
    threading.Thread(target=run_wta_thread, daemon=True).start()
    return jsonify({"success": True})

@app.route("/api/vote", methods=["POST"])
def start_vote_phase():
    """Inicia la Fase 3 (Votación WTA) en segundo plano para un registro específico."""
    data = request.json
    row_idx = int(data.get("row_idx"))
    
    # Obtener el registro del Excel
    record = {}
    if excel._sheet and excel._column_map:
        for col_name, col_idx in excel._column_map.items():
            val = excel._sheet.cell(row=row_idx, column=col_idx).value
            record[col_name] = str(val) if val is not None else ""
        record["row_idx"] = row_idx
        
    if not record:
        return jsonify({"success": False, "message": "Fila de registro no válida o no encontrada"})
        
    # Ejecutar en segundo plano
    def run_vote_thread():
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(run_vote_phase_for_row(row_idx, record, excel_manager=excel))
            print(colorize(f"✅ Votación WTA finalizada para Fila #{row_idx}.", "success"))
        except Exception as e:
            print(colorize(f"❌ Error en Fase 3 (Voto) para Fila #{row_idx}: {e}", "error"))
            
    threading.Thread(target=run_vote_thread, daemon=True).start()
    return jsonify({"success": True})

@app.route("/api/update_email", methods=["POST"])
def update_email_endpoint():
    """Actualiza manualmente el correo de un registro en el Excel."""
    data = request.json
    row_idx = int(data.get("row_idx"))
    new_email = str(data.get("correo")).strip()

    if not excel._sheet or not excel._column_map:
        return jsonify({"success": False, "message": "Excel no cargado"})

    try:
        # Actualizar columna 'correo'
        correo_col = excel._column_map.get("correo")
        if correo_col:
            excel._sheet.cell(row=row_idx, column=correo_col, value=new_email)

        # Sincronizar 'correo_separado' (parte local sin dominio)
        separado_col = excel._column_map.get("correo_separado")
        if separado_col:
            local_part = new_email.split("@")[0] if "@" in new_email else new_email
            excel._sheet.cell(row=row_idx, column=separado_col, value=local_part)

        excel._workbook.save(excel._file_path)
        excel.reload()
        excel.analyze()
        print(colorize(f"📝 Correo de Fila {row_idx} actualizado en Excel a: {new_email}", "success"))
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)})

# ═══════════════════════════════════════════════════════════════
# DASHBOARD DE INTERFAZ WEB PREMIUM (HTML, CSS y JavaScript)
# ═══════════════════════════════════════════════════════════════

HTML_DASHBOARD = """
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🛡️ Panel de Control — Automatización UC Anti-Detección</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-radial: radial-gradient(circle at top, #1e293b 0%, #0f172a 50%, #020617 100%);
            --panel-bg: rgba(15, 23, 42, 0.65);
            --border-glow: rgba(255, 255, 255, 0.05);
            --border-glow-hover: rgba(99, 102, 241, 0.2);
            --text-main: #f1f5f9;
            --text-muted: #94a3b8;
            --primary-glow: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
            --accent-cyan: #06b6d4;
            --status-pending: #f59e0b;
            --status-completed: #10b981;
            --status-error: #ef4444;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        /* Sleek custom scrollbars */
        ::-webkit-scrollbar {
            width: 6px;
            height: 6px;
        }
        ::-webkit-scrollbar-track {
            background: rgba(0, 0, 0, 0.05);
        }
        ::-webkit-scrollbar-thumb {
            background: rgba(255, 255, 255, 0.1);
            border-radius: 999px;
            transition: background 0.3s;
        }
        ::-webkit-scrollbar-thumb:hover {
            background: rgba(99, 102, 241, 0.4);
        }

        body {
            font-family: 'Outfit', sans-serif;
            background: var(--bg-radial);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            overflow-x: hidden;
        }

        /* BANNER */
        header {
            position: sticky;
            top: 0;
            z-index: 100;
            padding: 16px 40px;
            background: rgba(15, 23, 42, 0.8);
            backdrop-filter: blur(16px);
            border-bottom: 1px solid var(--border-glow);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
            box-shadow: 0 4px 30px rgba(0, 0, 0, 0.2);
            transition: all 0.3s ease;
        }

        header h1 {
            font-size: 22px;
            font-weight: 700;
            letter-spacing: 0.5px;
            background: linear-gradient(135deg, #38bdf8 0%, #a855f7 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .header-actions {
            display: flex;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
        }

        /* BOTONES PREMIUM */
        .btn {
            padding: 10px 18px;
            font-family: 'Outfit', sans-serif;
            font-size: 13px;
            font-weight: 600;
            border-radius: 10px;
            border: 1px solid transparent;
            cursor: pointer;
            transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
            display: inline-flex;
            align-items: center;
            gap: 8px;
            user-select: none;
        }

        .btn-primary {
            background: var(--primary-glow);
            color: white;
            box-shadow: 0 4px 14px rgba(99, 102, 241, 0.35);
        }

        .btn-primary:hover:not(:disabled) {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(99, 102, 241, 0.45);
            filter: brightness(1.05);
        }

        .btn-primary:active:not(:disabled) {
            transform: translateY(0);
            box-shadow: 0 2px 8px rgba(99, 102, 241, 0.25);
        }

        .btn-secondary {
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid rgba(255, 255, 255, 0.08);
            color: var(--text-main);
        }

        .btn-secondary:hover:not(:disabled) {
            background: rgba(255, 255, 255, 0.08);
            border-color: rgba(255, 255, 255, 0.15);
            transform: translateY(-2px);
        }

        .btn-secondary:active:not(:disabled) {
            transform: translateY(0);
        }

        .btn:disabled {
            opacity: 0.4;
            cursor: not-allowed;
            transform: none !important;
            box-shadow: none !important;
        }

        /* GRID PRINCIPAL RESPONSIVE */
        .main-container {
            flex: 1;
            display: grid;
            grid-template-columns: 1.6fr 1fr;
            gap: 24px;
            padding: 24px 40px;
            max-width: 1800px;
            width: 100%;
            margin: 0 auto;
        }

        /* SECCIONES GLASSMORPHIC PREMIUM */
        .panel {
            background: var(--panel-bg);
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border: 1px solid var(--border-glow);
            border-radius: 20px;
            padding: 24px;
            display: flex;
            flex-direction: column;
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.3);
            max-height: calc(100vh - 120px);
            transition: border-color 0.3s ease, box-shadow 0.3s ease;
        }

        .panel:hover {
            border-color: var(--border-glow-hover);
            box-shadow: 0 12px 45px rgba(99, 102, 241, 0.05);
        }

        .panel-title {
            font-size: 17px;
            font-weight: 600;
            margin-bottom: 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
            padding-bottom: 12px;
            letter-spacing: 0.3px;
        }

        /* ZONA DE CARGA ARRASTRABLE */
        .upload-area {
            border: 2px dashed rgba(99, 102, 241, 0.25);
            border-radius: 14px;
            padding: 40px 20px;
            text-align: center;
            background: rgba(99, 102, 241, 0.01);
            cursor: pointer;
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            margin-bottom: 20px;
        }

        .upload-area:hover {
            border-color: #6366f1;
            background: rgba(99, 102, 241, 0.04);
            box-shadow: inset 0 0 12px rgba(99, 102, 241, 0.08);
            transform: scale(0.995);
        }

        .upload-area-collapsed {
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: rgba(255, 255, 255, 0.02);
            border: 1px solid rgba(255, 255, 255, 0.06);
            border-radius: 12px;
            padding: 12px 20px;
            margin-bottom: 20px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }

        /* PROMPTS INTERACTIVOS A LA ESPERA (ESTILO DIÁLOGO) */
        .prompts-container {
            display: flex;
            flex-direction: column;
            gap: 14px;
            margin-bottom: 20px;
        }

        .prompt-card {
            background: rgba(99, 102, 241, 0.08);
            border: 1px solid rgba(99, 102, 241, 0.3);
            border-radius: 14px;
            padding: 18px;
            animation: pulse-glow 2.5s infinite ease-in-out;
            transition: all 0.3s ease;
        }

        @keyframes pulse-glow {
            0% { box-shadow: 0 0 5px rgba(99, 102, 241, 0.15); border-color: rgba(99, 102, 241, 0.25); }
            50% { box-shadow: 0 0 20px rgba(99, 102, 241, 0.4); border-color: rgba(99, 102, 241, 0.5); }
            100% { box-shadow: 0 0 5px rgba(99, 102, 241, 0.15); border-color: rgba(99, 102, 241, 0.25); }
        }

        .prompt-header {
            font-size: 14px;
            font-weight: 600;
            color: #c7d2fe;
            margin-bottom: 10px;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .prompt-text {
            font-size: 13px;
            color: #cbd5e1;
            margin-bottom: 14px;
            line-height: 1.5;
        }

        .prompt-actions {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
        }

        .btn-prompt-success {
            background: #10b981;
            color: white;
            font-size: 12px;
            padding: 8px 14px;
            border-radius: 8px;
            border: none;
            cursor: pointer;
            font-weight: 600;
            transition: all 0.2s;
        }
        .btn-prompt-success:hover {
            background: #059669;
            transform: translateY(-1px);
        }

        .btn-prompt-danger {
            background: #ef4444;
            color: white;
            font-size: 12px;
            padding: 8px 14px;
            border-radius: 8px;
            border: none;
            cursor: pointer;
            font-weight: 600;
            transition: all 0.2s;
        }
        .btn-prompt-danger:hover {
            background: #dc2626;
            transform: translateY(-1px);
        }

        /* CUADRÍCULA DE REGISTROS DE EXCEL */
        .table-wrapper {
            flex: 1;
            overflow: auto;
            border-radius: 12px;
            background: rgba(0, 0, 0, 0.2);
            border: 1px solid rgba(255, 255, 255, 0.04);
            position: relative;
        }

        table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            text-align: left;
            min-width: 800px;
        }

        thead {
            position: sticky;
            top: 0;
            background: #0b0f19;
            z-index: 10;
        }

        th {
            padding: 14px 18px;
            font-weight: 600;
            color: var(--text-muted);
            border-bottom: 1px solid rgba(255, 255, 255, 0.06);
            letter-spacing: 0.3px;
        }

        td {
            padding: 12px 18px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.03);
            vertical-align: middle;
            transition: all 0.2s ease;
        }

        tr {
            transition: background-color 0.2s ease;
        }

        tr:hover {
            background: rgba(255, 255, 255, 0.02);
        }

        tr:hover td {
            color: #ffffff;
        }

        /* CONFIG Y LOGS */
        .right-side {
            display: grid;
            grid-template-rows: auto auto 1fr;
            gap: 24px;
        }

        /* FORMULARIOS */
        .control-group {
            display: flex;
            gap: 15px;
            margin-bottom: 15px;
        }

        .control-field {
            flex: 1;
            display: flex;
            flex-direction: column;
            gap: 8px;
        }

        .control-field label {
            font-size: 12px;
            font-weight: 600;
            color: var(--text-muted);
            letter-spacing: 0.3px;
        }

        select, input[type="text"] {
            width: 100%;
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 10px;
            padding: 10px 14px;
            color: var(--text-main);
            font-family: 'Outfit', sans-serif;
            font-size: 13px;
            outline: none;
            transition: all 0.25s ease;
        }

        select:focus, input[type="text"]:focus {
            border-color: #6366f1;
            background: rgba(255, 255, 255, 0.05);
            box-shadow: 0 0 10px rgba(99, 102, 241, 0.15);
        }

        /* ESTADOS BADGES */
        .badge {
            display: inline-flex;
            padding: 4px 10px;
            border-radius: 6px;
            font-size: 10px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.1);
        }

        .badge-pendiente {
            background: rgba(245, 158, 11, 0.1);
            color: var(--status-pending);
            border: 1px solid rgba(245, 158, 11, 0.25);
        }

        .badge-completado {
            background: rgba(16, 185, 129, 0.1);
            color: var(--status-completed);
            border: 1px solid rgba(16, 185, 129, 0.25);
        }

        .badge-error, .badge-no_creado {
            background: rgba(239, 68, 68, 0.1);
            color: var(--status-error);
            border: 1px solid rgba(239, 68, 68, 0.25);
        }

        /* CONSOLA DE LOGS */
        .console {
            flex: 1;
            background: #090d16;
            border-radius: 12px;
            border: 1px solid rgba(255, 255, 255, 0.04);
            font-family: 'Consolas', 'Fira Code', 'Courier New', monospace;
            padding: 16px;
            font-size: 12px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 6px;
            box-shadow: inset 0 2px 10px rgba(0,0,0,0.5);
            max-height: 350px;
        }

        .log-line {
            display: flex;
            gap: 12px;
            line-height: 1.6;
            border-bottom: 1px solid rgba(255, 255, 255, 0.01);
            padding-bottom: 2px;
        }

        .log-time {
            color: #475569;
            user-select: none;
            font-size: 11px;
        }

        .log-text-info { color: #38bdf8; }
        .log-text-warning { color: #fbbf24; font-weight: 500; }
        .log-text-error { color: #f87171; font-weight: 600; }
        .log-text-success { color: #34d399; font-weight: 500; }
        .log-text-dim { color: #64748b; }

        /* ACCIONES DE FILA EN GRID */
        .row-actions {
            display: flex;
            gap: 6px;
            flex-wrap: wrap;
            justify-content: center;
        }

        .btn-mini {
            padding: 6px 12px;
            font-size: 11px;
            font-weight: 600;
            border-radius: 6px;
            border: 1px solid transparent;
            cursor: pointer;
            transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
            display: inline-flex;
            align-items: center;
            gap: 4px;
        }

        .btn-mini:hover {
            transform: translateY(-1px);
        }

        .btn-mini-play {
            background: rgba(99, 102, 241, 0.12);
            color: #a5b4fc;
            border: 1px solid rgba(99, 102, 241, 0.25);
        }
        .btn-mini-play:hover {
            background: rgba(99, 102, 241, 0.25);
            border-color: rgba(99, 102, 241, 0.4);
            box-shadow: 0 2px 8px rgba(99, 102, 241, 0.2);
        }

        .btn-mini-wta {
            background: rgba(139, 92, 246, 0.12);
            color: #c084fc;
            border: 1px solid rgba(139, 92, 246, 0.25);
        }
        .btn-mini-wta:hover {
            background: rgba(139, 92, 246, 0.25);
            border-color: rgba(139, 92, 246, 0.4);
            box-shadow: 0 2px 8px rgba(139, 92, 246, 0.2);
        }

        .btn-mini-vote {
            background: rgba(6, 182, 212, 0.12);
            color: #22d3ee;
            border: 1px solid rgba(6, 182, 212, 0.25);
        }
        .btn-mini-vote:hover {
            background: rgba(6, 182, 212, 0.25);
            border-color: rgba(6, 182, 212, 0.4);
            box-shadow: 0 2px 8px rgba(6, 182, 212, 0.2);
        }

        .btn-mini-success {
            background: rgba(16, 185, 129, 0.08);
            color: #34d399;
            border: 1px solid rgba(16, 185, 129, 0.2);
        }
        .btn-mini-success:hover {
            background: rgba(16, 185, 129, 0.2);
            border-color: rgba(16, 185, 129, 0.3);
        }

        .btn-mini-danger {
            background: rgba(239, 68, 68, 0.08);
            color: #f87171;
            border: 1px solid rgba(239, 68, 68, 0.2);
        }
        .btn-mini-danger:hover {
            background: rgba(239, 68, 68, 0.2);
            border-color: rgba(239, 68, 68, 0.3);
        }

        /* CHECKBOXES PERSONALIZADOS */
        input[type="checkbox"] {
            width: 17px;
            height: 17px;
            accent-color: #6366f1;
            cursor: pointer;
            border-radius: 4px;
            border: 1px solid rgba(255,255,255,0.25);
            background: rgba(0,0,0,0.3);
            transition: all 0.2s;
        }

        input[type="checkbox"]:hover {
            transform: scale(1.1);
        }

        /* FILAS EN EJECUCIÓN (CON NAVEGADOR ABIERTO) */
        tr.row-running {
            background: rgba(99, 102, 241, 0.15) !important;
            border-left: 4px solid #6366f1;
            box-shadow: 0 0 15px rgba(99, 102, 241, 0.2);
        }
        tr.row-running td {
            color: #ffffff !important;
            font-weight: 600;
        }

        /* BOTONES DE FILTRADO SUPERIOR */
        .btn-filter {
            padding: 8px 14px;
            font-size: 12px;
            font-weight: 600;
            border-radius: 8px;
            border: 1px solid rgba(255, 255, 255, 0.08);
            background: rgba(255, 255, 255, 0.02);
            color: var(--text-muted);
            cursor: pointer;
            transition: all 0.2s ease;
            font-family: 'Outfit', sans-serif;
            display: inline-flex;
            align-items: center;
            gap: 6px;
        }
        .btn-filter:hover {
            background: rgba(255, 255, 255, 0.06);
            color: var(--text-main);
        }
        .btn-filter.active {
            background: var(--primary-glow);
            color: white;
            border-color: transparent;
            box-shadow: 0 4px 10px rgba(99, 102, 241, 0.25);
        }

        /* ═══════════════════════════════════════════════════════════════
           DISEÑO RESPONSIVO (MEDIA QUERIES)
           ═══════════════════════════════════════════════════════════════ */

        @media (max-width: 1200px) {
            .main-container {
                grid-template-columns: 1fr;
                padding: 20px;
                gap: 20px;
            }

            .panel {
                max-height: none;
            }

            .console {
                max-height: 250px;
            }
        }

        @media (max-width: 768px) {
            header {
                padding: 16px 20px;
                flex-direction: column;
                align-items: stretch;
            }

            .header-actions {
                justify-content: space-between;
                width: 100%;
            }

            #vpn-status {
                width: 100%;
                justify-content: center;
                margin-bottom: 5px;
            }

            .btn {
                flex: 1;
                justify-content: center;
                padding: 10px 12px;
                font-size: 12px;
            }

            .panel {
                padding: 16px;
            }

            .panel-title {
                flex-direction: column;
                gap: 10px;
                align-items: flex-start;
            }

            .panel-title div {
                width: 100%;
            }

            #btn-automate-bulk {
                width: 100%;
                justify-content: center;
            }
        }

        @media (max-width: 480px) {
            .header-actions {
                flex-direction: column;
            }

            .btn {
                width: 100%;
            }
        }
    </style>
</head>
<body>

    <header>
        <h1>🛡️ PANEL DE CONTROL — UC ANTI-DETECCIÓN</h1>
        <div class="header-actions">
            <span id="vpn-status" style="font-size: 13px; color: var(--text-muted); display: flex; align-items: center; gap: 8px;">
                🌐 IP Pública: <strong id="current-ip" style="color: var(--accent-cyan);">Cargando...</strong>
            </span>
            <button class="btn btn-secondary" onclick="checkIp()">🔄 Recargar IP</button>
            <button class="btn btn-secondary" onclick="rotateVpn()">🗺️ Rotar VPN</button>
        </div>
    </header>

    <div class="main-container">
        
        <!-- CUADRÍCULA DE REGISTROS DE EXCEL -->
        <div class="panel">
            
            <!-- PANEL DINÁMICO DE SUBIDA / CARGA DE EXCEL -->
            <div id="excel-load-panel">
                <div id="upload-zone" class="upload-area" onclick="document.getElementById('file-input').click()">
                    <div style="font-size: 32px; margin-bottom: 8px;">📂</div>
                    <div style="font-weight: 600; font-size: 14px;">Arrastra tu Excel aquí o haz clic para buscar</div>
                    <div style="font-size: 11px; color: var(--text-muted); margin-top: 4px;">Soporta archivos .xlsx y .xls</div>
                    <input type="file" id="file-input" accept=".xlsx, .xls" style="display: none;" onchange="handleFileSelect(this)">
                </div>
            </div>

            <div class="panel-title">
                <span>📋 registros de usuarios cargados</span>
                <div>
                    <button class="btn btn-primary" onclick="automateSelected()" id="btn-automate-bulk" disabled>
                        🚀 Iniciar Seleccionados
                    </button>
                </div>
            </div>

            <!-- PESTAÑAS DE FILTRADO INTELIGENTE -->
            <div id="filter-tabs-container" style="display: none; gap: 8px; margin-bottom: 18px; flex-wrap: wrap;">
                <button class="btn-filter active" onclick="setFilter('all')" id="filter-all">📋 Todos (<span id="count-all">0</span>)</button>
                <button class="btn-filter" onclick="setFilter('pending')" id="filter-pending">⏳ Pendientes (<span id="count-pending">0</span>)</button>
                <button class="btn-filter" onclick="setFilter('completed')" id="filter-completed">✅ Completados (<span id="count-completed">0</span>)</button>
                <button class="btn-filter" onclick="setFilter('active')" id="filter-active">⚡ Activos (<span id="count-active">0</span>)</button>
            </div>

            <!-- EVENTOS ESPERANDO CONFIRMACIÓN (CAPTCHAS) -->
            <div id="prompts-area" class="prompts-container">
                <!-- Se inyectan dinámicamente -->
            </div>

            <div class="table-wrapper">
                <table>
                    <thead>
                        <tr>
                            <th style="width: 40px; text-align: center;">
                                <input type="checkbox" id="check-all" onclick="toggleSelectAll(this)" disabled>
                            </th>
                            <th style="width: 50px;">Fila</th>
                            <th>Nombre Completo</th>
                            <th>Correo Original</th>
                            <th>Correo Creado Real</th>
                            <th>Estado</th>
                            <th style="width: 260px; text-align: center;">Acciones</th>
                        </tr>
                    </thead>
                    <tbody id="users-table-body">
                        <tr>
                            <td colspan="7" style="text-align: center; padding: 40px; color: var(--text-muted);">
                                Por favor, sube un archivo Excel para ver los usuarios.
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>

        <!-- CONTROLES Y CONSOLA DE LOGS -->
        <div class="right-side">
            
            <!-- PROCESOS EN EJECUCIÓN -->
            <div id="active-processes-container"></div>
            
            <!-- PANEL DE CONFIGURACIÓN -->
            <div class="panel" style="max-height: auto;">
                <div class="panel-title">⚙️ Configuración del Lanzador</div>
                
                <div class="control-group">
                    <div class="control-field">
                        <label for="browser-type">Navegador Incógnito</label>
                        <select id="browser-type">
                            <option value="chrome" selected>Google Chrome (Nativo)</option>
                            <option value="edge">Microsoft Edge (Nativo)</option>
                        </select>
                    </div>
                </div>

                <div class="control-group" style="margin-top: 15px;">
                    <div class="control-field">
                        <label for="creation-mode">🛡️ Creación de Outlook</label>
                        <select id="creation-mode">
                            <option value="automatico" selected>100% Automático (Completo)</option>
                            <option value="manual">Manual (Tú escribes el Correo/Clave)</option>
                        </select>
                    </div>
                </div>

                <div class="control-group" style="margin-top: 15px; border-top: 1px solid rgba(255,255,255,0.05); padding-top: 15px;">
                    <div class="control-field">
                        <label for="captcha-key">🔑 API Key de 2Captcha</label>
                        <input type="text" id="captcha-key" placeholder="Ingresa tu API Key de 2Captcha..." style="font-family: monospace;">
                    </div>
                </div>

                <div class="control-group" style="margin-top: 15px;">
                    <div class="control-field">
                        <label for="asocks-url">🛰️ Enlace API de Asocks (JSON Proxies)</label>
                        <input type="text" id="asocks-url" placeholder="Pega el enlace de Asocks (.json)..." style="font-family: monospace;">
                    </div>
                </div>

                <div style="display: flex; justify-content: flex-end; margin-top: 15px;">
                    <button class="btn btn-primary" onclick="saveSettings()" style="width: 100%; justify-content: center; font-weight: 700;">💾 Guardar Configuración</button>
                </div>
            </div>

            <!-- CONSOLA DE LOGS -->
            <div class="panel">
                <div class="panel-title">
                    <span>🖥️ Consola del Sistema en Tiempo Real</span>
                    <span id="system-status" class="badge" style="background: rgba(255,255,255,0.05); color: #94a3b8;">Inactivo</span>
                </div>
                <div id="console-output" class="console">
                    <!-- Logs inyectados en tiempo real -->
                </div>
            </div>

        </div>

    </div>

    <script>
        let excelRows = [];
        let autoScroll = true;
        let runningBrowsers = [];
        let isEditingEmail = false;

        async function fetchStatus() {
            try {
                const res = await fetch("/api/status");
                const data = await res.json();
                
                // Actualizar estado general
                const statusBadge = document.getElementById("system-status");
                if (data.is_running) {
                    statusBadge.innerText = "AUTOMATIZANDO";
                    statusBadge.style.background = "rgba(16, 185, 129, 0.2)";
                    statusBadge.style.color = "#4ade80";
                    document.getElementById("btn-automate-bulk").disabled = true;
                } else {
                    statusBadge.innerText = "INACTIVO";
                    statusBadge.style.background = "rgba(255, 255, 255, 0.05)";
                    statusBadge.style.color = "#94a3b8";
                    // Habilitar botón de lote sólo si hay Excel cargado
                    document.getElementById("btn-automate-bulk").disabled = !data.excel_loaded;
                }

                // Renderizar el panel de subida de Excel de forma dinámica
                const loadPanel = document.getElementById("excel-load-panel");
                const filterContainer = document.getElementById("filter-tabs-container");
                if (data.excel_loaded) {
                    loadPanel.innerHTML = `
                        <div class="upload-area-collapsed">
                            <span style="font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 8px;">
                                📁 Archivo activo: <strong style="color:#a5b4fc;">${data.excel_name}</strong>
                                <span class="badge badge-completado" style="font-size: 10px; padding: 2px 6px;">Listo</span>
                            </span>
                            <button class="btn btn-secondary" style="padding: 4px 10px; font-size:11px;" onclick="resetUploadZone()">
                                📂 Cargar Otro Excel
                            </button>
                        </div>
                    `;
                    document.getElementById("check-all").disabled = false;
                    if (filterContainer) filterContainer.style.display = "flex";
                } else {
                    if (!document.getElementById("upload-zone")) {
                        resetUploadZone();
                    }
                    document.getElementById("check-all").disabled = true;
                    if (filterContainer) filterContainer.style.display = "none";
                }

                // Renderizar tabla
                excelRows = data.rows;
                runningBrowsers = data.running_browsers || [];
                renderTable(data.excel_loaded);

                // Renderizar los procesos activos (navegadores abiertos)
                const activeContainer = document.getElementById("active-processes-container");
                if (runningBrowsers && runningBrowsers.length > 0) {
                    let activeHtml = `
                        <div class="panel" style="margin-bottom: 25px; border-color: rgba(239, 68, 68, 0.4); background: rgba(239, 68, 68, 0.05); box-shadow: 0 4px 20px rgba(239, 68, 68, 0.15);">
                            <div class="panel-title" style="color: #f87171; font-weight: 700; border-bottom-color: rgba(239, 68, 68, 0.15); margin-bottom: 12px; padding-bottom: 6px;">
                                ⚡ Navegadores Abiertos (${runningBrowsers.length})
                            </div>
                            <div style="display: flex; flex-direction: column; gap: 8px;">
                    `;
                    
                    runningBrowsers.forEach(rowIdx => {
                        const userRow = excelRows.find(r => r.row_idx === rowIdx);
                        const userName = userRow ? `${userRow.nombre} ${userRow.apellidos}` : `Usuario #${rowIdx}`;
                        const browserInfo = data.running_browsers_info && data.running_browsers_info[rowIdx] ? data.running_browsers_info[rowIdx] : { ip: "Obteniendo...", country: "Obteniendo..." };
                        activeHtml += `
                            <div style="display: flex; flex-direction: column; background: rgba(0, 0, 0, 0.3); border: 1px solid rgba(239, 68, 68, 0.2); border-radius: 8px; padding: 10px 12px; gap: 6px;">
                                <div style="display: flex; align-items: center; justify-content: space-between;">
                                    <span style="font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 70%;">
                                        <strong>Fila #${rowIdx}</strong>: ${userName}
                                    </span>
                                    <button class="btn-mini btn-mini-danger" onclick="closeBrowserRow(${rowIdx})" style="padding: 4px 10px; font-weight: 700; font-size: 11px;">
                                        🛑 Cerrar
                                    </button>
                                </div>
                                <div style="font-size: 11px; color: var(--text-muted); display: flex; flex-direction: column; gap: 2px; border-top: 1px solid rgba(255,255,255,0.03); padding-top: 4px;">
                                    <div>🌐 <b>Proxy IP:</b> <span style="color: #38bdf8;">${browserInfo.ip}</span></div>
                                    <div>🌍 <b>Ubicación:</b> <span style="color: #fbbf24;">${browserInfo.country}</span></div>
                                </div>
                            </div>
                        `;
                    });
                    
                    activeHtml += `
                            </div>
                        </div>
                    `;
                    activeContainer.innerHTML = activeHtml;
                } else {
                    activeContainer.innerHTML = "";
                }

            } catch (err) {
                console.error("Error al obtener estado:", err);
            }
        }

        let currentFilter = 'all';

        function setFilter(filter) {
            currentFilter = filter;
            document.querySelectorAll('.btn-filter').forEach(btn => btn.classList.remove('active'));
            const btnEl = document.getElementById(`filter-${filter}`);
            if (btnEl) btnEl.classList.add('active');
            renderTable(true);
        }

        async function closeBrowserRow(rowIdx) {
            if (!confirm(`¿Estás seguro de que deseas cerrar el navegador de la Fila #${rowIdx}?`)) return;
            try {
                const res = await fetch("/api/close_browser", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ row_idx: rowIdx })
                });
                const data = await res.json();
                if (data.success) {
                    fetchStatus();
                } else {
                    alert("Error al cerrar el navegador: " + data.message);
                }
            } catch (e) {
                console.error(e);
            }
        }

        function renderTable(excelLoaded) {
            if (isEditingEmail) return;
            const tbody = document.getElementById("users-table-body");
            if (!excelLoaded) {
                tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; padding: 40px; color: var(--text-muted);">Por favor, sube un archivo Excel para ver los usuarios.</td></tr>`;
                return;
            }

            if (excelRows.length === 0) {
                tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; padding: 40px; color: var(--text-muted);">No se encontraron filas con datos en este Excel.</td></tr>`;
                return;
            }

            // Actualizar contadores en pestañas
            const allCount = excelRows.length;
            const pendingCount = excelRows.filter(r => r.estado === 'pendiente' || !r.estado || r.estado.trim() === '').length;
            const completedCount = excelRows.filter(r => r.estado === 'completado').length;
            const activeCount = excelRows.filter(r => runningBrowsers.includes(r.row_idx)).length;

            const countAllEl = document.getElementById("count-all");
            const countPendingEl = document.getElementById("count-pending");
            const countCompletedEl = document.getElementById("count-completed");
            const countActiveEl = document.getElementById("count-active");

            if (countAllEl) countAllEl.innerText = allCount;
            if (countPendingEl) countPendingEl.innerText = pendingCount;
            if (countCompletedEl) countCompletedEl.innerText = completedCount;
            if (countActiveEl) countActiveEl.innerText = activeCount;

            // Filtrar las filas según la pestaña activa
            let filteredRows = excelRows;
            if (currentFilter === 'pending') {
                filteredRows = excelRows.filter(r => r.estado === 'pendiente' || !r.estado || r.estado.trim() === '');
            } else if (currentFilter === 'completed') {
                filteredRows = excelRows.filter(r => r.estado === 'completado');
            } else if (currentFilter === 'active') {
                filteredRows = excelRows.filter(r => runningBrowsers.includes(r.row_idx));
            }

            if (filteredRows.length === 0) {
                tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; padding: 40px; color: var(--text-muted);">No hay registros en esta sección.</td></tr>`;
                return;
            }

            let html = "";
            filteredRows.forEach(row => {
                const isRunning = runningBrowsers.includes(row.row_idx);
                const playBtn = isRunning
                    ? `<button class="btn-mini btn-mini-wta" onclick="fillWta(${row.row_idx})" style="margin-right: 4px;">🔑 Rellenar WTA</button>` +
                      `<button class="btn-mini btn-mini-vote" onclick="fillVotes(${row.row_idx})">🗳️ Votos</button>`
                    : `<button class="btn-mini btn-mini-play" onclick="automateSingle(${row.row_idx}, 'automatico')" style="margin-right: 4px;" title="Iniciar registro 100% automático">🚀 Auto</button>` +
                      `<button class="btn-mini btn-mini-wta" onclick="automateSingle(${row.row_idx}, 'manual')" style="background: rgba(139, 92, 246, 0.12); color: #c084fc; border: 1px solid rgba(139, 92, 246, 0.25);" title="Iniciar registro manual paso a paso">🎮 Manual</button>`;

                html += `
                    <tr class="${isRunning ? 'row-running' : ''}">
                        <td style="text-align: center;">
                            <input type="checkbox" class="row-selector" data-row="${row.row_idx}">
                        </td>
                        <td style="color: var(--text-muted); font-weight: 600;">#${row.row_idx}</td>
                        <td style="font-weight: 600;">${row.nombre} ${row.apellidos}</td>
                        <td ondblclick="editEmail(this, ${row.row_idx})" style="cursor: pointer;" title="Doble clic para editar correo">
                            <span class="email-text">${row.correo || '<span style="color:var(--text-muted)">No generado aún</span>'}</span>
                        </td>
                        <td style="color: #38bdf8; font-weight: 600;">
                            ${row.correo_creado || '<span style="color:var(--text-muted)">-</span>'}
                        </td>
                        <td><span class="badge badge-${row.estado}">${row.estado}</span></td>
                        <td style="text-align: center;">
                            <div class="row-actions">
                                ${playBtn}
                                <button class="btn-mini btn-mini-success" onclick="markStatus(${row.row_idx}, 'completado')">✔ Creado</button>
                                <button class="btn-mini btn-mini-danger" onclick="markStatus(${row.row_idx}, 'no_creado')">✘ No Creado</button>
                            </div>
                        </td>
                    </tr>
                `;
            });
            tbody.innerHTML = html;
        }

        function toggleSelectAll(master) {
            const checkboxes = document.querySelectorAll(".row-selector");
            checkboxes.forEach(cb => cb.checked = master.checked);
        }

        async function handleFileSelect(input) {
            const file = input.files[0];
            if (!file) return;
            
            const formData = new FormData();
            formData.append("file", file);
            
            try {
                const uploadZone = document.getElementById("excel-load-panel");
                uploadZone.innerHTML = `
                    <div class="upload-area-collapsed" style="justify-content: center; padding: 15px;">
                        <span style="font-size: 13px; font-weight: 600;">⌛ Subiendo y analizando ${file.name}...</span>
                    </div>
                `;
                
                const res = await fetch("/api/upload", {
                    method: "POST",
                    body: formData
                });
                const data = await res.json();
                
                if (data.success) {
                    fetchStatus();
                } else {
                    alert("Error: " + data.message);
                    resetUploadZone();
                }
            } catch (e) {
                alert("Error al subir el archivo");
                resetUploadZone();
            }
        }

        function resetUploadZone() {
            const loadPanel = document.getElementById("excel-load-panel");
            loadPanel.innerHTML = `
                <div id="upload-zone" class="upload-area" onclick="document.getElementById('file-input').click()">
                    <div style="font-size: 32px; margin-bottom: 8px;">📂</div>
                    <div style="font-weight: 600; font-size: 14px;">Arrastra tu Excel aquí o haz clic para buscar</div>
                    <div style="font-size: 11px; color: var(--text-muted); margin-top: 4px;">Soporta archivos .xlsx y .xls</div>
                    <input type="file" id="file-input" accept=".xlsx, .xls" style="display: none;" onchange="handleFileSelect(this)">
                </div>
            `;
        }

        async function markStatus(rowIdx, status) {
            try {
                const res = await fetch("/api/update_row_status", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ row_idx: rowIdx, status: status })
                });
                const data = await res.json();
                if (data.success) {
                    fetchStatus();
                } else {
                    alert("Error al actualizar estado");
                }
            } catch (e) {
                console.error(e);
            }
        }

        async function checkIp() {
            document.getElementById("current-ip").innerText = "Obteniendo...";
            try {
                const res = await fetch("/api/vpn/ip");
                const data = await res.json();
                document.getElementById("current-ip").innerText = data.ip;
            } catch (e) {
                document.getElementById("current-ip").innerText = "Error";
            }
        }

        async function rotateVpn() {
            try {
                await fetch("/api/vpn/rotate", { method: "POST" });
                alert("VPN rotada manualmente. Asegúrate de activarla en ExpressVPN desktop.");
                checkIp();
            } catch (e) {
                alert("Error al rotar VPN");
            }
        }

        async function automateSingle(rowIdx, modo) {
            const browserType = document.getElementById("browser-type").value;
            const creationMode = modo || document.getElementById("creation-mode").value || "automatico";
            try {
                const res = await fetch("/api/automate", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        row_indices: [rowIdx],
                        browser_type: browserType,
                        outlook_modo_creacion: creationMode
                    })
                });
                const data = await res.json();
                if (!data.success) alert(data.message);
                fetchStatus();
            } catch (e) {
                console.error(e);
            }
        }

        async function automateSelected() {
            const checkboxes = document.querySelectorAll(".row-selector:checked");
            const selectedIndices = Array.from(checkboxes).map(cb => parseInt(cb.getAttribute("data-row")));
            
            if (selectedIndices.length === 0) {
                alert("Debes seleccionar al menos un usuario en la tabla usando las casillas de verificación.");
                return;
            }

            const browserType = document.getElementById("browser-type").value;
            const creationMode = document.getElementById("creation-mode").value || "automatico";
            try {
                const res = await fetch("/api/automate", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        row_indices: selectedIndices,
                        browser_type: browserType,
                        outlook_modo_creacion: creationMode
                    })
                });
                const data = await res.json();
                if (!data.success) alert(data.message);
                fetchStatus();
            } catch (e) {
                console.error(e);
            }
        }

        // POLLING DE LOGS Y PROMPTS
        let lastLogIndex = 0;
        async function fetchLogs() {
            try {
                const res = await fetch("/api/logs");
                const data = await res.json();
                
                const consoleDiv = document.getElementById("console-output");
                if (data.logs.length > lastLogIndex) {
                    const newLogs = data.logs.slice(lastLogIndex);
                    newLogs.forEach(log => {
                        const line = document.createElement("div");
                        line.className = "log-line";
                        line.innerHTML = `
                            <span class="log-time">[${log.time}]</span>
                            <span class="log-text-${log.level}">${log.text}</span>
                        `;
                        consoleDiv.appendChild(line);
                    });
                    lastLogIndex = data.logs.length;
                    
                    if (autoScroll) {
                        consoleDiv.scrollTop = consoleDiv.scrollHeight;
                    }
                }
            } catch (err) {
                console.error("Error al obtener logs:", err);
            }
        }

        async function fetchPrompts() {
            try {
                const res = await fetch("/api/prompts");
                const data = await res.json();
                
                const container = document.getElementById("prompts-area");
                if (data.prompts.length === 0) {
                    container.innerHTML = "";
                    return;
                }

                let html = "";
                data.prompts.forEach(p => {
                    let actionButtons = "";
                    if (p.step === "captcha") {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', '')">✅ Confirmar CAPTCHA Resuelto</button>
                        `;
                    } else if (p.step === "resolve_captcha_choice") {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', 's')" style="background: var(--primary-glow); box-shadow: 0 4px 12px rgba(99, 102, 241, 0.35);">🤖 Resolver con 2Captcha</button>
                            <button class="btn btn-prompt-danger" onclick="resolvePrompt('${p.key}', 'n')" style="background: rgba(245, 158, 11, 0.1); color: var(--status-pending); border: 1px solid rgba(245, 158, 11, 0.25);">🎮 Resolver Manualmente</button>
                            <button class="btn btn-prompt-danger" onclick="cancelContext(${p.ctx_id})" style="margin-left: 8px;">🛑 Cancelar</button>
                        `;
                    } else if (p.step.includes("CAPTCHA") && p.step.includes("pantalla")) {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', '')">✅ Ya llegué al CAPTCHA (Continuar)</button>
                            <button class="btn btn-prompt-danger" onclick="cancelContext(${p.ctx_id})">🛑 Cancelar</button>
                        `;
                    } else if (p.step.includes("CAPTCHA") && p.step.includes("persistencia")) {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', '')">✅ Ya lo resolví (Continuar)</button>
                            <button class="btn btn-prompt-danger" onclick="cancelContext(${p.ctx_id})">🛑 Cancelar</button>
                        `;
                    } else if (p.step === "birthday_manual_skip") {
                        actionButtons = `
                            <button class="btn btn-prompt-danger" onclick="resolvePrompt('${p.key}', 'skip')" style="background:#f59e0b; color:white;">⏭ Saltar a Rellenado Manual</button>
                        `;
                    } else if (p.step === "wta_manual") {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', 's')">✅ Sí, WTA Completado</button>
                            <button class="btn btn-prompt-danger" onclick="resolvePrompt('${p.key}', 'n')">❌ No, Saltar</button>
                        `;
                    } else if (p.step === "cycle_complete") {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', '')">✅ Finalizar y Cerrar Navegador</button>
                        `;
                    } else if (p.step === "outlook_manual") {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', '')">✅ Outlook Completado</button>
                            <button class="btn btn-prompt-danger" onclick="cancelContext(${p.ctx_id})">🛑 Cancelar Contexto</button>
                        `;
                    } else {
                        actionButtons = `
                            <button class="btn btn-prompt-success" onclick="resolvePrompt('${p.key}', '')">✅ Continuar / Confirmar</button>
                        `;
                    }

                    html += `
                        <div class="prompt-card">
                            <div class="prompt-header">⏳ Acción Requerida en Contexto ${p.ctx_id} (${p.step})</div>
                            <div class="prompt-text">${p.prompt}</div>
                            <div class="prompt-actions">
                                ${actionButtons}
                            </div>
                        </div>
                    `;
                });
                container.innerHTML = html;

            } catch (err) {
                console.error("Error al obtener prompts:", err);
            }
        }

        async function resolvePrompt(key, response) {
            try {
                await fetch("/api/prompts/resolve", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ key: key, response: response })
                });
                fetchPrompts();
            } catch (e) {
                console.error(e);
            }
        }

        async function cancelContext(ctxId) {
            if (!confirm(`¿Estás seguro de que deseas cancelar la solicitud del Contexto ${ctxId}? Esto cerrará su navegador nativo de forma inmediata.`)) return;
            try {
                const res = await fetch("/api/cancel_context", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ ctx_id: ctxId })
                });
                const data = await res.json();
                if (data.success) {
                    fetchPrompts();
                    fetchStatus();
                } else {
                    alert("Error al cancelar contexto");
                }
            } catch (e) {
                console.error(e);
            }
        }

        async function fillWta(rowIdx) {
            try {
                console.log("Solicitando rellenado WTA para fila #" + rowIdx);
                const res = await fetch("/api/wta", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ row_idx: rowIdx })
                });
                const data = await res.json();
                if (!data.success) {
                    alert("Error al iniciar auto-rellenado WTA: " + data.message);
                }
            } catch (e) {
                console.error("Error fillWta:", e);
                alert("Error de conexión al rellenar WTA");
            }
        }

        async function fillVotes(rowIdx) {
            try {
                console.log("Solicitando votación WTA para fila #" + rowIdx);
                const res = await fetch("/api/vote", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ row_idx: rowIdx })
                });
                const data = await res.json();
                if (data.success) {
                    alert("Se ha iniciado la votación automática de WTA (Fase 3). Revisa la ventana de incógnito.");
                } else {
                    alert("Error al iniciar votación WTA: " + data.message);
                }
            } catch (e) {
                console.error("Error fillVotes:", e);
                alert("Error de conexión al rellenar votos");
            }
        }

        function editEmail(cell, rowIdx) {
            if (cell.querySelector("input")) return;
            isEditingEmail = true;
            
            const currentRecord = excelRows.find(r => r.row_idx === rowIdx);
            const currentText = currentRecord ? currentRecord.correo : "";
            
            const input = document.createElement("input");
            input.type = "text";
            input.value = currentText;
            input.style.width = "100%";
            input.style.background = "#181b22";
            input.style.border = "1px solid #6366f1";
            input.style.color = "#ffffff";
            input.style.borderRadius = "4px";
            input.style.padding = "2px 6px";
            input.style.fontSize = "12px";
            input.style.outline = "none";
            input.style.fontFamily = "'Outfit', sans-serif";
            
            const span = cell.querySelector(".email-text");
            span.style.display = "none";
            cell.appendChild(input);
            input.focus();
            input.select();
            
            let saved = false;
            async function save() {
                if (saved) return;
                saved = true;
                const newValue = input.value.trim();
                input.remove();
                span.style.display = "";
                isEditingEmail = false;
                
                if (newValue !== currentText) {
                    span.innerText = newValue || "No generado aún";
                    try {
                        const res = await fetch("/api/update_email", {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ row_idx: rowIdx, correo: newValue })
                        });
                        const data = await res.json();
                        if (data.success) {
                            fetchStatus();
                        } else {
                            alert("Error al actualizar correo: " + data.message);
                            span.innerText = currentText || "No generado aún";
                        }
                    } catch (e) {
                        alert("Error de red al actualizar correo");
                        span.innerText = currentText || "No generado aún";
                    }
                }
            }
            
            function cancel() {
                if (saved) return;
                saved = true;
                input.remove();
                span.style.display = "";
                isEditingEmail = false;
            }
            
            input.onblur = save;
            input.onkeydown = function(e) {
                if (e.key === "Enter") {
                    e.preventDefault();
                    save();
                } else if (e.key === "Escape") {
                    e.preventDefault();
                    cancel();
                }
            };
        }

        // BUCLES DE POLLING CONSTANTES
        setInterval(fetchStatus, 2000);
        setInterval(fetchLogs, 1000);
        setInterval(fetchPrompts, 1000);

        async function loadSettings() {
            try {
                const res = await fetch("/api/settings");
                const data = await res.json();
                document.getElementById("captcha-key").value = data.two_captcha_api_key || "";
                document.getElementById("asocks-url").value = data.asocks_api_url || "";
                if (data.outlook_modo_creacion) {
                    document.getElementById("creation-mode").value = data.outlook_modo_creacion;
                }
            } catch (e) {
                console.error("Error al cargar configuraciones:", e);
            }
        }

        async function saveSettings() {
            const apiKey = document.getElementById("captcha-key").value.trim();
            const asocksUrl = document.getElementById("asocks-url").value.trim();
            const creationMode = document.getElementById("creation-mode").value;
            try {
                const res = await fetch("/api/settings", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        two_captcha_api_key: apiKey,
                        captcha_use_proxy: false,
                        asocks_api_url: asocksUrl,
                        outlook_modo_creacion: creationMode
                    })
                });
                const data = await res.json();
                if (data.success) {
                    alert("¡Configuración guardada y sincronizada exitosamente!");
                    fetchStatus();
                } else {
                    alert("Error al guardar: " + data.message);
                }
            } catch (e) {
                alert("Error de red al guardar la configuración.");
            }
        }

        // Inicializar
        fetchStatus();
        checkIp();
        loadSettings();
    </script>
</body>
</html>
"""

# ═══════════════════════════════════════════════════════════════
# ARRANQUE DE LA APLICACIÓN
# ═══════════════════════════════════════════════════════════════

def main():
    print(colorize("""
  ╔══════════════════════════════════════════════════════════╗
  ║    🌐 INICIANDO INTERFAZ WEB GRÁFICA DEL SISTEMA         ║
  ║  Servidor Flask iniciado localmente en puerto 8000       ║
  ║  Abriendo navegador de forma automática...               ║
  ╚══════════════════════════════════════════════════════════╝
    """, "header"))
    
    url = "http://127.0.0.1:8000"
    
    def open_browser():
        import time
        time.sleep(1.5)
        webbrowser.open(url)
        
    threading.Thread(target=open_browser, daemon=True).start()

    # Arrancar Flask
    try:
        app.run(host="127.0.0.1", port=8000, debug=False, threaded=True)
    except Exception as e:
        print(colorize(f"❌ Error al iniciar el servidor Flask: {e}", "error"))

if __name__ == "__main__":
    main()
