"""
╔══════════════════════════════════════════════════════════════╗
║      🎯 ORCHESTRATOR — UC Chrome + Threading paralelo        ║
║      undetected-chromedriver · asyncio wrappers · GUI compat ║
╚══════════════════════════════════════════════════════════════╝
"""

import asyncio
import time
import shutil
import os

from src.config import (
    SYSTEM_CONFIG, colorize, COLORS,
    await_operator_confirmation, operator_confirmation_sync,
    RUNNING_BROWSERS
)
from src.excel_manager import ExcelManager
from src.vpn_manager import VPNManager
from src.browser_manager import create_uc_driver, test_proxy_connectivity_sync
from src.outlook_bot import OutlookBot
from src.wta_bot import WTABot


# ═══════════════════════════════════════════════════════════════
# GESTIÓN DE PROXIES
# ═══════════════════════════════════════════════════════════════

async def fetch_asocks_proxy_for_country(country_code):
    """Consulta la API de Asocks para obtener un proxy del país dado."""
    base_url = SYSTEM_CONFIG.get("asocks_api_url", "")
    if not base_url or not base_url.strip():
        return None

    import urllib.parse as urlparse
    parsed = urlparse.urlparse(base_url)
    queries = urlparse.parse_qs(parsed.query)
    queries["country"] = [country_code]
    queries["limit"] = ["1"]

    new_query = urlparse.urlencode(queries, doseq=True)
    url = urlparse.urlunparse((
        parsed.scheme, parsed.netloc, parsed.path,
        parsed.params, new_query, parsed.fragment
    ))

    loop = asyncio.get_running_loop()
    def sync_req():
        import urllib.request
        import json
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode())
            return data[0] if data else None
    try:
        return await loop.run_in_executor(None, sync_req)
    except Exception as e:
        print(f"  [Asocks] ⚠ Error para {country_code}: {e}")
    return None


async def get_proxy_for_row(row_idx, record=None):
    """Obtiene un proxy de Asocks o del fichero proxies.txt local."""
    asocks_url = SYSTEM_CONFIG.get("asocks_api_url", "")
    if asocks_url and asocks_url.strip():
        countries_pool = ["ES", "FR", "DE", "IT", "GB", "NL", "BE", "PT", "AT", "IE"]
        target_country = countries_pool[row_idx % len(countries_pool)]
        print(f"  [Asocks] 🛰️ Solicitando IP para {target_country} (Fila #{row_idx})...")
        proxy = await fetch_asocks_proxy_for_country(target_country)
        if proxy:
            print(f"  [Asocks] ✅ {proxy['host']}:{proxy['port']} ({target_country})")
            return proxy

    proxies_txt = os.path.join("data", "proxies.txt")
    if os.path.exists(proxies_txt):
        try:
            with open(proxies_txt, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip()]
            if lines:
                parts = lines[row_idx % len(lines)].split(":")
                if len(parts) >= 4:
                    return {"host": parts[0], "port": int(parts[1]),
                            "login": parts[2], "password": parts[3]}
                elif len(parts) >= 2:
                    return {"host": parts[0], "port": int(parts[1]),
                            "login": "", "password": ""}
        except Exception as e:
            print(f"  [Proxy] Error al leer proxies.txt: {e}")

    return None


# ═══════════════════════════════════════════════════════════════
# ORQUESTADOR PRINCIPAL
# ═══════════════════════════════════════════════════════════════

class Orchestrator:
    """Orquesta la ejecución paralela de 3 contextos UC Chrome."""

    def __init__(self, excel_manager: ExcelManager, browser_type: str = "chrome",
                 parallel_contexts: int = 3):
        self.excel = excel_manager
        self.vpn = VPNManager()
        self.browser_type = browser_type.strip().lower()
        self.parallel_contexts = parallel_contexts
        self._cycle_count = 0

    async def run(self):
        """Loop principal: procesa ciclos de 3 registros hasta agotar el Excel."""
        print(f"\n{colorize('  ═══ INICIANDO AUTOMATIZACIÓN UC ═══', 'header')}\n")

        while True:
            batch = self.excel.get_next_batch(self.parallel_contexts)
            if not batch:
                print(colorize("\n  ✅ No hay más registros pendientes. ¡Completado!", "success"))
                break

            self._cycle_count += 1
            print(f"\n{colorize(f'  ═══ CICLO {self._cycle_count} — {len(batch)} registros ═══', 'header')}")
            for i, r in enumerate(batch, 1):
                print(f"    {colorize(f'[{i}]', 'bold')} {r.get('nombre','')} {r.get('apellidos','')} → {r.get('correo','')}")

            self.vpn.rotate()
            await self._run_cycle(batch)

            pending = self.excel.get_pending_count()
            if pending > 0:
                print(f"\n  {colorize(f'📊 Quedan {pending} registros pendientes.', 'info')}")
                resp = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: input(colorize("\n  ¿Continuar? (s/n): ", "info")).strip().lower()
                )
                if resp != "s":
                    print(colorize("\n  ⏹ Automatización detenida.", "warning"))
                    break

        self._print_summary()

    async def _run_cycle(self, batch):
        """Ejecuta N contextos UC en paralelo dentro de un ciclo."""
        # Obtener proxies antes de lanzar los hilos
        proxies = []
        for record in batch:
            proxy = await get_proxy_for_row(record["row_idx"], record)
            proxies.append(proxy)

        loop = asyncio.get_running_loop()

        # Escalonar el inicio para evitar race conditions en creación de drivers
        tasks = []
        for idx, (record, proxy) in enumerate(zip(batch, proxies)):
            ctx_id = idx + 1
            country = self.vpn.current_server
            task = loop.run_in_executor(
                None,
                self._run_single_context_sync,
                ctx_id, record, proxy, country
            )
            tasks.append(task)
            await asyncio.sleep(2.5)  # Escalonar inicio para UC

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Procesar resultados
        for ctx_id, result in enumerate(results, 1):
            if isinstance(result, Exception):
                print(colorize(f"  [Contexto {ctx_id}] ❌ Error: {result}", "error"))
                continue
            if isinstance(result, dict):
                if result.get("status") == "completado":
                    row_idx = batch[ctx_id - 1]["row_idx"]
                    correo_final = result.get("correo_final")
                    correo_original = batch[ctx_id - 1].get("correo", "")
                    if correo_final and correo_final != correo_original:
                        await self.excel.update_email(row_idx, correo_final)
                        print(colorize(
                            f"  [Contexto {ctx_id}] 📝 Correo actualizado: {correo_original} → {correo_final}",
                            "info"
                        ))
                    await self.excel.mark_completed(row_idx)
                    print(colorize(
                        f"  [Contexto {ctx_id}] ✅ Completado "
                        f"(Outlook: {result.get('outlook','?')} | WTA: {result.get('wta','?')})",
                        "success"
                    ))
                else:
                    print(colorize(
                        f"  [Contexto {ctx_id}] ⏭ No completado "
                        f"(Outlook: {result.get('outlook','?')} | WTA: {result.get('wta','?')})",
                        "warning"
                    ))

        # Mantener navegadores abiertos para revisión manual
        h, b, s, i, r = (COLORS[k] for k in ("header", "bold", "success", "info", "reset"))
        print(f"""
{h}{b}  ╔══════════════════════════════════════════════════════════╗
  ║      ✅ AUTO-FILL COMPLETADO EN TODOS LOS CONTEXTOS    ║
  ╚══════════════════════════════════════════════════════════╝{r}
  {s}Todas las pestañas permanecen abiertas para revisión.{r}
""")

        await await_operator_confirmation(
            0, "cycle_complete",
            colorize("  ⏎ Presiona ENTER cuando hayas terminado con TODAS las pestañas... ", "info")
        )

        # Cerrar todos los drivers del ciclo
        for record in batch:
            row_idx = record["row_idx"]
            if row_idx in RUNNING_BROWSERS:
                try:
                    driver = RUNNING_BROWSERS[row_idx].get("driver")
                    if driver:
                        driver.quit()
                        temp_dir = getattr(driver, "_temp_dir", None)
                        if temp_dir:
                            shutil.rmtree(temp_dir, ignore_errors=True)
                except Exception:
                    pass
                finally:
                    del RUNNING_BROWSERS[row_idx]

        print(colorize("  🔒 Navegadores cerrados.", "dim"))
        self.excel.export_results()

    def _run_single_context_sync(self, ctx_id, record, proxy=None, country=None):
        """
        Ejecuta el flujo completo (Outlook + WTA) para UN contexto.
        Corre en un hilo OS separado. Retorna dict con resultado.
        """
        from src.config import CANCEL_REQUESTS
        result = {"ctx_id": ctx_id, "status": "error"}
        driver = None
        row_idx = record["row_idx"]

        try:
            if ctx_id in CANCEL_REQUESTS:
                result["status"] = "cancelled"
                return result

            # Crear driver UC con stealth
            print(colorize(f"  [Contexto {ctx_id}] 🚀 Creando Chrome UC...", "info"))
            driver = create_uc_driver(proxy=proxy, headless=False, country=country)

            RUNNING_BROWSERS[row_idx] = {
                "driver": driver,
                "proxy": proxy,
                "detected_ip": "Verificando...",
                "detected_country": "Verificando...",
            }

            # Test de proxy
            print(colorize(f"  [Contexto {ctx_id}] 🔮 Verificando conectividad...", "info"))
            proxy_ok, ip, detected_country = test_proxy_connectivity_sync(driver)
            RUNNING_BROWSERS[row_idx]["detected_ip"] = ip
            RUNNING_BROWSERS[row_idx]["detected_country"] = detected_country

            if proxy_ok:
                print(colorize(f"  [Contexto {ctx_id}] 🌍 IP: {ip} ({detected_country})", "success"))
            else:
                print(colorize(f"  [Contexto {ctx_id}] ⚠ Proxy inactivo. Usando IP local.", "warning"))

            # ─── Fase 1: Outlook ─────────────────────────
            if ctx_id in CANCEL_REQUESTS:
                result["status"] = "cancelled"
                return result

            driver.get("https://outlook.live.com/mail/?prompt=create_account")
            outlook_bot = OutlookBot(ctx_id, driver, record)
            outlook_bot.register()

            correo_final = record.get("correo_creado") or outlook_bot.correo_final or record.get("correo")
            record["correo_creado"] = correo_final
            result["outlook"] = "ok"
            result["correo_final"] = correo_final
            print(colorize(f"  [Contexto {ctx_id}] ✅ Outlook completado. Correo: {correo_final}", "success"))

        except ValueError as e:
            if str(e) == "CANCELLED" or ctx_id in CANCEL_REQUESTS:
                print(colorize(f"  [Contexto {ctx_id}] 🛑 CANCELADO por operador", "warning"))
                result["outlook"] = "cancelled"
                result["status"] = "cancelled"
            else:
                print(colorize(f"  [Contexto {ctx_id}] ⚠ Outlook falló: {e}", "warning"))
                result["outlook"] = "error"
            return result

        except Exception as e:
            print(colorize(f"  [Contexto {ctx_id}] ⚠ Error en Outlook: {e}", "warning"))
            result["outlook"] = "error"
            return result

        # ─── Fase 2: WTA (nueva pestaña del mismo driver) ────────
        try:
            if ctx_id in CANCEL_REQUESTS:
                result["status"] = "cancelled"
                result["wta"] = "cancelled"
                return result

            wta_url = SYSTEM_CONFIG["wta_url"]
            # Abrir WTA en pestaña nueva para no perder la sesión de Outlook
            driver.execute_script(f"window.open('{wta_url}');")
            time.sleep(1.5)
            driver.switch_to.window(driver.window_handles[-1])

            vpn_host = proxy.get("host") if proxy else self.vpn.current_server
            wta_bot = WTABot(ctx_id, driver, record, vpn_server=vpn_host)
            wta_bot.register()
            result["wta"] = "ok"

            # ─── Fase de Verificación de Correo ──────────────
            # Volver a la pestaña de Outlook
            driver.switch_to.window(driver.window_handles[0])
            print(colorize(f"  [Contexto {ctx_id}] 📧 Verificando correo WTA...", "info"))
            verified = outlook_bot.verify_wta_email()
            result["verification"] = "ok" if verified else "failed"

            result["status"] = "completado"

        except ValueError as e:
            if str(e) == "CANCELLED":
                print(colorize(f"  [Contexto {ctx_id}] 🛑 WTA CANCELADO", "warning"))
                result["wta"] = "cancelled"
            else:
                result["wta"] = "error"
                print(colorize(f"  [Contexto {ctx_id}] ⚠ WTA falló: {e}", "warning"))
        except Exception as e:
            print(colorize(f"  [Contexto {ctx_id}] ⚠ Error en WTA: {e}", "warning"))
            resp = operator_confirmation_sync(
                ctx_id, "wta_manual",
                f"  [Contexto {ctx_id}] ¿Completaste WTA manualmente? (s/n): "
            )
            if str(resp).strip().lower() == "s":
                result["wta"] = "manual"
                result["status"] = "completado"
            else:
                result["wta"] = "skipped"

        if ctx_id in CANCEL_REQUESTS:
            try:
                from src.config import CANCEL_REQUESTS as CR
                CR.discard(ctx_id)
            except Exception:
                pass

        return result

    def _print_summary(self):
        pending = self.excel.get_pending_count()
        completed = self.excel.get_completed_count()
        h, b, s, w, r = (COLORS[k] for k in ("header", "bold", "success", "warning", "reset"))
        print(f"""
{h}{b}  ╔══════════════════════════════════════════════════════════╗
  ║              📊 RESUMEN DE SESIÓN                      ║
  ╠══════════════════════════════════════════════════════════╣{r}
  ║  {s}Ciclos:{r}       {b}{self._cycle_count}{r}
  ║  {s}Completados:{r}  {b}{completed}{r}
  ║  {w}Pendientes:{r}   {b}{pending}{r}
{h}{b}  ╚══════════════════════════════════════════════════════════╝{r}
""")


# ═══════════════════════════════════════════════════════════════
# FUNCIONES STANDALONE PARA LA GUI (wrappers async)
# La GUI llama a estas funciones desde hilos con asyncio.new_event_loop()
# ═══════════════════════════════════════════════════════════════

async def run_outlook_phase_for_row(row_idx, browser_type, record):
    """
    Inicia Chrome UC para una fila, ejecuta el OutlookBot y guarda el driver.
    El driver queda vivo en RUNNING_BROWSERS para las fases siguientes.
    """
    proxy = await get_proxy_for_row(row_idx, record)
    loop = asyncio.get_running_loop()

    def sync_work():
        driver = create_uc_driver(proxy=proxy, headless=False)
        RUNNING_BROWSERS[row_idx] = {
            "driver": driver,
            "proxy": proxy,
            "detected_ip": "Verificando...",
            "detected_country": "Verificando...",
        }

        proxy_ok, ip, country = test_proxy_connectivity_sync(driver)
        RUNNING_BROWSERS[row_idx]["detected_ip"] = ip
        RUNNING_BROWSERS[row_idx]["detected_country"] = country

        if proxy_ok:
            print(colorize(f"  [Fila #{row_idx}] 🌍 IP: {ip} ({country})", "success"))
        else:
            print(colorize(f"  [Fila #{row_idx}] ⚠ Proxy inactivo.", "warning"))

        driver.get("https://outlook.live.com/mail/?prompt=create_account")
        bot = OutlookBot(row_idx, driver, record)
        bot.register()

        correo_final = record.get("correo_creado") or bot.correo_final or record.get("correo")
        record["correo_creado"] = correo_final
        print(colorize(f"✅ Fase 1 (Outlook) completada — Fila #{row_idx}. Correo: {correo_final}", "success"))

    await loop.run_in_executor(None, sync_work)


async def run_wta_phase_for_row(row_idx, record, excel_manager=None):
    """
    Ejecuta WTA en el driver ya activo de la fila.
    Abre una nueva pestaña en el mismo Chrome para WTA.
    """
    if row_idx not in RUNNING_BROWSERS:
        raise RuntimeError(f"No hay navegador activo para Fila #{row_idx}")

    info = RUNNING_BROWSERS[row_idx]
    loop = asyncio.get_running_loop()

    def sync_work():
        driver = info["driver"]
        proxy = info.get("proxy")

        # Leer correo_creado real del Excel si no lo tenemos
        if excel_manager and excel_manager._sheet and excel_manager._column_map:
            col_idx = excel_manager._column_map.get("correo_creado")
            if col_idx:
                val = excel_manager._sheet.cell(row=row_idx, column=col_idx).value
                if val:
                    record["correo_creado"] = str(val).strip()

        wta_url = SYSTEM_CONFIG["wta_url"]

        # Intentar abrir en nueva pestaña
        try:
            driver.execute_script(f"window.open('{wta_url}');")
            time.sleep(1.5)
            driver.switch_to.window(driver.window_handles[-1])
        except Exception:
            driver.get(wta_url)

        vpn_host = proxy.get("host") if proxy else None
        wta_bot = WTABot(row_idx, driver, record, vpn_server=vpn_host)
        wta_bot.register()

        # Verificar correo en la pestaña de Outlook
        if len(driver.window_handles) > 1:
            driver.switch_to.window(driver.window_handles[0])
        outlook_bot = OutlookBot(row_idx, driver, record)
        outlook_bot.verify_wta_email()

        if excel_manager:
            import asyncio as _asyncio
            try:
                loop2 = _asyncio.new_event_loop()
                loop2.run_until_complete(
                    excel_manager.update_created_email(
                        row_idx, record.get("correo_creado", "")
                    )
                )
                loop2.close()
            except Exception:
                pass

        print(colorize(f"✅ Fase WTA completada para Fila #{row_idx}.", "success"))

    await loop.run_in_executor(None, sync_work)


async def run_vote_phase_for_row(row_idx, record, excel_manager=None):
    """Ejecuta la votación WTA en el driver activo de la fila."""
    from src.wta_vote_bot import WTAVoteBot

    if row_idx not in RUNNING_BROWSERS:
        raise RuntimeError(f"No hay navegador activo para Fila #{row_idx}")

    info = RUNNING_BROWSERS[row_idx]
    loop = asyncio.get_running_loop()

    if excel_manager and excel_manager._sheet and excel_manager._column_map:
        col_idx = excel_manager._column_map.get("correo_creado")
        if col_idx:
            val = excel_manager._sheet.cell(row=row_idx, column=col_idx).value
            if val:
                record["correo_creado"] = str(val).strip()

    def sync_work():
        driver = info["driver"]
        vote_url = "https://www.worldtravelawards.com/vote-r12#votenow"

        # Buscar pestaña de WTA si ya está abierta
        for handle in driver.window_handles:
            try:
                driver.switch_to.window(handle)
                if "worldtravelawards.com" in driver.current_url:
                    break
            except Exception:
                pass
        else:
            driver.execute_script(f"window.open('{vote_url}');")
            time.sleep(1.5)
            driver.switch_to.window(driver.window_handles[-1])

        bot = WTAVoteBot(row_idx, driver, record)
        bot.vote()
        print(colorize(f"✅ Votación WTA completada para Fila #{row_idx}.", "success"))

    await loop.run_in_executor(None, sync_work)


async def terminate_browser_for_row(row_idx):
    """Cierra el driver UC y limpia el directorio temporal de la fila."""
    if row_idx not in RUNNING_BROWSERS:
        return

    info = RUNNING_BROWSERS[row_idx]
    driver = info.get("driver")

    def sync_quit():
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
            temp_dir = getattr(driver, "_temp_dir", None)
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)

    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, sync_quit)

    try:
        del RUNNING_BROWSERS[row_idx]
    except KeyError:
        pass
