# 📑 Clasificador de Albaranes con OCR

Este proyecto procesa **PDFs o imágenes de albaranes** y los clasifica automáticamente en carpetas según su **número de albarán** y **fecha**.  
Está pensado para organizar documentos de forma rápida y mantener un archivo limpio.

---

## 🚀 Funcionalidades
- Extrae el número de albarán (ejemplo: `AL12345`).
- Detecta la fecha del documento (`dd/mm/yyyy` o `dd-mm-yyyy`).
- Clasifica los archivos en carpetas:
  - `año/millar/`
  - `no_clasificados/` si falta algún dato.
- Genera un archivo ZIP con la clasificación.

---

## ⚙️ Requisitos

### Dependencias del sistema
Instala **Tesseract OCR** y **Poppler** (para PDFs):

```bash
sudo apt-get install -y tesseract-ocr tesseract-ocr-spa poppler-utils
