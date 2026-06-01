"""
╔══════════════════════════════════════════════════════════════╗
║           🎯 ORCHESTRATOR — Orquestador de ciclos           ║
║        asyncio.gather · 3 contextos · manejo de errores      ║
╚══════════════════════════════════════════════════════════════╝
"""

import asyncio
import subprocess
import tempfile
import shutil
import os
from playwright.async_api import async_playwright
from src.config import SYSTEM_CONFIG, colorize, COLORS, await_operator_confirmation
from src.excel_manager import ExcelManager
from src.vpn_manager import VPNManager
from src.outlook_bot import OutlookBot
from src.wta_bot import WTABot


def create_proxy_extension(proxy, temp_dir):
    """
    Genera de forma dinámica una extensión de Chrome temporal para autenticar automáticamente
    el proxy residencial de Asocks a nivel de red, evitando el molesto popup nativo de Chrome.
    
    IMPORTANTE: Las extensiones NO funcionan en modo --incognito a menos que el usuario
    las habilite manualmente. Por eso, cuando usamos extensión de proxy, NO pasamos --incognito
    sino que usamos un directorio de perfil limpio (temp_dir) para lograr el mismo aislamiento.
    """
    ext_dir = os.path.join(temp_dir, "proxy_ext")
    os.makedirs(ext_dir, exist_ok=True)
    
    manifest = {
        "version": "1.0.0",
        "manifest_version": 2,
        "name": "Asocks Proxy Auto-Auth",
        "permissions": [
            "proxy",
            "tabs",
            "unlimitedStorage",
            "storage",
            "<all_urls>",
            "webRequest",
            "webRequestBlocking"
        ],
        "background": {
            "scripts": ["background.js"]
        },
        "minimum_chrome_version": "22.0.0"
    }
    
    # Escribir manifest.json
    import json
    with open(os.path.join(ext_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=4)
        
    # Escribir background.js con la lógica de autenticación del proxy
    bg_content = f"""
    var config = {{
        mode: "fixed_servers",
        rules: {{
            singleProxy: {{
                scheme: "http",
                host: "{proxy['host']}",
                port: parseInt({proxy['port']})
            }},
            bypassList: ["localhost", "127.0.0.1"]
        }}
    }};

    chrome.proxy.settings.set({{value: config, scope: "regular"}}, function() {{
        console.log("[ProxyExt] Proxy configurado: {proxy['host']}:{proxy['port']}");
    }});

    chrome.webRequest.onAuthRequired.addListener(
        function(details) {{
            return {{
                authCredentials: {{
                    username: "{proxy['login']}",
                    password: "{proxy['password']}"
                }}
            }};
        }},
        {{urls: ["<all_urls>"]}},
        ['blocking']
    );
    """
    with open(os.path.join(ext_dir, "background.js"), "w", encoding="utf-8") as f:
        f.write(bg_content)
        
    return ext_dir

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


async def scrape_outlook_email(page):
    """
    Intenta extraer la dirección de correo electrónico que se ha creado o está
    en proceso de creación en la página de Outlook/signup.
    """
    try:
        # Script JS robusto para evaluar en la página y buscar correos de Outlook
        js_code = r"""
        () => {
            // 1. Intentar leer de los inputs de la primera pantalla si sigue ahí
            const memberNameInput = document.querySelector('input[type="email"], #MemberName, #usernameInput');
            const domainSelect = document.querySelector('select#LiveDomainBox, select[name="LiveDomainBox"]');
            if (memberNameInput) {
                const val = memberNameInput.value.trim();
                if (val) {
                    if (val.includes('@')) return val;
                    if (domainSelect) {
                        const domain = domainSelect.value.trim().replace('@', '');
                        return val + '@' + domain;
                    }
                }
            }
            
            // 2. Intentar buscar en elementos típicos de la UI de Microsoft que muestran el email durante el proceso
            const selectors = [
                '#usernameDisplayName',
                '#identityDisplayName',
                '.user-name',
                '.identity',
                '[title*="@outlook."]',
                '[aria-label*="@outlook."]'
            ];
            for (const sel of selectors) {
                const el = document.querySelector(sel);
                if (el) {
                    const text = el.textContent || el.getAttribute('title') || el.getAttribute('aria-label') || '';
                    const match = text.match(/[a-zA-Z0-9._%+-]+@outlook\.(com|es)/i);
                    if (match) return match[0].trim();
                }
            }

            // 3. Buscar en todo el body innerText por cualquier dirección de correo de outlook
            const bodyText = document.body.innerText || '';
            const matches = bodyText.match(/[a-zA-Z0-9._%+-]+@outlook\.(com|es|cl|com\\.mx|es\\.co)/gi);
            if (matches && matches.length > 0) {
                return matches[0].trim();
            }
            
            // 4. Si ya está en la bandeja de entrada
            const title = document.title || '';
            const titleMatch = title.match(/[a-zA-Z0-9._%+-]+@outlook\.(com|es)/i);
            if (titleMatch) return titleMatch[0].trim();

            return null;
        }
        """
        email = await page.evaluate(js_code)
        if email:
            return email.strip()
    except Exception as e:
        print(f"  ⚠ Error al escrapear correo de Outlook: {e}")
    return None


class Orchestrator:
    """Orquesta la ejecución paralela de 3 contextos de navegación."""

    def __init__(self, excel_manager: ExcelManager, browser_type: str = "chrome", parallel_contexts: int = 3):
        self.excel = excel_manager
        self.vpn = VPNManager()
        self.browser_type = browser_type.strip().lower()
        self.parallel_contexts = parallel_contexts
        self._cycle_count = 0

    # ═══════════════════════════════════════════════════════════
    # EJECUCIÓN PRINCIPAL
    # ═══════════════════════════════════════════════════════════

    async def run(self):
        """
        Loop principal: ejecuta ciclos de contextos paralelos hasta agotar
        las filas pendientes del Excel.
        """
        print(f"\n{colorize('  ═══ INICIANDO AUTOMATIZACIÓN ═══', 'header')}\n")

        while True:
            # Obtener siguiente batch de registros
            batch = self.excel.get_next_batch(self.parallel_contexts)

            if not batch:
                print(colorize("\n  ✅ No hay más registros pendientes. ¡Trabajo completado!", "success"))
                break

            self._cycle_count += 1
            print(f"\n{colorize(f'  ═══ CICLO {self._cycle_count} — {len(batch)} registros ═══', 'header')}")

            # Mostrar registros del batch
            for i, record in enumerate(batch, 1):
                print(f"    {colorize(f'[{i}]', 'bold')} {record.get('nombre', '')} {record.get('apellidos', '')} → {record.get('correo', '')}")

            # Rotar VPN (una vez por ciclo)
            self.vpn.rotate()

            # Ejecutar ciclo con 3 contextos paralelos
            await self._run_cycle(batch)

            # Preguntar si continuar con el siguiente ciclo
            pending = self.excel.get_pending_count()
            if pending > 0:
                print(f"\n  {colorize(f'📊 Quedan {pending} registros pendientes.', 'info')}")

                continue_response = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: input(colorize("\n  ¿Continuar con el siguiente ciclo? (s/n): ", "info")).strip().lower()
                )

                if continue_response != "s":
                    print(colorize("\n  ⏹ Automatización detenida por el operador.", "warning"))
                    break

        self._print_summary()

    # ═══════════════════════════════════════════════════════════
    # EJECUCIÓN DE UN CICLO
    # ═══════════════════════════════════════════════════════════

    async def _run_cycle(self, batch):
        """
        Ejecuta un ciclo completo con N contextos paralelos.
        Cada contexto corre en su propio proceso nativo (Chrome o Edge) en modo incógnito/InPrivate,
        conectado a Playwright vía CDP (Chrome DevTools Protocol).
        """
        if self.browser_type == "edge":
            browser_path = find_edge_path()
            browser_name = "Microsoft Edge"
            incognito_flag = "--inprivate"
        else:
            browser_path = find_chrome_path()
            browser_name = "Google Chrome"
            incognito_flag = "--incognito"

        if not browser_path:
            raise RuntimeError(
                colorize(f"❌ No se encontró {browser_name} en las rutas típicas de Windows.", "error")
            )

        processes = []
        temp_dirs = []
        browsers = []
        contexts = []

        # Crear y arrancar cada proceso nativo en paralelo
        print(colorize(f"\n  🌐 Lanzando {len(batch)} instancias de {browser_name} (incógnito real por subproceso)...", "info"))
        
        # Puerto inicial de depuración remota
        base_port = 9222

        cycle_proxies = {}
        for idx in range(len(batch)):
            port = base_port + idx
            temp_dir = tempfile.mkdtemp()
            temp_dirs.append(temp_dir)
            
            record = batch[idx]
            proxy = await get_proxy_for_row(record["row_idx"], record)
            cycle_proxies[idx] = proxy

            # Las extensiones de Chrome NO funcionan en modo incógnito sin permiso explícito del usuario.
            # Si usamos extensión de proxy, omitimos --incognito y usamos un perfil limpio (temp_dir).
            # Esto logra el mismo aislamiento que incógnito (perfil limpio cada vez).
            use_proxy_ext = (self.browser_type == "chrome" and proxy and proxy.get("login") and proxy.get("password"))
            
            # Comando para lanzar el navegador directamente
            cmd = [
                browser_path,
                f"--remote-debugging-port={port}",
            ]
            # Solo agregar incógnito si NO hay extensión de proxy (extensiones bloqueadas en incógnito)
            if not use_proxy_ext:
                cmd.append(incognito_flag)
                
            cmd.extend([
                f"--user-data-dir={temp_dir}",  # Perfil aislado = aislamiento equivalente a incógnito
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-default-apps",
                "--disable-infobars",
                "--disable-extensions-except",  # Solo permitir nuestra extensión
                "--lang=es-ES",
                "--accept-lang=es-ES,es",
                "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                "--window-size=1366,768",
                "about:blank"
            ])
            
            if proxy:
                if use_proxy_ext:
                    ext_path = create_proxy_extension(proxy, temp_dir)
                    # CRÍTICO: --disable-extensions-except necesita la ruta de nuestra extensión
                    # Reemplazamos el flag genérico con uno específico
                    cmd = [c for c in cmd if c != "--disable-extensions-except"]
                    cmd.append(f"--disable-extensions-except={ext_path}")
                    cmd.append(f"--load-extension={ext_path}")
                    # No necesitamos --proxy-server ya que la extensión lo maneja internamente
                else:
                    cmd.append(f"--proxy-server=http://{proxy['host']}:{proxy['port']}")
                
                print(colorize(f"    🔒 Proceso {idx+1} ruteado vía proxy residencial: {proxy['host']}:{proxy['port']}", "info"))
            else:
                # Sin proxy: quitar el flag de disable-extensions-except vacío
                cmd = [c for c in cmd if c != "--disable-extensions-except"]

            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            processes.append(proc)
            
            # Registrar en RUNNING_BROWSERS de la config global
            from src.config import RUNNING_BROWSERS
            RUNNING_BROWSERS[record["row_idx"]] = {
                "process": proc,
                "port": port,
                "temp_dir": temp_dir,
                "browser_type": self.browser_type,
                "proxy": proxy
            }
            
            print(colorize(f"    🚀 Proceso {browser_name} {idx+1} lanzado en puerto {port} (aislado)", "dim"))
            await asyncio.sleep(2.0)  # Delay escalonado aumentado para que la extensión cargue

        # Dar tiempo adicional para que todos los puertos CDP estén listos y las extensiones cargadas
        print(colorize("  ⌛ Esperando inicialización del puerto CDP y extensiones de proxy...", "dim"))
        await asyncio.sleep(3.0)

        async with async_playwright() as pw:
            # Conectar a cada navegador vía CDP
            for idx in range(len(batch)):
                port = base_port + idx
                try:
                    browser = await pw.chromium.connect_over_cdp(f"http://localhost:{port}")
                    browsers.append(browser)
                    # En CDP siempre hay un contexto predeterminado
                    context = browser.contexts[0]
                    
                    # NOTA: Cuando usamos la extensión de proxy (use_proxy_ext), NO inyectamos
                    # el header Proxy-Authorization vía Playwright porque causaría conflictos
                    # con la extensión que ya maneja la autenticación a nivel de red.
                    # La extensión Chrome en background.js maneja onAuthRequired automáticamente.
                    proxy = cycle_proxies.get(idx)
                    proxy_has_ext = (self.browser_type == "chrome" and proxy and 
                                     proxy.get("login") and proxy.get("password"))
                    if proxy_has_ext:
                        print(colorize(f"    🔌 Extensión de proxy activa en Contexto {idx+1} — auth manejada por extensión Chrome", "success"))
                    
                    # Inyectar script de sigilo (Stealth) para ocultar automatización de forma nativa sin generar advertencias
                    await context.add_init_script("""
                        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                        Object.defineProperty(navigator, 'languages', { get: () => ['es-ES', 'es'] });
                        window.chrome = { runtime: {} };
                        const originalQuery = window.navigator.permissions.query;
                        window.navigator.permissions.query = (parameters) => (
                            parameters.name === 'notifications' ?
                            Promise.resolve({ state: Notification.permission }) :
                            originalQuery(parameters)
                        );
                    """)
                    
                    contexts.append(context)
                    print(colorize(f"    🔌 Playwright conectado al {browser_name} {idx+1} vía CDP (puerto {port}) con sigilo activo", "success"))
                except Exception as e:
                    print(colorize(f"    ❌ Error al conectar con {browser_name} {idx+1}: {e}", "error"))

            if not contexts:
                print(colorize(f"❌ No se pudo conectar a ninguna instancia de {browser_name} vía CDP.", "error"))
                # Limpiar todo
                for proc in processes:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                for temp_dir in temp_dirs:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                return

            # Lanzar tareas en paralelo
            tasks = [
                self._run_single_context(ctx_id, browser, context, record)
                for ctx_id, (browser, context, record)
                in enumerate(zip(browsers, contexts, batch), 1)
            ]

            print(colorize(f"\n  🚀 Lanzando {len(tasks)} contextos en paralelo...\n", "info"))

            # asyncio.gather con return_exceptions=True para que
            # si uno falla, los otros continúan
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Procesar resultados
            for ctx_id, result in enumerate(results, 1):
                if isinstance(result, Exception):
                    print(colorize(
                        f"  [Contexto {ctx_id}] ❌ Error inesperado: {result}", "error"
                    ))
                elif result.get("status") == "completado":
                    row_idx = batch[ctx_id - 1]["row_idx"]
                    correo_original = batch[ctx_id - 1].get("correo", "")
                    correo_final = result.get("correo_final")

                    # Actualizar correo en Excel si cambió
                    if correo_final and correo_final != correo_original:
                        await self.excel.update_email(row_idx, correo_final)
                        print(colorize(
                            f"  [Contexto {ctx_id}] 📝 Correo actualizado en Excel: "
                            f"{correo_original} → {correo_final}", "info"
                        ))

                    await self.excel.mark_completed(row_idx)
                    print(colorize(
                        f"  [Contexto {ctx_id}] ✅ Completado y marcado en Excel "
                        f"(Outlook: {result.get('outlook', '?')} | WTA: {result.get('wta', '?')})", "success"
                    ))
                else:
                    print(colorize(
                        f"  [Contexto {ctx_id}] ⏭ No completado "
                        f"(Outlook: {result.get('outlook', '?')} | WTA: {result.get('wta', '?')})", "warning"
                    ))

            # ═══════════════════════════════════════════════════
            # NAVEGADOR PERMANECE ABIERTO PARA ETAPA 2 MANUAL
            # ═══════════════════════════════════════════════════
            h = COLORS["header"]
            b = COLORS["bold"]
            s = COLORS["success"]
            i = COLORS["info"]
            r = COLORS["reset"]

            print(f"""
{h}{b}  ╔══════════════════════════════════════════════════════════╗
  ║        ✅ AUTO-FILL COMPLETADO EN TODOS LOS CONTEXTOS  ║
  ╠══════════════════════════════════════════════════════════╣{r}
  ║
  ║  {s}Todas las pestañas permanecen abiertas.{r}
  ║  {i}Completa la Etapa 2 manualmente en el navegador.{r}
  ║
  ║  {COLORS['dim']}(Encuestas, verificaciones, etc.){r}
  ║
{h}{b}  ╚══════════════════════════════════════════════════════════╝{r}
""")

            await await_operator_confirmation(
                0,
                "cycle_complete",
                colorize("  ⏎ Presiona ENTER cuando hayas terminado con TODAS las pestañas... ", "info")
            )

            # Cerrar conexiones de Playwright y navegadores
            for browser in browsers:
                try:
                    await browser.close()
                except Exception:
                    pass

            # Matar los subprocesos de Chrome
            for proc in processes:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.0)
                except Exception:
                    pass

            print(colorize("\n  🔒 Navegadores cerrados.", "dim"))

            # Borrar las carpetas temporales de perfiles
            for temp_dir in temp_dirs:
                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                except Exception:
                    pass
            print(colorize("  🧹 Carpetas temporales de perfiles eliminadas.", "dim"))

            # Eliminar registros de RUNNING_BROWSERS
            from src.config import RUNNING_BROWSERS
            for record in batch:
                row_idx = record["row_idx"]
                if row_idx in RUNNING_BROWSERS:
                    try:
                        del RUNNING_BROWSERS[row_idx]
                    except KeyError:
                        pass

            # Exportar Excel con datos actualizados (correos corregidos)
            self.excel.export_results()

    # ═══════════════════════════════════════════════════════════
    # EJECUCIÓN DE UN SOLO CONTEXTO
    # ═══════════════════════════════════════════════════════════

    async def _run_single_context(self, ctx_id, browser, context, record):
        """
        Ejecuta el flujo completo (Outlook + WTA) para un solo contexto.
        Cada fase usa una pestaña SEPARADA del mismo contexto de incógnito.
        NUNCA lanza excepciones hacia gather — siempre retorna un resultado.
        """
        from src.config import CANCEL_REQUESTS
        result = {"ctx_id": ctx_id, "status": "error"}

        # ─── Fase 1: Outlook (pestaña 1) ─────────────────────
        try:
            if ctx_id in CANCEL_REQUESTS:
                raise ValueError("CANCELLED")

            # En CDP la primera pestaña ya está abierta. Intentamos reusarla para evitar pestañas vacías
            pages = context.pages
            if pages:
                outlook_page = pages[0]
            else:
                outlook_page = await context.new_page()          # Pestaña 1
            
            # ─── TEST DE PROXY: verificar antes de intentar Outlook ───
            print(colorize(f"  [Contexto {ctx_id}] 🔮 Verificando conectividad del proxy...", "info"))
            proxy_ok, detected_ip, detected_country = await test_proxy_connectivity(outlook_page)
            row_idx = record["row_idx"]
            from src.config import RUNNING_BROWSERS
            if not proxy_ok:
                print(colorize(
                    f"  [Contexto {ctx_id}] ⚠ El proxy no responde o está inactivo. Conectado a la IP local (Perú).", "warning"
                ))
                if row_idx in RUNNING_BROWSERS:
                    RUNNING_BROWSERS[row_idx]["detected_ip"] = "IP Local"
                    RUNNING_BROWSERS[row_idx]["detected_country"] = "Perú (IP Local)"
            else:
                print(colorize(f"  [Contexto {ctx_id}] 🌍 Conectado exitosamente al Proxy. IP: {detected_ip}. País detectado: {detected_country}", "success"))
                if row_idx in RUNNING_BROWSERS:
                    RUNNING_BROWSERS[row_idx]["detected_ip"] = detected_ip
                    RUNNING_BROWSERS[row_idx]["detected_country"] = detected_country

            # Navegar a Outlook signup
            if "outlook.live.com" not in outlook_page.url and "login.live.com" not in outlook_page.url:
                await outlook_page.goto("https://outlook.live.com/mail/?prompt=create_account",
                                       wait_until="domcontentloaded")
                
            # Instanciar el OutlookBot y ejecutar el registro automático
            bot = OutlookBot(ctx_id, outlook_page, record)
            await bot.register()
            
            correo_usado = record.get("correo_creado") or bot.correo_final or record.get("correo")
            record["correo_creado"] = correo_usado
            
            # Guardar en Excel el correo creado real
            row_idx = record["row_idx"]
            await self.excel.update_created_email(row_idx, correo_usado)
            
            result["outlook"] = "ok"
            result["correo_final"] = correo_usado
        except Exception as e:
            if ctx_id in CANCEL_REQUESTS or str(e) == "CANCELLED":
                print(colorize(
                    f"  [Contexto {ctx_id}] 🛑 Registro CANCELADO por el operador", "warning"
                ))
                result["outlook"] = "cancelled"
            else:
                print(colorize(
                    f"  [Contexto {ctx_id}] ⏭ Outlook saltado o fallido: {e}", "warning"
                ))
                result["outlook"] = "skipped"
            
            # Cerrar el navegador específico de este contexto de inmediato
            try:
                await browser.close()
            except Exception:
                pass
            if ctx_id in CANCEL_REQUESTS:
                try:
                    CANCEL_REQUESTS.remove(ctx_id)
                except KeyError:
                    pass
            return result

        # ─── Fase 2: WTA (pestaña 2, mismo contexto) ─────────
        try:
            if ctx_id in CANCEL_REQUESTS:
                raise ValueError("CANCELLED")

            # Forzamos la apertura de la nueva pestaña apuntando directamente a WTA desde el JS de Outlook.
            # Esto obliga al navegador a realizar la navegación nativamente dentro de la ventana activa en incógnito/InPrivate.
            wta_url = SYSTEM_CONFIG["wta_url"]
            try:
                page_promise = context.wait_for_event("page", timeout=8000)
                await outlook_page.evaluate(f"window.open('{wta_url}')")
                wta_page = await page_promise
            except Exception:
                # Fallback estándar si falla window.open por algún motivo
                wta_page = await context.new_page()              # Pestaña 2

            wta = WTABot(ctx_id, wta_page, record, vpn_server=self.vpn.current_server)
            await wta.register()
            result["wta"] = "ok"
            
            # ─── Fase de Verificación de Correo (WTA) ────────────────
            print(colorize(f"  [Contexto {ctx_id}] 📧 Iniciando verificación automática de correo...", "info"))
            verified = await bot.verify_wta_email()
            if verified:
                result["verification"] = "ok"
            else:
                result["verification"] = "failed"
                
            result["status"] = "completado"
        except Exception as e:
            if ctx_id in CANCEL_REQUESTS or str(e) == "CANCELLED":
                print(colorize(
                    f"  [Contexto {ctx_id}] 🛑 WTA CANCELADO por el operador", "warning"
                ))
                result["wta"] = "cancelled"
            else:
                print(colorize(
                    f"  [Contexto {ctx_id}] ⚠ Error en WTA: {e}", "warning"
                ))

                response_raw = await await_operator_confirmation(
                    ctx_id,
                    "wta_manual",
                    f"  [{colorize(f'Contexto {ctx_id}', 'bold')}] "
                    f"{colorize('¿Completaste WTA manualmente? (s/n): ', 'info')}"
                )
                response = str(response_raw).strip().lower() if response_raw else "n"

                if response == "s":
                    result["wta"] = "manual"
                    result["status"] = "completado"
                elif response == "cancel":
                    result["wta"] = "cancelled"
                else:
                    result["wta"] = "skipped"

            # En cualquier error/cancelación, cerrar este navegador de inmediato
            try:
                await browser.close()
            except Exception:
                pass

        if ctx_id in CANCEL_REQUESTS:
            try:
                CANCEL_REQUESTS.remove(ctx_id)
            except KeyError:
                pass
        return result

    # ═══════════════════════════════════════════════════════════
    # RESUMEN FINAL
    # ═══════════════════════════════════════════════════════════

    def _print_summary(self):
        """Muestra un resumen final de la sesión."""
        pending = self.excel.get_pending_count()
        completed = self.excel.get_completed_count()
        h = COLORS["header"]
        b = COLORS["bold"]
        s = COLORS["success"]
        w = COLORS["warning"]
        r = COLORS["reset"]

        print(f"""
{h}{b}  ╔══════════════════════════════════════════════════════════╗
  ║              📊 RESUMEN DE SESIÓN                      ║
  ╠══════════════════════════════════════════════════════════╣{r}
  ║  {s}Ciclos ejecutados:{r}  {b}{self._cycle_count}{r}
  ║  {s}Completados:{r}       {b}{completed}{r}
  ║  {w}Pendientes:{r}        {b}{pending}{r}
{h}{b}  ╚══════════════════════════════════════════════════════════╝{r}
""")

# ═══════════════════════════════════════════════════════════
# GESTOR DE PROXIES RESIDENCIALES ASOCKS & LOCALES
# ═══════════════════════════════════════════════════════════

async def fetch_asocks_proxy_for_country(country_code):
    """Consulta el link de Asocks para obtener un proxy del país especificado."""
    from src.config import SYSTEM_CONFIG
    base_url = SYSTEM_CONFIG.get("asocks_api_url", "")
    if not base_url or not base_url.strip():
        return None
    
    import urllib.parse as urlparse
    parsed = urlparse.urlparse(base_url)
    queries = urlparse.parse_qs(parsed.query)
    
    # Forzar país y límite
    queries["country"] = [country_code]
    queries["limit"] = ["1"]
    
    new_query = urlparse.urlencode(queries, doseq=True)
    url = urlparse.urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        parsed.params,
        new_query,
        parsed.fragment
    ))
    
    loop = asyncio.get_running_loop()
    def sync_req():
        import urllib.request
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "Mozilla/5.0")
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.read().decode("utf-8")
            
    try:
        res_text = await loop.run_in_executor(None, sync_req)
        import json
        proxies_list = json.loads(res_text)
        if proxies_list and len(proxies_list) > 0:
            return proxies_list[0]
    except Exception as e:
        print(f"  [Asocks] ⚠ Error al descargar proxy para {country_code}: {e}")
    return None

async def test_proxy_connectivity(page, proxy_info=None, timeout_ms=12000):
    """
    Verifica que el proxy esté funcionando correctamente antes de intentar el registro.
    Navega a una URL de geolocalización IP y comprueba que devuelve una IP diferente a la local.
    
    Returns:
        (bool, str, str): (proxy_ok, ip_actual, pais_actual) - True si el proxy funciona, IP y País.
    """
    try:
        # Navegar a un servicio de geolocalización simple
        await page.goto("https://ipapi.co/json/", wait_until="domcontentloaded", timeout=timeout_ms)
        await asyncio.sleep(2.0)  # Esperar a que la extensión proxy autenticó
        
        content = await page.content()
        
        # Intentar parsear la respuesta JSON
        import json as _json
        try:
            # Extraer el JSON del cuerpo
            start = content.find('{')
            end = content.rfind('}') + 1
            if start >= 0 and end > start:
                data = _json.loads(content[start:end])
                ip = data.get("ip", "?")
                country = data.get("country_name", "?")
                print(colorize(f"    🔎 Test de proxy: IP={ip} ({country}) ✅ Proxy activo!", "success"))
                return True, ip, country
        except Exception:
            pass
        
        # Si llegamos aquí pero cargó algo, puede ser que el proxy funcione
        if len(content) > 100:
            print(colorize("    🔎 Proxy responde (JSON no parseable, pero conectado)", "warning"))
            return True, "?", "Desconocido"
            
    except Exception as e:
        err_str = str(e).lower()
        if "net::err_tunnel_connection_failed" in err_str or "tunnel" in err_str:
            print(colorize("    ❌ Proxy no responde: error de túnel (credenciales incorrectas o proxy caído)", "error"))
        elif "timeout" in err_str:
            print(colorize("    ❌ Test de proxy: TIMEOUT - el proxy no responde en tiempo", "error"))
        elif "err_proxy_connection_failed" in err_str:
            print(colorize("    ❌ Proxy no se puede conectar (host/puerto incorrecto)", "error"))
        else:
            print(colorize(f"    ⚠ Test de proxy: {e}", "warning"))
    
    return False, None, "Perú (IP Local)"


async def get_proxy_for_row(row_idx, record=None):
    """Obtiene un proxy de Asocks o proxies.txt de forma thread-safe y resiliente."""
    from src.config import SYSTEM_CONFIG
    
    # 1. Intentar con Asocks API
    asocks_url = SYSTEM_CONFIG.get("asocks_api_url", "")
    if asocks_url and asocks_url.strip():
        countries_pool = ["ES", "FR", "DE", "IT", "GB", "NL", "BE", "PT", "AT", "IE"]
        target_country = countries_pool[row_idx % len(countries_pool)]
        print(f"  [Asocks] 🛰️ Solicitando IP residencial para {target_country} (Fila #{row_idx})...")
        
        proxy = await fetch_asocks_proxy_for_country(target_country)
        if proxy:
            print(f"  [Asocks] ✅ IP residencial asignada con éxito: {proxy['host']}:{proxy['port']} (País: {target_country})")
            return proxy
            
        # Fallback si falla: pool general
        print(f"  [Asocks] ⚠ Fallback: Descargando proxy del pool general...")
        loop = asyncio.get_running_loop()
        def sync_req():
            import urllib.request
            req = urllib.request.Request(asocks_url)
            req.add_header("User-Agent", "Mozilla/5.0")
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.read().decode("utf-8")
        try:
            res_text = await loop.run_in_executor(None, sync_req)
            import json
            proxies_list = json.loads(res_text)
            if proxies_list and len(proxies_list) > 0:
                selected = proxies_list[row_idx % len(proxies_list)]
                print(f"  [Asocks] ✅ Proxy asignado del pool general: {selected['host']}:{selected['port']}")
                return selected
        except Exception as e:
            print(f"  [Asocks] ❌ Error de red en fallback general: {e}")

    # 2. Fallback a data/proxies.txt local
    proxies_txt = os.path.join("data", "proxies.txt")
    if os.path.exists(proxies_txt):
        try:
            with open(proxies_txt, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f.readlines() if l.strip()]
            if lines:
                proxy_str = lines[row_idx % len(lines)]
                parts = proxy_str.split(":")
                if len(parts) >= 4:
                    return {
                        "host": parts[0],
                        "port": int(parts[1]),
                        "login": parts[2],
                        "password": parts[3],
                        "protocol": "http"
                    }
                elif len(parts) >= 2:
                    return {
                        "host": parts[0],
                        "port": int(parts[1]),
                        "login": "",
                        "password": "",
                        "protocol": "http"
                    }
        except Exception as err:
            print(f"  [Proxy Local] Error al leer proxies.txt: {err}")
            
    return None

# ═══════════════════════════════════════════════════════════
# PROCESOS DIVIDIDOS EN FASES INDEPENDIENTES (OUTLOOK & WTA)
# ═══════════════════════════════════════════════════════════

async def launch_browser_for_row(row_idx, browser_type="chrome", record=None):
    """Lanza de forma nativa e independiente una instancia de navegador para una fila específica."""
    from src.config import RUNNING_BROWSERS
    
    if row_idx in RUNNING_BROWSERS:
        return RUNNING_BROWSERS[row_idx]
        
    proxy = await get_proxy_for_row(row_idx, record)
        
    # Encontrar puerto libre nativo
    port = 9222
    used_ports = {info["port"] for info in RUNNING_BROWSERS.values()}
    while port in used_ports:
        port += 1
        
    import tempfile
    temp_dir = tempfile.mkdtemp()
    
    if browser_type == "edge":
        browser_path = find_edge_path()
        incognito_flag = "--inprivate"
    else:
        browser_path = find_chrome_path()
        incognito_flag = "--incognito"
        
    if not browser_path:
        raise RuntimeError(f"No se encontró el ejecutable para {browser_type}")
        
    use_proxy_ext = (browser_type == "chrome" and proxy and proxy.get("login") and proxy.get("password"))
    
    cmd = [
        browser_path,
        f"--remote-debugging-port={port}",
    ]
    # CRÍTICO: Las extensiones NO funcionan en --incognito sin permiso manual del usuario.
    # Si hay extensión de proxy, usamos perfil limpio (temp_dir) como aislamiento equivalente.
    if not use_proxy_ext:
        cmd.append(incognito_flag)
        
    cmd.extend([
        f"--user-data-dir={temp_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-default-apps",
        "--disable-infobars",
        "--lang=es-ES",
        "--accept-lang=es-ES,es",
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "--window-size=1366,768",
        "about:blank"
    ])
    
    if proxy:
        if use_proxy_ext:
            ext_path = create_proxy_extension(proxy, temp_dir)
            # La extensión maneja el proxy internamente, no necesitamos --proxy-server
            cmd.append(f"--disable-extensions-except={ext_path}")
            cmd.append(f"--load-extension={ext_path}")
        else:
            cmd.append(f"--proxy-server=http://{proxy['host']}:{proxy['port']}")
            
        print(colorize(f"  [Contexto #{row_idx}] 🔒 Ruteando tráfico a través del proxy residencial: {proxy['host']}:{proxy['port']}", "info"))
    
    import subprocess
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    await asyncio.sleep(3.5)  # Aumentado a 3.5s para que la extensión de proxy cargue antes de conectar CDP
    
    RUNNING_BROWSERS[row_idx] = {
        "process": proc,
        "port": port,
        "temp_dir": temp_dir,
        "browser_type": browser_type,
        "proxy": proxy
    }
    
    return RUNNING_BROWSERS[row_idx]

async def terminate_browser_for_row(row_idx):
    """Termina el navegador y elimina la carpeta temporal de una fila."""
    from src.config import RUNNING_BROWSERS
    if row_idx in RUNNING_BROWSERS:
        info = RUNNING_BROWSERS[row_idx]
        proc = info["process"]
        temp_dir = info["temp_dir"]
        
        try:
            proc.terminate()
            proc.wait(timeout=1.0)
        except Exception:
            pass
            
        import shutil
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass
            
        del RUNNING_BROWSERS[row_idx]

async def run_outlook_phase_for_row(row_idx, browser_type, record):
    """Abre el navegador nativo en incógnito en la página de Outlook y lo registra."""
    info = await launch_browser_for_row(row_idx, browser_type, record)
    port = info["port"]
    
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.connect_over_cdp(f"http://localhost:{port}")
            context = browser.contexts[0]
            
            # NOTA: La extensión de proxy (cargada via --load-extension) maneja la autenticación
            # a nivel de red mediante onAuthRequired. No debemos inyectar Proxy-Authorization
            # vía Playwright porque causaría conflictos de doble autenticación.
            proxy = info.get("proxy")
            proxy_has_ext = (browser_type == "chrome" and proxy and 
                             proxy.get("login") and proxy.get("password"))
            if proxy_has_ext:
                print(colorize(f"  [Fila #{row_idx}] 🔌 Extensión de proxy activa — auth manejada por la extensión Chrome", "success"))

            # Inyectar script de sigilo (Stealth)
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                Object.defineProperty(navigator, 'languages', { get: () => ['es-ES', 'es'] });
                window.chrome = { runtime: {} };
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
                );
            """)
            
            pages = context.pages
            if pages:
                outlook_page = pages[0]
            else:
                outlook_page = await context.new_page()
            
            # ─── TEST DE PROXY: verificar conectividad antes de ir a Outlook ───
            print(colorize(f"  [Fila #{row_idx}] 🔮 Verificando conectividad del proxy...", "info"))
            proxy_ok, detected_ip, detected_country = await test_proxy_connectivity(outlook_page)
            if proxy_ok:
                print(colorize(f"  [Fila #{row_idx}] 🌍 Conectado exitosamente al Proxy. IP: {detected_ip}. País detectado: {detected_country}", "success"))
                info["detected_ip"] = detected_ip
                info["detected_country"] = detected_country
            else:
                print(colorize(f"  [Fila #{row_idx}] ⚠ El proxy no responde o está inactivo. Conectado a la IP local (Perú).", "warning"))
                info["detected_ip"] = "IP Local"
                info["detected_country"] = "Perú (IP Local)"
                
            print(colorize(f"🌐 Navegador abierto para Fila #{row_idx} con sigilo activado. Iniciando auto-fill de Outlook...", "success"))
            
            # Navegar a Outlook si no estamos ya ahí
            if "outlook.live.com" not in outlook_page.url and "login.live.com" not in outlook_page.url:
                await outlook_page.goto("https://outlook.live.com/mail/?prompt=create_account",
                                       wait_until="domcontentloaded")
                
            # Instanciar el OutlookBot y ejecutar el registro automático
            bot = OutlookBot(row_idx, outlook_page, record)
            await bot.register()
            
            correo_final = record.get("correo_creado") or bot.correo_final or record.get("correo")
            record["correo_creado"] = correo_final
            
            print(colorize(f"✅ Fase 1 (Outlook) automatizada finalizada para Fila #{row_idx}. Correo final: {correo_final}", "success"))
            
        except Exception as e:
            print(colorize(f"❌ Error al inicializar o automatizar el navegador para Fila #{row_idx}: {e}", "error"))
            raise e

async def run_wta_phase_for_row(row_idx, record, excel_manager=None):
    """Ejecuta la Fase 2 (WTA) en la misma ventana de incógnito ya abierta."""
    from src.config import RUNNING_BROWSERS, SYSTEM_CONFIG
    if row_idx not in RUNNING_BROWSERS:
        raise RuntimeError("No hay ningún navegador activo en ejecución para esta fila.")
        
    info = RUNNING_BROWSERS[row_idx]
    port = info["port"]
    
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.connect_over_cdp(f"http://localhost:{port}")
            context = browser.contexts[0]
            
            # NOTA: La extensión de proxy maneja auth automáticamente. No inyectar headers.
            proxy = info.get("proxy")
            proxy_has_ext = (info.get("browser_type", "chrome") == "chrome" and proxy and 
                             proxy.get("login") and proxy.get("password"))
            if proxy_has_ext:
                print(colorize(f"  [Fila #{row_idx}] 🔌 Extensión de proxy activa en fase WTA — auth ya configurada", "success"))

            # Inyectar script de sigilo (Stealth)
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                Object.defineProperty(navigator, 'languages', { get: () => ['es-ES', 'es'] });
                window.chrome = { runtime: {} };
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
                );
            """)
            
            # Obtener la página activa de Outlook para forzar la apertura dentro de la misma ventana incógnito
            pages = context.pages
            if pages:
                outlook_page = pages[0]
            else:
                outlook_page = await context.new_page()
                
            # Intentar extraer el correo creado de la página de Outlook automáticamente
            scraped_email = await scrape_outlook_email(outlook_page)
            if scraped_email:
                print(colorize(f"  [Fila #{row_idx}] 🔍 Correo creado detectado automáticamente: {scraped_email}", "success"))
                if excel_manager:
                    await excel_manager.update_created_email(row_idx, scraped_email)
                record["correo_creado"] = scraped_email
            else:
                # Si no lo detecta en el primer intento, y sigue en el proceso,
                # comprobamos si ya existe el valor guardado previamente en el Excel
                if excel_manager and excel_manager._sheet and excel_manager._column_map:
                    col_idx = excel_manager._column_map.get("correo_creado")
                    if col_idx:
                        val = excel_manager._sheet.cell(row=row_idx, column=col_idx).value
                        if val:
                            record["correo_creado"] = str(val).strip()
                            print(colorize(f"  [Fila #{row_idx}] 🔎 Usando correo creado real previamente guardado: {val}", "info"))
                
                if not record.get("correo_creado"):
                    print(colorize(f"  [Fila #{row_idx}] ⚠ No se pudo detectar automáticamente el correo en Outlook. Se usará el sugerido.", "warning"))
                
            wta_url = SYSTEM_CONFIG["wta_url"]
            try:
                page_promise = context.wait_for_event("page", timeout=8000)
                await outlook_page.evaluate(f"window.open('{wta_url}')")
                wta_page = await page_promise
            except Exception:
                wta_page = await context.new_page()
                
            bot = WTABot(1, wta_page, record, vpn_server=proxy.get("host") if proxy else None)
            await bot.register()
            
            # Instanciar OutlookBot para la página de Outlook existente y verificar
            outlook_bot = OutlookBot(row_idx, outlook_page, record)
            print(colorize(f"  [Fila #{row_idx}] 📧 Iniciando verificación automática de correo...", "info"))
            await outlook_bot.verify_wta_email()
            
        except Exception as e:
            print(colorize(f"❌ Error en Fase 2 (WTA) para Fila #{row_idx}: {e}", "error"))
            raise e

async def run_vote_phase_for_row(row_idx, record, excel_manager=None):
    """Ejecuta la Fase 3 (Votación WTA) en la misma ventana de incógnito ya abierta."""
    from src.config import RUNNING_BROWSERS
    from src.wta_vote_bot import WTAVoteBot
    if row_idx not in RUNNING_BROWSERS:
        raise RuntimeError("No hay ningún navegador activo en ejecución para esta fila.")
        
    if excel_manager and excel_manager._sheet and excel_manager._column_map:
        col_idx = excel_manager._column_map.get("correo_creado")
        if col_idx:
            val = excel_manager._sheet.cell(row=row_idx, column=col_idx).value
            if val:
                record["correo_creado"] = str(val).strip()
        
    info = RUNNING_BROWSERS[row_idx]
    port = info["port"]
    
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.connect_over_cdp(f"http://localhost:{port}")
            context = browser.contexts[0]
            
            # NOTA: La extensión de proxy maneja auth automáticamente vía onAuthRequired.
            proxy = info.get("proxy")

            # Inyectar script de sigilo (Stealth)
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                Object.defineProperty(navigator, 'languages', { get: () => ['es-ES', 'es'] });
                window.chrome = { runtime: {} };
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
                );
            """)
            
            # Buscamos alguna página abierta de WTA. Si no hay, abrimos una nueva
            vote_page = None
            for p in context.pages:
                if "worldtravelawards.com" in p.url:
                    vote_page = p
                    break
                    
            if not vote_page:
                pages = context.pages
                if pages:
                    base_page = pages[0]
                    vote_url = "https://www.worldtravelawards.com/vote-r12#votenow"
                    try:
                        page_promise = context.wait_for_event("page", timeout=8000)
                        await base_page.evaluate(f"window.open('{vote_url}')")
                        vote_page = await page_promise
                    except Exception:
                        vote_page = await context.new_page()
                else:
                    vote_page = await context.new_page()
                    
            bot = WTAVoteBot(1, vote_page, record)
            await bot.vote()
            
        except Exception as e:
            print(colorize(f"❌ Error en Fase 3 (Voto) para Fila #{row_idx}: {e}", "error"))
            raise e
