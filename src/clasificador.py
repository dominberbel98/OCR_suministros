import os, io, re, shutil
from datetime import datetime
from PIL import Image, ImageEnhance, ImageOps
import fitz  # PyMuPDF
import pytesseract
from pytesseract import Output

# ==========================
# CONFIG
# ==========================
CONF_UMBRAL = 80  # confianza mínima OCR
INPUT_DIR = "albaranes"  # carpeta con los PDFs/JPG/PNGs
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_ROOT = f"salida_{RUN_ID}"
os.makedirs(OUTPUT_ROOT, exist_ok=True)

# ==========================
# UTILIDADES
# ==========================
def postprocesar_texto(txt: str) -> str:
    txt = txt.replace("\n", " ")
    txt = re.sub(r"[^\w/:.\- ]", " ", txt)
    txt = re.sub(r"\s{2,}", " ", txt)
    return txt.strip().upper()

def pdf_to_images(pdf_path):
    """Convierte PDF a lista de imágenes (bytes)."""
    doc = fitz.open(pdf_path)
    return [page.get_pixmap(dpi=400).pil_tobytes(format="png") for page in doc]

def prepare_crop(img_bytes, box=None):
    """Recorta, pasa a escala de grises, autocontraste y sube contraste."""
    im = Image.open(io.BytesIO(img_bytes)).convert("L")
    im = ImageOps.autocontrast(im)
    if box:
        im = im.crop(box)
    im = ImageEnhance.Contrast(im).enhance(2.0)
    return im

def mean_conf_of_digits(data_dict):
    """Confianza media solo sobre tokens con dígitos."""
    confs = []
    for t, c in zip(data_dict["text"], data_dict["conf"]):
        if t and re.search(r"\d", t):
            try:
                confs.append(float(c))
            except:
                pass
    return (sum(confs) / len(confs)) if confs else 0.0

def ocr_num_albaran(pil_img):
    """Lee SOLO dígitos en la zona del albarán."""
    cfg = "--oem 1 --psm 6 -c tessedit_char_whitelist=0123456789"
    data = pytesseract.image_to_data(pil_img, lang="eng", config=cfg, output_type=Output.DICT)
    raw = " ".join([t for t in data["text"] if t])
    raw_digits = re.sub(r"[^\d]+", " ", raw)
    candidatos = re.findall(r"\b(\d{4,6})\b", raw_digits)

    if not candidatos:
        txt2 = pytesseract.image_to_string(pil_img, lang="eng", config=cfg)
        candidatos = re.findall(r"\b(\d{4,6})\b", txt2)

    if not candidatos:
        return None, 0.0

    conf_media = mean_conf_of_digits(data)
    mejor = candidatos[0]
    return mejor, conf_media

def ocr_fecha(pil_img):
    """Lee fecha dd/mm/yyyy o dd-mm-yyyy."""
    cfg = "--oem 1 --psm 6"
    txt = pytesseract.image_to_string(pil_img, lang="spa", config=cfg)
    txt = postprocesar_texto(txt)
    m = re.search(r"\b(0?[1-9]|[12][0-9]|3[01])[\/\-](0?[1-9]|1[0-2])[\/\-](\d{4})\b", txt)
    if not m:
        return None
    d, mth, y = m.groups()
    try:
        return datetime.strptime(f"{d}/{mth}/{y}", "%d/%m/%Y")
    except:
        return None

def extract_data_from_file(path):
    """Extrae (ALxxxxx, fecha) del documento."""
    if path.lower().endswith(".pdf"):
        pages = pdf_to_images(path)
    else:
        with open(path, "rb") as f:
            pages = [f.read()]

    best_al, best_fecha = None, None

    for img_bytes in pages:
        im_full = Image.open(io.BytesIO(img_bytes))
        W, H = im_full.size

        # Cajas
        box_albaran = (int(W*0.05), int(H*0.02), int(W*0.50), int(H*0.20))
        box_fecha   = (int(W*0.05), int(H*0.02), int(W*0.50), int(H*0.20))

        # --- ALBARÁN ---
        crop_alb = prepare_crop(img_bytes, box_albaran)
        num, conf_media = ocr_num_albaran(crop_alb)
        if num and conf_media >= CONF_UMBRAL:
            best_al = f"AL{num}"
        else:
            cfg_full = "--oem 1 --psm 6"
            txt_alb = pytesseract.image_to_string(crop_alb, lang="spa", config=cfg_full)
            txt_alb = postprocesar_texto(txt_alb)
            m1 = re.search(r"\bAL\s*[-:]?\s*(\d{4,6})\b", txt_alb)
            m2 = re.search(r"REF\.?\s*AL\s*[-:]?\s*(\d{4,6})\b", txt_alb)
            if m1 or m2:
                best_al = f"AL{(m1 or m2).group(1)}"

        # --- FECHA ---
        crop_fec = prepare_crop(img_bytes, box_fecha)
        f = ocr_fecha(crop_fec)
        if not f:
            crop_full = prepare_crop(img_bytes, None)
            f = ocr_fecha(crop_full)
        if f:
            best_fecha = f

        if best_al and best_fecha:
            break

    return best_al, best_fecha

def _safe_move(src_path, dst_dir, dst_name):
    """Mueve evitando colisiones añadiendo sufijo __1, __2... si hace falta."""
    os.makedirs(dst_dir, exist_ok=True)
    base, ext = os.path.splitext(dst_name)
    destino = os.path.join(dst_dir, dst_name)
    i = 1
    while os.path.exists(destino):
        destino = os.path.join(dst_dir, f"{base}__{i}{ext}")
        i += 1
    shutil.move(src_path, destino)
    return destino

# ==========================
# CLASIFICACIÓN
# ==========================
def guardar_en_carpeta(path, albaran, fecha):
    """Clasifica por año y millar dentro de OUTPUT_ROOT."""
    m = re.search(r"\d{1,6}", albaran or "")
    if not m:
        print(f"❌ Número inválido: {albaran}")
        return
    numero = int(m.group().lstrip("0") or "0")
    milesima = (numero // 1000) * 1000
    year = fecha.year
    destino_dir = os.path.join(OUTPUT_ROOT, f"{year}", f"{milesima:06d}")
    nuevo_nombre = f"{albaran}_{os.path.basename(path)}"
    destino = _safe_move(path, destino_dir, nuevo_nombre)
    print(f"✅ {os.path.basename(path)} → {destino}")

def guardar_no_clasificado(path, albaran, fecha):
    """Guarda bajo OUTPUT_ROOT/no_clasificados en subcarpetas según el caso."""
    base_path = os.path.join(OUTPUT_ROOT, "no_clasificados")
    if not albaran and not fecha:
        sub, base = "sin_datos", "SIN_DATOS"
    elif not albaran:
        sub = "sin_albaran"; base = fecha.strftime("%Y-%m-%d") if fecha else "FECHA_DESCONOCIDA"
    elif not fecha:
        sub = "sin_fecha"; base = albaran
    else:
        sub = "otros"; base = f"{albaran}_{fecha.strftime('%Y-%m-%d')}"
    destino_dir = os.path.join(base_path, sub)
    nuevo_nombre = f"{base}_{os.path.basename(path)}"
    destino = _safe_move(path, destino_dir, nuevo_nombre)
    print(f"📂 {os.path.basename(path)} → {destino}")

# ==========================
# MAIN
# ==========================
def main():
    if not os.path.exists(INPUT_DIR):
        print(f"⚠️ No existe la carpeta '{INPUT_DIR}'. Crea la carpeta y coloca tus albaranes allí.")
        return

    for archivo in os.listdir(INPUT_DIR):
        ruta = os.path.join(INPUT_DIR, archivo)
        if not os.path.isfile(ruta):
            continue
        albaran, fecha = extract_data_from_file(ruta)
        print(f"\n📄 {archivo} → Albarán: {albaran} | Fecha: {fecha}")

        if albaran and fecha:
            guardar_en_carpeta(ruta, albaran, fecha)
        elif albaran:
            guardar_no_clasificado(ruta, albaran, None)
        elif fecha:
            guardar_no_clasificado(ruta, None, fecha)
        else:
            guardar_no_clasificado(ruta, None, None)

    # Crear ZIP final
    zip_path = shutil.make_archive(f"archivos_clasificados_{RUN_ID}", "zip", OUTPUT_ROOT)
    print(f"\n📦 ZIP creado en {zip_path}")

if __name__ == "__main__":
    main()
