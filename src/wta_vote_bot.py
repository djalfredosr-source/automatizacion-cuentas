"""
╔══════════════════════════════════════════════════════════════╗
║      🗳️ WTA VOTE BOT — Sistema de Votos (Selenium Sync)     ║
║      Categorías objetivo + Votos señuelo de camuflaje        ║
╚══════════════════════════════════════════════════════════════╝
"""

import time
import random

from selenium.webdriver.common.by import By

from src.config import colorize
from src.browser_manager import random_delay, find_element_with_text


class WTAVoteBot:
    """Bot SINCRÓNICO para votación en World Travel Awards."""

    def __init__(self, ctx_id, driver, record):
        self.ctx_id = ctx_id
        self.driver = driver
        self.record = record

    def vote(self):
        """Flujo completo: cargar página, votar targets, votar señuelos."""
        self._log("🗳️ Iniciando Fase 3 (Votación WTA)...")

        try:
            vote_url = "https://www.worldtravelawards.com/vote-r12#votenow"
            if "vote-r12" not in self.driver.current_url:
                self.driver.get(vote_url)
            self._log("📄 Página de votación cargada")
            random_delay(1.5, 3.0)

            south_america_targets = [
                ("South America's Leading Adventure Tour Operator", "Machu Travel Peru"),
                ("South America's Leading Destination Management Company", "Machu Travel Peru"),
                ("South America's Leading Tour Operator", "Machu Travel Peru"),
                ("South America's Leading Travel Agency", "Machu Travel Peru"),
            ]
            peru_targets = [
                ("Peru's Leading Destination Management Company", "Machu Travel Peru"),
                ("Peru's Leading Tour Operator", "Machu Travel Peru"),
                ("Peru's Leading Travel Agency", "Cusco Peru Travel"),
            ]

            # Sudamérica
            self._log("🌎 Votando categorías de Sudamérica...")
            self._click_menu("SOUTH AMERICA")
            for category, nominee in south_america_targets:
                self._process_vote(category, nominee)

            # Perú
            self._log("🇵🇪 Votando categorías de Perú...")
            self._click_menu("Peru")
            for category, nominee in peru_targets:
                self._process_vote(category, nominee)

            # Votos señuelo
            decoy_count = random.randint(7, 12)
            self._log(f"🎭 Iniciando {decoy_count} votos señuelo de camuflaje...")
            self._run_decoys(count=decoy_count)

            self._log("✅ Votación completada exitosamente", "success")
            return True

        except Exception as e:
            self._log(f"❌ Error en votación: {e}", "error")
            raise

    def _click_menu(self, menu_text):
        """Hace clic en un elemento del menú lateral por texto."""
        try:
            links = self.driver.find_elements(By.TAG_NAME, "a")
            for link in links:
                try:
                    if menu_text.lower() in link.text.lower() and link.is_displayed():
                        link.click()
                        random_delay(2.0, 3.0)
                        return
                except Exception:
                    pass
            self._log(f"⚠ Menú '{menu_text}' no encontrado", "warning")
        except Exception as e:
            self._log(f"⚠ Error al clicar menú '{menu_text}': {e}", "warning")

    def _process_vote(self, category, nominee):
        """Vota por un nominado específico en una categoría."""
        self._log(f"🔍 Buscando categoría: '{category}'...")
        try:
            # Buscar enlace de categoría
            cat_link = self._find_link_with_text(category)
            if not cat_link:
                self._log(f"⏭ Categoría '{category}' no visible o ya votada.", "warning")
                return

            try:
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({block:'center'});", cat_link
                )
                time.sleep(0.3)
            except Exception:
                pass
            cat_link.click()
            random_delay(1.0, 2.0)

            # Buscar el nominado (label con ese texto)
            nominee_el = self._find_label_or_text(nominee)
            if nominee_el:
                nominee_el.click()
                self._log(f"✅ Voto para '{nominee}' en '{category}'", "success")
                random_delay(1.0, 2.0)
            else:
                self._log(f"⚠ Nominado '{nominee}' no encontrado.", "warning")

        except Exception as e:
            self._log(f"⚠ Error al procesar voto '{category}': {e}", "warning")

    def _run_decoys(self, count=12):
        """Realiza votos señuelo en categorías aleatorias para camuflaje."""
        try:
            self._log("🌎 Regresando a Sudamérica para señuelos...")
            self._click_menu("SOUTH AMERICA")

            target_names = {
                "South America's Leading Adventure Tour Operator",
                "South America's Leading Destination Management Company",
                "South America's Leading Tour Operator",
                "South America's Leading Travel Agency",
                "Peru's Leading Destination Management Company",
                "Peru's Leading Tour Operator",
                "Peru's Leading Travel Agency",
            }

            # Obtener todos los enlaces de categorías disponibles
            all_links = self.driver.find_elements(By.CSS_SELECTOR, "ol a, .outstanding-votes a, #outstanding_votes a")
            if not all_links:
                # Fallback: buscar cualquier enlace en la lista de votación
                all_links = self.driver.find_elements(By.CSS_SELECTOR, "li a")

            # Filtrar categorías que NO son nuestros objetivos estratégicos
            decoy_categories = []
            for link in all_links:
                try:
                    text = link.text.strip()
                    if text and not any(t in text for t in target_names):
                        decoy_categories.append(text)
                except Exception:
                    pass

            if not decoy_categories:
                self._log("No hay categorías señuelo disponibles.", "warning")
                return

            self._log(f"🚀 Iniciando {count} votos señuelo...")
            voted = 0

            for step in range(count):
                # Escoger una categoría aleatoria
                category = random.choice(decoy_categories)
                cat_link = self._find_link_with_text(category)
                if not cat_link:
                    continue

                try:
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({block:'center'});", cat_link
                    )
                    time.sleep(0.3)
                    cat_link.click()
                    random_delay(1.0, 2.0)
                except Exception:
                    continue

                # Escoger un nominado aleatorio
                labels = self.driver.find_elements(
                    By.CSS_SELECTOR,
                    'form label, .nominees label, input[type="radio"] + label'
                )
                valid_labels = []
                for lbl in labels:
                    try:
                        txt = lbl.text.strip().lower()
                        if txt and "skip" not in txt and "saltar" not in txt and lbl.is_displayed():
                            valid_labels.append(lbl)
                    except Exception:
                        pass

                if not valid_labels:
                    continue

                chosen = random.choice(valid_labels)
                nom_name = chosen.text.strip()
                delay = random.uniform(1.2, 2.5)
                time.sleep(delay)

                try:
                    chosen.click()
                    voted += 1
                    self._log(f"🎭 Señuelo {voted}/{count} → '{nom_name}'", "dim")
                    random_delay(1.0, 2.0)
                except Exception:
                    pass

            self._log(f"✅ Ciclo señuelo completado. {voted} votos simulados.", "success")

        except Exception as e:
            self._log(f"⚠ Error en señuelos: {e}", "warning")

    def _find_link_with_text(self, text):
        """Busca un <a> cuyo texto contenga el valor dado."""
        try:
            links = self.driver.find_elements(By.TAG_NAME, "a")
            for link in links:
                try:
                    if text.lower() in link.text.lower() and link.is_displayed():
                        return link
                except Exception:
                    pass
        except Exception:
            pass
        return None

    def _find_label_or_text(self, text):
        """Busca un <label> o elemento de texto con el valor dado."""
        try:
            for selector in ['form label', '.nominees label', 'label']:
                els = self.driver.find_elements(By.CSS_SELECTOR, selector)
                for el in els:
                    try:
                        if text.lower() in el.text.lower() and el.is_displayed():
                            return el
                    except Exception:
                        pass
        except Exception:
            pass
        return None

    def _log(self, message, level="info"):
        prefix = colorize(f"[Contexto {self.ctx_id}]", "bold")
        print(f"  {prefix} {colorize(message, level)}")
