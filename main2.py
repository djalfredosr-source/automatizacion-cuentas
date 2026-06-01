"""
╔══════════════════════════════════════════════════════════════╗
║          🕵️‍♂️ MAIN2 — TEST DE INCÓGNITO (CHROME & EDGE)       ║
║     Comprobación visual de incógnito/InPrivate con PW        ║
╚══════════════════════════════════════════════════════════════╝
"""

import asyncio
import sys
import os
import subprocess
import tempfile
import shutil
from playwright.async_api import async_playwright

# Forzar encoding UTF-8 en consola Windows
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# Habilitar colores ANSI en Windows
os.system("")

# Colores para consola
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
    return f"{COLORS.get(color_key, '')}{text}{COLORS['reset']}"

def find_chrome_path():
    """Busca la ruta del ejecutable de Google Chrome en Windows."""
    paths = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in paths:
        if os.path.exists(path):
            return path
    return None

def find_edge_path():
    """Busca la ruta del ejecutable de Microsoft Edge en Windows."""
    paths = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for path in paths:
        if os.path.exists(path):
            return path
    return None

# ═══════════════════════════════════════════════════════════════
# MÉTODOS DE PRUEBA - GOOGLE CHROME
# ═══════════════════════════════════════════════════════════════

async def test_chrome_method_a():
    """
    Chrome Método A: Lanzamiento estándar de Playwright con args=['--incognito'].
    """
    print(colorize("\n--- [CHROME - MÉTODO A] Lanzamiento estándar de Playwright ---", "info"))
    print("Iniciando Chrome con Playwright y el flag '--incognito'...")
    
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(
                channel="chrome",
                headless=False,
                args=[
                    "--incognito",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-infobars",
                    "--no-first-run",
                ]
            )
            
            context = await browser.new_context(viewport={"width": 1000, "height": 600})
            page = await context.new_page()
            print("Abriendo Outlook (signup.live.com)...")
            await page.goto("https://signup.live.com")
            
            print(colorize("\n👁️  ¡Revisa tu pantalla!", "bold"))
            print("¿La ventana de Chrome tiene el tema oscuro y el icono de incógnito?")
            
            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: input(colorize("\nPresiona ENTER en esta consola para cerrar la ventana y continuar... ", "warning"))
            )
            
            await context.close()
            await browser.close()
            print(colorize("✔ Ventana de Chrome (Método A) cerrada con éxito.", "success"))
            
        except Exception as e:
            print(colorize(f"❌ Error en Chrome Método A: {e}", "error"))

async def test_chrome_method_b():
    """
    Chrome Método B: Lanzamiento directo vía Subprocess con --incognito y conexión CDP.
    """
    print(colorize("\n--- [CHROME - MÉTODO B] Lanzamiento directo + Conexión CDP ---", "info"))
    
    chrome_path = find_chrome_path()
    if not chrome_path:
        print(colorize("❌ No se encontró Google Chrome en las rutas típicas de Windows.", "error"))
        return
        
    print(f"Chrome detectado en: {chrome_path}")
    temp_dir = tempfile.mkdtemp()
    port = 9222
    
    cmd = [
        chrome_path,
        f"--remote-debugging-port={port}",
        "--incognito",
        f"--user-data-dir={temp_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "https://signup.live.com"
    ]
    
    print("Lanzando proceso nativo de Chrome...")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    await asyncio.sleep(2)
    
    print("Conectando Playwright vía CDP...")
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.connect_over_cdp(f"http://localhost:{port}")
            contexts = browser.contexts
            if contexts and contexts[0].pages:
                page = contexts[0].pages[0]
                await page.wait_for_load_state("load")
                print(f"Título de la página: {colorize(await page.title(), 'success')}")
            
            print(colorize("\n👁️  ¡Revisa tu pantalla!", "bold"))
            print("¿La ventana de Chrome nativo se abrió en modo incógnito real oficial?")
            
            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: input(colorize("\nPresiona ENTER en esta consola para cerrar Chrome y continuar... ", "warning"))
            )
            
        except Exception as e:
            print(colorize(f"❌ Error al conectar Playwright: {e}", "error"))
        finally:
            proc.terminate()
            shutil.rmtree(temp_dir, ignore_errors=True)
            print(colorize("✔ Proceso y archivos temporales de Chrome limpiados.", "success"))


# ═══════════════════════════════════════════════════════════════
# MÉTODOS DE PRUEBA - MICROSOFT EDGE
# ═══════════════════════════════════════════════════════════════

async def test_edge_method_a():
    """
    Edge Método A: Lanzamiento estándar de Playwright con args=['--inprivate'].
    """
    print(colorize("\n--- [EDGE - MÉTODO A] Lanzamiento estándar de Playwright ---", "info"))
    print("Iniciando Microsoft Edge con Playwright y el flag '--inprivate'...")
    
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(
                channel="msedge",
                headless=False,
                args=[
                    "--inprivate",  # Flag nativo de Edge para InPrivate (modo incógnito)
                    "--disable-blink-features=AutomationControlled",
                    "--disable-infobars",
                    "--no-first-run",
                ]
            )
            
            context = await browser.new_context(viewport={"width": 1000, "height": 600})
            page = await context.new_page()
            print("Abriendo Outlook (signup.live.com)...")
            await page.goto("https://signup.live.com")
            
            print(colorize("\n👁️  ¡Revisa tu pantalla!", "bold"))
            print("¿La ventana de Edge tiene la barra de navegación oscura de InPrivate y el logo InPrivate?")
            
            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: input(colorize("\nPresiona ENTER en esta consola para cerrar la ventana y continuar... ", "warning"))
            )
            
            await context.close()
            await browser.close()
            print(colorize("✔ Ventana de Edge (Método A) cerrada con éxito.", "success"))
            
        except Exception as e:
            print(colorize(f"❌ Error en Edge Método A: {e}", "error"))

async def test_edge_method_b():
    """
    Edge Método B: Lanzamiento directo vía Subprocess con --inprivate y conexión CDP.
    Garantiza al 100% que Edge se abra en el modo InPrivate visual nativo.
    """
    print(colorize("\n--- [EDGE - MÉTODO B] Lanzamiento directo + Conexión CDP (100% Real) ---", "info"))
    
    edge_path = find_edge_path()
    if not edge_path:
        print(colorize("❌ No se encontró Microsoft Edge en las rutas típicas de Windows.", "error"))
        return
        
    print(f"Edge detectado en: {edge_path}")
    temp_dir = tempfile.mkdtemp()
    port = 9222
    
    cmd = [
        edge_path,
        f"--remote-debugging-port={port}",
        "--inprivate",  # Modo InPrivate visual
        f"--user-data-dir={temp_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "https://signup.live.com"
    ]
    
    print("Lanzando proceso nativo de Edge...")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    await asyncio.sleep(2)
    
    print("Conectando Playwright vía CDP...")
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.connect_over_cdp(f"http://localhost:{port}")
            contexts = browser.contexts
            if contexts and contexts[0].pages:
                page = contexts[0].pages[0]
                await page.wait_for_load_state("load")
                print(f"Título de la página: {colorize(await page.title(), 'success')}")
            
            print(colorize("\n👁️  ¡Revisa tu pantalla!", "bold"))
            print("¿La ventana de Edge se abrió en el modo nativo visual InPrivate (barra oscura, logo azul InPrivate)?")
            
            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: input(colorize("\nPresiona ENTER en esta consola para cerrar Edge y terminar... ", "warning"))
            )
            
        except Exception as e:
            print(colorize(f"❌ Error al conectar Playwright: {e}", "error"))
        finally:
            proc.terminate()
            shutil.rmtree(temp_dir, ignore_errors=True)
            print(colorize("✔ Proceso y archivos temporales de Edge limpiados.", "success"))


# ═══════════════════════════════════════════════════════════════
# MENÚ PRINCIPAL
# ═══════════════════════════════════════════════════════════════

async def main():
    print(colorize("""
  ╔══════════════════════════════════════════════════════════╗
  ║    🕵️‍♂️  TEST DE INCÓGNITO / INPRIVATE (CHROME & EDGE)     ║
  ║  Comprueba la apertura de incógnito en ambos navegadores ║
  ╚══════════════════════════════════════════════════════════╝
    """, "header"))
    
    print(colorize("--- GOOGLE CHROME ---", "bold"))
    print(f" [1] Chrome Método A (Playwright estándar + '--incognito')")
    print(f" [2] Chrome Método B (Subproceso nativo + CDP - RECOMENDADO)")
    
    print(colorize("\n--- MICROSOFT EDGE ---", "bold"))
    print(f" [3] Edge Método A (Playwright estándar + '--inprivate')")
    print(f" [4] Edge Método B (Subproceso nativo + CDP - RECOMENDADO)")
    
    print(colorize("\n--- OTRAS OPCIONES ---", "bold"))
    print(f" [5] Salir")
    
    choice = input(colorize("\nSelecciona una opción (1-5): ", "info")).strip()
    
    if choice == "1":
        await test_chrome_method_a()
    elif choice == "2":
        await test_chrome_method_b()
    elif choice == "3":
        await test_edge_method_a()
    elif choice == "4":
        await test_edge_method_b()
    elif choice == "5":
        print(colorize("\nSaliendo del test...", "dim"))
    else:
        print(colorize("\nOpción no válida. Saliendo.", "error"))

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(colorize("\n\n⏹ Test interrumpido.", "warning"))
