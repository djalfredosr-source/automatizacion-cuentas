"""
╔══════════════════════════════════════════════════════════════╗
║           📊 EXCEL MANAGER — Carga, Análisis y Gestión      ║
║        Diálogo nativo · Auto-detección de columnas           ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import shutil
import asyncio
from openpyxl import load_workbook
from src.config import SYSTEM_CONFIG, COLORS, colorize


class ExcelManager:
    """Gestiona la carga, análisis y manipulación del Excel de cuentas."""

    def __init__(self):
        self._workbook = None
        self._sheet = None
        self._file_path = None
        self._headers = {}          # {col_index: header_name}
        self._column_map = {}       # {field_name: col_index}
        self._total_rows = 0
        self._lock = asyncio.Lock()

    # ═══════════════════════════════════════════════════════════
    # CARGA DEL ARCHIVO
    # ═══════════════════════════════════════════════════════════

    def load_file(self, file_path=None):
        """
        Carga el Excel. Si no se pasa ruta, abre diálogo nativo de Windows.
        Copia el archivo a data/ como respaldo.
        """
        if file_path is None:
            file_path = self._open_file_dialog()

        if not file_path or not os.path.exists(file_path):
            print(colorize("  ❌ Archivo no encontrado o no seleccionado.", "error"))
            return False

        # Crear directorio data/ si no existe
        data_dir = SYSTEM_CONFIG["data_dir"]
        os.makedirs(data_dir, exist_ok=True)

        # Copiar a data/ como respaldo
        dest_path = os.path.join(data_dir, os.path.basename(file_path))
        if os.path.abspath(file_path) != os.path.abspath(dest_path):
            shutil.copy2(file_path, dest_path)
            print(colorize(f"  📁 Archivo copiado a: {dest_path}", "info"))

        self._file_path = dest_path
        self._workbook = load_workbook(self._file_path)
        self._sheet = self._workbook.active

        print(colorize(f"  ✅ Excel cargado: {os.path.basename(self._file_path)}", "success"))
        return True

    def _open_file_dialog(self):
        """Abre un diálogo nativo de Windows para seleccionar un archivo .xlsx"""
        try:
            import tkinter as tk
            from tkinter import filedialog

            root = tk.Tk()
            root.withdraw()             # Ocultar ventana principal
            root.attributes('-topmost', True)

            file_path = filedialog.askopenfilename(
                title="📂 Selecciona tu archivo Excel de cuentas",
                filetypes=[
                    ("Archivos Excel", "*.xlsx *.xls"),
                    ("Todos los archivos", "*.*"),
                ],
                initialdir=os.path.expanduser("~\\Desktop"),
            )

            root.destroy()
            return file_path if file_path else None

        except Exception as e:
            print(colorize(f"  ⚠ Error al abrir diálogo: {e}", "warning"))
            # Fallback: pedir ruta por consola
            return input("  📝 Ingresa la ruta completa del archivo Excel: ").strip().strip('"')

    # ═══════════════════════════════════════════════════════════
    # ANÁLISIS DE COLUMNAS
    # ═══════════════════════════════════════════════════════════

    def analyze(self):
        """
        Lee los headers del Excel, detecta columnas automáticamente
        y muestra un resumen visual en consola.
        """
        if not self._sheet:
            print(colorize("  ❌ Primero debes cargar un archivo Excel.", "error"))
            return False

        # Leer headers de la fila 1
        self._headers = {}
        self._column_map = {}
        expected_columns = SYSTEM_CONFIG["column_map"]

        for col_idx, cell in enumerate(self._sheet[1], 1):
            header_value = str(cell.value).strip().lower() if cell.value else ""
            self._headers[col_idx] = header_value

            # Mapear columnas conocidas
            for field_name, expected_header in expected_columns.items():
                if header_value == expected_header.lower():
                    self._column_map[field_name] = col_idx

        # Contar filas de datos (excluyendo header)
        self._total_rows = self._sheet.max_row - 1  # -1 por header

        # Verificar y crear columnas requeridas si no existen
        self._ensure_custom_columns()

        # Contar pendientes y completados
        pending, completed = self._count_status()

        # Mostrar resumen visual
        self._print_analysis(pending, completed)

        return True

    def _ensure_custom_columns(self):
        """Crea las columnas 'estado' y 'correo_creado' si no existen en el Excel."""
        updated = False
        if "estado" not in self._column_map:
            # Agregar en la siguiente columna disponible
            next_col = self._sheet.max_column + 1
            self._sheet.cell(row=1, column=next_col, value="estado")
            self._headers[next_col] = "estado"
            self._column_map["estado"] = next_col
            updated = True
            print(colorize("  🔧 Columna 'estado' creada automáticamente.", "info"))

        if "correo_creado" not in self._column_map:
            # Agregar en la siguiente columna disponible
            next_col = self._sheet.max_column + 1
            self._sheet.cell(row=1, column=next_col, value="correo_creado")
            self._headers[next_col] = "correo_creado"
            self._column_map["correo_creado"] = next_col
            updated = True
            print(colorize("  🔧 Columna 'correo_creado' creada automáticamente.", "info"))

        if updated:
            self._workbook.save(self._file_path)

    def _count_status(self):
        """Cuenta filas pendientes y completadas."""
        estado_col = self._column_map.get("estado")
        if not estado_col:
            return self._total_rows, 0

        pending = 0
        completed = 0
        for row_idx in range(2, self._sheet.max_row + 1):
            valor = self._sheet.cell(row=row_idx, column=estado_col).value
            if valor and str(valor).strip().lower() == "completado":
                completed += 1
            else:
                pending += 1

        return pending, completed

    def _print_analysis(self, pending, completed):
        """Muestra un resumen visual del análisis del Excel."""
        filename = os.path.basename(self._file_path)
        h = COLORS["header"]
        b = COLORS["bold"]
        s = COLORS["success"]
        w = COLORS["warning"]
        i = COLORS["info"]
        r = COLORS["reset"]

        # Mapeo de letras de columna
        col_letters = {idx: chr(64 + idx) for idx in self._headers}

        print(f"""
{h}{b}  ╔══════════════════════════════════════════════════════════╗
  ║              📊 ANÁLISIS DEL EXCEL                     ║
  ╠══════════════════════════════════════════════════════════╣{r}""")

        print(f"  ║  {i}Archivo:{r}     {b}{filename}{r}")
        print(f"  ║  {i}Total filas:{r}  {b}{self._total_rows}{r}")
        print(f"  ║  {i}Columnas detectadas:{r}")

        for col_idx, header_name in sorted(self._headers.items()):
            status = ""
            if header_name in [v.lower() for v in SYSTEM_CONFIG["column_map"].values()]:
                status = f" {s}✔ mapeada{r}"
            else:
                status = f" {w}⚠ no reconocida{r}"

            # Verificar si fue auto-creada
            if header_name == "estado" and "estado" not in [
                str(self._sheet.cell(row=1, column=c).value).strip().lower()
                for c in range(1, self._sheet.max_column + 1)
                if self._sheet.cell(row=1, column=c).value
            ]:
                status += f" {i}(auto-creada){r}"

            letter = col_letters.get(col_idx, "?")
            print(f"  ║    {b}{letter}{r} → {header_name}{status}")

        print(f"  ║")
        print(f"  ║  {s}Pendientes:{r}  {b}{pending}{r}  │  {w}Completados:{r}  {b}{completed}{r}")

        print(f"""{h}{b}  ╚══════════════════════════════════════════════════════════╝{r}
""")

    # ═══════════════════════════════════════════════════════════
    # OPERACIONES DE DATOS
    # ═══════════════════════════════════════════════════════════

    def get_next_batch(self, n=3):
        """
        Retorna las próximas N filas que no han sido procesadas.
        Cada registro es un dict con los campos mapeados + row_idx.
        """
        if not self._sheet or not self._column_map:
            return []

        estado_col = self._column_map.get("estado")
        batch = []

        for row_idx in range(2, self._sheet.max_row + 1):
            if len(batch) >= n:
                break

            # Saltar filas ya completadas
            if estado_col:
                estado = self._sheet.cell(row=row_idx, column=estado_col).value
                if estado and str(estado).strip().lower() == "completado":
                    continue

            # Construir registro
            record = {"row_idx": row_idx}
            for field_name, col_idx in self._column_map.items():
                if field_name != "estado":
                    value = self._sheet.cell(row=row_idx, column=col_idx).value
                    record[field_name] = str(value).strip() if value else ""

            # Validar que al menos tiene nombre y contraseña
            if record.get("nombre") and record.get("contraseña"):
                batch.append(record)

        return batch

    async def mark_completed(self, row_idx):
        """Marca una fila como completada en el Excel (thread-safe)."""
        async with self._lock:
            estado_col = self._column_map.get("estado")
            if estado_col:
                self._sheet.cell(row=row_idx, column=estado_col, value="completado")
                self._workbook.save(self._file_path)

    def get_pending_count(self):
        """Retorna el número de filas pendientes."""
        pending, _ = self._count_status()
        return pending

    def get_completed_count(self):
        """Retorna el número de filas completadas."""
        _, completed = self._count_status()
        return completed

    def reload(self):
        """Recarga el workbook desde disco (para ver cambios externos)."""
        if self._file_path and os.path.exists(self._file_path):
            self._workbook = load_workbook(self._file_path)
            self._sheet = self._workbook.active

    # ═══════════════════════════════════════════════════════════
    # ACTUALIZACIÓN DE CORREO
    # ═══════════════════════════════════════════════════════════

    async def update_email(self, row_idx, new_email):
        """
        Actualiza el correo en el Excel cuando el operador lo cambió.
        Thread-safe con asyncio.Lock.
        """
        async with self._lock:
            correo_col = self._column_map.get("correo")
            if correo_col:
                self._sheet.cell(row=row_idx, column=correo_col, value=new_email)
                self._workbook.save(self._file_path)

    async def update_created_email(self, row_idx, created_email):
        """
        Actualiza el correo efectivamente creado en la columna 'correo_creado'.
        Thread-safe con asyncio.Lock.
        """
        async with self._lock:
            col_idx = self._column_map.get("correo_creado")
            if col_idx:
                self._sheet.cell(row=row_idx, column=col_idx, value=created_email)
                self._workbook.save(self._file_path)

    # ═══════════════════════════════════════════════════════════
    # EXPORTAR RESULTADOS
    # ═══════════════════════════════════════════════════════════

    def export_results(self, output_path=None):
        """
        Genera un Excel aparte con los datos actualizados
        (correos corregidos, estados, etc.).
        """
        if not self._file_path:
            print(colorize("  ❌ No hay Excel cargado.", "error"))
            return None

        if output_path is None:
            base, ext = os.path.splitext(self._file_path)
            output_path = f"{base}_resultados{ext}"

        # Guardar estado actual primero
        self._workbook.save(self._file_path)

        # Copiar como archivo de resultados
        shutil.copy2(self._file_path, output_path)
        print(colorize(f"  📤 Resultados exportados: {os.path.basename(output_path)}", "success"))
        return output_path
