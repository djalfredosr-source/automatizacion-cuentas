# 🚀 Automatización Masiva — Outlook + World Travel Awards

Sistema de automatización web con **Playwright Async** que registra cuentas en Outlook y World Travel Awards en paralelo, usando 3 contextos de incógnito independientes por ciclo con rotación de VPN por países europeos.

## 📋 Requisitos

- **Python 3.10+**
- **ExpressVPN Desktop** (instalado en Windows)
- **Excel (.xlsx)** con columnas: `nombre`, `apellidos`, `correo`, `correo_separado`, `contraseña`

## 🛠 Instalación

```bash
# 1. Clonar o descargar el proyecto
cd automatizacon_correos

# 2. Crear entorno virtual (ya creado)
python -m venv .venv

# 3. Activar entorno virtual
.venv\Scripts\activate

# 4. Instalar dependencias
pip install -r requirements.txt

# 5. Instalar navegador Chromium para Playwright
playwright install chromium
```

## 🚀 Uso

```bash
# Activar entorno virtual
.venv\Scripts\activate

# Ejecutar el programa
python main.py
```

### Menú Principal

```
[1] 📂 Subir / Seleccionar Excel     → Abre diálogo nativo de Windows
[2] 📊 Analizar columnas del Excel   → Muestra resumen de columnas detectadas
[3] 🚀 Iniciar automatización        → Lanza ciclos de 3 contextos paralelos
[4] 🌐 Verificar IP actual (VPN)     → Muestra tu IP pública
[5] ❌ Salir
```

### Flujo de Automatización

1. **Selecciona tu Excel** → se copia a `data/` como respaldo
2. **Analiza las columnas** → verifica que detectó correctamente las 5 columnas
3. **Inicia la automatización**:
   - Se rota la VPN a un país europeo aleatorio
   - Se abre 1 navegador Chromium con 3 contextos independientes
   - Cada contexto registra una cuenta en Outlook hasta el CAPTCHA
   - **Resuelves los CAPTCHAs manualmente** y presionas ENTER
   - Cada contexto continúa al registro de WTA
   - Las filas completadas se marcan en el Excel

## 📂 Estructura del Proyecto

```
automatizacon_correos/
├── .venv/                  # Entorno virtual Python
├── data/                   # Excel subido (respaldo)
├── src/
│   ├── config.py           # Configuración centralizada
│   ├── vpn_manager.py      # ExpressVPN Desktop Manager
│   ├── excel_manager.py    # Carga, análisis y gestión del Excel
│   ├── outlook_bot.py      # Bot de registro en Outlook (async)
│   ├── wta_bot.py          # Bot de registro en WTA (async)
│   └── orchestrator.py     # Orquestador de ciclos paralelos
├── main.py                 # Punto de entrada
├── requirements.txt        # Dependencias
└── README.md
```

## ⚠ Notas Importantes

- Los **selectores CSS** están marcados con `# SELECTOR` en el código para fácil mantenimiento
- Si un contexto falla, los otros 2 continúan normalmente
- La VPN rota **una sola vez por ciclo de 3**, no por cada contexto
- El Excel se guarda automáticamente después de cada fila completada
