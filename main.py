"""
╔══════════════════════════════════════════════════════════════╗
║           🚀 MAIN — Punto de entrada principal              ║
║        Menú interactivo · Excel Upload · Automatización      ║
╚══════════════════════════════════════════════════════════════╝
"""

import asyncio
import sys
import os

# Forzar encoding UTF-8 en consola Windows
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# Asegurar que el directorio raíz esté en el path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config import SYSTEM_CONFIG, COLORS, colorize, print_banner
from src.excel_manager import ExcelManager
from src.orchestrator import Orchestrator

# Habilitar colores ANSI en Windows
os.system("")


def print_menu(excel_loaded=False, excel_analyzed=False):
    """Muestra el menú principal interactivo."""
    h = COLORS["header"]
    b = COLORS["bold"]
    s = COLORS["success"]
    w = COLORS["warning"]
    d = COLORS["dim"]
    r = COLORS["reset"]

    status_excel = f"{s}✔ Cargado{r}" if excel_loaded else f"{w}✘ No cargado{r}"
    status_analyzed = f"{s}✔ Analizado{r}" if excel_analyzed else f"{d}—{r}"

    print(f"""
{h}{b}  ╔══════════════════════════════════════════════════════════╗
  ║                 📋 MENÚ PRINCIPAL                      ║
  ╠══════════════════════════════════════════════════════════╣{r}
  ║                                                         
  ║  {b}[1]{r}  📂 Subir / Seleccionar Excel     {status_excel}
  ║  {b}[2]{r}  📊 Analizar columnas del Excel   {status_analyzed}
  ║  {b}[3]{r}  🚀 Iniciar automatización                    
  ║  {b}[4]{r}  🌐 Verificar IP actual (VPN)                 
  ║  {b}[5]{r}  ❌ Salir                                     
  ║                                                         
{h}{b}  ╚══════════════════════════════════════════════════════════╝{r}
""")


def main():
    """Función principal con menú interactivo."""
    print_banner()

    excel = ExcelManager()
    excel_loaded = False
    excel_analyzed = False

    while True:
        print_menu(excel_loaded, excel_analyzed)
        choice = input(colorize("  ➤ Selecciona una opción: ", "info")).strip()

        # ─── Opción 1: Subir/Seleccionar Excel ─────────────────
        if choice == "1":
            print(f"\n{colorize('  ═══ CARGA DE EXCEL ═══', 'header')}\n")
            if excel.load_file():
                excel_loaded = True
                excel_analyzed = False   # Necesita re-análisis
            else:
                print(colorize("  ❌ No se pudo cargar el archivo.", "error"))

        # ─── Opción 2: Analizar columnas ───────────────────────
        elif choice == "2":
            if not excel_loaded:
                print(colorize("\n  ⚠ Primero debes cargar un archivo Excel (opción 1).\n", "warning"))
                continue

            print(f"\n{colorize('  ═══ ANÁLISIS DE COLUMNAS ═══', 'header')}\n")
            if excel.analyze():
                excel_analyzed = True
            else:
                print(colorize("  ❌ Error al analizar el Excel.", "error"))

        # ─── Opción 3: Iniciar automatización ──────────────────
        elif choice == "3":
            if not excel_loaded:
                print(colorize("\n  ⚠ Primero debes cargar un archivo Excel (opción 1).\n", "warning"))
                continue
            if not excel_analyzed:
                print(colorize("\n  ⚠ Primero debes analizar el Excel (opción 2).\n", "warning"))
                continue

            pending = excel.get_pending_count()
            if pending == 0:
                print(colorize("\n  ✅ No hay registros pendientes en el Excel.\n", "success"))
                continue

            print(f"\n{colorize(f'  📊 {pending} registros pendientes. Iniciando...', 'info')}\n")

            confirm = input(colorize("  ¿Estás seguro de iniciar la automatización? (s/n): ", "warning")).strip().lower()
            if confirm != "s":
                print(colorize("  ⏹ Cancelado.", "dim"))
                continue

            # Seleccionar navegador
            print(f"\n{colorize('  🌐 SELECCIÓN DE NAVEGADOR (MODO INCÓGNITO REAL) ═══', 'header')}")
            print(f"    {colorize('[1]', 'bold')} Google Chrome (Subproceso + CDP)")
            print(f"    {colorize('[2]', 'bold')} Microsoft Edge (Subproceso + CDP)")
            
            browser_choice = input(colorize("\n  ➤ Selecciona un navegador (1-2) [Defecto Chrome]: ", "info")).strip()
            browser_type = "edge" if browser_choice == "2" else "chrome"

            # Seleccionar paralelismo
            print(f"\n{colorize('  📊 MODO DE AUTOMATIZACIÓN ═══', 'header')}")
            print(f"    {colorize('[1]', 'bold')} De uno en uno (Recomendado para CAPTCHAs y comodidad)")
            print(f"    {colorize('[3]', 'bold')} De tres en tres (Simultáneo original)")
            
            parallel_choice = input(colorize("\n  ➤ Selecciona modo (1 o 3) [Defecto 3]: ", "info")).strip()
            parallel_contexts = 1 if parallel_choice == "1" else 3

            # Ejecutar el orquestador async
            orchestrator = Orchestrator(excel, browser_type=browser_type, parallel_contexts=parallel_contexts)
            try:
                asyncio.run(orchestrator.run())
            except KeyboardInterrupt:
                print(colorize("\n\n  ⏹ Automatización interrumpida por el usuario (Ctrl+C).", "warning"))
            except Exception as e:
                print(colorize(f"\n  ❌ Error fatal: {e}", "error"))

            # Recargar Excel para ver cambios
            excel.reload()
            excel.analyze()

        # ─── Opción 4: Verificar IP ───────────────────────────
        elif choice == "4":
            from src.vpn_manager import VPNManager
            vpn = VPNManager()
            ip = vpn.get_current_ip()
            if ip:
                print(colorize(f"\n  🌐 Tu IP pública actual: {ip}\n", "success"))
            else:
                print(colorize("\n  ⚠ No se pudo obtener la IP.\n", "warning"))

        # ─── Opción 5: Salir ──────────────────────────────────
        elif choice == "5":
            print(colorize("\n  👋 ¡Hasta luego! Sesión finalizada.\n", "header"))
            break

        else:
            print(colorize("\n  ⚠ Opción no válida. Intenta de nuevo.\n", "warning"))


if __name__ == "__main__":
    main()
