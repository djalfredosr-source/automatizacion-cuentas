"""
╔══════════════════════════════════════════════════════════════╗
║           📧 OUTLOOK BOT — Registro automático async        ║
║        Fluent UI Dropdowns · Resiliencia por pasos           ║
║        Flujo: email → pass → country+birthday → nombre → CAPTCHA ║
╚══════════════════════════════════════════════════════════════╝
"""

import random
import asyncio
from datetime import datetime
from src.config import SYSTEM_CONFIG, colorize, await_operator_confirmation, CANCEL_REQUESTS


# ═══════════════════════════════════════════════════════════════
# CONSTANTES
# ═══════════════════════════════════════════════════════════════

MONTH_NAMES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre" ,"enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
]

# ═══════════════════════════════════════════════════════════════
# SELECTORES — Marcados con # SELECTOR para edición rápida
# ═══════════════════════════════════════════════════════════════

SELECTORS = {
    # ─── Email ─────────────────────────────────────────────────
    "email_input":     'input[type="email"], #MemberName, #usernameInput',              # SELECTOR
    "email_error":     '#MemberNameError',                                               # SELECTOR
    "email_taken_texts": [
        "ya está en uso", "already taken", "Someone already has",
        "already in use", "is not available",
    ],

    # ─── Contraseña ────────────────────────────────────────────
    "password_input":  '#PasswordInput, #Password, input[type="password"]',              # SELECTOR

    # ─── Fecha de nacimiento (Fluent UI Dropdowns) ─────────────
    "birth_month_btn": '#BirthMonthDropdown',                                            # SELECTOR
    "birth_day_btn":   '#BirthDayDropdown',                                              # SELECTOR
    "birth_year":      '#BirthYear, input[name="BirthYear"]',                            # SELECTOR
    "fluent_listbox":  '[role="listbox"]',                                               # SELECTOR
    "fluent_option":   '[role="option"]',                                                # SELECTOR

    # ─── Country/Region (Fluent UI Dropdown) ───────────────────
    "country_btn":     '#CountryDropdown, [role="combobox"][aria-label*="Country"], '
                       '[role="combobox"][aria-label*="country"]',                        # SELECTOR

    # ─── Nombre / Apellido (IDs reales del inspector) ──────────
    "first_name":      '#firstNameInput, input[name="firstNameInput"]',                   # SELECTOR
    "last_name":       '#lastNameInput, input[name="lastNameInput"]',                     # SELECTOR

    # ─── Botones ───────────────────────────────────────────────
    "next_button":     '#iSignupAction, #nextButton, button[type="submit"]',             # SELECTOR
    "decline_session": '#declineButton, #idBtn_Back, button:has-text("No")',              # SELECTOR

    # ─── Detectores de pantalla (para resiliencia) ─────────────
    "screen_email":    '#MemberName, input[type="email"]',                                # SELECTOR
    "screen_password": '#PasswordInput, input[type="password"]',                          # SELECTOR
    "screen_birthday": '#BirthMonthDropdown',                                             # SELECTOR
    "screen_name":     '#firstNameInput, input[name="firstNameInput"]',                   # SELECTOR
    "screen_captcha":  'iframe[title*="captcha"], iframe[title*="Captcha"], '
                       'iframe[src*="hsprotect.net"], iframe[data-testid="humanCaptchaIframe"], '
                       '#captchaContainer, #enforcementFrame, #human',                            # SELECTOR
}


class OutlookBot:
    """Bot async para registro automático en Outlook/signup.live.com"""

    def __init__(self, ctx_id, page, record):
        self.ctx_id = ctx_id          # Identificador 1/2/3
        self.page = page              # Página ya creada por el Orchestrator
        self.record = record          # Dict con datos del Excel
        self._correo_final = None     # Correo efectivamente registrado

    @property
    def correo_final(self):
        """Correo real registrado (puede ser .com o .es dependiendo de lo que asignó Outlook)."""
        return self._correo_final or self.record.get("correo_creado") or self.record.get("correo")

    # ═══════════════════════════════════════════════════════════
    # FLUJO PRINCIPAL
    # ═══════════════════════════════════════════════════════════

    async def register(self):
        """
        Flujo completo de registro en Outlook:
        email → contraseña → country + fecha nacimiento → nombre/apellido → CAPTCHA (auto/manual)

        Cada paso es resiliente: si falla, pausa → operador resuelve → reanuda.
        El CAPTCHA se intenta resolver automáticamente con 2captcha si hay API key.
        Retorna la página (page) para ser reutilizada.
        """
        self._log("🚀 Iniciando registro en Outlook...")

        # ─── Paso 1: Navegar a signup ──────────────────────
        await self._run_step(
            "Navegar a Outlook",
            self._step_navigate,
            next_screen=SELECTORS["screen_email"]
        )

        modo_creacion = SYSTEM_CONFIG.get("outlook_modo_creacion", "automatico")
        if modo_creacion == "manual":
            self._log("🎮 [MODO CREACIÓN MANUAL ACTIVO] Rellena el correo, clave, fecha y nombre manualmente.", "warning")
            self._log("⏳ Esperando que completes el formulario y llegues al CAPTCHA para continuar...", "info")
            await self._wait_for_manual_advance(
                SELECTORS["screen_captcha"],
                "pantalla del CAPTCHA"
            )
        else:
            # ─── Paso 2: Ingresar correo (con manejo de duplicados) ───
            await self._run_step(
                "Ingresar correo",
                self._step_email,
                next_screen=SELECTORS["screen_password"]
            )

            # ─── Paso 3: Ingresar contraseña ──────────────────
            await self._run_step(
                "Ingresar contraseña",
                self._step_password,
                next_screen=SELECTORS["screen_birthday"]
            )

            # ─── Paso 4: Country + Fecha de nacimiento ─────────
            await self._run_step(
                "Fecha de nacimiento",
                self._step_birthday,
                next_screen=SELECTORS["screen_name"]
            )

            # ─── Paso 5: Nombre y Apellido ─────────────────────
            await self._run_step(
                "Nombre y Apellido",
                self._step_name,
                next_screen=SELECTORS["screen_captcha"]
            )

        # ─── Paso 6: Verificar bloqueos + Extraer correo + Resolver CAPTCHA ───
        captcha_solved = await self._verify_and_scrape_before_captcha()

        if captcha_solved:
            self._log("✅ Cuenta de Outlook creada automáticamente (CAPTCHA resuelto por 2captcha)", "success")
        else:
            self._log("⚠ El CAPTCHA no se pudo resolver de forma automática. Deteniendo flujo para resolución manual en el navegador.", "warning")
            await self._wait_for_manual_advance(
                '#declineButton, #idBtn_Back, button:has-text("No"), div[role="listbox"], a[href*="mail"]', 
                "resolución del CAPTCHA y persistencia de sesión"
            )

        # ─── Paso 7: Rechazar persistencia de sesión (decline session) ───
        await self._handle_post_captcha()
        await self._random_delay(2.0, 3.0)
        
        return self.page

    # ═══════════════════════════════════════════════════════════
    # PASOS INDIVIDUALES DEL FLUJO
    # ═══════════════════════════════════════════════════════════

    async def _check_account_creation_blocked(self):
        """Verifica si Microsoft ha bloqueado la creación de cuentas en esta IP."""
        blocking_selectors = [
            'div:has-text("temporalmente")',
            'div:has-text("bloqueado")',
            'div:has-text("limit")',
            'div:has-text("límite")',
            'div:has-text("unavailable")',
            'div:has-text("inténtalo de nuevo")',
            '#error_Description',
            '#error_Title',
            '.error',
        ]
        for sel in blocking_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    text = await el.inner_text()
                    low = text.lower()
                    if any(w in low for w in ["bloque", "limit", "temporar", "unavail", "tarde", "error"]):
                        self._log(f"📛 [ALERTA DE SEGURIDAD] Creación de cuentas bloqueada en Outlook: '{text.strip()}'", "error")
                        return True
            except Exception:
                continue
        return False

    async def _step_navigate(self):
        """Paso 1: Navegar a la página de registro y comprobar bloqueos."""
        self.page.set_default_timeout(SYSTEM_CONFIG["default_timeout"])
        
        # Si ya estamos en Outlook signup/login, no navegamos de nuevo para no perder el estado
        current_url = self.page.url
        already_there = (
            "outlook.live.com" in current_url or
            "login.live.com" in current_url or
            "signup.live.com" in current_url or
            "account.live.com" in current_url
        )
        if not already_there:
            await self.page.goto(
                SYSTEM_CONFIG["outlook_url"],
                wait_until="domcontentloaded"
            )
            self._log("📄 Página de registro cargada")
        else:
            self._log("📄 Ya estamos en Outlook — omitiendo navegación")
            
        await self._random_delay(2, 4)
        
        # Verificar bloqueo inmediato de creación
        if await self._check_account_creation_blocked():
            self._log("❌ Creación de cuentas de correo bloqueada temporalmente por Outlook en esta IP.", "error")
            await await_operator_confirmation(
                self.ctx_id,
                "account_blocked",
                f"  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
                f"{colorize('📛 Outlook bloqueó la creación de cuentas en esta IP. Resuelve o cambia de proxy y presiona ENTER...', 'error')}\n"
            )


    async def _step_email(self):
        """Paso 2: Ingresar correo segmentado (solo parte local)."""
        # Usar correo_separado (solo la parte local, sin dominio)
        correo_separado = self.record.get("correo_separado", "")
        if not correo_separado:
            # Fallback: extraer del correo completo
            correo_completo = self.record.get("correo", "")
            correo_separado = correo_completo.split("@")[0] if "@" in correo_completo else correo_completo
        self._correo_final = await self._fill_email_with_retry(correo_separado)

    async def _step_password(self):
        """Paso 3: Ingresar contraseña y avanzar. Extrae activamente el dominio .com/.es de la UI."""
        contraseña = self.record.get("contraseña", "")
        
        # Esperar a que la pantalla de contraseña esté visible
        await self.page.wait_for_selector(
            SELECTORS["password_input"],                 # SELECTOR
            state="visible"
        )
        
        # ─── EXTRACCIÓN ACTIVA DE CORREO DESDE LA UI ───
        try:
            scraped = await self.page.evaluate("""
                () => {
                    const selectors = ['#usernameDisplayName', '#identityDisplayName', '.user-name', '.identity'];
                    for (const sel of selectors) {
                        const el = document.querySelector(sel);
                        if (el && el.textContent) {
                            const match = el.textContent.match(/[a-zA-Z0-9._%+-]+@outlook\\.(com|es)/i);
                            if (match) return match[0].trim();
                        }
                    }
                    return null;
                }
            """)
            if scraped and "@" in scraped:
                self._correo_final = scraped.strip()
                self.record["correo_creado"] = self._correo_final
                self.record["correo"] = self._correo_final
                self._log(f"🔍 Dominio real detectado y sincronizado de la UI: {self._correo_final}", "success")
        except Exception as err:
            self._log(f"⚠ No se pudo re-verificar el correo en la pantalla de contraseña: {err}", "dim")

        await self._human_type(
            SELECTORS["password_input"],                 # SELECTOR
            contraseña
        )
        self._log("🔒 Contraseña ingresada")
        await self._random_delay(1, 2)

        await self.page.click(SELECTORS["next_button"])  # SELECTOR
        self._log("➡ Avanzando...")
        await self._random_delay(2, 4)

    async def _fill_birthday_auto(self, birth_year, birth_month, birth_day):
        """Intento automático de rellenar la fecha en segundo plano."""
        # Mes (Fluent UI Dropdown)
        month_name = MONTH_NAMES[birth_month - 1]
        await self._select_fluent_dropdown(
            SELECTORS["birth_month_btn"],            # SELECTOR
            month_name
        )
        self._log(f"📅 Mes seleccionado: {month_name}")

        # Día (Fluent UI Dropdown)
        await self._select_fluent_dropdown(
            SELECTORS["birth_day_btn"],              # SELECTOR
            str(birth_day)
        )
        self._log(f"📅 Día seleccionado: {birth_day}")

        # Año (input de texto normal)
        await self._human_type(
            SELECTORS["birth_year"],                 # SELECTOR
            str(birth_year)
        )
        self._log(f"🎂 Fecha: {birth_day}/{month_name}/{birth_year}")
        await self._random_delay(1, 2)

        # Click en Siguiente
        await self.page.click(SELECTORS["next_button"])  # SELECTOR
        self._log("➡ Avanzando...")
        await self._random_delay(2, 4)

    async def _step_birthday(self):
        """
        Paso 4: Country/Region + fecha de nacimiento (Fluent UI Dropdowns).
        Si CUALQUIER campo de fecha falla o el usuario decide saltar -> fallback manual inmediato.
        El botón para saltar y hacerlo manual está disponible desde el primer segundo.
        """
        birth_year, birth_month, birth_day = self._generate_random_birthday()

        if self.ctx_id in CANCEL_REQUESTS:
            raise ValueError("CANCELLED")

        # Esperar a que aparezca el dropdown de mes con timeout corto
        try:
            await self.page.wait_for_selector(
                SELECTORS["birth_month_btn"],                # SELECTOR
                state="visible",
                timeout=5000
            )
        except Exception:
            self._log("⚠ No se detectó el dropdown de mes de inmediato — saltando a manual", "warning")
            await self._wait_for_manual_advance(
                SELECTORS["screen_name"],
                "pantalla de Nombre y Apellido"
            )
            return

        # ─── Country/Region (dejar por defecto, se asigna por IP/VPN) ───
        try:
            country_btn = await self.page.wait_for_selector(
                SELECTORS["country_btn"],                # SELECTOR
                state="visible",
                timeout=1500
            )
            if country_btn:
                self._log("🌍 Country/Region detectado — dejando el valor por defecto")
        except Exception:
            pass

        # ─── Ejecución en Paralelo: Auto-relleno y Prompt "Saltar" en GUI ───
        # El botón de saltar aparecerá en el dashboard de inmediato.
        prompt_task = asyncio.create_task(
            await_operator_confirmation(
                self.ctx_id,
                "birthday_manual_skip",
                f"  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
                f"{colorize('📅 Rellenando fechas automáticamente... ¿Quieres saltar / completar manualmente?', 'info')}\n"
            )
        )
        
        auto_fill_task = asyncio.create_task(
            self._fill_birthday_auto(birth_year, birth_month, birth_day)
        )

        done, pending = await asyncio.wait(
            [prompt_task, auto_fill_task],
            return_when=asyncio.FIRST_COMPLETED
        )

        # Cancelar tareas pendientes
        for task in pending:
            task.cancel()

        user_skipped = False
        if prompt_task in done:
            response = prompt_task.result()
            if response == "cancel":
                raise ValueError("CANCELLED")
            if response == "auto_completed":
                user_skipped = False
            else:
                user_skipped = True
                self._log("⏭ Operador eligió saltar auto-fill de fecha para rellenar manualmente", "warning")
        
        auto_fill_success = False
        if auto_fill_task in done:
            try:
                await auto_fill_task
                auto_fill_success = True
                # Descartar prompt en la GUI si sigue pendiente
                from src.config import dismiss_prompt
                dismiss_prompt(self.ctx_id, "birthday_manual_skip")
            except Exception as auto_err:
                self._log(f"⚠ Error en auto-fill de fechas: {auto_err}", "warning")
                auto_fill_success = False

        if user_skipped or not auto_fill_success:
            # ─── FALLBACK MANUAL COMPLETO ──────────────────────
            self._log("🔧 Completa Mes, Día y Año en el navegador si es necesario, luego presiona Next", "warning")
            await self._wait_for_manual_advance(
                SELECTORS["screen_name"],
                "pantalla de Nombre y Apellido"
            )

    async def _step_name(self):
        """Paso 5: Nombre, Apellido y avanzar."""
        nombre = self.record.get("nombre", "")
        await self.page.wait_for_selector(
            SELECTORS["first_name"],                     # SELECTOR
            state="visible"
        )
        await self._human_type(
            SELECTORS["first_name"],                     # SELECTOR
            nombre
        )
        self._log(f"👤 Nombre ingresado: {nombre}")

        apellidos = self.record.get("apellidos", "")
        await self._human_type(
            SELECTORS["last_name"],                      # SELECTOR
            apellidos
        )
        self._log(f"👤 Apellidos ingresados: {apellidos}")
        await self._random_delay(0.5, 1)

        await self.page.click(SELECTORS["next_button"])  # SELECTOR
        self._log("➡ Avanzando al CAPTCHA...")
        await self._random_delay(3, 6)

    # ═══════════════════════════════════════════════════════════
    # RESILIENCIA: WRAPPER DE PASOS
    # ═══════════════════════════════════════════════════════════

    async def _run_step(self, step_name, step_fn, next_screen=None):
        """
        Ejecuta un paso con resiliencia.
        Si falla → pausa manual → detecta pantalla → reanuda o salta.
        Nunca crashea el contexto.
        """
        if self.ctx_id in CANCEL_REQUESTS:
            raise ValueError("CANCELLED")

        try:
            await step_fn()
            return True
        except Exception as e:
            if self.ctx_id in CANCEL_REQUESTS or str(e) == "CANCELLED":
                raise ValueError("CANCELLED")

            self._log(f"⚠ Error en '{step_name}': {type(e).__name__}: {e}", "warning")
            self._log("🔧 Resuelve en el navegador y presiona ENTER para continuar...", "warning")

            response = await await_operator_confirmation(
                self.ctx_id,
                f"step_{step_name}",
                f"  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
                f"{colorize(f'⚠ [{step_name}] fallido — resuelve y presiona ENTER...', 'warning')}\n"
            )

            if response == "cancel":
                raise ValueError("CANCELLED")

            # Detectar si el operador avanzó a la siguiente pantalla
            if next_screen:
                try:
                    await self.page.wait_for_selector(
                        next_screen, state="visible", timeout=5000
                    )
                    self._log(f"✅ Pantalla siguiente detectada — reanudando", "success")
                    return True
                except Exception:
                    # La siguiente pantalla no se detectó, pero no crasheamos
                    self._log(f"⚠ Pantalla no detectada — continuando de todos modos", "warning")
                    return True

            return True

    # ═══════════════════════════════════════════════════════════
    # ESPERA MANUAL CON DETECCIÓN DE PANTALLA
    # ═══════════════════════════════════════════════════════════

    async def _wait_for_manual_advance(self, expected_screen, screen_name="siguiente"):
        """
        Espera a que el operador resuelva algo manualmente en el navegador.
        Loop: pide ENTER → verifica si la pantalla cambió → si sí, retorna.
        Si no detecta la pantalla, vuelve a pedir ENTER.
        """
        max_attempts = 10
        for attempt in range(max_attempts):
            response = await await_operator_confirmation(
                self.ctx_id,
                f"advance_{screen_name.replace(' ', '_')}",
                f"  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
                f"{colorize(f'⏎ ENTER cuando hayas avanzado a la {screen_name}...', 'info')}\n"
            )
            if response == "cancel":
                raise ValueError("CANCELLED")

            # Verificar si la pantalla esperada está visible
            try:
                await self.page.wait_for_selector(
                    expected_screen, state="visible", timeout=5000
                )
                self._log(f"✅ {screen_name} detectada — reanudando auto-fill", "success")
                return  # ¡Éxito! El operador avanzó correctamente
            except Exception:
                self._log(f"⚠ Aún no se detecta la {screen_name} — intenta de nuevo", "warning")

        # Si después de max_attempts sigue sin detectar, continuamos de todas formas
        self._log("⚠ Continuando sin detección — el operador decidirá", "warning")

    # ═══════════════════════════════════════════════════════════
    # FLUENT UI DROPDOWN HELPER
    # ═══════════════════════════════════════════════════════════

    async def _select_fluent_dropdown(self, button_selector, value_text):
        """
        Interactúa con dropdowns Fluent UI (role="combobox"):
        1. Click en el botón para abrir el dropdown
        2. Esperar que aparezca el listbox
        3. Click en la opción con el texto deseado
        """
        # 1. Click para abrir
        await self.page.click(button_selector)                            # SELECTOR: fluent_btn
        await self._random_delay(0.3, 0.5)

        # 2. Esperar listbox visible
        await self.page.wait_for_selector(
            SELECTORS["fluent_listbox"],                                  # SELECTOR: listbox
            state="visible",
            timeout=5000
        )

        # 3. Click en la opción correcta
        option_selector = f'{SELECTORS["fluent_option"]}:has-text("{value_text}")'
        await self.page.click(option_selector)                            # SELECTOR: option
        await self._random_delay(0.3, 0.5)

    # ═══════════════════════════════════════════════════════════
    # MANEJO DE CORREO DUPLICADO
    # ═══════════════════════════════════════════════════════════

    async def _fill_email_with_retry(self, correo_separado, max_retries=5):
        """
        Ingresa solo la parte local del correo (correo_separado) en el campo.
        El dominio lo maneja el dropdown del propio Outlook.
        Si el correo ya esta registrado, reintenta con sufijo numerico.
        """
        local_part = correo_separado.split("@")[0] if "@" in correo_separado else correo_separado
        local_part = local_part.strip()

        for attempt in range(max_retries + 1):
            if attempt > 0:
                username = f"{local_part}{attempt}"
                self._log(f"Reintento {attempt}: probando {username}", "warning")
            else:
                username = local_part

            # Limpiar campo y escribir solo la parte local
            await self._human_type(SELECTORS["email_input"], username)   # SELECTOR
            self._log(f"Correo segmentado ingresado: {username}")
            await self._random_delay(0.3, 0.6)

            # Intentar seleccionar dominio outlook.com en el dropdown
            await self._select_email_domain("outlook.com")
            await self._random_delay(0.3, 0.5)

            # Click en Siguiente
            await self.page.click(SELECTORS["next_button"])              # SELECTOR
            self._log("Verificando disponibilidad...")
            await self._random_delay(1.5, 2.5)

            # Verificar si fue aceptado
            if not await self._check_email_taken():
                # Leer el dominio real seleccionado en el dropdown
                selected_domain = await self._read_selected_domain()
                if not selected_domain:
                    selected_domain = "outlook.com"
                correo_final = f"{username}@{selected_domain}"
                if attempt > 0:
                    self._log(f"Correo disponible: {correo_final}", "success")
                else:
                    self._log(f"Correo registrado: {correo_final}")
                return correo_final

        # Todos los reintentos fallaron - manual
        self._log("Todos los reintentos fallaron - resuelve manualmente", "warning")

        response = await await_operator_confirmation(
            self.ctx_id,
            "email_taken",
            f"\n  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
            f"{colorize('Correo no disponible - modifica en el navegador y presiona ENTER', 'warning')}\n"
        )
        if response == "cancel":
            raise ValueError("CANCELLED")

        # Leer el correo REAL que el operador escribio en el navegador
        correo_real = await self._read_current_email()
        if correo_real:
            if "@" not in correo_real:
                selected_domain = await self._read_selected_domain()
                if not selected_domain:
                    selected_domain = "outlook.com"
                correo_real = f"{correo_real}@{selected_domain}"
            self._log(f"Correo actualizado por operador: {correo_real}", "success")
            return correo_real

        # Ultimo recurso
        selected_domain = await self._read_selected_domain()
        if not selected_domain:
            selected_domain = "outlook.com"
        return f"{local_part}@{selected_domain}"

    async def _check_email_taken(self):
        """Verifica si Outlook muestra error de correo ya registrado."""
        try:
            error_el = await self.page.wait_for_selector(
                SELECTORS["email_error"],                                # SELECTOR
                state="visible", timeout=3000
            )
            if error_el:
                text = await error_el.inner_text()
                for taken in SELECTORS["email_taken_texts"]:
                    if taken.lower() in text.lower():
                        self._log(f"📛 Correo ya registrado: {text.strip()}", "warning")
                        return True
                self._log(f"⚠ Error detectado: {text.strip()}", "warning")
                return True
        except Exception:
            pass
        return False

    # ═══════════════════════════════════════════════════════════
    # LECTURA DE CORREO REAL DESDE EL NAVEGADOR
    # ═══════════════════════════════════════════════════════════

    async def _read_current_email(self):
        """
        Lee el valor actual del campo de email desde el navegador.
        Util cuando el operador cambia manualmente el correo.
        """
        try:
            email_el = await self.page.query_selector(SELECTORS["email_input"])  # SELECTOR
            if email_el:
                value = await email_el.input_value()
                return value.strip() if value else None
        except Exception:
            pass
        return None

    # ═══════════════════════════════════════════════════════════
    # SELECCION Y LECTURA DE DOMINIO EN EL DROPDOWN
    # ═══════════════════════════════════════════════════════════

    async def _select_email_domain(self, target_domain="outlook.com"):
        """
        Intenta cambiar el dropdown de dominio de Outlook al valor deseado.
        Selectores conocidos: #LiveDomainBox, select[name='LiveDomainBox'].
        Si no existe el dropdown (formulario sin segmentar), no hace nada.
        """
        domain_selectors = [
            "select#LiveDomainBox",
            "select[name='LiveDomainBox']",
            "select[id*='omain']",
            "select[id*='domain']",
        ]
        for selector in domain_selectors:
            try:
                el = await self.page.query_selector(selector)
                if el:
                    # Intentar seleccionar por value exacto
                    try:
                        await self.page.select_option(selector, value=target_domain)
                        self._log(f"Dominio seleccionado: @{target_domain}")
                        return True
                    except Exception:
                        pass
                    # Intentar por label con @
                    try:
                        await self.page.select_option(selector, label=f"@{target_domain}")
                        self._log(f"Dominio seleccionado por label: @{target_domain}")
                        return True
                    except Exception:
                        pass
                    # Intentar seleccion por indice 0 (generalmente outlook.com)
                    try:
                        await self.page.select_option(selector, index=0)
                        self._log("Dominio seleccionado por indice 0")
                        return True
                    except Exception:
                        pass
            except Exception:
                continue
        return False

    async def _read_selected_domain(self):
        """
        Lee el dominio actualmente seleccionado en el dropdown de Outlook.
        Retorna el valor sin @, ej: 'outlook.com' o 'outlook.es'.
        Si no existe el dropdown, retorna None.
        """
        domain_selectors = [
            "select#LiveDomainBox",
            "select[name='LiveDomainBox']",
            "select[id*='omain']",
            "select[id*='domain']",
        ]
        for selector in domain_selectors:
            try:
                el = await self.page.query_selector(selector)
                if el:
                    val = await el.input_value()
                    if val:
                        # Limpiar: quitar @ inicial si existe y espacios
                        clean = val.strip().lstrip("@").strip()
                        if "." in clean:
                            return clean
            except Exception:
                continue
        return None

    # ═══════════════════════════════════════════════════════════
    # POST-CAPTCHA
    # ═══════════════════════════════════════════════════════════

    async def _handle_post_captcha(self):
        """Maneja pasos adicionales después del CAPTCHA."""
        try:
            no_btn = await self.page.wait_for_selector(
                SELECTORS["decline_session"],                            # SELECTOR
                timeout=10000
            )
            if no_btn:
                await no_btn.click()
                self._log("📋 Rechazada la persistencia de sesión")
                await self._random_delay(1, 2)
        except Exception:
            pass

    async def _scrape_current_email_from_page(self):
        """Intenta extraer la dirección de correo real desde cualquier elemento visible en el DOM."""
        try:
            js_code = r"""
            () => {
                // 1. Buscar en elementos de identidad comunes en signup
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
                
                // 2. Buscar en todo el body
                const bodyText = document.body.innerText || '';
                const matches = bodyText.match(/[a-zA-Z0-9._%+-]+@outlook\.(com|es|cl|com\.mx|es\.co)/gi);
                if (matches && matches.length > 0) {
                    return matches[0].trim();
                }
                
                return null;
            }
            """
            email = await self.page.evaluate(js_code)
            if email:
                return email.strip()
        except Exception as e:
            self._log(f"⚠ Error al escrapear correo actual: {e}", "dim")
        return None

    async def _verify_and_scrape_before_captcha(self):
        """
        Verifica bloqueos, extrae el correo real (.es/.com), e intenta resolver
        el CAPTCHA de Arkose Labs automáticamente con 2captcha.
        
        Returns:
            bool: True si el CAPTCHA fue resuelto automáticamente, False si queda pendiente.
        """
        self._log("🔍 Analizando pantalla post-datos de Outlook...")
        await self._random_delay(2.0, 4.0)
        
        # 1. Comprobar si hay un bloqueo de cuenta
        if await self._check_account_creation_blocked():
            self._log("❌ [BLOQUEO DETECTADO] Microsoft ha bloqueado la creación de cuentas en esta IP.", "error")
            await await_operator_confirmation(
                self.ctx_id,
                "account_blocked_pre_captcha",
                f"  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
                f"{colorize('📛 Creación bloqueada por Microsoft. Cambia de IP o proxy y presiona ENTER para continuar...', 'error')}\n"
            )
            if await self._check_account_creation_blocked():
                self._log("⚠ Sigue apareciendo mensaje de bloqueo. Continuando bajo propio riesgo...", "warning")

        # 2. Extraer el correo REAL que Outlook asignó (puede ser .com o .es)
        self._log("🧩 Buscando CAPTCHA y extrayendo correo real...")
        scraped_email = await self._scrape_current_email_from_page()
        if scraped_email:
            self._correo_final = scraped_email
            self.record["correo_creado"] = scraped_email
            self.record["correo"] = scraped_email
            self._log(f"🎯 Correo real verificado: {scraped_email}", "success")
        else:
            self._log("⚠ No se pudo leer el correo de la UI. Se mantendrá el sugerido.", "warning")

        # 3. Detectar si el CAPTCHA está en pantalla
        captcha_found = await self._detect_captcha_presence()
        
        if not captcha_found:
            self._log("ℹ CAPTCHA no detectado visualmente. Quizás ya pasamos o está cargando.", "info")
            await self._random_delay(3.0, 5.0)
            captcha_found = await self._detect_captcha_presence()



        # ─── 4. Intentar resolver automáticamente ───
        api_key = SYSTEM_CONFIG.get("two_captcha_api_key", "").strip()
        
        if captcha_found:
            # Preguntar al usuario si desea intentar resolver automáticamente con 2Captcha o si prefiere manual directo
            response = await await_operator_confirmation(
                self.ctx_id,
                "resolve_captcha_choice",
                f"  [{colorize(f'Contexto {self.ctx_id}', 'bold')}] "
                f"{colorize('🧩 CAPTCHA detectado. ¿Intentar resolver automáticamente con 2Captcha? (s/n/cancel): ', 'info')}"
            )
            
            if response == "cancel" or self.ctx_id in CANCEL_REQUESTS:
                raise ValueError("CANCELLED")
                
            use_2captcha = str(response).strip().lower() in ("s", "y", "yes", "si", "auto_completed", "")
            
            # 1. Intentar resolver prioritariamente con la API de 2Captcha
            if use_2captcha and api_key:
                self._log("🤖 API key de 2captcha detectada. Intentando resolución automática con la API de 2Captcha...", "info")
                solved = await self._solve_funcaptcha_with_2captcha()
                if solved:
                    return True
                self._log("⚠ 2Captcha no pudo resolver el captcha. Intentando plan de contingencia secundario...", "warning")
            elif use_2captcha and not api_key:
                self._log("🛡️ Sin API key de 2captcha. No se puede realizar la resolución automática por API.", "warning")
            else:
                self._log("⏭ Operador decidió omitir resolución por API (2Captcha).", "warning")

            # 2. Plan de contingencia secundario: si es un captcha de presión (hsprotect), intentar simulación biométrica
            is_hsprotect = False
            for f in self.page.frames:
                if "hsprotect.net" in f.url:
                    is_hsprotect = True
                    break
                    
            if is_hsprotect:
                self._log("👆 Captcha 'Mantener pulsado' de hsprotect detectado. Iniciando simulación biométrica de presión de ratón...", "success")
                solved_press = await self._solve_press_and_hold_captcha()
                if solved_press:
                    return True
        
        elif api_key and not captcha_found:
            self._log("ℹ No se detectó CAPTCHA pero hay API key. ¿Ya se resolvió solo?", "info")
            # Verificar si ya pasamos el captcha (la página cambió)
            await self._random_delay(2.0, 3.0)
            if await self._check_post_captcha_success():
                return True

        return False

    async def _detect_captcha_presence(self):
        """Detecta si hay un iframe de Arkose Labs / FunCaptcha visible en la página."""
        captcha_selectors = [
            SELECTORS["screen_captcha"],
            '#enforcementFrame',
            'iframe[src*="hsprotect.net"]',
            'iframe[data-testid="humanCaptchaIframe"]',
            'iframe[src*="arkoselabs"]',
            'iframe[title*="captcha"]',
            'iframe[src*="funcaptcha"]',
            'iframe[title*="Desafío"]',
            'iframe[title*="comprobación"]',
            'iframe[data-e2e="enforcement-frame"]',
            '#human',
        ]
        for sel in captcha_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    return True
            except Exception:
                continue
        return False

    async def _check_post_captcha_success(self):
        """Verifica si ya pasamos el CAPTCHA (la página muestra inbox o post-signup)."""
        try:
            url = self.page.url
            # Si la URL cambió a la bandeja de entrada o a un paso post-captcha
            if any(x in url for x in ["outlook.live.com/mail", "outlook.office.com", "account.live.com"]):
                self._log("✅ ¡Cuenta creada con éxito! La bandeja de entrada está abierta.", "success")
                return True
            # Buscar el botón de declinar sesión (indica que ya pasamos)
            decline = await self.page.query_selector(SELECTORS["decline_session"])
            if decline and await decline.is_visible():
                self._log("✅ Post-CAPTCHA detectado (botón de sesión visible). Cuenta creada.", "success")
                await self._handle_post_captcha()
                return True
        except Exception:
            pass
        return False

    # ═══════════════════════════════════════════════════════════
    # SOLVER DE FUNCAPTCHA CON 2CAPTCHA
    # ═══════════════════════════════════════════════════════════

    async def _solve_funcaptcha_with_2captcha(self):
        """
        Resuelve el FunCaptcha de Microsoft (Arkose Labs) usando la API de 2captcha.
        
        Flujo:
        1. Extraer la URL actual + PublicKey de Arkose
        2. Enviar tarea FunCaptchaTaskProxyless a 2captcha
        3. Polling hasta obtener token (~30-120 segundos)
        4. Inyectar token en la página via JavaScript/callback
        5. Verificar que Microsoft aceptó la solución
        
        Returns:
            bool: True si el captcha fue resuelto exitosamente.
        """
        api_key = SYSTEM_CONFIG.get("two_captcha_api_key", "").strip()
        if not api_key:
            return False

        page_url = self.page.url
        public_key = SYSTEM_CONFIG.get("arkose_public_key", "B7D8911C-5CC8-A9A3-35B0-554ACEE604DA")
        max_wait = SYSTEM_CONFIG.get("captcha_max_wait", 120)
        poll_interval = SYSTEM_CONFIG.get("captcha_poll_interval", 5)

        # ─── 1. Extraer el subdomain de Arkose/hsprotect desde el iframe con polling de inicialización ───
        self._log("⏳ Esperando que el contenedor del captcha de Arkose/hsprotect se inicialice...", "info")
        arkose_subdomain = "client-api.arkoselabs.com"
        iframe_src = None
        blob_data = None
        
        # Hacemos polling e investigamos la lista de frames activos en el navegador para hsprotect/Arkose
        for attempt in range(6):  # 6 intentos x 3s = 18s máximo
            for f in self.page.frames:
                url = f.url
                if "hsprotect.net" in url or "arkoselabs" in url or "funcaptcha" in url:
                    iframe_src = url
                    import re
                    match = re.search(r'data=([^&]+)', url)
                    if match:
                        try:
                            import urllib.parse
                            blob_data = urllib.parse.unquote(match.group(1))
                        except Exception:
                            pass
                    break
            if iframe_src and blob_data:
                break
            await asyncio.sleep(3.0)

        # Fallback de búsqueda en el DOM principal
        if not iframe_src:
            try:
                iframe_src = await self.page.evaluate("""
                    () => {
                        const frames = document.querySelectorAll(
                            'iframe[src*="hsprotect.net"], iframe[src*="arkoselabs"], iframe[src*="funcaptcha"], iframe[data-testid="humanCaptchaIframe"]'
                        );
                        for (const f of frames) {
                            const src = f.getAttribute('src') || '';
                            if (src) return src;
                        }
                        return null;
                    }
                """)
            except Exception:
                pass

        if iframe_src:
            try:
                import re
                match = re.search(r'https?://([^/]+)', iframe_src)
                if match:
                    arkose_subdomain = match.group(1)
                    self._log(f"🔗 Subdomain de captcha detectado: {arkose_subdomain}", "dim")
                
                if not blob_data:
                    match_blob = re.search(r'data=([^&]+)', iframe_src)
                    if match_blob:
                        import urllib.parse
                        blob_data = urllib.parse.unquote(match_blob.group(1))
            except Exception:
                pass

        # ─── 2. Extraer el data-callback (si existe) para la inyección posterior ───
        if not blob_data:
            try:
                blob_data = await self.page.evaluate("""
                    () => {
                        const frames = document.querySelectorAll(
                            'iframe[src*="hsprotect.net"], iframe[src*="arkoselabs"], iframe[src*="funcaptcha"]'
                        );
                        for (const f of frames) {
                            const src = f.getAttribute('src') || '';
                            const match = src.match(/data=([^&]+)/);
                            if (match) return decodeURIComponent(match[1]);
                        }
                        return null;
                    }
                """)
            except Exception:
                pass

        if blob_data:
            self._log(f"📦 Blob de datos de captcha detectado: {blob_data[:30]}...", "dim")

        # ─── 3. Crear tarea en 2captcha ───
        self._log(f"🤖 Enviando FunCaptcha a 2captcha (publicKey: {public_key[:12]}...)...", "info")
        
        loop = asyncio.get_running_loop()
        task_id = await loop.run_in_executor(
            None,
            lambda: _create_2captcha_funcaptcha_task(
                api_key, public_key, page_url, arkose_subdomain, blob_data
            )
        )
        
        if not task_id:
            self._log("❌ Error al crear la tarea en 2captcha. ¿API key válida?", "error")
            return False
        
        self._log(f"⏳ Tarea enviada a 2captcha (ID: {task_id}). Esperando resolución (máx. {max_wait}s)...", "info")

        # ─── 4. Polling para obtener el token ───
        token = await loop.run_in_executor(
            None,
            lambda: _poll_2captcha_result(api_key, task_id, max_wait, poll_interval)
        )
        
        if not token:
            self._log("❌ 2captcha no pudo resolver el captcha en tiempo o falló.", "error")
            return False
        
        self._log(f"✅ Token de captcha recibido ({len(token)} caracteres). Inyectando...", "success")

        # ─── 5. Inyectar el token en la página ───
        injected = await self._inject_arkose_token(token)
        if not injected:
            self._log("⚠ No se pudo inyectar el token vía JS. Intentando método alternativo...", "warning")
        
        # Esperar a que Microsoft procese
        await self._random_delay(3.0, 5.0)

        # ─── 6. Verificar resultado ───
        # Verificar si la página avanzó (post-captcha)
        if await self._check_post_captcha_success():
            return True
        
        # Si no avanzó, puede que necesite un click en submit
        try:
            submit = await self.page.query_selector(
                '#iSignupAction, #nextButton, button[type="submit"]'
            )
            if submit and await submit.is_visible():
                await submit.click()
                self._log("▶ Click en submit post-captcha", "info")
                await self._random_delay(4.0, 6.0)
                if await self._check_post_captcha_success():
                    return True
        except Exception:
            pass

        # Si aún no avanzó, quizá el token fue rechazado
        self._log("⚠ El token fue inyectado pero Microsoft no avanzó. Puede requerir resolución manual.", "warning")
        return False

    async def _inject_arkose_token(self, token):
        """
        Inyecta el token resuelto de Arkose Labs en la página.
        Usa múltiples métodos de fallback para maximizar la probabilidad de éxito.
        """
        try:
            result = await self.page.evaluate("""
                (token) => {
                    let success = false;
                    
                    // Método 1: Callback global de Arkose (ArkoseEnforcement)
                    if (typeof window.ArkoseEnforcement !== 'undefined') {
                        try {
                            if (window.ArkoseEnforcement.setConfig) {
                                window.ArkoseEnforcement.setConfig({ data: { token: token } });
                                success = true;
                            }
                        } catch(e) {}
                    }
                    
                    // Método 2: Variable global arkoseToken
                    if (typeof window.arkoseToken !== 'undefined' || true) {
                        window.arkoseToken = token;
                        success = true;
                    }
                    
                    // Método 3: Campo hidden de la sesión de Arkose
                    const hiddenFields = document.querySelectorAll(
                        'input[type="hidden"]'
                    );
                    hiddenFields.forEach(field => {
                        const name = (field.name || '').toLowerCase();
                        const id = (field.id || '').toLowerCase();
                        if (name.includes('token') || name.includes('captcha') ||
                            name.includes('arkose') || name.includes('enforcement') ||
                            id.includes('token') || id.includes('captcha') ||
                            id.includes('arkose') || id.includes('enforcement') ||
                            name === 'hpgact' || name === 'hiptoken') {
                            field.value = token;
                            success = true;
                        }
                    });
                    
                    // Método 4: Buscar el campo HIP (Human Interactive Proof) de Microsoft
                    const hipFields = document.querySelectorAll(
                        '#hipTokenInput, input[name="hipToken"], ' +
                        'input[name="HipToken"], input[name="enforcement_token"]'
                    );
                    hipFields.forEach(f => { f.value = token; success = true; });
                    
                    // Método 5: PostMessage al iframe de Arkose
                    const frames = document.querySelectorAll(
                        'iframe[src*="arkoselabs"], iframe[src*="funcaptcha"]'
                    );
                    frames.forEach(f => {
                        try {
                            f.contentWindow.postMessage(JSON.stringify({
                                eventId: 'challenge-complete',
                                payload: { sessionToken: token }
                            }), '*');
                            success = true;
                        } catch(e) {}
                    });
                    
                    // Método 6: Disparar evento custom que Microsoft podría escuchar
                    try {
                        window.dispatchEvent(new CustomEvent('arkose-token-received', {
                            detail: { token: token }
                        }));
                    } catch(e) {}
                    
                    return success;
                }
            """, token)
            
            if result:
                self._log("💉 Token de Arkose inyectado exitosamente en la página", "success")
            return result
        except Exception as e:
            self._log(f"⚠ Error al inyectar token: {e}", "warning")
            return False

    # ═══════════════════════════════════════════════════════════
    # UTILIDADES
    # ═══════════════════════════════════════════════════════════

    def _generate_random_birthday(self):
        """Genera fecha de nacimiento aleatoria (20-70 años)."""
        min_age, max_age = SYSTEM_CONFIG["age_range"]
        year = datetime.now().year - random.randint(min_age, max_age)
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        return year, month, day

    async def _random_delay(self, min_sec, max_sec):
        """Espera aleatoria para simular comportamiento humano."""
        await asyncio.sleep(random.uniform(min_sec, max_sec))

    async def _human_type(self, selector: str, text: str):
        """Escribe texto carácter por carácter simulando velocidad humana."""
        await self.page.click(selector)
        await asyncio.sleep(random.uniform(0.3, 0.6))
        await self.page.fill(selector, "")
        for char in text:
            await self.page.keyboard.type(char)
            await asyncio.sleep(random.uniform(0.06, 0.19))
        await asyncio.sleep(random.uniform(0.2, 0.5))

    def _log(self, message, level="info"):
        """Imprime mensaje con identificador de contexto."""
        prefix = colorize(f"[Contexto {self.ctx_id}]", "bold")
        print(f"  {prefix} {colorize(message, level)}")

    async def _solve_press_and_hold_captcha(self):
        """
        Detecta y resuelve de forma automática el captcha de tipo 'Mantén presionado el botón'
        (hsprotect / Press & Hold / shadow-root closed) simulando la presión del ratón en Playwright,
        buscando de manera recursiva en todos los frames del contexto del navegador para saltar shadow DOMs cerrados.
        """
        self._log("🔍 Buscando el botón real de 'Mantener pulsado' en todos los frames del navegador...", "info")
        
        target_frame = None
        button = None
        
        # Intentar localizar el frame y el botón mediante un barrido inteligente de todos los frames activos
        # Damos hasta 5 intentos de 2 segundos para dar tiempo a que los frames internos se descarguen e inicialicen
        for attempt in range(5):
            for f in self.page.frames:
                try:
                    # Selectores del botón real de hsprotect (incluye aria-label en español e inglés y selectores genéricos)
                    selectors = [
                        'a[role="button"][aria-label*="pulsado"]',
                        'a[role="button"][aria-label*="Pulsar"]',
                        'div[role="button"][aria-label*="pulsado"]',
                        'div[role="button"][aria-label*="Pulsar"]',
                        '[aria-label*="Pulsar y mantener pulsado"]',
                        '[aria-label*="Pulsar y mantener pulsado Desafío humano"]',
                        'a:has-text("Pulsar y mantener pulsado")',
                        'div:has-text("Pulsar y mantener pulsado")',
                        'a:has-text("pulsar")',
                        'div:has-text("pulsar")',
                        'button',
                        'a[role="button"]',
                        'div[role="button"]'
                    ]
                    for sel in selectors:
                        el = await f.query_selector(sel)
                        if el and await el.is_visible():
                            # Comprobar que el texto o aria-label coincida con pulsar/pulsado/hold/presionar/challenge
                            label = await el.get_attribute("aria-label") or ""
                            text = await el.inner_text() or ""
                            combined = (label + " " + text).lower()
                            if any(w in combined for w in ["pulsar", "pulsado", "hold", "presion", "presiona", "challenge"]):
                                button = el
                                target_frame = f
                                self._log(f"🎯 Botón de presión física detectado dentro del Frame: {f.url[:60]}...", "success")
                                break
                    if button:
                        break
                except Exception:
                    continue
            if button:
                break
            await asyncio.sleep(2.0)

        if not button or not target_frame:
            self._log("ℹ No se detectó visualmente el botón de 'Mantener pulsado' en ningún frame de la página.", "info")
            return False

        # Realizar la presión prolongada
        try:
            self._log("👆 ¡Botón real localizado! Iniciando simulación de presión prolongada (Mouse Down)...", "success")
            await button.scroll_into_view_if_needed()
            
            # Hover para posicionar el ratón sobre el botón en la pantalla
            await button.hover()
            await asyncio.sleep(0.5)
            
            # Presionar el botón izquierdo
            await self.page.mouse.down()
            
            # Mantener presionado durante 10-12 segundos o hasta que desaparezca
            self._log("⏳ Manteniendo presionado el botón...", "info")
            for i in range(12):
                await asyncio.sleep(1.0)
                try:
                    # Si el botón ya no está visible o el frame se destruyó, soltamos antes
                    still_visible = await button.is_visible()
                    if not still_visible:
                        self._log("✨ El botón desapareció. Soltando...", "success")
                        break
                except Exception:
                    break
            
            # Soltar el botón izquierdo
            await self.page.mouse.up()
            self._log("👋 Botón soltado.", "info")
            await asyncio.sleep(4.0)
            
            # Verificar si pasamos el captcha
            if await self._check_post_captcha_success():
                self._log("✅ ¡Bypass de 'Mantener pulsado' (hsprotect) exitoso!", "success")
                return True
                
        except Exception as e:
            self._log(f"⚠ Error durante la simulación de presión: {e}", "warning")
            try:
                await self.page.mouse.up()
            except Exception:
                pass
                
        return False

    async def verify_wta_email(self):
        """
        Navega a la bandeja de entrada de Outlook, espera a que llegue el correo de verificación
        de World Travel Awards, abre el correo, extrae el enlace de verificación y lo activa.
        """
        self._log("📧 Iniciando verificación automática de correo para World Travel Awards...", "info")
        
        # 1. Navegar a la bandeja de entrada
        try:
            current_url = self.page.url
            if "outlook.live.com/mail" not in current_url:
                self._log("📨 Navegando a la bandeja de entrada de Outlook...", "info")
                await self.page.goto("https://outlook.live.com/mail/0/inbox", wait_until="domcontentloaded", timeout=45000)
            else:
                self._log("📨 Ya estamos en Outlook, navegando a bandeja de entrada...", "info")
                await self.page.goto("https://outlook.live.com/mail/0/inbox", wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(5.0)
        except Exception as e:
            self._log(f"⚠ Error al navegar a la bandeja de entrada: {e}. Intentando continuar...", "warning")

        # 2. Esperar a que el listado de correos esté disponible
        try:
            await self.page.wait_for_selector('div[role="listbox"], div[role="option"], div[role="row"]', timeout=30000)
        except Exception:
            self._log("⚠ No se cargó el listado de correos en 30s. Recargando...", "warning")
            try:
                await self.page.reload(wait_until="domcontentloaded")
                await asyncio.sleep(5.0)
            except Exception:
                pass

        # 3. Buscar el correo de WTA de forma proactiva con refrescos
        self._log("⏳ Esperando que llegue el correo de World Travel Awards (máx. 90s)...", "info")
        email_found = False
        
        # Selectores de correos en la lista de Outlook
        selectors = [
            'div[role="option"]:has-text("World Travel Awards")',
            'div[role="row"]:has-text("World Travel Awards")',
            '[aria-label*="World Travel Awards"]',
            'span:has-text("World Travel Awards")',
            'div[role="option"]:has-text("verification")',
            'div[role="row"]:has-text("verification")'
        ]
        
        for attempt in range(18):  # 18 intentos x 5s = 90s
            for sel in selectors:
                try:
                    mail_item = await self.page.query_selector(sel)
                    if mail_item and await mail_item.is_visible():
                        self._log("✉ ¡Correo de WTA detectado en la lista! Haciendo clic para abrir...", "success")
                        await mail_item.click()
                        email_found = True
                        break
                except Exception:
                    continue
            
            if email_found:
                break
                
            # Si no ha llegado, recargar cada 4 intentos para forzar refresco del listado
            if attempt > 0 and attempt % 4 == 0:
                self._log("🔄 Forzando recarga de Outlook para refrescar bandeja de entrada...", "info")
                try:
                    await self.page.reload(wait_until="domcontentloaded")
                    await asyncio.sleep(5.0)
                except Exception:
                    pass
            else:
                await asyncio.sleep(5.0)

        if not email_found:
            self._log("❌ No se encontró ningún correo de World Travel Awards en 90 segundos.", "error")
            return False

        await asyncio.sleep(3.0)  # Esperar a que cargue el correo

        # 4. Buscar el cuerpo del mensaje y extraer el enlace de verificación
        self._log("🔍 Analizando el contenido del correo para extraer el enlace...", "info")
        try:
            # Esperar a que el cuerpo del correo sea visible
            await self.page.wait_for_selector('div[role="document"], div[aria-label="Cuerpo del mensaje"], .ReadingPane', timeout=15000)
        except Exception:
            pass

        # Evaluar el DOM del correo para encontrar el enlace de verificación de WTA
        verification_url = await self.page.evaluate("""
            () => {
                const links = Array.from(document.querySelectorAll('a'));
                for (const l of links) {
                    const href = l.href || '';
                    if (href.includes('worldtravelawards.com') && 
                        (href.includes('verify') || href.includes('activate') || href.includes('confirm') || href.includes('register'))) {
                        return href;
                    }
                }
                // Si no tiene href, buscar por texto visible
                for (const l of links) {
                    const text = (l.textContent || '').toLowerCase();
                    if (text.includes('verify') || text.includes('verificar') || text.includes('activar') || text.includes('confirmar')) {
                        return l.href || null;
                    }
                }
                return null;
            }
        """)

        if not verification_url:
            self._log("❌ No se encontró el enlace de verificación de WTA en el correo.", "error")
            return False

        self._log(f"🎯 Enlace de verificación encontrado: {verification_url}", "success")

        # 5. Cargar el enlace en una pestaña nueva para verificar
        try:
            self._log("🌍 Navegando al enlace de verificación en pestaña temporal...", "info")
            verify_page = await self.page.context.new_page()
            await verify_page.goto(verification_url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(6.0)  # Dar tiempo a que registre la verificación

            # Verificar si la página muestra mensajes de éxito
            content = await verify_page.content()
            content_lower = content.lower()
            
            success_keywords = ["verified", "exitosamente", "success", "thank you", "gracias", "confirmado", "confirmed", "activado", "activated"]
            verified = any(kw in content_lower for kw in success_keywords)
            
            if verified:
                self._log("✅ ¡Tu cuenta de World Travel Awards ha sido VERIFICADA con éxito de forma automática!", "success")
                await verify_page.close()
                return True
            else:
                self._log("⚠ El enlace cargó, pero no se pudo confirmar la verificación de forma inequívoca en la respuesta de la web.", "warning")
                await verify_page.close()
                return True  # Retornamos True ya que navegó al enlace
                
        except Exception as e:
            self._log(f"❌ Error al procesar el enlace de verificación: {e}", "error")
            
        return False



# ═══════════════════════════════════════════════════════════════
# FUNCIONES HELPER PARA 2CAPTCHA (FUERA DE LA CLASE)
# ═══════════════════════════════════════════════════════════════

def _create_2captcha_funcaptcha_task(api_key, public_key, page_url, subdomain=None, blob_data=None):
    """
    Crea una tarea FunCaptchaTaskProxyless en 2captcha.
    
    Args:
        api_key: API key de 2captcha
        public_key: PublicKey de Arkose Labs (fijo para Microsoft)
        page_url: URL de la página donde está el captcha
        subdomain: Subdomain del API JS de Arkose (ej: client-api.arkoselabs.com)
        blob_data: Datos blob opcionales extraídos del iframe
    
    Returns:
        int or None: Task ID si fue creado exitosamente
    """
    import urllib.request
    import json
    
    task = {
        "type": "FunCaptchaTaskProxyless",
        "websiteURL": page_url,
        "websitePublicKey": public_key,
    }
    
    if subdomain:
        task["funcaptchaApiJSSubdomain"] = subdomain
    if blob_data:
        task["data"] = json.dumps({"blob": blob_data})
    
    payload = json.dumps({
        "clientKey": api_key,
        "task": task
    }).encode("utf-8")
    
    req = urllib.request.Request(
        "https://api.2captcha.com/createTask",
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
            if data.get("errorId") == 0:
                task_id = data.get("taskId")
                print(f"  [2captcha] ✅ Tarea creada exitosamente (ID: {task_id})")
                return task_id
            else:
                error_code = data.get("errorCode", "?")
                error_desc = data.get("errorDescription", "Error desconocido")
                print(f"  [2captcha] ❌ Error al crear tarea: {error_code} — {error_desc}")
    except Exception as e:
        print(f"  [2captcha] ❌ Error de red al crear tarea: {e}")
    
    return None


def _poll_2captcha_result(api_key, task_id, max_wait=120, interval=5):
    """
    Hace polling a 2captcha hasta obtener el resultado de la tarea.
    
    Args:
        api_key: API key de 2captcha
        task_id: ID de la tarea creada
        max_wait: Segundos máximos de espera
        interval: Segundos entre cada consulta
    
    Returns:
        str or None: Token de solución si fue resuelto exitosamente
    """
    import urllib.request
    import json
    import time
    
    # Espera inicial obligatoria (2captcha recomienda 15-20s antes de consultar)
    initial_wait = min(15, max_wait // 2)
    print(f"  [2captcha] ⏳ Esperando {initial_wait}s antes de consultar resultado...")
    time.sleep(initial_wait)
    elapsed = initial_wait
    
    payload = json.dumps({
        "clientKey": api_key,
        "taskId": task_id
    }).encode("utf-8")
    
    attempt = 0
    while elapsed < max_wait:
        attempt += 1
        req = urllib.request.Request(
            "https://api.2captcha.com/getTaskResult",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode())
                status = data.get("status")
                
                if status == "ready":
                    solution = data.get("solution", {})
                    token = solution.get("token")
                    if token:
                        print(f"  [2captcha] ✅ ¡Captcha resuelto! Token recibido ({len(token)} chars)")
                        return token
                    else:
                        print(f"  [2captcha] ⚠ Status=ready pero sin token en la respuesta")
                        return None
                        
                elif data.get("errorId") and data.get("errorId") != 0:
                    error_code = data.get("errorCode", "?")
                    error_desc = data.get("errorDescription", "?")
                    print(f"  [2captcha] ❌ Error permanente: {error_code} — {error_desc}")
                    return None
                else:
                    remaining = max_wait - elapsed
                    print(f"  [2captcha] ⏳ Procesando... (intento {attempt}, ~{remaining}s restantes)")
                    
        except Exception as e:
            print(f"  [2captcha] ⚠ Error de red en polling (intento {attempt}): {e}")
        
        time.sleep(interval)
        elapsed += interval
    
    print(f"  [2captcha] ❌ Timeout: no se obtuvo resultado en {max_wait}s")
    return None
