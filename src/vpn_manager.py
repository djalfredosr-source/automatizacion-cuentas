"""
╔══════════════════════════════════════════════════════════════╗
║           🌐 VPN MANAGER — ExpressVPN Desktop (Manual)      ║
║        Rotación manual por países europeos                   ║
╚══════════════════════════════════════════════════════════════╝
"""

import random
import json
import urllib.request
from src.config import SYSTEM_CONFIG, colorize, COLORS


class VPNManager:
    """Gestiona la rotación VPN de forma 100% manual (ExpressVPN Desktop)."""

    def __init__(self):
        self._servers = list(SYSTEM_CONFIG["vpn_servers_europe"])
        self._current_server = None
        self._last_used = []          # Historial para no repetir

    # ═══════════════════════════════════════════════════════════
    # ROTACIÓN MANUAL
    # ═══════════════════════════════════════════════════════════

    def rotate(self):
        """
        Solicita al operador rotar la VPN manualmente.
        Sugiere un servidor europeo aleatorio (diferente al anterior).
        Bloquea hasta que el operador confirme con ENTER.
        """
        suggested = self._pick_random_server()
        self._current_server = suggested

        h = COLORS["header"]
        b = COLORS["bold"]
        w = COLORS["warning"]
        i = COLORS["info"]
        s = COLORS["success"]
        r = COLORS["reset"]

        print(f"""
{h}{b}  ╔══════════════════════════════════════════════════════════╗
  ║        🌍 ROTACIÓN DE VPN REQUERIDA                    ║
  ╠══════════════════════════════════════════════════════════╣{r}
  ║
  ║  {i}Servidor sugerido:{r}  {b}{suggested}{r}
  ║
  ║  {w}1. Abre ExpressVPN Desktop{r}
  ║  {w}2. Desconecta si estás conectado{r}
  ║  {w}3. Selecciona el servidor y conecta{r}
  ║     {COLORS['dim']}(o elige cualquier país europeo){r}
  ║
{h}{b}  ╚══════════════════════════════════════════════════════════╝{r}
""")

        input(colorize("  ⏎ Presiona ENTER cuando la VPN esté conectada... ", "info"))

        # Verificar IP
        ip = self.get_current_ip()
        if ip:
            print(colorize(f"  ✅ VPN confirmada — IP actual: {ip}", "success"))
        else:
            print(colorize("  ✅ VPN confirmada por operador.", "success"))

        return True

    # ═══════════════════════════════════════════════════════════
    # SELECCIÓN DE SERVIDOR
    # ═══════════════════════════════════════════════════════════

    def _pick_random_server(self):
        """Selecciona un servidor europeo aleatorio, evitando los últimos usados."""
        available = [s for s in self._servers if s not in self._last_used[-3:]]
        if not available:
            available = self._servers

        server = random.choice(available)
        self._last_used.append(server)

        return server

    # ═══════════════════════════════════════════════════════════
    # VERIFICACIÓN DE IP
    # ═══════════════════════════════════════════════════════════

    def get_current_ip(self):
        """Obtiene la IP pública actual para verificar la VPN."""
        try:
            req = urllib.request.Request(
                "https://httpbin.org/ip",
                headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode())
                return data.get("origin", "desconocida")
        except Exception:
            return None

    @property
    def current_server(self):
        return self._current_server
