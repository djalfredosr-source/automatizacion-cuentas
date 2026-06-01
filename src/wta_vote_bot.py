"""
╔══════════════════════════════════════════════════════════════╗
║          🗳️ WTA VOTE BOT — Sistema de Votos Automatizado    ║
║        Selección de Categorías y Candidatos Premium          ║
║        Stealth Decoy (Votos de camuflaje) para Sigilo        ║
╚══════════════════════════════════════════════════════════════╝
"""

import asyncio
import random
from src.config import SYSTEM_CONFIG, colorize

class WTAVoteBot:
    def __init__(self, ctx_id, page, record):
        self.ctx_id = ctx_id
        self.page = page
        self.record = record
        
    def _log(self, message, level="info"):
        prefix = colorize(f"[Contexto {self.ctx_id}]", "bold")
        print(f"  {prefix} {colorize(message, level)}")

    async def vote(self):
        self._log("🗳️ Iniciando Fase 3 (Votación WTA)...")
        
        try:
            # 1. Navegar a la página de votación si no estamos en ella
            vote_url = "https://www.worldtravelawards.com/vote-r12#votenow"
            if "vote-r12" not in self.page.url:
                await self.page.goto(vote_url, wait_until="domcontentloaded")
            else:
                try:
                    await self.page.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception:
                    pass
                    
            self._log("📄 Página de votación cargada")
            await asyncio.sleep(1.5)
            
            # Definir objetivos y candidatos
            south_america_targets = [
                ("South America's Leading Adventure Tour Operator", "Machu Travel Peru"),
                ("South America's Leading Destination Management Company", "Machu Travel Peru"),
                ("South America's Leading Tour Operator", "Machu Travel Peru"),
                ("South America's Leading Travel Agency", "Machu Travel Peru")
            ]
            
            peru_targets = [
                ("Peru's Leading Destination Management Company", "Machu Travel Peru"),
                ("Peru's Leading Tour Operator", "Machu Travel Peru"),
                ("Peru's Leading Travel Agency", "Cusco Peru Travel")
            ]
            
            # --- Votación de Sudamérica ---
            self._log("🌎 Cargando categorías de Sudamérica...")
            # Clicar en SOUTH AMERICA en el menú lateral para asegurar la carga
            try:
                sa_menu = self.page.locator('a', has_text="SOUTH AMERICA").first
                await sa_menu.wait_for(state="visible", timeout=5000)
                await sa_menu.click()
                # Espera de transición segura para que el AJAX cargue las categorías de Sudamérica
                await asyncio.sleep(2.0)
            except Exception as e:
                self._log(f"⚠ No se pudo hacer clic en el menú SOUTH AMERICA: {e}", "warning")
                
            for category, nominee in south_america_targets:
                await self._process_vote(category, nominee)
                
            # --- Votación de Perú ---
            self._log("🇵🇪 Cargando categorías de Perú...")
            try:
                peru_menu = self.page.locator('a', has_text="Peru").first
                await peru_menu.wait_for(state="visible", timeout=5000)
                await peru_menu.click()
                # Espera de transición segura para que carguen las categorías de Perú
                await asyncio.sleep(2.0)
            except Exception as e:
                self._log(f"⚠ No se pudo hacer clic en el menú de Perú: {e}", "warning")
                
            for category, nominee in peru_targets:
                await self._process_vote(category, nominee)
                
            # --- Votación Señuelo (Decoys) en Sudamérica ---
            decoy_count = random.randint(7, 12)
            self._log(f"🎭 Iniciando {decoy_count} votos señuelo para pasar desapercibido...")
            await self._run_decoys(count=decoy_count)
            
            self._log("✅ Proceso de votación completado exitosamente", "success")
            return True
            
        except Exception as e:
            self._log(f"❌ Error en Fase de Votación: {e}", "error")
            raise e
            
    async def _process_vote(self, category, nominee):
        self._log(f"🔍 Buscando categoría: '{category}'...")
        try:
            # Esperar de manera activa a que el enlace de la categoría sea visible (hasta 4 segundos)
            link = self.page.locator(f'a:has-text("{category}")').first
            try:
                await link.wait_for(state="visible", timeout=4000)
                await link.scroll_into_view_if_needed()
            except Exception:
                pass
                
            if await link.is_visible():
                await link.click()
                await asyncio.sleep(1.2)
                
                # Esperar a que la lista de nominados se cargue y sea visible
                nominee_label = self.page.locator(f'label:has-text("{nominee}")').first
                try:
                    await nominee_label.wait_for(state="visible", timeout=3000)
                except Exception:
                    pass
                    
                if not await nominee_label.is_visible():
                    nominee_label = self.page.locator(f'text="{nominee}"').first
                    try:
                        await nominee_label.wait_for(state="visible", timeout=1500)
                    except Exception:
                        pass
                    
                if await nominee_label.is_visible():
                    await nominee_label.click()
                    self._log(f"✅ Voto registrado para '{nominee}' en '{category}'", "success")
                    await asyncio.sleep(1.5)
                else:
                    self._log(f"⚠ Nominado '{nominee}' no encontrado en esta categoría.", "warning")
            else:
                self._log(f"⏭ Categoría '{category}' ya votada o no visible en el listado.", "warning")
        except Exception as e:
            self._log(f"⚠ Error al procesar voto para '{category}': {e}", "warning")
            
    async def _run_decoys(self, count=12):
        """
        Regresa a Sudamérica y realiza de 7 a 12 votos señuelo consecutivos de forma orgánica,
        permitiendo que la página avance de categoría automáticamente tras cada clic.
        """
        try:
            # 1. Asegurar que regresamos a Sudamérica en la barra lateral
            try:
                self._log("🌎 Regresando a Sudamérica para votos señuelo...")
                sa_menu = self.page.locator('a', has_text="SOUTH AMERICA").first
                await sa_menu.wait_for(state="visible", timeout=5000)
                await sa_menu.click()
                await asyncio.sleep(2.0)
            except Exception as e:
                self._log(f"⚠ No se pudo hacer clic en el menú SOUTH AMERICA: {e}", "warning")

            # 2. Obtener todos los enlaces de categorías pendientes en la vista actual
            links_locator = self.page.locator('ol a, .outstanding-votes a, #outstanding_votes a')
            count_links = await links_locator.count()
            if count_links == 0:
                self._log("No se encontraron categorías pendientes para votos señuelo.", "warning")
                return
                
            targets = [
                "South America's Leading Adventure Tour Operator",
                "South America's Leading Destination Management Company",
                "South America's Leading Tour Operator",
                "South America's Leading Travel Agency",
                "Peru's Leading Destination Management Company",
                "Peru's Leading Tour Operator",
                "Peru's Leading Travel Agency"
            ]
            
            # Buscar una categoría inicial que no sea objetivo estratégico para arrancar el ciclo
            start_category = None
            for i in range(count_links):
                link = links_locator.nth(i)
                text = await link.inner_text()
                text = text.strip()
                if text and not any(t in text for t in targets):
                    start_category = text
                    break
                    
            if not start_category:
                self._log("No hay categorías señuelo independientes disponibles para iniciar.", "warning")
                return
                
            self._log(f"🚀 Iniciando ciclo de {count} votos señuelo secuenciales con la categoría: '{start_category}'")
            
            # Clicar en la categoría inicial para cargarla en pantalla
            link = self.page.locator(f'a:has-text("{start_category}")').first
            try:
                await link.wait_for(state="visible", timeout=4000)
                await link.scroll_into_view_if_needed()
            except Exception:
                pass
                
            await link.click()
            await asyncio.sleep(1.5)
            
            # Realizar el bucle secuencial (7 a 12 clicks)
            voted_count = 0
            for step in range(count):
                # Localizar los nominados en la categoría actualmente visible
                nominee_labels = self.page.locator('form label, .nominees label, input[type="radio"] + label')
                try:
                    await nominee_labels.first.wait_for(state="visible", timeout=6000)
                except Exception:
                    pass
                    
                nom_count = await nominee_labels.count()
                if nom_count == 0:
                    self._log("⏹ No se encontraron más nominados visibles. Finalizando camuflaje.", "dim")
                    break
                    
                # Filtrar opciones reales excluyendo la opción de omitir / saltar ("skip")
                options = []
                for idx in range(nom_count):
                    lbl = nominee_labels.nth(idx)
                    txt = await lbl.inner_text()
                    txt_lower = txt.lower().strip()
                    if "skip" not in txt_lower and "saltar" not in txt_lower:
                        options.append(lbl)
                        
                # Si por algún motivo no hay opciones normales, usar todas
                if not options:
                    options = [nominee_labels.nth(idx) for idx in range(nom_count)]
                    
                selected_nom = random.choice(options)
                nom_name = await selected_nom.inner_text()
                
                # Simular tiempo de decisión humana rápida (1.2 a 2.2 segundos)
                delay = random.uniform(1.2, 2.2)
                await asyncio.sleep(delay)
                
                # Votar (esto envía el formulario por AJAX y carga automáticamente la siguiente categoría)
                await selected_nom.click()
                voted_count += 1
                self._log(f"🎭 Voto señuelo {voted_count}/{count} registrado -> '{nom_name.strip()}'", "dim")
                
                # Esperar la carga de la siguiente categoría en secuencia
                await asyncio.sleep(1.5)
                
            self._log(f"✅ Bucle de camuflaje señuelo completado. Se simularon {voted_count} votos exitosamente.", "success")
            
        except Exception as e:
            self._log(f"⚠ Error en el bucle secuencial de votos señuelo: {e}", "warning")
