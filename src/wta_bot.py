"""
╔══════════════════════════════════════════════════════════════╗
║      🏆 WTA BOT — Registro en World Travel Awards (Sync)    ║
║      Selenium · Selectores reales · País por IP/VPN          ║
╚══════════════════════════════════════════════════════════════╝
"""

import time
import random

from selenium.webdriver.common.by import By

from src.config import SYSTEM_CONFIG, VPN_TO_COUNTRY, colorize, operator_confirmation_sync, CANCEL_REQUESTS
from src.browser_manager import (
    human_type, random_delay, wait_for_element,
    find_element_multi, click_element, select_option_by_label
)


WTA_SELECTORS = {
    "first_name": 'input[name="firstname"], input[name="first_name"], '
                  'input[id*="first"], input[placeholder*="First"]',
    "last_name":  'input[name="lastname"], input[name="last_name"], '
                  'input[id*="last"], input[placeholder*="Last"]',
    "country":    'select[name="country"], select[name="country_id"], select[id*="country"]',
    "email":      'input[name="email"], input[type="email"]',
    "password":   'input[name="password"], input[type="password"]',
    "recaptcha_iframe": 'iframe[src*="recaptcha"], iframe[title*="reCAPTCHA"]',
    "submit":     'button[type="submit"], input[type="submit"]',
    "cloudflare_indicators": [
        'iframe[src*="challenges.cloudflare"]',
        '#cf-challenge-running',
        'div[class*="cf-turnstile"]',
        '#challenge-form',
    ],
}


class WTABot:
    """Bot SINCRÓNICO para registro en World Travel Awards."""

    def __init__(self, ctx_id, driver, record, vpn_server=None):
        self.ctx_id = ctx_id
        self.driver = driver
        self.record = record
        self.vpn_server = vpn_server

    def register(self):
        """
        Flujo: navegar → Cloudflare? → nombre/apellido/país
        → email/contraseña → reCAPTCHA → SUBMIT → verificar
        """
        self._log("🚀 Iniciando registro en World Travel Awards...")

        try:
            # Paso 1: Navegar a WTA
            if SYSTEM_CONFIG["wta_url"] not in self.driver.current_url:
                self.driver.get(SYSTEM_CONFIG["wta_url"])
            self._log("📄 Página WTA cargada")
            random_delay(1.5, 3.0)

            # Paso 2: Detectar Cloudflare
            self._handle_cloudflare()

            # Paso 3: Nombre
            nombre = self.record.get("nombre", "")
            fn_el = wait_for_element(self.driver, WTA_SELECTORS["first_name"], timeout=15)
            random_delay(1.0, 2.5)
            human_type(self.driver, fn_el, nombre)
            self._log(f"👤 First Name: {nombre}")
            random_delay(0.8, 1.8)

            # Paso 4: Apellido
            apellidos = self.record.get("apellidos", "")
            ln_el = find_element_multi(self.driver, WTA_SELECTORS["last_name"])
            if ln_el:
                human_type(self.driver, ln_el, apellidos)
            self._log(f"👤 Last Name: {apellidos}")
            random_delay(1.2, 2.4)

            # Paso 5: País
            self._select_country()
            random_delay(1.0, 2.2)

            # Paso 6: Email
            correo = self.record.get("correo_creado", "") or self.record.get("correo", "")
            email_el = find_element_multi(self.driver, WTA_SELECTORS["email"])
            if email_el:
                human_type(self.driver, email_el, correo)
            self._log(f"📧 Email: {correo}")
            random_delay(0.8, 1.8)

            # Paso 7: Contraseña
            contraseña = self.record.get("contraseña", "")
            pw_el = find_element_multi(self.driver, WTA_SELECTORS["password"])
            if pw_el:
                human_type(self.driver, pw_el, contraseña)
            self._log("🔒 Contraseña ingresada")
            random_delay(1.5, 2.8)

            self._log("✅ Formulario WTA rellenado con éxito", "success")

            # Paso 8: reCAPTCHA — intentar con 2Captcha o dejar manual
            recaptcha_resolved = self._try_resolve_recaptcha()

            if not recaptcha_resolved:
                self._log("🔧 Modo Manual: resuelve el reCAPTCHA y haz clic en SUBMIT.", "warning")
                return True

            # Paso 9: SUBMIT automático
            self._log("🚀 Haciendo clic en SUBMIT...")
            submit_btn = find_element_multi(self.driver, WTA_SELECTORS["submit"])
            if submit_btn:
                click_element(self.driver, submit_btn)
            random_delay(3.0, 5.0)

            # Verificar Cloudflare Turnstile post-submit
            self._handle_turnstile_post_submit()

            # Verificar éxito
            self._verify_registration()
            return True

        except Exception as e:
            self._log(f"❌ Error en WTA: {e}", "error")
            raise

    # ═══════════════════════════════════════════════════════════
    # SELECCIÓN DE PAÍS
    # ═══════════════════════════════════════════════════════════

    def _select_country(self):
        """Detecta país por IP/VPN y lo selecciona en el dropdown."""
        self._log("🔍 Detectando país de la conexión...")
        country = None

        try:
            ip_data = self.driver.execute_script("""
                var xhr = new XMLHttpRequest();
                xhr.open('GET', 'https://ipapi.co/json/', false);
                xhr.send(null);
                if (xhr.status === 200) {
                    try { return JSON.parse(xhr.responseText); }
                    catch(e) { return null; }
                }
                return null;
            """)
            if ip_data and isinstance(ip_data, dict) and "country_name" in ip_data:
                country = ip_data["country_name"]
                self._log(f"🌍 País detectado por IP: {country}", "success")
        except Exception as e:
            self._log(f"⚠ Error al geolocalizar: {e}", "warning")

        if not country and self.vpn_server:
            if not str(self.vpn_server).replace(".", "").isdigit():
                server_key = str(self.vpn_server).lower().strip()
                country = VPN_TO_COUNTRY.get(server_key)
                if not country:
                    for k, v in VPN_TO_COUNTRY.items():
                        if k in server_key or server_key in k:
                            country = v
                            break

        if not country:
            self._log("⚠ País no determinado — usando España por defecto", "warning")
            country = "Spain"

        try:
            click_element(self.driver, WTA_SELECTORS["country"])
            random_delay(0.5, 1.2)
            if select_option_by_label(self.driver, WTA_SELECTORS["country"], country):
                self._log(f"🌍 País seleccionado: {country}", "success")
            else:
                self._log(f"⚠ País '{country}' no encontrado en el select", "warning")
        except Exception as e:
            self._log(f"⚠ Error al seleccionar país: {e}", "warning")

    # ═══════════════════════════════════════════════════════════
    # RECAPTCHA
    # ═══════════════════════════════════════════════════════════

    def _try_resolve_recaptcha(self):
        """Intenta resolver el reCAPTCHA con 2Captcha si hay API key."""
        api_key = SYSTEM_CONFIG.get("two_captcha_api_key", "").strip()
        if not api_key:
            return False

        try:
            self._log("🔍 Buscando reCAPTCHA sitekey...")
            iframe_el = find_element_multi(self.driver, WTA_SELECTORS["recaptcha_iframe"])
            if not iframe_el:
                return False

            iframe_src = iframe_el.get_attribute("src") or ""
            import urllib.parse as urlparse
            parsed = urlparse.urlparse(iframe_src)
            queries = urlparse.parse_qs(parsed.query)
            sitekey = queries.get("k", [None])[0]

            if not sitekey:
                raise ValueError("Sitekey no encontrado en el iframe de reCAPTCHA")

            self._log(f"🔑 Sitekey: {sitekey}")

            from src.captcha_solver import solve_recaptcha_sync
            page_url = self.driver.current_url
            token = solve_recaptcha_sync(api_key, sitekey, page_url)

            if token:
                self._log("💉 Inyectando token de reCAPTCHA...", "success")
                self.driver.execute_script(
                    'document.getElementById("g-recaptcha-response").value = arguments[0];',
                    token
                )
                # Disparar callbacks internos de Google
                self.driver.execute_script("""
                    var token = arguments[0];
                    if (typeof ___grecaptcha_cfg !== 'undefined') {
                        for (var k in ___grecaptcha_cfg.clients) {
                            var c = ___grecaptcha_cfg.clients[k];
                            for (var j in c) {
                                if (c[j] && typeof c[j].callback === 'function') {
                                    c[j].callback(token);
                                }
                            }
                        }
                    }
                """, token)
                self._log("✅ reCAPTCHA resuelto automáticamente.", "success")
                random_delay(1.0, 2.0)
                return True
            else:
                self._log("❌ 2Captcha no resolvió el reCAPTCHA.", "error")
        except Exception as e:
            self._log(f"⚠ Error con 2Captcha en WTA: {e}", "warning")

        return False

    # ═══════════════════════════════════════════════════════════
    # CLOUDFLARE
    # ═══════════════════════════════════════════════════════════

    def _handle_cloudflare(self):
        """Detecta Cloudflare y pausa para resolución manual."""
        for selector in WTA_SELECTORS["cloudflare_indicators"]:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, selector)
                if any(e.is_displayed() for e in els):
                    self._log("🛡 Cloudflare detectado", "warning")
                    resp = operator_confirmation_sync(
                        self.ctx_id, "cloudflare",
                        f"\n  [Contexto {self.ctx_id}] 🛡 Cloudflare — resuelve y confirma\n"
                    )
                    if resp == "cancel" or self.ctx_id in CANCEL_REQUESTS:
                        raise ValueError("CANCELLED")
                    self._log("✅ Cloudflare resuelto por operador", "success")
                    random_delay(2.0, 3.0)
                    return
            except ValueError:
                raise
            except Exception:
                pass

    def _handle_turnstile_post_submit(self):
        """Detecta Cloudflare Turnstile post-submit y lo maneja."""
        for selector in WTA_SELECTORS["cloudflare_indicators"]:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, selector)
                if any(e.is_displayed() for e in els):
                    self._log("🛡️ Cloudflare Turnstile post-submit detectado!", "warning")
                    api_key = SYSTEM_CONFIG.get("two_captcha_api_key", "").strip()
                    if api_key:
                        try:
                            sitekey = self.driver.execute_script("""
                                var el = document.querySelector('.cf-turnstile, [data-sitekey]');
                                if (el) return el.getAttribute('data-sitekey');
                                var iframes = document.querySelectorAll('iframe[src*="challenges.cloudflare.com"]');
                                for (var i=0;i<iframes.length;i++){
                                    var m = (iframes[i].getAttribute('src')||'').match(/sitekey=([a-zA-Z0-9_-]+)/);
                                    if(m) return m[1];
                                }
                                return null;
                            """)
                            if not sitekey:
                                sitekey = "0x4AAAAAAADnPIDROo2N_5nF"

                            from src.captcha_solver import solve_turnstile_sync
                            token = solve_turnstile_sync(api_key, sitekey, self.driver.current_url)
                            if token:
                                self.driver.execute_script("""
                                    var t=arguments[0];
                                    var inputs=document.querySelectorAll(
                                        'input[name="cf-turnstile-response"],[name="g-recaptcha-response"]');
                                    for(var i=0;i<inputs.length;i++) inputs[i].value=t;
                                    var form=document.querySelector('#challenge-form,form');
                                    if(form) form.submit();
                                """, token)
                                random_delay(5.0, 8.0)
                                return True
                        except Exception as e:
                            self._log(f"⚠ Error en bypass Turnstile: {e}", "warning")

                    resp = operator_confirmation_sync(
                        self.ctx_id, "wta_manual",
                        f"  [Contexto {self.ctx_id}] 🛡️ Turnstile activo — resuélvelo manualmente.\n"
                    )
                    if resp == "cancel" or self.ctx_id in CANCEL_REQUESTS:
                        raise ValueError("CANCELLED")
                    return True
            except ValueError:
                raise
            except Exception:
                pass
        return False

    # ═══════════════════════════════════════════════════════════
    # VERIFICACIÓN
    # ═══════════════════════════════════════════════════════════

    def _verify_registration(self):
        """Verifica si el registro en WTA fue exitoso."""
        success_selectors = ['.success', '.alert-success', '.thank-you']
        success_texts = ["thank you", "successfully", "welcome", "verify"]

        for sel in success_selectors:
            try:
                el = find_element_multi(self.driver, sel)
                if el:
                    self._log("✅ Registro WTA verificado.", "success")
                    return True
            except Exception:
                pass

        try:
            body = self.driver.page_source.lower()
            if any(t in body for t in success_texts):
                self._log("✅ Registro WTA verificado (texto en body).", "success")
                return True
        except Exception:
            pass

        self._log("⚠ No se pudo verificar automáticamente el registro WTA", "warning")
        return True

    # ═══════════════════════════════════════════════════════════
    # UTILIDADES
    # ═══════════════════════════════════════════════════════════

    def _log(self, message, level="info"):
        prefix = colorize(f"[Contexto {self.ctx_id}]", "bold")
        print(f"  {prefix} {colorize(message, level)}")
