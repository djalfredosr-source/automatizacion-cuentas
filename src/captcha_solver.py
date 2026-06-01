"""
╔══════════════════════════════════════════════════════════════╗
║         🧩 CAPTCHA SOLVER — Integración con 2Captcha API      ║
║        Resolución de reCAPTCHA V2 Async                      ║
║        Soporta Proxy-less (VPN) y Proxy-based (Residencial)  ║
╚══════════════════════════════════════════════════════════════╝
"""

import json
import urllib.request
import urllib.parse
import asyncio
from src.config import SYSTEM_CONFIG, colorize

class CaptchaSolver:
    """Módulo asíncrono para interactuar con la API de 2Captcha sin dependencias externas."""

    def __init__(self, api_key=None):
        self.api_key = api_key or SYSTEM_CONFIG.get("two_captcha_api_key", "")

    async def _request(self, url, params, method="POST"):
        """Realiza peticiones HTTP asíncronas no bloqueantes usando urllib en executor."""
        loop = asyncio.get_running_loop()
        query_string = urllib.parse.urlencode(params)
        
        if method == "POST":
            data = query_string.encode("utf-8")
        else:
            data = None
            if params:
                url = f"{url}?{query_string}"

        def sync_req():
            req = urllib.request.Request(url, data=data, method=method)
            req.add_header("User-Agent", "CaptchaSolver/1.0")
            with urllib.request.urlopen(req, timeout=15) as response:
                return response.read().decode("utf-8")

        try:
            return await loop.run_in_executor(None, sync_req)
        except Exception as e:
            print(colorize(f"  [2Captcha] Error de red en API: {e}", "error"))
            return None

    async def solve_recaptcha(self, sitekey, page_url, proxy=None):
        """
        Envía un reCAPTCHA V2 a 2Captcha para resolver.
        Soporta modo proxy (si se proveen datos de proxy).
        """
        if not self.api_key or not self.api_key.strip():
            print(colorize("  [2Captcha] ❌ Error: API Key de 2Captcha no configurada.", "error"))
            return None

        # Parámetros básicos para 2Captcha
        params = {
            "key": self.api_key,
            "method": "userrecaptcha",
            "googlekey": sitekey,
            "pageurl": page_url,
            "json": 1
        }

        # Si se usa proxy residencial estático (futura integración)
        if proxy and SYSTEM_CONFIG.get("captcha_use_proxy", False):
            # Formato de proxy para 2Captcha: usuario:contraseña@IP:puerto
            # O IP:puerto si es pública
            params["proxy"] = proxy.get("proxy_str", "")
            params["proxytype"] = proxy.get("proxy_type", "HTTP")
            print(colorize(f"  [2Captcha] 🔒 Resolviendo a través del proxy residencial: {proxy.get('ip')}", "info"))

        # 1. Enviar el captcha
        print(colorize("  [2Captcha] 🚀 Enviando reCAPTCHA a resolver en segundo plano...", "info"))
        in_url = "http://2captcha.com/in.php"
        res_text = await self._request(in_url, params, method="POST")
        if not res_text:
            return None

        try:
            res_json = json.loads(res_text)
        except Exception:
            res_json = dict(urllib.parse.parse_qsl(res_text))

        if str(res_json.get("status")) != "1":
            error_code = res_json.get("request", "UNKNOWN_ERROR")
            print(colorize(f"  [2Captcha] ❌ Error al enviar captcha: {error_code}", "error"))
            return None

        task_id = res_json.get("request")
        print(colorize(f"  [2Captcha] ⏳ Captcha enviado. ID de tarea: {task_id}. Esperando solución...", "info"))

        # 2. Polling para obtener el resultado
        res_url = "http://2captcha.com/res.php"
        poll_params = {
            "key": self.api_key,
            "action": "get",
            "id": task_id,
            "json": 1
        }

        max_attempts = 35  # ~175 segundos máximo
        for attempt in range(1, max_attempts + 1):
            await asyncio.sleep(5)

            check_text = await self._request(res_url, poll_params, method="GET")
            if not check_text:
                continue

            try:
                check_json = json.loads(check_text)
            except Exception:
                check_json = dict(urllib.parse.parse_qsl(check_text))

            status = str(check_json.get("status"))
            request_val = check_json.get("request")

            if status == "1":
                print(colorize("  [2Captcha] ✅ Captcha resuelto exitosamente por el resolvedor.", "success"))
                return request_val  # Retorna el Token
            elif request_val == "CAPCHA_NOT_READY":
                if attempt % 3 == 0:
                    print(colorize(f"  [2Captcha] ⏳ Solución aún no lista (Intento {attempt}/{max_attempts})...", "dim"))
                continue
            else:
                print(colorize(f"  [2Captcha] ❌ Error en la resolución de 2Captcha: {request_val}", "error"))
                return None

        print(colorize("  [2Captcha] ❌ Tiempo de espera agotado (Timeout) sin respuesta del resolvedor.", "error"))
        return None

    async def solve_turnstile(self, sitekey, page_url, proxy=None):
        """
        Envía un Cloudflare Turnstile a 2Captcha para resolver.
        Soporta modo proxy (si se proveen datos de proxy).
        """
        if not self.api_key or not self.api_key.strip():
            print(colorize("  [2Captcha] ❌ Error: API Key de 2Captcha no configurada.", "error"))
            return None

        # Parámetros básicos para 2Captcha Turnstile
        params = {
            "key": self.api_key,
            "method": "turnstile",
            "sitekey": sitekey,
            "pageurl": page_url,
            "json": 1
        }

        if proxy and SYSTEM_CONFIG.get("captcha_use_proxy", False):
            params["proxy"] = proxy.get("proxy_str", "")
            params["proxytype"] = proxy.get("proxy_type", "HTTP")
            print(colorize(f"  [2Captcha] 🔒 Resolviendo a través del proxy: {proxy.get('ip')}", "info"))

        # 1. Enviar el captcha
        print(colorize("  [2Captcha] 🚀 Enviando Turnstile a resolver en segundo plano...", "info"))
        in_url = "http://2captcha.com/in.php"
        res_text = await self._request(in_url, params, method="POST")
        if not res_text:
            return None

        try:
            res_json = json.loads(res_text)
        except Exception:
            res_json = dict(urllib.parse.parse_qsl(res_text))

        if str(res_json.get("status")) != "1":
            error_code = res_json.get("request", "UNKNOWN_ERROR")
            print(colorize(f"  [2Captcha] ❌ Error al enviar Turnstile: {error_code}", "error"))
            return None

        task_id = res_json.get("request")
        print(colorize(f"  [2Captcha] ⏳ Turnstile enviado. ID de tarea: {task_id}. Esperando solución...", "info"))

        # 2. Polling para obtener el resultado
        res_url = "http://2captcha.com/res.php"
        poll_params = {
            "key": self.api_key,
            "action": "get",
            "id": task_id,
            "json": 1
        }

        max_attempts = 35  # ~175 segundos máximo
        for attempt in range(1, max_attempts + 1):
            await asyncio.sleep(5)

            check_text = await self._request(res_url, poll_params, method="GET")
            if not check_text:
                continue

            try:
                check_json = json.loads(check_text)
            except Exception:
                check_json = dict(urllib.parse.parse_qsl(check_text))

            status = str(check_json.get("status"))
            request_val = check_json.get("request")

            if status == "1":
                print(colorize("  [2Captcha] ✅ Turnstile resuelto exitosamente.", "success"))
                return request_val  # Retorna el Token
            elif request_val == "CAPCHA_NOT_READY":
                if attempt % 3 == 0:
                    print(colorize(f"  [2Captcha] ⏳ Solución aún no lista (Intento {attempt}/{max_attempts})...", "dim"))
                continue
            else:
                print(colorize(f"  [2Captcha] ❌ Error en la resolución de Turnstile: {request_val}", "error"))
                return None

        print(colorize("  [2Captcha] ❌ Tiempo de espera agotado (Timeout) sin respuesta de Turnstile.", "error"))
        return None


# ═══════════════════════════════════════════════════════════════
# VERSIONES SINCRÓNICAS PARA USO EN HILOS DE SELENIUM
# ═══════════════════════════════════════════════════════════════

def solve_recaptcha_sync(api_key, sitekey, page_url):
    """
    Resuelve reCAPTCHA V2 con 2Captcha de forma sincrónica (sin asyncio).
    Para uso desde hilos de Selenium.
    """
    import urllib.request
    import urllib.parse
    import json
    import time

    if not api_key or not api_key.strip():
        print(colorize("  [2Captcha] ❌ API Key no configurada.", "error"))
        return None

    params = urllib.parse.urlencode({
        "key": api_key,
        "method": "userrecaptcha",
        "googlekey": sitekey,
        "pageurl": page_url,
        "json": 1
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            "http://2captcha.com/in.php",
            data=params,
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            res = json.loads(resp.read().decode())

        if str(res.get("status")) != "1":
            print(colorize(f"  [2Captcha] ❌ Error al enviar: {res.get('request')}", "error"))
            return None

        task_id = res.get("request")
        print(colorize(f"  [2Captcha] ⏳ reCAPTCHA enviado. ID: {task_id}", "info"))

        poll_params = urllib.parse.urlencode({
            "key": api_key,
            "action": "get",
            "id": task_id,
            "json": 1
        })

        for attempt in range(35):
            time.sleep(5)
            poll_req = urllib.request.Request(
                f"http://2captcha.com/res.php?{poll_params}",
                method="GET"
            )
            try:
                with urllib.request.urlopen(poll_req, timeout=15) as r:
                    check = json.loads(r.read().decode())
                if str(check.get("status")) == "1":
                    print(colorize("  [2Captcha] ✅ reCAPTCHA resuelto.", "success"))
                    return check.get("request")
                elif check.get("request") != "CAPCHA_NOT_READY":
                    print(colorize(f"  [2Captcha] ❌ Error: {check.get('request')}", "error"))
                    return None
                if attempt % 4 == 0:
                    print(colorize(f"  [2Captcha] ⏳ Esperando... (intento {attempt + 1})", "dim"))
            except Exception:
                pass

    except Exception as e:
        print(colorize(f"  [2Captcha] ❌ Error de red: {e}", "error"))

    print(colorize("  [2Captcha] ❌ Timeout en reCAPTCHA.", "error"))
    return None


def solve_funcaptcha_sync(api_key, public_key, page_url, subdomain=None, blob_data=None):
    """
    Resuelve FunCaptcha/Arkose Labs con 2Captcha de forma sincrónica.
    Para uso desde hilos de Selenium.
    """
    import urllib.request
    import json
    import time

    if not api_key:
        return None

    task = {
        "type": "FunCaptchaTaskProxyless",
        "websiteURL": page_url,
        "websitePublicKey": public_key,
    }
    if subdomain:
        task["funcaptchaApiJSSubdomain"] = subdomain
    if blob_data:
        task["data"] = json.dumps({"blob": blob_data})

    payload = json.dumps({"clientKey": api_key, "task": task}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.2captcha.com/createTask",
        data=payload,
        headers={"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
        if data.get("errorId") != 0:
            print(colorize(f"  [2Captcha] ❌ Error al crear tarea: {data.get('errorCode')}", "error"))
            return None
        task_id = data.get("taskId")
        print(colorize(f"  [2Captcha] ⏳ FunCaptcha enviado. ID: {task_id}", "info"))
    except Exception as e:
        print(colorize(f"  [2Captcha] ❌ Error de red al crear tarea: {e}", "error"))
        return None

    # Polling
    time.sleep(15)  # Espera inicial recomendada por 2Captcha
    poll_payload = json.dumps({"clientKey": api_key, "taskId": task_id}).encode("utf-8")

    for attempt in range(24):
        poll_req = urllib.request.Request(
            "https://api.2captcha.com/getTaskResult",
            data=poll_payload,
            headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(poll_req, timeout=30) as r:
                result = json.loads(r.read().decode())
            if result.get("status") == "ready":
                token = result.get("solution", {}).get("token")
                if token:
                    print(colorize(f"  [2Captcha] ✅ FunCaptcha resuelto ({len(token)} chars)", "success"))
                    return token
                return None
            elif result.get("errorId") and result.get("errorId") != 0:
                print(colorize(f"  [2Captcha] ❌ Error permanente: {result.get('errorCode')}", "error"))
                return None
        except Exception:
            pass
        time.sleep(5)

    print(colorize("  [2Captcha] ❌ Timeout en FunCaptcha.", "error"))
    return None


def solve_turnstile_sync(api_key, sitekey, page_url):
    """
    Resuelve Cloudflare Turnstile con 2Captcha de forma sincrónica.
    """
    import urllib.request
    import urllib.parse
    import json
    import time

    if not api_key:
        return None

    params = urllib.parse.urlencode({
        "key": api_key,
        "method": "turnstile",
        "sitekey": sitekey,
        "pageurl": page_url,
        "json": 1
    }).encode("utf-8")

    try:
        req = urllib.request.Request("http://2captcha.com/in.php", data=params, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            res = json.loads(resp.read().decode())
        if str(res.get("status")) != "1":
            return None
        task_id = res.get("request")
        print(colorize(f"  [2Captcha] ⏳ Turnstile enviado. ID: {task_id}", "info"))

        poll_params = urllib.parse.urlencode({
            "key": api_key, "action": "get", "id": task_id, "json": 1
        })
        for _ in range(35):
            time.sleep(5)
            poll_req = urllib.request.Request(
                f"http://2captcha.com/res.php?{poll_params}", method="GET"
            )
            with urllib.request.urlopen(poll_req, timeout=15) as r:
                check = json.loads(r.read().decode())
            if str(check.get("status")) == "1":
                print(colorize("  [2Captcha] ✅ Turnstile resuelto.", "success"))
                return check.get("request")
            elif check.get("request") != "CAPCHA_NOT_READY":
                return None
    except Exception as e:
        print(colorize(f"  [2Captcha] ❌ Error Turnstile: {e}", "error"))

    return None

