"""
╔══════════════════════════════════════════════════════════════╗
║      📧 OUTLOOK BOT — Registro automático (Selenium Sync)   ║
║      undetected-chromedriver · Anti-Detección Total          ║
║      Flujo: email → pass → country+birthday → nombre → CAPTCHA ║
╚══════════════════════════════════════════════════════════════╝
"""

import re
import time
import random
import urllib.parse
from datetime import datetime

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

from src.config import SYSTEM_CONFIG, colorize, operator_confirmation_sync, CANCEL_REQUESTS
from src.browser_manager import (
    human_type, human_move_to_element, random_delay,
    wait_for_element, find_element_multi, find_element_with_text,
    click_element, select_option_by_label, get_element_value,
    get_iframe_sources
)


# ═══════════════════════════════════════════════════════════════
# CONSTANTES
# ═══════════════════════════════════════════════════════════════

MONTH_NAMES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

SELECTORS = {
    "email_input":     'input[type="email"], #MemberName, #usernameInput',
    "email_error":     '#MemberNameError',
    "email_taken_texts": [
        "ya está en uso", "already taken", "Someone already has",
        "already in use", "is not available",
    ],
    "password_input":  '#PasswordInput, #Password, input[type="password"]',
    "birth_month_btn": '#BirthMonthDropdown',
    "birth_day_btn":   '#BirthDayDropdown',
    "birth_year":      '#BirthYear, input[name="BirthYear"]',
    "fluent_listbox":  '[role="listbox"]',
    "fluent_option":   '[role="option"]',
    "country_btn":     '#CountryDropdown, [role="combobox"][aria-label*="Country"], '
                       '[role="combobox"][aria-label*="country"]',
    "first_name":      '#firstNameInput, input[name="firstNameInput"]',
    "last_name":       '#lastNameInput, input[name="lastNameInput"]',
    "next_button":     '#iSignupAction, #nextButton, button[type="submit"]',
    "decline_session": '#declineButton, #idBtn_Back',
    "screen_email":    '#MemberName, input[type="email"]',
    "screen_password": '#PasswordInput, input[type="password"]',
    "screen_birthday": '#BirthMonthDropdown',
    "screen_name":     '#firstNameInput, input[name="firstNameInput"]',
    "screen_captcha":  'iframe[title*="captcha"], iframe[title*="Captcha"], '
                       'iframe[src*="hsprotect.net"], iframe[data-testid="humanCaptchaIframe"], '
                       '#captchaContainer, #enforcementFrame, #human',
    "domain_select":   'select#LiveDomainBox, select[name="LiveDomainBox"]',
}


class OutlookBot:
    """Bot SINCRÓNICO para registro automático en Outlook/signup.live.com."""

    def __init__(self, ctx_id, driver, record):
        self.ctx_id = ctx_id
        self.driver = driver
        self.record = record
        self._correo_final = None

    @property
    def correo_final(self):
        return self._correo_final or self.record.get("correo_creado") or self.record.get("correo")

    # ═══════════════════════════════════════════════════════════
    # FLUJO PRINCIPAL
    # ═══════════════════════════════════════════════════════════

    def register(self):
        """
        Flujo completo: email → contraseña → birthday → nombre → CAPTCHA.
        Todos los pasos tienen resiliencia con fallback manual.
        """
        self._log("🚀 Iniciando registro en Outlook...")

        self._run_step("Navegar a Outlook", self._step_navigate,
                       next_screen=SELECTORS["screen_email"])

        modo = SYSTEM_CONFIG.get("outlook_modo_creacion", "automatico")
        if modo == "manual":
            self._log("🎮 [MODO MANUAL] Rellena el formulario manualmente hasta el CAPTCHA.", "warning")
            self._wait_for_manual_advance(SELECTORS["screen_captcha"], "pantalla del CAPTCHA")
        else:
            self._run_step("Ingresar correo", self._step_email,
                           next_screen=SELECTORS["screen_password"])
            self._run_step("Ingresar contraseña", self._step_password,
                           next_screen=SELECTORS["screen_birthday"])
            self._run_step("Fecha de nacimiento", self._step_birthday,
                           next_screen=SELECTORS["screen_name"])
            self._run_step("Nombre y Apellido", self._step_name,
                           next_screen=SELECTORS["screen_captcha"])

        captcha_solved = self._verify_and_scrape_before_captcha()

        if captcha_solved:
            self._log("✅ Cuenta de Outlook creada automáticamente.", "success")
        else:
            self._log("⚠ CAPTCHA pendiente de resolución manual.", "warning")
            self._wait_for_manual_advance(
                '#declineButton, #idBtn_Back, a[href*="mail"]',
                "resolución del CAPTCHA"
            )

        self._handle_post_captcha()
        random_delay(2.0, 3.5)

    # ═══════════════════════════════════════════════════════════
    # PASOS DEL FLUJO
    # ═══════════════════════════════════════════════════════════

    def _step_navigate(self):
        """Navega al signup de Outlook y verifica bloqueos."""
        current_url = self.driver.current_url
        already_there = any(x in current_url for x in [
            "outlook.live.com", "login.live.com",
            "signup.live.com", "account.live.com"
        ])
        if not already_there:
            self.driver.get(SYSTEM_CONFIG["outlook_url"])
            self._log("📄 Página de registro cargada")
        else:
            self._log("📄 Ya estamos en Outlook — omitiendo navegación")

        random_delay(2.0, 4.0)

        if self._check_account_creation_blocked():
            self._log("❌ Creación de cuentas bloqueada en esta IP.", "error")
            operator_confirmation_sync(
                self.ctx_id, "account_blocked",
                f"  [Contexto {self.ctx_id}] 📛 Outlook bloqueó cuentas en esta IP. Resuelve y presiona ENTER..."
            )

    def _step_email(self):
        """Ingresa el correo segmentado (solo parte local sin @dominio)."""
        correo_sep = self.record.get("correo_separado", "")
        if not correo_sep:
            correo_sep = self.record.get("correo", "").split("@")[0]
        self._correo_final = self._fill_email_with_retry(correo_sep)

    def _step_password(self):
        """Ingresa la contraseña y avanza. Extrae el dominio real de la UI."""
        contraseña = self.record.get("contraseña", "")

        pw_el = wait_for_element(self.driver, SELECTORS["password_input"])

        # Intentar leer el correo completo que Outlook asignó
        try:
            scraped = self.driver.execute_script("""
                () => {
                    const sels = ['#usernameDisplayName','#identityDisplayName',
                                  '.user-name','.identity'];
                    for (const s of sels) {
                        const el = document.querySelector(s);
                        if (el) {
                            const m = (el.textContent||'').match(
                                /[a-zA-Z0-9._%+\\-]+@outlook\\.(com|es)/i);
                            if (m) return m[0].trim();
                        }
                    }
                    return null;
                }
            """)
            # execute_script no acepta arrow functions como argumento directo
            # lo pasamos como string a evaluar
            scraped = self.driver.execute_script(
                "return (function(){"
                "var sels=['#usernameDisplayName','#identityDisplayName','.user-name','.identity'];"
                "for(var i=0;i<sels.length;i++){"
                "  var el=document.querySelector(sels[i]);"
                "  if(el){var m=(el.textContent||'').match(/[a-zA-Z0-9._%+\\-]+@outlook\\.(com|es)/i);"
                "   if(m)return m[0].trim();}}"
                "return null;})()"
            )
            if scraped and "@" in scraped:
                self._correo_final = scraped.strip()
                self.record["correo_creado"] = self._correo_final
                self.record["correo"] = self._correo_final
                self._log(f"🔍 Dominio real detectado: {self._correo_final}", "success")
        except Exception as e:
            self._log(f"⚠ No se pudo re-verificar el correo: {e}", "dim")

        human_type(self.driver, pw_el, contraseña)
        self._log("🔒 Contraseña ingresada")
        random_delay(1.0, 2.0)

        click_element(self.driver, SELECTORS["next_button"])
        self._log("➡ Avanzando...")
        random_delay(2.0, 4.0)

    def _fill_birthday_auto(self, birth_year, birth_month, birth_day):
        """Rellena la fecha de nacimiento con los dropdowns Fluent UI."""
        month_name = MONTH_NAMES[birth_month - 1]
        self._select_fluent_dropdown(SELECTORS["birth_month_btn"], month_name)
        self._log(f"📅 Mes: {month_name}")

        self._select_fluent_dropdown(SELECTORS["birth_day_btn"], str(birth_day))
        self._log(f"📅 Día: {birth_day}")

        year_el = wait_for_element(self.driver, SELECTORS["birth_year"])
        human_type(self.driver, year_el, str(birth_year))
        self._log(f"🎂 Fecha: {birth_day}/{month_name}/{birth_year}")
        random_delay(1.0, 2.0)

        click_element(self.driver, SELECTORS["next_button"])
        self._log("➡ Avanzando...")
        random_delay(2.0, 4.0)

    def _step_birthday(self):
        """Paso 4: Country + fecha de nacimiento. Fallback manual si falla."""
        birth_year, birth_month, birth_day = self._generate_random_birthday()

        if self.ctx_id in CANCEL_REQUESTS:
            raise ValueError("CANCELLED")

        # Verificar que el dropdown de mes esté visible
        try:
            wait_for_element(self.driver, SELECTORS["birth_month_btn"], timeout=6)
        except TimeoutError:
            self._log("⚠ Dropdown de mes no detectado — fallback manual", "warning")
            self._wait_for_manual_advance(SELECTORS["screen_name"], "pantalla de Nombre")
            return

        # Intentar auto-fill; si falla, pedir manual
        try:
            self._fill_birthday_auto(birth_year, birth_month, birth_day)
        except Exception as e:
            self._log(f"⚠ Error en auto-fill de fecha: {e} — completa manualmente", "warning")
            self._wait_for_manual_advance(SELECTORS["screen_name"], "pantalla de Nombre")

    def _step_name(self):
        """Paso 5: Nombre y Apellido."""
        nombre = self.record.get("nombre", "")
        apellidos = self.record.get("apellidos", "")

        fn_el = wait_for_element(self.driver, SELECTORS["first_name"])
        human_type(self.driver, fn_el, nombre)
        self._log(f"👤 Nombre: {nombre}")

        ln_el = find_element_multi(self.driver, SELECTORS["last_name"])
        if ln_el:
            human_type(self.driver, ln_el, apellidos)
        self._log(f"👤 Apellidos: {apellidos}")
        random_delay(0.5, 1.0)

        click_element(self.driver, SELECTORS["next_button"])
        self._log("➡ Avanzando al CAPTCHA...")
        random_delay(3.0, 6.0)

    # ═══════════════════════════════════════════════════════════
    # RESILIENCIA — WRAPPER DE PASOS
    # ═══════════════════════════════════════════════════════════

    def _run_step(self, step_name, step_fn, next_screen=None):
        """Ejecuta un paso con resiliencia: si falla, pausa para resolución manual."""
        if self.ctx_id in CANCEL_REQUESTS:
            raise ValueError("CANCELLED")
        try:
            step_fn()
            return True
        except ValueError as e:
            if str(e) == "CANCELLED":
                raise
            raise
        except Exception as e:
            if self.ctx_id in CANCEL_REQUESTS:
                raise ValueError("CANCELLED")
            self._log(f"⚠ Error en '{step_name}': {type(e).__name__}: {e}", "warning")
            self._log("🔧 Resuelve en el navegador...", "warning")

            resp = operator_confirmation_sync(
                self.ctx_id, f"step_{step_name}",
                f"  [Contexto {self.ctx_id}] ⚠ [{step_name}] fallido — resuelve y presiona ENTER..."
            )
            if resp == "cancel":
                raise ValueError("CANCELLED")

            if next_screen:
                try:
                    wait_for_element(self.driver, next_screen, timeout=5)
                    self._log("✅ Pantalla siguiente detectada", "success")
                except TimeoutError:
                    self._log("⚠ Continuando sin confirmar pantalla", "warning")
            return True

    def _wait_for_manual_advance(self, expected_screen, screen_name="siguiente"):
        """Espera a que el operador complete una acción manual en el navegador."""
        for _ in range(10):
            resp = operator_confirmation_sync(
                self.ctx_id,
                f"advance_{screen_name.replace(' ', '_')}",
                f"  [Contexto {self.ctx_id}] ⏎ ENTER cuando hayas llegado a: {screen_name}..."
            )
            if resp == "cancel":
                raise ValueError("CANCELLED")
            try:
                wait_for_element(self.driver, expected_screen, timeout=5)
                self._log(f"✅ {screen_name} detectada", "success")
                return
            except TimeoutError:
                self._log(f"⚠ Aún no se detecta {screen_name} — reintenta", "warning")

        self._log("⚠ Continuando sin confirmar pantalla", "warning")

    # ═══════════════════════════════════════════════════════════
    # FLUENT UI DROPDOWN HELPER
    # ═══════════════════════════════════════════════════════════

    def _select_fluent_dropdown(self, button_selector, value_text):
        """
        Interactúa con dropdowns Fluent UI de Microsoft (role="combobox"):
        clic en el botón → esperar listbox → clic en opción con texto.
        """
        click_element(self.driver, button_selector)
        random_delay(0.3, 0.5)

        wait_for_element(self.driver, SELECTORS["fluent_listbox"], timeout=5)

        options = self.driver.find_elements(By.CSS_SELECTOR, SELECTORS["fluent_option"])
        for opt in options:
            try:
                if value_text.lower() in opt.text.lower():
                    opt.click()
                    random_delay(0.3, 0.5)
                    return True
            except Exception:
                pass

        raise ValueError(f"Opción '{value_text}' no encontrada en dropdown Fluent")

    # ═══════════════════════════════════════════════════════════
    # MANEJO DE CORREO (retry si está tomado)
    # ═══════════════════════════════════════════════════════════

    def _fill_email_with_retry(self, correo_separado, max_retries=5):
        """
        Ingresa la parte local del correo (sin @dominio).
        Reintenta con sufijos numéricos si el correo ya está registrado.
        """
        local_part = correo_separado.split("@")[0].strip() if "@" in correo_separado else correo_separado.strip()

        for attempt in range(max_retries + 1):
            username = f"{local_part}{attempt}" if attempt > 0 else local_part
            if attempt > 0:
                self._log(f"Reintento {attempt}: probando {username}", "warning")

            email_el = wait_for_element(self.driver, SELECTORS["email_input"])
            human_type(self.driver, email_el, username)
            self._log(f"Correo ingresado: {username}")
            random_delay(0.3, 0.6)

            self._select_email_domain("outlook.com")
            random_delay(0.3, 0.5)

            click_element(self.driver, SELECTORS["next_button"])
            self._log("Verificando disponibilidad...")
            random_delay(1.5, 2.5)

            if not self._check_email_taken():
                selected_domain = self._read_selected_domain() or "outlook.com"
                correo_final = f"{username}@{selected_domain}"
                self._log(f"Correo disponible: {correo_final}", "success")
                return correo_final

        # Todos los reintentos fallaron — solicitar intervención manual
        self._log("Todos los reintentos fallaron — intervención manual requerida", "warning")
        resp = operator_confirmation_sync(
            self.ctx_id, "email_taken",
            f"\n  [Contexto {self.ctx_id}] Correo no disponible — modifica en el navegador y presiona ENTER\n"
        )
        if resp == "cancel":
            raise ValueError("CANCELLED")

        correo_real = self._read_current_email()
        if correo_real:
            if "@" not in correo_real:
                domain = self._read_selected_domain() or "outlook.com"
                correo_real = f"{correo_real}@{domain}"
            self._log(f"Correo actualizado por operador: {correo_real}", "success")
            return correo_real

        domain = self._read_selected_domain() or "outlook.com"
        return f"{local_part}@{domain}"

    def _check_email_taken(self):
        """Verifica si Outlook muestra error de correo ya registrado."""
        try:
            err_el = find_element_multi(self.driver, SELECTORS["email_error"])
            if err_el and err_el.is_displayed():
                text = err_el.text
                for taken in SELECTORS["email_taken_texts"]:
                    if taken.lower() in text.lower():
                        self._log(f"📛 Correo registrado: {text.strip()}", "warning")
                        return True
                self._log(f"⚠ Error detectado: {text.strip()}", "warning")
                return True
        except Exception:
            pass
        return False

    def _read_current_email(self):
        """Lee el valor actual del campo de email."""
        return get_element_value(self.driver, SELECTORS["email_input"])

    def _select_email_domain(self, target_domain="outlook.com"):
        """Selecciona el dominio en el dropdown de Outlook si existe."""
        return select_option_by_label(self.driver, SELECTORS["domain_select"], target_domain)

    def _read_selected_domain(self):
        """Lee el dominio actualmente seleccionado en el dropdown."""
        try:
            el = find_element_multi(self.driver, SELECTORS["domain_select"], only_visible=False)
            if el:
                val = el.get_attribute("value") or ""
                clean = val.strip().lstrip("@").strip()
                if "." in clean:
                    return clean
        except Exception:
            pass
        return None

    # ═══════════════════════════════════════════════════════════
    # POST-CAPTCHA
    # ═══════════════════════════════════════════════════════════

    def _handle_post_captcha(self):
        """Maneja pasos adicionales después del CAPTCHA (sesión persistente)."""
        try:
            no_btn = wait_for_element(self.driver, SELECTORS["decline_session"], timeout=10)
            if no_btn:
                no_btn.click()
                self._log("📋 Rechazada la persistencia de sesión")
                random_delay(1.0, 2.0)
        except Exception:
            pass

    def _scrape_current_email_from_page(self):
        """Extrae la dirección de correo real desde cualquier elemento visible en el DOM."""
        try:
            email = self.driver.execute_script(
                "return (function(){"
                "var sels=['#usernameDisplayName','#identityDisplayName','.user-name','.identity'];"
                "for(var i=0;i<sels.length;i++){"
                "  var el=document.querySelector(sels[i]);"
                "  if(el){"
                "    var m=(el.textContent||'').match(/[a-zA-Z0-9._%+\\-]+@outlook\\.(com|es)/i);"
                "    if(m)return m[0].trim();"
                "  }"
                "}"
                "var b=document.body?document.body.innerText:'';"
                "var ms=b.match(/[a-zA-Z0-9._%+\\-]+@outlook\\.(com|es|cl)/gi);"
                "if(ms&&ms.length)return ms[0].trim();"
                "return null;})()"
            )
            if email:
                return email.strip()
        except Exception as e:
            self._log(f"⚠ Error al extraer correo: {e}", "dim")
        return None

    def _check_account_creation_blocked(self):
        """Verifica si Microsoft bloqueó la creación de cuentas en esta IP."""
        keywords = ["bloque", "limit", "temporar", "unavail", "tarde", "error"]
        blocking_selectors = [
            '#error_Description', '#error_Title', '.error',
            'div[class*="error"]',
        ]
        for sel in blocking_selectors:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                for el in els:
                    if el.is_displayed():
                        text = el.text.lower()
                        if any(k in text for k in keywords):
                            self._log(f"📛 Bloqueo detectado: '{el.text.strip()}'", "error")
                            return True
            except Exception:
                pass
        return False

    # ═══════════════════════════════════════════════════════════
    # VERIFICACIÓN Y CAPTCHA
    # ═══════════════════════════════════════════════════════════

    def _verify_and_scrape_before_captcha(self):
        """
        Verifica bloqueos, extrae el correo real y resuelve el CAPTCHA de Arkose Labs.
        Retorna True si el CAPTCHA fue resuelto automáticamente.
        """
        self._log("🔍 Analizando pantalla post-datos...")
        random_delay(2.0, 4.0)

        if self._check_account_creation_blocked():
            self._log("❌ Bloqueo de Microsoft detectado.", "error")
            operator_confirmation_sync(
                self.ctx_id, "account_blocked_pre_captcha",
                f"  [Contexto {self.ctx_id}] 📛 Bloqueado — cambia de IP/proxy y presiona ENTER..."
            )

        scraped = self._scrape_current_email_from_page()
        if scraped:
            self._correo_final = scraped
            self.record["correo_creado"] = scraped
            self.record["correo"] = scraped
            self._log(f"🎯 Correo real verificado: {scraped}", "success")

        captcha_found = self._detect_captcha_presence()
        if not captcha_found:
            self._log("ℹ CAPTCHA no detectado. Esperando...", "info")
            random_delay(3.0, 5.0)
            captcha_found = self._detect_captcha_presence()

        api_key = SYSTEM_CONFIG.get("two_captcha_api_key", "").strip()

        if captcha_found:
            resp = operator_confirmation_sync(
                self.ctx_id, "resolve_captcha_choice",
                f"  [Contexto {self.ctx_id}] 🧩 CAPTCHA detectado. ¿Resolver con 2Captcha? (s/n): "
            )
            if resp == "cancel" or self.ctx_id in CANCEL_REQUESTS:
                raise ValueError("CANCELLED")

            use_2captcha = str(resp).strip().lower() in ("s", "y", "yes", "si", "auto_completed", "")

            if use_2captcha and api_key:
                self._log("🤖 Intentando resolución automática con 2Captcha...", "info")
                solved = self._solve_funcaptcha_with_2captcha()
                if solved:
                    return True
                self._log("⚠ 2Captcha no pudo resolver. Intentando plan B...", "warning")

            # Plan B: captcha de presión hsprotect
            iframe_srcs = get_iframe_sources(self.driver)
            if any("hsprotect.net" in s for s in iframe_srcs):
                self._log("👆 Captcha 'Mantener pulsado' detectado. Intentando...", "success")
                if self._solve_press_and_hold_captcha():
                    return True

        elif api_key and not captcha_found:
            random_delay(2.0, 3.0)
            if self._check_post_captcha_success():
                return True

        return False

    def _detect_captcha_presence(self):
        """Detecta si hay un iframe de Arkose Labs / FunCaptcha visible."""
        captcha_selectors = [
            SELECTORS["screen_captcha"],
            '#enforcementFrame',
            'iframe[src*="hsprotect.net"]',
            'iframe[data-testid="humanCaptchaIframe"]',
            'iframe[src*="arkoselabs"]',
            'iframe[title*="captcha"]',
            'iframe[src*="funcaptcha"]',
            '#human',
        ]
        for sel in [s.strip() for s in ",".join(captcha_selectors).split(",") if s.strip()]:
            try:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                if any(e.is_displayed() for e in els):
                    return True
            except Exception:
                pass
        return False

    def _check_post_captcha_success(self):
        """Verifica si ya pasamos el CAPTCHA."""
        try:
            url = self.driver.current_url
            if any(x in url for x in ["outlook.live.com/mail", "outlook.office.com", "account.live.com"]):
                self._log("✅ Bandeja de entrada detectada. Cuenta creada.", "success")
                return True
            try:
                btn = find_element_multi(self.driver, SELECTORS["decline_session"])
                if btn and btn.is_displayed():
                    self._log("✅ Post-CAPTCHA: botón de sesión visible. Cuenta creada.", "success")
                    self._handle_post_captcha()
                    return True
            except Exception:
                pass
        except Exception:
            pass
        return False

    def _solve_funcaptcha_with_2captcha(self):
        """
        Resuelve FunCaptcha/Arkose Labs con 2Captcha sync.
        1. Extrae subdomain del iframe
        2. Envía tarea a 2Captcha
        3. Obtiene token
        4. Inyecta token en la página
        """
        from src.captcha_solver import solve_funcaptcha_sync

        api_key = SYSTEM_CONFIG.get("two_captcha_api_key", "").strip()
        if not api_key:
            return False

        page_url = self.driver.current_url
        public_key = SYSTEM_CONFIG.get("arkose_public_key", "B7D8911C-5CC8-A9A3-35B0-554ACEE604DA")

        # Extraer subdomain y blob del iframe de Arkose
        arkose_subdomain = "client-api.arkoselabs.com"
        blob_data = None

        for attempt in range(6):
            iframe_srcs = get_iframe_sources(self.driver)
            for src in iframe_srcs:
                if "hsprotect.net" in src or "arkoselabs" in src or "funcaptcha" in src:
                    m = re.search(r'https?://([^/]+)', src)
                    if m:
                        arkose_subdomain = m.group(1)
                    m_blob = re.search(r'data=([^&]+)', src)
                    if m_blob:
                        blob_data = urllib.parse.unquote(m_blob.group(1))
                    break
            if blob_data:
                break
            time.sleep(3.0)

        self._log(f"🤖 Enviando FunCaptcha a 2Captcha (pubKey: {public_key[:12]}...)...", "info")

        token = solve_funcaptcha_sync(api_key, public_key, page_url, arkose_subdomain, blob_data)
        if not token:
            self._log("❌ 2Captcha no resolvió el FunCaptcha.", "error")
            return False

        self._log(f"✅ Token recibido ({len(token)} chars). Inyectando...", "success")
        self._inject_arkose_token(token)
        random_delay(3.0, 5.0)

        if self._check_post_captcha_success():
            return True

        # Intentar click en submit
        try:
            submit = find_element_multi(self.driver, '#iSignupAction, #nextButton, button[type="submit"]')
            if submit and submit.is_displayed():
                submit.click()
                random_delay(4.0, 6.0)
                if self._check_post_captcha_success():
                    return True
        except Exception:
            pass

        self._log("⚠ Token inyectado pero Microsoft no avanzó.", "warning")
        return False

    def _inject_arkose_token(self, token):
        """Inyecta el token de Arkose Labs en la página via JavaScript."""
        try:
            result = self.driver.execute_script("""
                var token = arguments[0];
                var success = false;
                if (window.ArkoseEnforcement && window.ArkoseEnforcement.setConfig) {
                    try { window.ArkoseEnforcement.setConfig({data:{token:token}}); success=true; }
                    catch(e) {}
                }
                window.arkoseToken = token; success = true;
                var fields = document.querySelectorAll('input[type="hidden"]');
                for (var i=0; i<fields.length; i++) {
                    var n=(fields[i].name||'').toLowerCase();
                    var id=(fields[i].id||'').toLowerCase();
                    if(n.includes('token')||n.includes('captcha')||n.includes('arkose')||
                       n.includes('hip')||id.includes('token')||id.includes('hip')) {
                        fields[i].value=token; success=true;
                    }
                }
                var hipFields = document.querySelectorAll(
                    '#hipTokenInput, input[name="hipToken"], input[name="HipToken"], input[name="enforcement_token"]');
                for(var j=0;j<hipFields.length;j++){hipFields[j].value=token; success=true;}
                return success;
            """, token)
            if result:
                self._log("💉 Token Arkose inyectado", "success")
            return result
        except Exception as e:
            self._log(f"⚠ Error al inyectar token: {e}", "warning")
            return False

    def _solve_press_and_hold_captcha(self):
        """
        Simula presión prolongada del ratón para el captcha hsprotect/press-and-hold.
        """
        from selenium.webdriver.common.action_chains import ActionChains

        self._log("🔍 Buscando botón 'Mantener pulsado'...", "info")
        button = None

        for attempt in range(5):
            iframes = self.driver.find_elements(By.TAG_NAME, "iframe")
            for iframe in iframes:
                try:
                    src = iframe.get_attribute("src") or ""
                    if "hsprotect.net" not in src:
                        continue
                    self.driver.switch_to.frame(iframe)
                    selectors_btn = [
                        '[aria-label*="pulsado"]', '[aria-label*="Pulsar"]',
                        'a[role="button"]', 'div[role="button"]', 'button',
                    ]
                    for sel in selectors_btn:
                        els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                        for el in els:
                            if el.is_displayed():
                                label = el.get_attribute("aria-label") or ""
                                text = el.text or ""
                                combined = (label + " " + text).lower()
                                if any(w in combined for w in ["pulsar", "pulsado", "hold", "presion", "challenge"]):
                                    button = el
                                    break
                        if button:
                            break
                    if button:
                        break
                    self.driver.switch_to.default_content()
                except Exception:
                    try:
                        self.driver.switch_to.default_content()
                    except Exception:
                        pass
            if button:
                break
            time.sleep(2.0)

        if not button:
            self._log("ℹ Botón 'Mantener pulsado' no detectado.", "info")
            try:
                self.driver.switch_to.default_content()
            except Exception:
                pass
            return False

        try:
            self._log("👆 Iniciando simulación de presión prolongada...", "success")
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", button)
            time.sleep(0.5)

            actions = ActionChains(self.driver)
            actions.move_to_element(button).perform()
            time.sleep(0.3)
            actions = ActionChains(self.driver)
            actions.click_and_hold(button).perform()

            self._log("⏳ Manteniendo presionado...", "info")
            for _ in range(12):
                time.sleep(1.0)
                try:
                    if not button.is_displayed():
                        self._log("✨ Botón desapareció. Soltando...", "success")
                        break
                except Exception:
                    break

            actions = ActionChains(self.driver)
            actions.release().perform()
            self._log("👋 Botón soltado.", "info")
            time.sleep(4.0)

            self.driver.switch_to.default_content()

            if self._check_post_captcha_success():
                self._log("✅ Bypass de 'Mantener pulsado' exitoso!", "success")
                return True

        except Exception as e:
            self._log(f"⚠ Error en simulación de presión: {e}", "warning")
            try:
                actions = ActionChains(self.driver)
                actions.release().perform()
            except Exception:
                pass
            try:
                self.driver.switch_to.default_content()
            except Exception:
                pass

        return False

    # ═══════════════════════════════════════════════════════════
    # VERIFICACIÓN DE CORREO WTA (Outlook inbox)
    # ═══════════════════════════════════════════════════════════

    def verify_wta_email(self):
        """
        Navega a la bandeja de Outlook, espera el correo de WTA,
        extrae el enlace de verificación y lo activa.
        """
        self._log("📧 Iniciando verificación de correo WTA...", "info")

        main_window = self.driver.current_window_handle

        try:
            if "outlook.live.com/mail" not in self.driver.current_url:
                self._log("📨 Navegando a la bandeja de entrada...")
                self.driver.get("https://outlook.live.com/mail/0/inbox")
            time.sleep(5.0)
        except Exception as e:
            self._log(f"⚠ Error al navegar a bandeja: {e}", "warning")

        # Esperar que cargue la lista de correos
        try:
            wait_for_element(self.driver, 'div[role="listbox"], div[role="option"], div[role="row"]', timeout=30)
        except TimeoutError:
            self._log("⚠ Lista de correos no cargó. Recargando...", "warning")
            try:
                self.driver.refresh()
                time.sleep(5.0)
            except Exception:
                pass

        self._log("⏳ Esperando correo de World Travel Awards (máx. 90s)...", "info")
        email_found = False
        selectors_mail = [
            'div[role="option"]', 'div[role="row"]',
            '[aria-label*="World Travel Awards"]', 'span',
        ]

        for attempt in range(18):
            try:
                all_rows = self.driver.find_elements(
                    By.CSS_SELECTOR,
                    'div[role="option"], div[role="row"]'
                )
                for row in all_rows:
                    try:
                        if "World Travel Awards" in row.text or "verification" in row.text.lower():
                            self._log("✉ Correo de WTA detectado. Abriendo...", "success")
                            row.click()
                            email_found = True
                            break
                    except Exception:
                        pass
            except Exception:
                pass

            if email_found:
                break

            if attempt > 0 and attempt % 4 == 0:
                self._log("🔄 Recargando bandeja...", "info")
                try:
                    self.driver.refresh()
                    time.sleep(5.0)
                except Exception:
                    pass
            else:
                time.sleep(5.0)

        if not email_found:
            self._log("❌ No se encontró correo de WTA en 90s.", "error")
            return False

        time.sleep(3.0)

        # Extraer enlace de verificación del cuerpo del correo
        self._log("🔍 Extrayendo enlace de verificación...", "info")
        try:
            wait_for_element(
                self.driver,
                'div[role="document"], .ReadingPane',
                timeout=15
            )
        except TimeoutError:
            pass

        verification_url = self.driver.execute_script("""
            var links = document.querySelectorAll('a');
            for (var i=0; i<links.length; i++) {
                var h = links[i].href || '';
                if (h.includes('worldtravelawards.com') &&
                    (h.includes('verify')||h.includes('activate')||
                     h.includes('confirm')||h.includes('register'))) {
                    return h;
                }
            }
            for (var j=0; j<links.length; j++) {
                var t = (links[j].textContent||'').toLowerCase();
                if (t.includes('verify')||t.includes('verificar')||
                    t.includes('activar')||t.includes('confirmar')) {
                    return links[j].href || null;
                }
            }
            return null;
        """)

        if not verification_url:
            self._log("❌ No se encontró enlace de verificación en el correo.", "error")
            return False

        self._log(f"🎯 Enlace encontrado. Verificando...", "success")

        try:
            # Abrir en nueva pestaña
            self.driver.execute_script(f"window.open('{verification_url}');")
            time.sleep(1.0)
            verify_window = self.driver.window_handles[-1]
            self.driver.switch_to.window(verify_window)
            time.sleep(6.0)

            content = self.driver.page_source.lower()
            success_kw = ["verified", "exitosamente", "success", "thank you",
                          "gracias", "confirmado", "activado", "activated"]
            verified = any(kw in content for kw in success_kw)

            if verified:
                self._log("✅ ¡Cuenta WTA VERIFICADA con éxito!", "success")
            else:
                self._log("⚠ Enlace cargó pero verificación no confirmada.", "warning")

            self.driver.close()
            self.driver.switch_to.window(main_window)
            return True

        except Exception as e:
            self._log(f"❌ Error al verificar enlace: {e}", "error")
            try:
                self.driver.switch_to.window(main_window)
            except Exception:
                pass

        return False

    # ═══════════════════════════════════════════════════════════
    # UTILIDADES
    # ═══════════════════════════════════════════════════════════

    def _generate_random_birthday(self):
        """Genera fecha de nacimiento aleatoria según el rango configurado."""
        min_age, max_age = SYSTEM_CONFIG["age_range"]
        year = datetime.now().year - random.randint(min_age, max_age)
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        return year, month, day

    def _log(self, message, level="info"):
        prefix = colorize(f"[Contexto {self.ctx_id}]", "bold")
        print(f"  {prefix} {colorize(message, level)}")
