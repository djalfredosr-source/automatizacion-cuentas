"""
╔══════════════════════════════════════════════════════════════╗
║           🏆 WTA BOT — Registro en World Travel Awards      ║
║        Selectores reales · País VPN · reCAPTCHA manual       ║
║        Reutiliza contexto/página de Outlook                  ║
╚══════════════════════════════════════════════════════════════╝
"""

import random
import asyncio
from src.config import SYSTEM_CONFIG, VPN_TO_COUNTRY, colorize, await_operator_confirmation, CANCEL_REQUESTS
from src.captcha_solver import CaptchaSolver


# ═══════════════════════════════════════════════════════════════
# SELECTORES REALES DEL FORMULARIO WTA — Fácil mantenimiento
# ═══════════════════════════════════════════════════════════════

WTA_SELECTORS = {
    # ─── Your Details ──────────────────────────────────────────
    "first_name": 'input[name="firstname"], input[name="first_name"], '
                  'input[id*="first"], input[placeholder*="First"]',           # SELECTOR: wta_first_name

    "last_name":  'input[name="lastname"], input[name="last_name"], '
                  'input[id*="last"], input[placeholder*="Last"]',             # SELECTOR: wta_last_name

    "country":    'select[name="country"], select[name="country_id"], '
                  'select[id*="country"]',                                      # SELECTOR: wta_country

    # ─── Login Details ─────────────────────────────────────────
    "email":      'input[name="email"], input[type="email"]',                  # SELECTOR: wta_email

    "password":   'input[name="password"], input[type="password"]',            # SELECTOR: wta_password

    # ─── reCAPTCHA ─────────────────────────────────────────────
    "recaptcha_iframe": 'iframe[src*="recaptcha"], iframe[title*="reCAPTCHA"]',  # SELECTOR: wta_recaptcha

    # ─── Submit ────────────────────────────────────────────────
    "submit":     'button[type="submit"], input[type="submit"], '
                  'button:has-text("SUBMIT"), button:has-text("Submit")',       # SELECTOR: wta_submit

    # ─── Cloudflare ────────────────────────────────────────────
    "cloudflare_indicators": [
        'iframe[src*="challenges.cloudflare"]',                                # SELECTOR: cloudflare_iframe
        '#cf-challenge-running',                                               # SELECTOR: cloudflare_challenge
        'div[class*="cf-turnstile"]',                                          # SELECTOR: cloudflare_turnstile
        '#challenge-form',                                                     # SELECTOR: cloudflare_form
    ],
}


class WTABot:
    """Bot async para registro en World Travel Awards con selectores reales."""

    def __init__(self, ctx_id, page, record, vpn_server=None):
        self.ctx_id = ctx_id              # Identificador 1/2/3
        self.page = page                  # Página ya abierta (del OutlookBot)
        self.record = record              # Dict con datos del Excel
        self.vpn_server = vpn_server      # Servidor VPN activo (para seleccionar país)

    # ═══════════════════════════════════════════════════════════
    # FLUJO PRINCIPAL
    # ═══════════════════════════════════════════════════════════

    async def register(self):
        """
        Flujo de registro en World Travel Awards:
        1. Navegar → 2. Cloudflare? → 3. Your Details (nombre, apellido, país)
        → 4. Login Details (email, password) → 5. IGNORAR checkboxes
        → 6. Pausa reCAPTCHA → 7. Click SUBMIT → 8. Verificar
        """
        self._log("🚀 Iniciando registro en World Travel Awards (Modo Humanizado)...")

        try:
            # ─── Paso 1: Navegar a WTA Register ────────────────
            if SYSTEM_CONFIG["wta_url"] not in self.page.url:
                await self.page.goto(
                    SYSTEM_CONFIG["wta_url"],
                    wait_until="domcontentloaded"
                )
            else:
                try:
                    await self.page.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception:
                    pass
            self._log("📄 Página de registro WTA cargada")
            await self._random_delay(1.5, 3.0)  # Simular tiempo de lectura/carga inicial

            # ─── Paso 2: Detectar Cloudflare ───────────────────
            await self._handle_cloudflare()

            # ─── Paso 3: YOUR DETAILS — First Name ─────────────
            nombre = self.record.get("nombre", "")
            await self.page.wait_for_selector(
                WTA_SELECTORS["first_name"],
                state="visible",
                timeout=15000
            )
            await self._random_delay(1.0, 2.5)  # Simular pausa antes de empezar a escribir
            await self._human_type(WTA_SELECTORS["first_name"], nombre)
            self._log(f"👤 First Name: {nombre}")
            await self._random_delay(0.8, 1.8)  # Simular pausa entre campos

            # ─── Paso 4: YOUR DETAILS — Last Name ──────────────
            apellidos = self.record.get("apellidos", "")
            await self._human_type(WTA_SELECTORS["last_name"], apellidos)
            self._log(f"👤 Last Name: {apellidos}")
            await self._random_delay(1.2, 2.4)  # Simular pausa larga antes de cambiar de sección

            # ─── Paso 5: YOUR DETAILS — Country/Territory ──────
            await self._select_country()
            await self._random_delay(1.0, 2.2)

            # ─── Paso 6: LOGIN DETAILS — Email ─────────────────
            correo = self.record.get("correo_creado", "")
            if not correo or not correo.strip():
                correo = self.record.get("correo", "")
            await self._human_type(WTA_SELECTORS["email"], correo)
            self._log(f"📧 Email: {correo}")
            await self._random_delay(0.8, 1.8)

            # ─── Paso 7: LOGIN DETAILS — Password ──────────────
            contraseña = self.record.get("contraseña", "")
            await self._human_type(WTA_SELECTORS["password"], contraseña)
            self._log("🔒 Contraseña ingresada")
            await self._random_delay(1.5, 2.8)  # Simular revisión general del formulario
            
            self._log("✅ Auto-rellenado de datos en WTA completado con éxito", "success")
            
            # ─── Paso 8: RESOLUCIÓN DE RECAPTCHA (2CAPTCHA) o FALLBACK MANUAL ───
            two_captcha_key = SYSTEM_CONFIG.get("two_captcha_api_key", "")
            
            recaptcha_resolved = False
            if two_captcha_key and two_captcha_key.strip():
                try:
                    self._log("🧩 2Captcha API Key detectada. Iniciando bypass automático...")
                    
                    # 1. Extraer dinámicamente el sitekey
                    self._log("🔍 Buscando reCAPTCHA sitekey en la página...")
                    iframe_el = await self.page.wait_for_selector(WTA_SELECTORS["recaptcha_iframe"], timeout=10000)
                    iframe_src = await iframe_el.get_attribute("src")
                    
                    # Buscar el parámetro 'k' en la URL del iframe
                    import urllib.parse as urlparse
                    parsed_url = urlparse.urlparse(iframe_src)
                    queries = urlparse.parse_qs(parsed_url.query)
                    sitekey = queries.get("k", [None])[0]
                    
                    if not sitekey:
                        raise ValueError("No se pudo extraer el sitekey del iframe de Google.")
                        
                    self._log(f"🔑 Sitekey de reCAPTCHA detectado: {sitekey}")
                    
                    # 2. Inicializar Solver
                    solver = CaptchaSolver(api_key=two_captcha_key)
                    
                    # 3. Solicitar solución de Captcha
                    page_url = self.page.url
                    token = await solver.solve_recaptcha(sitekey, page_url)
                    
                    if token:
                        self._log("💉 Inyectando token en el DOM y disparando callbacks de reCAPTCHA...", "success")
                        
                        # Inyectar el token en el text-area oculto
                        await self.page.evaluate(f'document.getElementById("g-recaptcha-response").value = "{token}"')
                        
                        # Buscar y disparar los callbacks internos de Google
                        callback_script = """
                        (token) => {
                            if (typeof ___grecaptcha_cfg !== 'undefined') {
                                for (const client of Object.values(___grecaptcha_cfg.clients)) {
                                    for (const item of Object.values(client)) {
                                        if (item && typeof item.callback === 'function') {
                                            item.callback(token);
                                        }
                                    }
                                }
                            }
                        }
                        """
                        await self.page.evaluate(callback_script, token)
                        
                        recaptcha_resolved = True
                        self._log("✅ reCAPTCHA resuelto automáticamente con éxito.", "success")
                        await self._random_delay(1.0, 2.0)
                    else:
                        self._log("❌ Falló la resolución del captcha vía 2Captcha.", "error")
                except Exception as cap_err:
                    self._log(f"⚠ Excepción al procesar 2Captcha: {cap_err}", "warning")
                    
            if not recaptcha_resolved:
                # ─── FALLBACK MANUAL ──────────────────────────────
                self._log("🔧 Modo Manual: Por favor, marca las casillas, resuelve el reCAPTCHA físicamente en el navegador y haz clic en SUBMIT.", "warning")
                return True
                
            # ─── Paso 9: Clic en SUBMIT automáticamente si se resolvió ───
            self._log("🚀 Haciendo clic automático en SUBMIT para completar registro...")
            await self.page.click(WTA_SELECTORS["submit"])
            await self._random_delay(3.0, 5.0)
            
            # Verificar si caímos en la pantalla de Cloudflare Turnstile después de enviar el formulario
            await self._handle_turnstile_post_submit()

            # Verificar si se completó con éxito
            await self._verify_registration()
            return True

        except Exception as e:
            self._log(f"❌ Error en registro WTA: {e}", "error")
            raise

    # ═══════════════════════════════════════════════════════════
    # SELECCIÓN DE PAÍS SEGÚN VPN / GEOLOCALIZACIÓN IP RESIDENCIAL
    # ═══════════════════════════════════════════════════════════

    async def _select_country(self):
        """
        Detecta dinámicamente el país del proxy residencial mediante geolocalización IP
        y lo selecciona en el dropdown del formulario de registro de WTA.
        """
        self._log("🔍 Detectando país de la conexión vía IP Geolocation...")
        country = None
        try:
            # Consultar geolocalización a través de la propia página (usa el proxy de forma nativa)
            ip_data = await self.page.evaluate("""
                async () => {
                    try {
                        const res = await fetch('https://ipapi.co/json/');
                        return await res.json();
                    } catch(e) {
                        return null;
                    }
                }
            """)
            if ip_data and "country_name" in ip_data:
                country = ip_data["country_name"]
                self._log(f"🌍 País detectado por IP: {country}", "success")
        except Exception as e:
            self._log(f"⚠ Error al geolocalizar IP: {e}", "warning")

        # Fallback si falla la geolocalización: usar mapeo de VPN_TO_COUNTRY
        if not country and self.vpn_server:
            # Si vpn_server es un host IP (Asocks), omitimos el mapeo de nombres de VPN de ExpressVPN
            if not self.vpn_server.replace(".", "").isdigit():
                server_key = self.vpn_server.lower().strip()
                country = VPN_TO_COUNTRY.get(server_key)
                if not country:
                    for vpn_key, country_name in VPN_TO_COUNTRY.items():
                        if vpn_key in server_key or server_key in vpn_key:
                            country = country_name
                            break

        if not country:
            self._log("⚠ No se pudo determinar el país del proxy/VPN — dejando España por defecto o manual", "warning")
            country = "Spain"

        try:
            # Simular comportamiento humano: hacer click en el select para abrir el desplegable
            await self.page.click(WTA_SELECTORS["country"])
            await self._random_delay(0.5, 1.2)  # Esperar a que se despliegue
            
            await self.page.select_option(
                WTA_SELECTORS["country"],
                label=country
            )
            self._log(f"🌍 País seleccionado en WTA: {country}", "success")
        except Exception:
            try:
                await self.page.select_option(
                    WTA_SELECTORS["country"],
                    value=country
                )
                self._log(f"🌍 País seleccionado en WTA (por value): {country}", "success")
            except Exception:
                self._log(f"⚠ País '{country}' no encontrado en el select de WTA — déjalo manual", "warning")

    async def _handle_turnstile_post_submit(self):
        """
        Detecta de forma proactiva si tras el submit caímos en un bucle/desafío de Turnstile.
        Intenta resolverlo vía 2Captcha Turnstile Solver o alerta al operador en la GUI.
        """
        is_turnstile_visible = False
        for selector in WTA_SELECTORS["cloudflare_indicators"]:
            try:
                el = await self.page.wait_for_selector(selector, state="visible", timeout=3000)
                if el:
                    is_turnstile_visible = True
                    break
            except Exception:
                continue

        if not is_turnstile_visible:
            return False

        self._log("🛡️ [Cloudflare Turnstile] ¡Desafío de seguridad detectado post-submit!", "warning")
        
        # Intentar bypass automático vía 2Captcha
        two_captcha_key = SYSTEM_CONFIG.get("two_captcha_api_key", "")
        if two_captcha_key and two_captcha_key.strip():
            try:
                self._log("🧩 Iniciando bypass automático de Cloudflare Turnstile con 2Captcha...")
                sitekey = await self.page.evaluate("""
                    () => {
                        const el = document.querySelector('.cf-turnstile, [data-sitekey]');
                        if (el) return el.getAttribute('data-sitekey');
                        const iframes = Array.from(document.querySelectorAll('iframe[src*="challenges.cloudflare.com"]'));
                        for (const iframe of iframes) {
                            const src = iframe.getAttribute('src');
                            const match = src.match(/sitekey=([a-zA-Z0-9_-]+)/);
                            if (match) return match[1];
                        }
                        return null;
                    }
                """)
                
                if not sitekey:
                    sitekey = "0x4AAAAAAADnPIDROo2N_5nF"  # Fallback de sitekey general de WTA
                    self._log("🔍 No se extrajo sitekey dinámico, usando sitekey de respaldo...", "dim")

                self._log(f"🔑 Sitekey de Turnstile obtenido: {sitekey}")
                solver = CaptchaSolver(api_key=two_captcha_key)
                page_url = self.page.url
                
                token = await solver.solve_turnstile(sitekey, page_url)
                if token:
                    self._log("💉 Inyectando token de Turnstile en el DOM y enviando...", "success")
                    await self.page.evaluate(f"""
                        (token) => {{
                            const inputs = document.querySelectorAll('input[name="cf-turnstile-response"], [name="g-recaptcha-response"]');
                            inputs.forEach(i => i.value = token);
                            const form = document.querySelector('#challenge-form, form');
                            if (form) form.submit();
                        }}
                    """, token)
                    await self._random_delay(5.0, 8.0)
                    return True
                else:
                    self._log("❌ Falló la resolución de Turnstile vía 2Captcha.", "error")
            except Exception as e:
                self._log(f"⚠ Excepción en bypass de Turnstile: {e}", "warning")

        # Fallback manual interactivo en la GUI
        self._log("🔧 [Bucle de Turnstile] Por favor, resuelve la casilla 'Verifique que es un ser humano' manualmente en el navegador.", "warning")
        response = await await_operator_confirmation(
            self.ctx_id,
            "wta_manual",
            f"  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
            f"{colorize('🛡️ Cloudflare Turnstile activo — resuélvelo manualmente en la pestaña y confirma aquí.', 'warning')}\n"
        )
        if response == "cancel" or self.ctx_id in CANCEL_REQUESTS:
            raise ValueError("CANCELLED")
        
        return True

    # ═══════════════════════════════════════════════════════════
    # CLOUDFLARE HANDLER
    # ═══════════════════════════════════════════════════════════

    async def _handle_cloudflare(self):
        """Detecta Cloudflare y pausa para intervención manual."""
        for selector in WTA_SELECTORS["cloudflare_indicators"]:
            try:
                element = await self.page.wait_for_selector(
                    selector, state="visible", timeout=3000
                )
                if element:
                    self._log("🛡 Cloudflare detectado", "warning")

                    response = await await_operator_confirmation(
                        self.ctx_id,
                        "cloudflare",
                        f"\n  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
                        f"{colorize('🛡 Cloudflare — resuelve y confirma', 'warning')}\n"
                    )
                    if response == "cancel" or self.ctx_id in CANCEL_REQUESTS:
                        raise ValueError("CANCELLED")

                    self._log("✅ Cloudflare resuelto por operador", "success")
                    await self._random_delay(2, 3)
                    return
            except Exception as e:
                if str(e) == "CANCELLED":
                    raise
                continue

    # ═══════════════════════════════════════════════════════════
    # VERIFICACIÓN DE REGISTRO
    # ═══════════════════════════════════════════════════════════

    async def _verify_registration(self):
        """Verifica si el registro fue exitoso."""
        success_indicators = [
            'text="Thank you"',                                # SELECTOR: wta_success_1
            'text="successfully"',                             # SELECTOR: wta_success_2
            'text="Welcome"',                                  # SELECTOR: wta_success_3
            'text="verify"',                                   # SELECTOR: wta_success_4
            '.success, .alert-success',                        # SELECTOR: wta_success_class
        ]

        for selector in success_indicators:
            try:
                element = await self.page.wait_for_selector(
                    selector, state="visible", timeout=5000
                )
                if element:
                    self._log("✅ Registro verificado exitosamente", "success")
                    return True
            except Exception:
                continue

        self._log("⚠ No se pudo verificar automáticamente — revisar visualmente", "warning")
        return True

    # ═══════════════════════════════════════════════════════════
    # UTILIDADES
    # ═══════════════════════════════════════════════════════════

    async def _human_type(self, selector, text):
        """Escribe texto simulando pulsaciones de teclado humanas con pequeños retrasos aleatorios."""
        await self.page.wait_for_selector(selector, state="visible")
        # Simular clicks e interacciones reales de enfoque
        await self.page.click(selector)
        await self.page.focus(selector)
        
        # Limpiar el valor actual si existiese
        await self.page.fill(selector, "")
        await self._random_delay(0.2, 0.6)
        
        # Escribir carácter por carácter con delays aleatorios realistas
        for char in text:
            await self.page.type(selector, char)
            # Retraso realista entre pulsaciones (de 45ms a 160ms)
            await asyncio.sleep(random.uniform(0.045, 0.160))

    async def _random_delay(self, min_sec, max_sec):
        """Espera un tiempo aleatorio para simular comportamiento humano."""
        delay = random.uniform(min_sec, max_sec)
        await asyncio.sleep(delay)

    def _log(self, message, level="info"):
        """Imprime un mensaje con el identificador del contexto."""
        prefix = colorize(f"[Contexto {self.ctx_id}]", "bold")
        msg = colorize(message, level)
        print(f"  {prefix} {msg}")
