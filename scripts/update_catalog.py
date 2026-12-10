#!/usr/bin/env python3
"""Actualiza catalog.json e img/ con los productos y precios actuales de tienda.mercadona.es.

Uso (desde la raíz del proyecto):  python3 scripts/update_catalog.py
Requiere: Python 3.9+ y Pillow  (pip install pillow)

No toca las listas de los usuarios (están en Upstash/Redis y se guardan por id de producto).
Los productos que Mercadona ya no vende se conservan marcados como retirados, con su
nombre y foto, para que las listas que los contienen se sigan viendo bien.
"""
import hashlib, io, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://tienda.mercadona.es/api/categories/"
IMG = "https://prod-mercadona.imgix.net/images/{}?fit=crop&h=80&w=80&fm=webp&q=70"
S, COLS, PER = 80, 10, 100           # tamaño de foto, columnas por hoja, fotos por hoja
UA = {"User-Agent": "Mozilla/5.0 (lista-compra catalog update)"}
# Cada almacén vende cosas algo distintas: se juntan varios para no dejarse productos.
# El primero manda cuando un producto aparece en varios (precio, nombre, foto).
WAREHOUSES = os.environ.get("MERCADONA_WH", "mad1,bcn1,vlc1,svq1,alc1").split(",")


def get(url, raw=False):
    err = None
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read() if raw else json.load(r)
        except Exception as e:  # reintenta ante cortes puntuales
            err = e
            time.sleep(2 * (i + 1))
    raise err


def load_old():
    path = os.path.join(ROOT, "catalog.json")
    if not os.path.exists(path):
        return [], []
    d = json.load(open(path, encoding="utf-8"))
    if isinstance(d, list):          # formato antiguo: solo la lista de productos
        return d, None
    return d["products"], d["cats"]


def old_sheet_crop(index, cache={}):
    s = index // PER
    if s not in cache:
        f = os.path.join(ROOT, "img", f"s{s}.webp")
        cache[s] = Image.open(f).convert("RGB") if os.path.exists(f) else None
    sh = cache[s]
    if sh is None:
        return None
    j = index % PER
    x, y = (j % COLS) * S, (j // COLS) * S
    return sh.crop((x, y, x + S, y + S))


def main():
    old, old_cats = load_old()
    legacy_cats = ["Aceite, especias y salsas","Agua y refrescos","Aperitivos","Arroz, legumbres y pasta","Azúcar, caramelos y chocolate","Bebé","Bodega","Cacao, café e infusiones","Carne","Cereales y galletas","Charcutería y quesos","Congelados","Conservas, caldos y cremas","Cuidado del cabello","Cuidado facial y corporal","Fitoterapia y parafarmacia","Fruta y verdura","Huevos, leche y mantequilla","Limpieza y hogar","Maquillaje","Marisco y pescado","Mascotas","Panadería y pastelería","Pizzas y platos preparados","Postres y yogures","Zumos"]
    old_cats = old_cats or legacy_cats

    # 1) Descargar el catálogo actual de cada almacén
    cats, prods, thumbs = [], {}, {}
    for wh in WAREHOUSES:
        before = len(prods)
        for c in get(f"{API}?lang=es&wh={wh}")["results"]:
            if c["name"] not in cats:
                cats.append(c["name"])
            ci = cats.index(c["name"])
            for sub in c["categories"]:
                d = get(f"{API}{sub['id']}/?lang=es&wh={wh}")
                for sc in d.get("categories", []):
                    for p in sc.get("products", []):
                        if p["id"] in prods:
                            continue
                        pi = p["price_instructions"]
                        fmt = ""
                        if pi.get("unit_size"):
                            us = pi["unit_size"]
                            us = int(us) if us == int(us) else us
                            fmt = f"{us} {pi.get('size_format') or ''}".strip()
                        price = float(pi["unit_price"]) if pi.get("unit_price") else 0
                        prods[p["id"]] = [p["id"], p["display_name"].strip(), (p.get("packaging") or "").strip(),
                                          fmt, price, ci]
                        thumbs[p["id"]] = p["thumbnail"].split("/images/")[1].split("?")[0]
                time.sleep(0.1)
        print(f"  almacén {wh}: +{len(prods) - before} (total {len(prods)})", file=sys.stderr)
    if len(prods) < 1000:
        sys.exit(f"Solo se descargaron {len(prods)} productos: parece un fallo, no se cambia nada.")

    # 2) Conservar los retirados (con su última información)
    old_index = {p[0]: i for i, p in enumerate(old)}
    gone = []
    for p in old:
        if p[0] in prods:
            continue
        cname = old_cats[p[5]] if p[5] < len(old_cats) else "Otros"
        if cname not in cats:
            cats.append(cname)
        gone.append([p[0], p[1], p[2], p[3], p[4], cats.index(cname), 1])
    gone_ids = {p[0]: p for p in gone}
    rows = [prods[p[0]] if p[0] in prods else gone_ids[p[0]] for p in old]   # cada producto conserva su sitio
    rows += [p for pid, p in prods.items() if pid not in old_index]          # los nuevos, al final

    # 3) Fotos: las nuevas se descargan; las de retirados salen de las hojas antiguas
    def fetch(pid):
        try:
            return pid, Image.open(io.BytesIO(get(IMG.format(thumbs[pid]), raw=True))).convert("RGBA")
        except Exception:
            return pid, None
    with ThreadPoolExecutor(16) as ex:
        pics = dict(ex.map(fetch, list(prods)))
    missing = 0
    for p in gone:
        pics[p[0]] = old_sheet_crop(old_index[p[0]])
    for pid, im in list(pics.items()):
        if im is None and pid in old_index:
            pics[pid] = old_sheet_crop(old_index[pid])   # si falla la descarga, se usa la foto anterior
        if pics[pid] is None:
            missing += 1

    os.makedirs(os.path.join(ROOT, "img"), exist_ok=True)
    sheets = (len(rows) + PER - 1) // PER
    for s in range(sheets):
        sh = Image.new("RGB", (COLS * S, COLS * S), "white")
        for j, p in enumerate(rows[s * PER:(s + 1) * PER]):
            im = pics.get(p[0])
            if im is None:
                continue
            if im.mode == "RGBA":
                bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im); im = bg
            sh.paste(im.convert("RGB").resize((S, S)), ((j % COLS) * S, (j // COLS) * S))
        sh.save(os.path.join(ROOT, "img", f"s{s}.webp"), "WEBP", quality=72, method=6)
    for f in os.listdir(os.path.join(ROOT, "img")):      # hojas sobrantes de antes
        if f.startswith("s") and f.endswith(".webp") and f[1:-5].isdigit() and int(f[1:-5]) >= sheets:
            os.remove(os.path.join(ROOT, "img", f))

    # 4) Escribir catalog.json (un producto por línea)
    with open(os.path.join(ROOT, "catalog.json"), "w", encoding="utf-8") as f:
        h = hashlib.sha1()
        for s in range(sheets):
            h.update(open(os.path.join(ROOT, "img", f"s{s}.webp"), "rb").read())
        # imgv cambia cuando cambian las fotos: obliga al navegador a bajar las hojas nuevas
        f.write('{"date":%s,"imgv":%s,\n"cats":%s,\n"products":[\n' % (
            json.dumps(time.strftime("%Y-%m-%d")), json.dumps(h.hexdigest()[:10]), json.dumps(cats, ensure_ascii=False)))
        f.write(",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows))
        f.write("\n]}\n")

    # 5) Resumen
    oldp = {p[0]: p for p in old}
    new_ids = [i for i in prods if i not in oldp]
    up = sum(1 for i, p in prods.items() if i in oldp and p[4] > oldp[i][4])
    down = sum(1 for i, p in prods.items() if i in oldp and p[4] < oldp[i][4])
    newly_gone = sum(1 for p in gone if not (len(oldp[p[0]]) > 6 and oldp[p[0]][6]))
    print(json.dumps({"productos_a_la_venta": len(prods), "nuevos": len(new_ids), "retirados_ahora": newly_gone,
                      "retirados_total": len(gone), "suben_de_precio": up, "bajan_de_precio": down,
                      "sin_foto": missing, "hojas": sheets}, ensure_ascii=False))


if __name__ == "__main__":
    main()
