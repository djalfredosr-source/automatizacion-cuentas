"""
╔══════════════════════════════════════════════════════════════╗
║     🛡️ BROWSER MANAGER — Undetected Chrome + Stealth Full   ║
║     undetected-chromedriver · Selenium · Anti-Detección      ║
║     Movimiento humano · Typing humano · Timezone · UA real   ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import json
import random
import time
import tempfile
import threading

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC

from src.config import colorize

# ═══════════════════════════════════════════════════════════════
# LOCK GLOBAL PARA CREACIÓN SERIALIZADA DE DRIVERS
# UC tiene condiciones de carrera si se crean varios drivers en
# paralelo exactamente al mismo tiempo.
# ═══════════════════════════════════════════════════════════════
_driver_creation_lock = threading.Lock()

# ═══════════════════════════════════════════════════════════════
# POOLS DE VALORES ALEATORIOS PARA ANTI-FINGERPRINTING
# ═══════════════════════════════════════════════════════════════

REAL_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
]

SCREEN_RESOLUTIONS = [
    (1366, 768),
    (1920, 1080),
    (1536, 864),
    (1440, 900),
    (1280, 720),
    (1600, 900),
    (1280, 800),
]

COUNTRY_TIMEZONES = {
    "France":         "Europe/Paris",
    "Germany":        "Europe/Berlin",
    "Netherlands":    "Europe/Amsterdam",
    "Spain":          "Europe/Madrid",
    "United Kingdom": "Europe/London",
    "Italy":          "Europe/Rome",
    "Sweden":         "Europe/Stockholm",
    "Switzerland":    "Europe/Zurich",
    "Romania":        "Europe/Bucharest",
    "Belgium":        "Europe/Brussels",
    "Poland":         "Europe/Warsaw",
    "Czech Republic": "Europe/Prague",
    "Denmark":        "Europe/Copenhagen",
    "Norway":         "Europe/Oslo",
    "Austria":        "Europe/Vienna",
    "Portugal":       "Europe/Lisbon",
    "Ireland":        "Europe/Dublin",
    "Finland":        "Europe/Helsinki",
    "Hungary":        "Europe/Budapest",
}


# ═══════════════════════════════════════════════════════════════
# EXTENSIÓN CHROME PARA PROXY CON AUTENTICACIÓN
# ═══════════════════════════════════════════════════════════════

def create_proxy_extension(proxy, temp_dir):
    """Genera extensión Chrome para autenticar proxy residencial."""
    ext_dir = os.path.join(temp_dir, "proxy_ext")
    os.makedirs(ext_dir, exist_ok=True)

    manifest = {
        "version": "1.0.0",
        "manifest_version": 2,
        "name": "Proxy Auto-Auth",
        "permissions": [
            "proxy", "tabs", "unlimitedStorage", "storage",
            "<all_urls>", "webRequest", "webRequestBlocking"
        ],
        "background": {"scripts": ["background.js"]},
        "minimum_chrome_version": "22.0.0"
    }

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
chrome.proxy.settings.set({{value: config, scope: "regular"}}, function() {{}});
chrome.webRequest.onAuthRequired.addListener(
    function(details) {{
        return {{
            authCredentials: {{
                username: "{proxy.get('login', '')}",
                password: "{proxy.get('password', '')}"
            }}
        }};
    }},
    {{urls: ["<all_urls>"]}},
    ['blocking']
);
"""
    with open(os.path.join(ext_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=4)
    with open(os.path.join(ext_dir, "background.js"), "w", encoding="utf-8") as f:
        f.write(bg_content)

    return ext_dir


# ═══════════════════════════════════════════════════════════════
# FÁBRICA DE DRIVER UC CON STEALTH COMPLETO
# ═══════════════════════════════════════════════════════════════

def create_uc_driver(proxy=None, headless=False, country=None):
    """
    Crea un Chrome Undetected con todas las medidas anti-detección:
    - navigator.webdriver = undefined
    - User-agent real de Chrome aleatorio
    - Resolución de pantalla aleatoria
    - Timezone que coincide con el país de la VPN/proxy
    - Plugins y propiedades de navegador realistas
    - Sin flags de automatización

    Args:
        proxy: dict con 'host', 'port', y opcionalmente 'login', 'password'
        headless: bool — False para que sean visibles y se puedan resolver CAPTCHAs
        country: str — Nombre del país para la timezone (ej. "Spain")

    Returns:
        driver (undetected_chromedriver.Chrome) con _temp_dir y _user_agent
    """
    user_agent = random.choice(REAL_USER_AGENTS)
    width, height = random.choice(SCREEN_RESOLUTIONS)
    timezone = COUNTRY_TIMEZONES.get(country or "Spain", "Europe/Madrid")

    options = uc.ChromeOptions()

    # ─── Flags anti-detección básicos ────────────────────
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument(f"--window-size={width},{height}")
    options.add_argument("--lang=es-ES")
    options.add_argument("--accept-lang=es-ES,es,en-US")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-infobars")
    options.add_argument("--disable-notifications")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-default-apps")
    options.add_argument(f"--user-agent={user_agent}")

    # ─── Perfil temporal aislado ──────────────────────────
    temp_dir = tempfile.mkdtemp()
    options.add_argument(f"--user-data-dir={temp_dir}")

    # ─── Proxy ────────────────────────────────────────────
    if proxy:
        if proxy.get("login") and proxy.get("password"):
            ext_path = create_proxy_extension(proxy, temp_dir)
            options.add_argument(f"--load-extension={ext_path}")
            print(colorize(f"    🔒 Proxy con auth: {proxy['host']}:{proxy['port']}", "info"))
        else:
            options.add_argument(f"--proxy-server=http://{proxy['host']}:{proxy['port']}")
            print(colorize(f"    🔒 Proxy: {proxy['host']}:{proxy['port']}", "info"))

    if headless:
        options.add_argument("--headless=new")

    # ─── Crear driver (serializado para evitar race conditions) ──
    with _driver_creation_lock:
        driver = uc.Chrome(options=options, use_subprocess=True)
        time.sleep(1.5)

    # ─── Inyectar stealth via CDP (persiste en cada nueva página) ──
    _inject_stealth_via_cdp(driver, timezone, user_agent)

    driver.set_window_size(width, height)
    driver._temp_dir = temp_dir
    driver._user_agent = user_agent
    driver._timezone = timezone

    return driver


def _inject_stealth_via_cdp(driver, timezone="Europe/Madrid", user_agent=""):
    """
    Usa el Chrome DevTools Protocol para inyectar scripts de stealth
    que se ejecutan en cada nueva página antes de cualquier JS del sitio.
    Equivalente a Playwright's context.add_init_script().
    """
    stealth_js = f"""
// 1. Eliminar webdriver
Object.defineProperty(navigator, 'webdriver', {{
    get: () => undefined,
    enumerable: false,
    configurable: true
}});

// 2. Plugins realistas (5 plugins como Chrome real)
Object.defineProperty(navigator, 'plugins', {{
    get: () => {{
        const plugins = [
            {{ name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer',
              description: 'Portable Document Format' }},
            {{ name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai',
              description: '' }},
            {{ name: 'Native Client', filename: 'internal-nacl-plugin',
              description: '' }},
            {{ name: 'Widevine Content Decryption Module',
              filename: 'widevinecdmadapter.dll',
              description: 'Enables Widevine licenses for playback of HTML audio/video content.' }},
            {{ name: 'Shockwave Flash', filename: 'pepflashplayer.dll',
              description: 'Shockwave Flash 32.0 r0' }}
        ];
        plugins.item = function(i) {{ return this[i] || null; }};
        plugins.namedItem = function(n) {{
            return plugins.find(p => p.name === n) || null;
        }};
        plugins.refresh = function() {{}};
        plugins.length = 5;
        return plugins;
    }},
    configurable: true
}});

// 3. Idiomas del navegador
Object.defineProperty(navigator, 'languages', {{
    get: () => ['es-ES', 'es', 'en-US', 'en'],
    configurable: true
}});

// 4. Chrome runtime presente (navegador no automatizado)
if (!window.chrome) {{
    window.chrome = {{
        runtime: {{
            id: undefined,
            connect: function() {{}},
            sendMessage: function() {{}}
        }},
        loadTimes: function() {{ return {{}}; }},
        csi: function() {{ return {{}}; }},
        app: {{ isInstalled: false }}
    }};
}}

// 5. Permisos sin rastros de automatización
const origQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => (
    parameters.name === 'notifications'
        ? Promise.resolve({{ state: Notification.permission }})
        : origQuery(parameters)
);

// 6. Eliminar variables de CDP que delatan automatización
const toDelete = [
    'cdc_adoQpoasnfa76pfcZLmcfl_Array',
    'cdc_adoQpoasnfa76pfcZLmcfl_Promise',
    'cdc_adoQpoasnfa76pfcZLmcfl_Symbol',
    '$chrome_asyncScriptInfo',
    '$cdc_asdjflasutopfhvcZLmcfl_'
];
toDelete.forEach(k => {{ try {{ delete window[k]; }} catch(e) {{}} }});

// 7. Timezone que coincide con el país de la VPN
const _origResolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions;
Intl.DateTimeFormat.prototype.resolvedOptions = function() {{
    const result = _origResolvedOptions.call(this);
    result.timeZone = '{timezone}';
    return result;
}};

// 8. WebGL fingerprint consistente
try {{
    const getParam = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {{
        if (parameter === 37445) return 'Intel Inc.';
        if (parameter === 37446) return 'Intel Iris OpenGL Engine';
        return getParam.call(this, parameter);
    }};
}} catch(e) {{}}

// 9. Screen dimensions realistas
Object.defineProperty(screen, 'availWidth', {{ get: () => window.innerWidth }});
Object.defineProperty(screen, 'availHeight', {{ get: () => window.innerHeight }});
"""

    try:
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": stealth_js
        })
    except Exception as e:
        print(colorize(f"  ⚠ No se pudo inyectar stealth CDP: {e}", "warning"))

    # También configurar timezone via CDP
    try:
        driver.execute_cdp_cmd("Emulation.setTimezoneOverride", {
            "timezoneId": timezone
        })
    except Exception:
        pass

    # Inyectar en la página actual también (por si acaso ya cargó)
    try:
        driver.execute_script(stealth_js)
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════
# PRUEBA DE CONECTIVIDAD DEL PROXY
# ═══════════════════════════════════════════════════════════════

def test_proxy_connectivity_sync(driver, timeout=12):
    """
    Navega a un servicio de geolocalización para verificar IP y país.

    Returns:
        (bool, str, str): (proxy_ok, ip, country)
    """
    try:
        driver.set_page_load_timeout(timeout)
        driver.get("https://ipapi.co/json/")
        time.sleep(2.5)

        content = driver.page_source
        start = content.find('{')
        end = content.rfind('}') + 1
        if start >= 0 and end > start:
            import json as _json
            data = _json.loads(content[start:end])
            ip = data.get("ip", "?")
            country = data.get("country_name", "Desconocido")
            print(colorize(f"    🔎 IP={ip} ({country}) ✅ Proxy activo!", "success"))
            return True, ip, country

        if len(content) > 200:
            return True, "?", "Desconocido"

    except Exception as e:
        err = str(e).lower()
        if "timeout" in err:
            print(colorize("    ❌ Test de proxy: TIMEOUT", "error"))
        elif "tunnel" in err or "proxy" in err:
            print(colorize("    ❌ Proxy no responde (error de túnel)", "error"))
        else:
            print(colorize(f"    ⚠ Test de proxy: {e}", "warning"))

    return False, "IP Local", "Perú (IP Local)"


# ═══════════════════════════════════════════════════════════════
# SIMULACIÓN DE COMPORTAMIENTO HUMANO
# ═══════════════════════════════════════════════════════════════

def human_type(driver, element, text, min_delay=0.05, max_delay=0.19):
    """
    Escribe texto carácter por carácter con delays aleatorios realistas.
    Incluye errores de tipeo ocasionales (y su corrección) para mayor verosimilitud.
    """
    try:
        element.clear()
    except Exception:
        pass
    time.sleep(random.uniform(0.3, 0.6))

    for i, char in enumerate(text):
        # 7% de probabilidad de error de tipeo (solo en el medio del texto)
        if random.random() < 0.07 and 0 < i < len(text) - 1:
            wrong = random.choice("qwertyuiopasdfghjklzxcvbnm")
            element.send_keys(wrong)
            time.sleep(random.uniform(0.08, 0.25))
            element.send_keys(Keys.BACK_SPACE)
            time.sleep(random.uniform(0.05, 0.12))

        element.send_keys(char)
        time.sleep(random.uniform(min_delay, max_delay))

    time.sleep(random.uniform(0.15, 0.45))


def human_move_to_element(driver, element):
    """
    Mueve el cursor hacia un elemento con trayectoria no lineal (humana).
    """
    try:
        actions = ActionChains(driver)
        # Waypoints intermedios aleatorios
        n_waypoints = random.randint(2, 4)
        for _ in range(n_waypoints):
            actions.move_by_offset(
                random.randint(-40, 40),
                random.randint(-20, 20)
            )
            actions.pause(random.uniform(0.02, 0.08))
        actions.move_to_element(element)
        actions.pause(random.uniform(0.05, 0.15))
        actions.perform()
    except Exception:
        pass


def random_delay(min_sec=0.5, max_sec=2.0):
    """Pausa aleatoria para simular comportamiento humano."""
    time.sleep(random.uniform(min_sec, max_sec))


# ═══════════════════════════════════════════════════════════════
# HELPERS DE SELECCIÓN Y ESPERA
# ═══════════════════════════════════════════════════════════════

def wait_for_element(driver, selector, timeout=30, condition="visible"):
    """
    Espera a que aparezca un elemento usando múltiples selectores CSS.
    Los selectores pueden estar separados por coma (como en Playwright).

    Args:
        driver: WebDriver
        selector: str — selector CSS, puede tener múltiples separados por ","
        timeout: int — segundos de espera máxima
        condition: "visible" | "present" | "clickable"

    Returns:
        WebElement — primer elemento que coincida

    Raises:
        TimeoutError si no se encuentra en el tiempo dado
    """
    selectors = [s.strip() for s in selector.split(",") if s.strip()]
    end_time = time.time() + timeout

    while time.time() < end_time:
        for sel in selectors:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, sel)
                for el in elements:
                    try:
                        visible = el.is_displayed()
                        if condition == "visible" and visible:
                            return el
                        elif condition == "present":
                            return el
                        elif condition == "clickable" and visible and el.is_enabled():
                            return el
                    except Exception:
                        pass
            except Exception:
                pass
        time.sleep(0.25)

    raise TimeoutError(f"Elemento no encontrado en {timeout}s: {selector[:80]}")


def find_element_multi(driver, selector, only_visible=True):
    """
    Busca el primer elemento que coincida con cualquier selector CSS de la lista.
    Retorna None si no se encuentra ninguno.
    """
    selectors = [s.strip() for s in selector.split(",") if s.strip()]
    for sel in selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, sel)
            for el in elements:
                try:
                    if not only_visible or el.is_displayed():
                        return el
                except Exception:
                    pass
        except Exception:
            pass
    return None


def find_element_with_text(driver, tag_or_selector, text, exact=False):
    """
    Busca un elemento que contenga un texto específico.
    Equivalente al :has-text() de Playwright.
    """
    try:
        if exact:
            xpath = f"//{tag_or_selector}[normalize-space(text())='{text}']"
        else:
            xpath = f"//{tag_or_selector}[contains(text(), '{text}')]"
        elements = driver.find_elements(By.XPATH, xpath)
        for el in elements:
            if el.is_displayed():
                return el
    except Exception:
        pass
    return None


def click_element(driver, selector_or_element, human=True):
    """
    Hace clic en un elemento con movimiento humano de ratón.
    Acepta selector CSS (str) o WebElement.
    """
    if isinstance(selector_or_element, str):
        el = wait_for_element(driver, selector_or_element)
    else:
        el = selector_or_element

    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
        time.sleep(0.2)
    except Exception:
        pass

    if human:
        human_move_to_element(driver, el)
        time.sleep(random.uniform(0.05, 0.15))

    try:
        el.click()
    except Exception:
        # Fallback via JS
        driver.execute_script("arguments[0].click();", el)

    return el


def select_option_by_label(driver, selector, label_or_value):
    """
    Selecciona una opción en un <select> estándar por label o value.
    """
    selectors = [s.strip() for s in selector.split(",") if s.strip()]
    for sel in selectors:
        try:
            el = find_element_multi(driver, sel, only_visible=False)
            if el:
                s = Select(el)
                try:
                    s.select_by_visible_text(label_or_value)
                    return True
                except Exception:
                    pass
                try:
                    s.select_by_value(label_or_value)
                    return True
                except Exception:
                    pass
                # Búsqueda parcial
                for option in s.options:
                    if label_or_value.lower() in option.text.lower():
                        s.select_by_visible_text(option.text)
                        return True
        except Exception:
            pass
    return False


def get_element_value(driver, selector):
    """
    Lee el valor actual de un input.
    Equivalente a element.input_value() de Playwright.
    """
    el = find_element_multi(driver, selector)
    if el:
        try:
            return el.get_attribute("value") or ""
        except Exception:
            pass
    return None


def get_iframe_sources(driver):
    """
    Retorna las URLs (src) de todos los iframes en la página actual.
    """
    sources = []
    try:
        iframes = driver.find_elements(By.TAG_NAME, "iframe")
        for iframe in iframes:
            src = iframe.get_attribute("src") or ""
            if src:
                sources.append(src)
    except Exception:
        pass
    return sources
