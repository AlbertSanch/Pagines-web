"""Genera la web estática de «¿Cuántos se llaman?» en cuantossellaman/web/ a partir de /data.

Uso:
    python cuantossellaman/scripts/generar_web.py                 # umbral por defecto
    python cuantossellaman/scripts/generar_web.py --umbral 2000   # menos páginas de nombre

Umbral de indexación: un nombre tiene página propia (indexable y en el sitemap) si lo llevan al
menos UMBRAL personas en España (sumando hombres y mujeres) o si aparece en alguna tabla de
ranking del INE (top por provincia, por década o de bebés). El resto se consulta solo desde el
buscador, que lee /indice/<letra>.json y no crea ninguna URL.
"""
import argparse
import json
import re
import shutil
import sys
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tildes import mostrar, mostrar_apellido, normalizar  # noqa: E402
import articulos  # noqa: E402
import santoral  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "data"
WEB = RAIZ / "web"
PLANTILLA = RAIZ / "plantilla"
SIGNIFICADOS = RAIZ / "content" / "significados"
ORIGENES_APELLIDOS = RAIZ / "content" / "significados-apellidos"
DOMINIO = "https://cuantossellaman.es"
SITIO = "¿Cuántos se llaman?"
RUTA_COMO_TU = "/cuantos-se-llaman-como-tu/"
ENLACE_COMO_TU = (f'<p class="ct-enlace">¿Y con tus apellidos? <a href="{RUTA_COMO_TU}">Calcula cuántas personas se llaman '
                  'exactamente como tú</a>.</p>')
SANTOS = {}  # nombre normalizado -> entrada del santoral (solo confianza «alta»); se carga en main()
ADSENSE = "ca-pub-8810566450749484"  # la misma cuenta que Ahorrómetro
# Modo de consentimiento de Google: en el EEE, Reino Unido y Suiza no hay cookies de publicidad hasta
# que el visitante acepta en el mensaje de Google (AdSense → Privacidad y mensajes); fuera, sí.
REGIONES_CONSENTIMIENTO = ["AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT",
                           "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS", "LI", "NO", "GB", "CH"]
CABECERA_ANUNCIOS = (
    '<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}'
    'gtag("consent","default",{ad_storage:"denied",ad_user_data:"denied",ad_personalization:"denied",analytics_storage:"denied",'
    f'wait_for_update:500,region:{json.dumps(REGIONES_CONSENTIMIENTO, separators=(",", ":"))}}});'
    'gtag("consent","default",{ad_storage:"granted",ad_user_data:"granted",ad_personalization:"granted",analytics_storage:"granted"});</script>\n'
    # Los anuncios solo se cargan para navegadores que parecen de España o en español: desde dic. 2026 llegan miles de
    # visitas automáticas (sobre todo de China y EE. UU.) que hicieron que AdSense limitara la cuenta por tráfico no válido.
    # Un navegador automatizado (navigator.webdriver), o con idioma y huso horario de fuera, no pide anuncios.
    '<script>(function(){var l=(navigator.languages||[navigator.language||""]).join(",").toLowerCase(),z="";'
    'try{z=Intl.DateTimeFormat().resolvedOptions().timeZone||""}catch(e){}'
    'var es=/(^|,)(es|ca|gl|eu)(-|,|$)/.test(l)||/^(Europe\\/Madrid|Atlantic\\/Canary|Africa\\/Ceuta)$/.test(z);'
    'if(!es||navigator.webdriver)return;var s=document.createElement("script");s.async=true;s.crossOrigin="anonymous";'
    f's.src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE}";document.head.appendChild(s)}})();</script>')
# Vuelve a abrir el mensaje de consentimiento de Google
CONFIGURAR_COOKIES = ('<a href="#" onclick="window.googlefc=window.googlefc||{};googlefc.callbackQueue=googlefc.callbackQueue||[];'
                      'googlefc.callbackQueue.push(function(){googlefc.showRevocationMessage()});return false">Configurar cookies</a>')
UMBRAL_POR_DEFECTO = 1000
UMBRAL_APELLIDOS_POR_DEFECTO = 1000  # personas con ese PRIMER apellido para tener página propia
# Desde el 3 nov 2026 solo van a Google (y al sitemap) los nombres y apellidos de al menos 5.000 personas: tras la caída
# del 26 oct, el resto (miles de páginas casi iguales con pocas personas) sigue existiendo pero con noindex.
UMBRAL_INDEXABLE = 5000
# Desde el 23 nov 2026 (sigue sin volver a Google): solo son indexables los nombres y apellidos que Google ya enseñaba
# (data/indexables.json, al menos 20 impresiones en Search Console) y los TOP_INDEXABLES más frecuentes; las demás
# páginas siguen existiendo para el buscador de la web, con noindex y fuera del sitemap.
TOP_INDEXABLES = 100
INDEXABLES_GSC = json.loads((Path(__file__).resolve().parent.parent / "data" / "indexables.json").read_text(encoding="utf-8"))


def marcar_indexables(entradas, tipo, peso):
    top = {id(e) for e in sorted((e for e in entradas if e["pagina"]), key=lambda e: -peso(e))[:TOP_INDEXABLES]}
    gsc = set(INDEXABLES_GSC[tipo])
    for e in entradas:
        e["indexable"] = e["pagina"] and peso(e) >= UMBRAL_INDEXABLE and (id(e) in top or e["slug"] in gsc)
MIN_PAGINAS = 500  # si salen menos, algo ha ido mal: el script falla para no publicar una web rota

TITULAR = {"nombre": "Albert Sanchez Guiu", "nif": "48167483D", "domicilio": "La Roca del Vallès (Barcelona), España",
           "email": "contacto@cuantossellaman.es"}

PROVINCIAS = {
    "01": "Álava", "02": "Albacete", "03": "Alicante", "04": "Almería", "05": "Ávila", "06": "Badajoz",
    "07": "Baleares", "08": "Barcelona", "09": "Burgos", "10": "Cáceres", "11": "Cádiz", "12": "Castellón",
    "13": "Ciudad Real", "14": "Córdoba", "15": "A Coruña", "16": "Cuenca", "17": "Girona", "18": "Granada",
    "19": "Guadalajara", "20": "Gipuzkoa", "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León",
    "25": "Lleida", "26": "La Rioja", "27": "Lugo", "28": "Madrid", "29": "Málaga", "30": "Murcia",
    "31": "Navarra", "32": "Ourense", "33": "Asturias", "34": "Palencia", "35": "Las Palmas", "36": "Pontevedra",
    "37": "Salamanca", "38": "Santa Cruz de Tenerife", "39": "Cantabria", "40": "Segovia", "41": "Sevilla",
    "42": "Soria", "43": "Tarragona", "44": "Teruel", "45": "Toledo", "46": "Valencia", "47": "Valladolid",
    "48": "Bizkaia", "49": "Zamora", "50": "Zaragoza", "51": "Ceuta", "52": "Melilla",
}
# Comunidades para los apellidos típicos: (nombre, gentilicio en plural, provincias). Solo se publican las que tienen al menos 8.
COMUNIDADES_APE = {
    "galicia": ("Galicia", "gallegos", ["15", "27", "32", "36"]), "pais-vasco": ("el País Vasco", "vascos", ["01", "20", "48"]),
    "asturias": ("Asturias", "asturianos", ["33"]), "cantabria": ("Cantabria", "cántabros", ["39"]), "navarra": ("Navarra", "navarros", ["31"]),
    "aragon": ("Aragón", "aragoneses", ["22", "44", "50"]), "canarias": ("Canarias", "canarios", ["35", "38"]),
    "baleares": ("Baleares", "baleares", ["07"]), "valenciana": ("la Comunidad Valenciana", "valencianos", ["03", "12", "46"]),
    "murcia": ("la Región de Murcia", "murcianos", ["30"]), "castilla-y-leon": ("Castilla y León", "castellanos y leoneses", ["05", "09", "24", "34", "37", "40", "42", "47", "49"]),
    "la-rioja": ("La Rioja", "riojanos", ["26"]), "castilla-la-mancha": ("Castilla-La Mancha", "manchegos", ["02", "13", "16", "19", "45"]),
    "extremadura": ("Extremadura", "extremeños", ["06", "10"]), "cataluna": ("Cataluña", "catalanes", ["08", "17", "25", "43"]),
    "andalucia": ("Andalucía", "andaluces", ["04", "11", "14", "18", "21", "23", "29", "41"]), "madrid": ("la Comunidad de Madrid", "madrileños", ["28"]),
}
SEXO = {"H": ("hombre", "hombres", "niños"), "M": ("mujer", "mujeres", "niñas")}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def slug(texto, ene="n", ce="c"):
    t = normalizar(texto).replace("ñ", ene).replace("ç", ce)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def asignar_slugs(entradas, peso):
    """Da a cada entrada un slug único. Si dos formas coinciden sin la ñ o la ç (Marina y Mariña,
    Muñoz y Munoz), la más frecuente se queda el slug corto y la otra usa «ny» o «ss» (marinya)
    o, si tampoco basta, un número (Pena -> pena-2, porque Peña ya es pena)."""
    usados = set()
    for e in sorted(entradas, key=lambda x: (-peso(x), x["k"])):
        for propuesta in (slug(e["k"]), slug(e["k"], "ny", "ss")):
            if propuesta not in usados:
                break
        base, i = propuesta, 2
        while propuesta in usados:
            propuesta, i = f"{base}-{i}", i + 1
        usados.add(propuesta)
        e["slug"] = propuesta


def bloque_compartir(texto, ruta):
    """Botones para compartir la cifra: WhatsApp y X funcionan sin JavaScript; «Más» y «Copiar» los activa compartir.js."""
    url = DOMINIO + ruta
    wa = quote(f"{texto} {url}")
    x = f"text={quote(texto)}&amp;url={quote(url)}"
    return (f'<div class="compartir"><span>Compártelo:</span>'
            f'<a class="btn-c wa" href="https://wa.me/?text={wa}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="btn-c" href="https://twitter.com/intent/tweet?{x}" target="_blank" rel="noopener">X</a>'
            f'<button type="button" class="btn-c" data-compartir hidden data-texto="{escape(texto)}" data-url="{url}">Más…</button>'
            f'<button type="button" class="btn-c" data-copiar="{url}" hidden>Copiar enlace</button></div>'
            f'<script src="/assets/compartir.js?v={VERSION}" defer></script>')


# Índices cruzados para avisar cuando un nombre es también apellido (Alberto, Miguel…); los rellena main()
CRUCE = {"nombres": {}, "apellidos": {}}


def nota_cruce(k, tipo):
    """En la página del apellido Alberto: «¿Buscabas el nombre Alberto?» (y al revés)."""
    if tipo == "apellido":
        x = CRUCE["nombres"].get(k)
        if x and x["pagina"]:
            return (f'<p class="note">¿Buscabas el nombre? En España hay {n(x["total"])} personas que se llaman {escape(x["mostrar"])}: '
                    f'<a href="/nombre/{x["slug"]}/">ver el nombre {escape(x["mostrar"])}</a>.</p>')
    else:
        x = CRUCE["apellidos"].get(k)
        if x and x["pagina"]:
            return (f'<p class="note">{escape(x["mostrar"])} también es apellido: {n(x["p1"])} personas lo tienen como primer apellido. '
                    f'<a href="/apellido/{x["slug"]}/">Ver el apellido {escape(x["mostrar"])}</a>.</p>')
    return ""


def nota_variantes(e, ruta, buscar, cifra):
    """«No confundir con Mariña (948 personas)»: el INE cuenta por separado las formas con y sin ñ, ç o ·."""
    if not e["var"]:
        return ""
    enlaces = []
    for v in sorted(e["var"], key=cifra, reverse=True):
        destino = f"{ruta}{v['slug']}/" if v["pagina"] else f"/?{buscar}q={quote(v['mostrar'])}"
        enlaces.append(f'<a href="{destino}">{escape(v["mostrar"])}</a> ({n(cifra(v))} personas)')
    return (f'<p class="note">No confundir con {" ni con ".join(enlaces)}: el INE cuenta por separado '
            f'cada forma de escribirlo.</p>')


def variantes(idx):
    """Agrupa las formas que solo se distinguen por la ñ o la ç, para enlazarlas entre sí."""
    grupos = {}
    for e in idx.values():
        grupos.setdefault(e["k"].replace("ñ", "n").replace("ç", "c"), []).append(e)
    for e in idx.values():
        e["var"] = [x for x in grupos[e["k"].replace("ñ", "n").replace("ç", "c")] if x is not e]


def n(x):
    return f"{x:,}".replace(",", ".")


def dec(x):
    return f"{x:.1f}".replace(".", ",")


def fecha_larga(iso):
    a, m, d = iso.split("-")
    return f"{int(d)} de {MESES[int(m) - 1]} de {a}"


def etiqueta_decada(clave, d):
    if clave == "antes-1930":
        return "antes de 1930"
    return f"años {str(d['desde'])[2:]}" if d["desde"] < 2000 else f"años {d['desde']}"


def titulo_decada(clave, d):
    if clave == "antes-1930":
        return "Nombres más comunes de los nacidos antes de 1930"
    return f"Nombres más comunes de los nacidos en los {etiqueta_decada(clave, d)}"


# ------------------------------------------------------------------------------------- Carga
def cargar():
    leer = lambda f: json.loads((DATOS / f).read_text(encoding="utf-8"))  # noqa: E731
    return leer("nombres.json"), leer("provincias.json"), leer("decadas.json"), leer("bebes.json"), leer("apellidos.json")


def construir_indice(nombres, provincias, decadas, bebes, umbral):
    """Une hombres y mujeres por forma normalizada y decide qué nombres tienen página."""
    idx = {}
    for s in "HM":
        for x in nombres[s]:
            k = normalizar(x["n"])
            e = idx.setdefault(k, {"k": k, "ine": x["n"], "mostrar": mostrar(x["n"]), "H": None, "M": None})
            if e[s]:  # dos filas del INE con la misma forma: no pisar una con otra sin avisar
                raise SystemExit(f"Nombre repetido en los datos del INE: {x['n']} y {e['ine']}")
            e[s] = {"f": x["f"], "r": x["r"], "e": x["e"]}
    for e in idx.values():
        e["total"] = sum(e[s]["f"] for s in "HM" if e[s])
        e["prov"], e["dec"], e["beb"] = [], {}, {}
    asignar_slugs(idx.values(), lambda x: x["total"])
    variantes(idx)

    en_listas = set()
    for cod, p in provincias.items():
        for s in "HM":
            for pos, (nom, f) in enumerate(p[s], 1):
                k = normalizar(nom)
                en_listas.add(k)
                if k in idx:
                    idx[k]["prov"].append({"cod": cod, "s": s, "pos": pos, "f": f})
    for clave, d in decadas.items():
        for s in "HM":
            for pos, (nom, f) in enumerate(d.get(s, []), 1):
                k = normalizar(nom)
                en_listas.add(k)
                if k in idx:
                    idx[k]["dec"].setdefault(clave, {})[s] = {"pos": pos, "f": f}
    for anio, zonas in bebes.items():
        for s in "HM":
            for pos, (nom, f) in enumerate(zonas["espana"][s]["top"], 1):
                k = normalizar(nom)
                en_listas.add(k)
                if k in idx:
                    idx[k]["beb"].setdefault(anio, {})[s] = {"pos": pos, "f": f}
            for zona, z in zonas.items():
                if zona != "espana":
                    for nom, _ in z[s]["top"]:
                        en_listas.add(normalizar(nom))

    for e in idx.values():
        e["pagina"] = e["total"] >= umbral or e["k"] in en_listas
    marcar_indexables(list(idx.values()), "nombre", lambda x: x["total"])
    return idx


# ------------------------------------------------------------------------------------ Plantilla
def pagina(ruta, titulo, descripcion, cuerpo, migas=None, extra_ld=None, indexable=True):
    """ruta: '/nombre/albert/' (con barras). migas: [(texto, ruta o None), ...]."""
    url = DOMINIO + ruta
    migas = migas or []
    ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": t, "item": DOMINIO + (r or ruta)}
        for i, (t, r) in enumerate([("Inicio", "/")] + migas)]}] if migas else []
    ld += extra_ld or []
    migas_html = ""
    if migas:
        partes = ['<a href="/">Inicio</a>'] + [f'<a href="{r}">{escape(t)}</a>' if r else escape(t) for t, r in migas]
        migas_html = f'<nav class="breadcrumbs" aria-label="Ruta">{" › ".join(partes)}</nav>'
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titulo)}</title>
<meta name="description" content="{escape(descripcion)}">
<link rel="canonical" href="{url}">
{'' if indexable else '<meta name="robots" content="noindex">'}
<meta name="theme-color" content="#3f51c4">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{SITIO}">
<meta property="og:locale" content="es_ES">
<meta property="og:title" content="{escape(titulo)}">
<meta property="og:description" content="{escape(descripcion)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{DOMINIO}/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
{f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>' if ld else ''}
<link rel="stylesheet" href="/assets/style.css?v={VERSION}">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" type="image/png" sizes="96x96" href="/favicon-96.png">
<link rel="icon" type="image/png" sizes="192x192" href="/favicon-192.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
{CABECERA_ANUNCIOS}
</head>
<body>
<header class="site-header">
  <div class="container">
    <a href="/" class="logo"><span class="logo-mark">?</span><span>¿Cuántos se <span class="hl">llaman</span>?</span></a>
    <nav class="nav">
      <a href="/apellidos/">Apellidos</a>
      <a href="/provincias/">Por provincia</a>
      <a href="/decadas/">Por década</a>
      <a href="/bebes/">Bebés</a>
      <a href="/ideas/">Ideas</a>
      <a href="/articulos/">Artículos</a>
      <a href="/juego/">Juego</a>
      <a href="/santoral/">Santoral</a>
      <a href="/sobre-los-datos/">Sobre los datos</a>
    </nav>
  </div>
</header>
<main class="container">
{migas_html}
{cuerpo}
</main>
<footer class="site-footer">
  <div class="container">
    <p><strong>{SITIO}</strong> responde cuántas personas se llaman o se apellidan de cada forma en España con los datos oficiales del Instituto Nacional de Estadística (INE).</p>
    <div class="links"><a href="/">Buscar un nombre</a><a href="/apellidos/">Apellidos</a><a href="/provincias/">Provincias</a><a href="/decadas/">Décadas</a><a href="/bebes/">Bebés</a><a href="/nombres/">Nombres de la A a la Z</a><a href="/apellidos/a/">Apellidos de la A a la Z</a><a href="/ideas/">Ideas para bebé</a><a href="/cuantos-se-llaman-como-tu/">Nombre y apellidos como tú</a><a href="/tu-nombre-el-ano-que-naciste/">Tu nombre el año que naciste</a><a href="/nombres-en-peligro-de-extincion/">Nombres en peligro de extinción</a><a href="/articulos/">Artículos</a><a href="/juego/">Juego diario</a><a href="/santoral/">Santoral</a><a href="/sobre-nosotros/">Sobre nosotros</a><a href="/sobre-los-datos/">Sobre los datos</a><a href="/contacto/">Contacto</a><a href="/aviso-legal/">Aviso legal</a><a href="/privacidad/">Privacidad y cookies</a>{CONFIGURAR_COOKIES}</div>
    <p>Fuente: INE. Datos reutilizados conforme a sus condiciones de uso; esta web no está vinculada al INE.</p>
  </div>
</footer>
</body>
</html>
"""


def guardar(ruta, html):
    destino = WEB / ruta.strip("/") / "index.html" if ruta.endswith("/") else WEB / ruta.lstrip("/")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html, encoding="utf-8")


def enlace(idx, nombre_ine, texto=None):
    e = idx.get(normalizar(nombre_ine))
    t = escape(texto or (e["mostrar"] if e else mostrar(nombre_ine)))
    return f'<a href="/nombre/{e["slug"]}/">{t}</a>' if e and e["pagina"] else t


def tabla_ranking(idx, lista, sexo, extra_por_mil=None):
    filas = "".join(f'<tr><td class="num">{i}</td><td>{enlace(idx, nom)}</td><td class="num">{n(f)}</td></tr>'
                    for i, (nom, f) in enumerate(lista, 1))
    return (f'<div class="table-wrap"><table class="data"><thead><tr><th class="num">#</th><th>Nombre de {SEXO[sexo][0]}</th>'
            f'<th class="num">Personas</th></tr></thead><tbody>{filas}</tbody></table></div>')


def barras(filas_datos):
    """filas_datos: [(etiqueta, valor o None, texto_valor)]"""
    maximo = max([v for _, v, _ in filas_datos if v] or [1])
    li = ""
    for et, v, tv in filas_datos:
        if v:
            li += f'<li><span>{escape(et)}</span><span class="barra"><span style="width:{max(2, v / maximo * 100):.1f}%"></span></span><span class="v">{tv}</span></li>'
        else:
            li += f'<li class="vacio"><span>{escape(et)}</span><span class="barra"></span><span class="v">{tv}</span></li>'
    return f'<ul class="barras">{li}</ul>'


def top3(idx, lista, k=3):
    """Lista ordenada corta: 1. Lucía 3.325 · 2. Sofía 2.830 · 3. Martina 2.364"""
    return '<ol class="top3">' + "".join(f"<li>{enlace(idx, x)} <small>{n(f)}</small></li>" for x, f in lista[:k]) + "</ol>"


def movimientos(lista, anterior):
    """Compara dos tops del INE: nombres nuevos, los que más suben y los que más bajan (dentro del top)."""
    antes = {x: i for i, (x, _) in enumerate(anterior, 1)}
    ahora = {x: i for i, (x, _) in enumerate(lista, 1)}
    nuevos = [(x, ahora[x]) for x, _ in lista if x not in antes]
    cambios = [(x, antes[x] - ahora[x], ahora[x]) for x, _ in lista if x in antes]
    suben = sorted([c for c in cambios if c[1] > 0], key=lambda c: -c[1])[:5]
    bajan = sorted([c for c in cambios if c[1] < 0], key=lambda c: c[1])[:5]
    return nuevos, suben, bajan


def bloque_movimientos(idx, lista, anterior, etiqueta):
    """Columna «Niños» o «Niñas» del panel de cambios: suben, bajan y nuevos en el top."""
    nuevos, suben, bajan = movimientos(lista, anterior)
    fila = lambda x, insignia, p: (f'<li><span class="mov-nombre">{enlace(idx, x)}</span>{insignia}'  # noqa: E731
                                   f'<span class="mov-pos">{p}.º</span></li>')
    html = f'<section class="mov"><h3>{etiqueta}</h3>'
    if suben:
        html += '<h4>Los que más suben</h4><ul class="mov-lista">' + "".join(
            fila(x, f'<span class="mov-badge sube" title="Sube {d} puestos">▲ {d}</span>', p) for x, d, p in suben) + "</ul>"
    if bajan:
        html += '<h4>Los que más bajan</h4><ul class="mov-lista">' + "".join(
            fila(x, f'<span class="mov-badge baja" title="Baja {-d} puestos">▼ {-d}</span>', p) for x, d, p in bajan) + "</ul>"
    if nuevos:
        html += '<h4>Nuevos en el top 100</h4><ul class="mov-lista">' + "".join(
            fila(x, '<span class="mov-badge nuevo" title="No estaba entre los 100 primeros el año anterior">nuevo</span>', p) for x, p in nuevos) + "</ul>"
    return html + "</section>"


def panel_movimientos(idx, bebes, anio, anterior, titulo, extra=""):
    a, b = bebes[anio]["espana"], bebes[anterior]["espana"]
    return (f'<div class="content"><h2>{titulo}</h2><p class="updated">Cambios de puesto entre los 100 nombres más puestos de {anterior} y de {anio}.</p>'
            '<div class="mov-grid">'
            + bloque_movimientos(idx, a["H"]["top"], b["H"]["top"], "Niños")
            + bloque_movimientos(idx, a["M"]["top"], b["M"]["top"], "Niñas")
            + f"</div>{extra}</div>")


# ---------------------------------------------------------------------------------- Página nombre
def similares(e, idx, por_total):
    primera = e["k"].split()[0]
    raiz = primera[:4]
    variantes = [x for x in por_total if x is not e and x["pagina"] and len(x["k"].split()) <= 2
                 and x["k"].split()[0][:4] == raiz and abs(len(x["k"].split()[0]) - len(primera)) <= 3]
    variantes = sorted(variantes, key=lambda x: (x["k"].split()[0] != primera, -x["total"]))[:8]
    pos = por_total.index(e)
    cerca = [x for x in por_total[max(0, pos - 6):pos + 7] if x is not e and x["pagina"] and x not in variantes][:8]
    return variantes, cerca


# Amazon Afiliados (misma cuenta que Ahorrómetro, con su propio ID de seguimiento). Son búsquedas en Amazon con el nombre, no
# productos concretos: no caducan ni hay que mantener precios.
AMAZON_TAG = "cuantossellaman-21"
AVISO_AMAZON = "Como Afiliado de Amazon, obtengo ingresos por las compras adscritas que cumplen los requisitos aplicables."
REGALOS_BEBE = [("🧸", "Manta con su nombre", "manta bebe personalizada nombre", "Bordada o estampada: un regalo de nacimiento que se guarda años."),
                ("👶", "Body o babero con nombre", "body bebe personalizado nombre", "Para las primeras fotos y para regalar en la visita al recién nacido."),
                ("🖼️", "Cuadro de nacimiento", "cuadro nacimiento personalizado nombre", "Con el nombre, la fecha, el peso y la hora en que nació."),
                ("🎒", "Mochila infantil con nombre", "mochila infantil personalizada nombre", "Para la guardería o el cole, sin confusiones.")]
REGALOS = [("☕", "Taza con su nombre", "taza personalizada nombre", "El clásico que siempre acierta: para el desayuno o la oficina."),
           ("📿", "{joya} con su nombre", "{joya_busqueda} personalizado nombre", "{joya_texto}"),
           ("🖼️", "Lámina con su nombre", "lamina personalizada nombre", "Para enmarcar: con el nombre en letras grandes o con una dedicatoria."),
           ("🔑", "Llavero grabado", "llavero grabado nombre", "Pequeño y barato, perfecto como detalle.")]


def bloque_regalos(e):
    """Regalos personalizados con el nombre (enlaces de afiliado a búsquedas de Amazon)."""
    X = e["mostrar"]
    s = max((s for s in "HM" if e[s]), key=lambda s: e[s]["f"])
    bebe = e[s]["e"] is not None and e[s]["e"] < 15  # nombre de moda entre los niños: regalos de bebé
    if bebe:
        lista = REGALOS_BEBE
    else:
        joya = ("Pulsera", "pulsera hombre", "Pulsera grabada de acero o cuero, un detalle que se lleva a diario.") if s == "H" else \
               ("Collar", "collar", "Con el nombre en plata o acero: uno de los regalos más buscados.")
        lista = [(i, t.format(joya=joya[0]), b.format(joya_busqueda=joya[1]), d.format(joya_texto=joya[2])) for i, t, b, d in REGALOS]
    items = "".join(
        f'<a class="aff-item" href="https://www.amazon.es/s?k={quote(busqueda + " " + X)}&amp;tag={AMAZON_TAG}" rel="sponsored nofollow noopener" target="_blank">'
        f'<span class="aff-icon">{icono}</span><b>{escape(titulo)}</b><span class="aff-desc">{escape(texto)}</span><span class="aff-cta">Ver ideas en Amazon →</span></a>'
        for icono, titulo, busqueda, texto in lista)
    return (f'<section class="affiliate"><h2>Regalos personalizados con el nombre {escape(X)}</h2><div class="aff-grid">{items}</div>'
            f'<p class="aff-note">Enlaces de afiliado: si compras a través de ellos, recibimos una pequeña comisión sin coste extra para ti. {AVISO_AMAZON}</p></section>')


def pagina_nombre(e, idx, por_total, ref, provincias, decadas, bebes):
    X = e["mostrar"]
    sexos = [s for s in "HM" if e[s]]
    referencia = fecha_larga(ref)
    # Respuesta directa
    if len(sexos) == 2:
        respuesta = (f"En España hay <strong>{n(e['H']['f'])} hombres</strong> y <strong>{n(e['M']['f'])} mujeres</strong> "
                     f"que se llaman {escape(X)}: {n(e['total'])} personas en total. Es el nombre número {n(e['H']['r'])} "
                     f"entre los hombres y el {n(e['M']['r'])} entre las mujeres.")
        cifra = n(e["total"])
    else:
        s = sexos[0]
        respuesta = (f"En España hay <strong>{n(e[s]['f'])} {SEXO[s][1]}</strong> que se llaman {escape(X)}. "
                     + (f"Es el nombre de {SEXO[s][0]} más frecuente de España." if e[s]["r"] == 1 else
                        f"Es el nombre de {SEXO[s][0]} número {n(e[s]['r'])} más frecuente."))
        cifra = n(e[s]["f"])
    edades = [f"{dec(e[s]['e'])} años ({SEXO[s][1]})" if len(sexos) == 2 else f"{dec(e[s]['e'])} años"
              for s in sexos if e[s]["e"] is not None]
    # La edad media va en una frase dentro del recuadro azul (no en recuadros aparte): así el buscador queda a la vista
    con_edad = [s for s in sexos if e[s]["e"] is not None]
    if len(con_edad) == 2:
        respuesta += f" La edad media es de <strong>{dec(e['H']['e'])} años</strong> en los hombres y <strong>{dec(e['M']['e'])}</strong> en las mujeres."
    elif con_edad and len(sexos) == 1:
        respuesta += f" Su edad media es de <strong>{dec(e[con_edad[0]]['e'])} años</strong>."
    elif con_edad:
        respuesta += f" La edad media de los {SEXO[con_edad[0]][1]} es de <strong>{dec(e[con_edad[0]]['e'])} años</strong>."

    if len(sexos) == 2:
        texto_compartir = f"En España hay {n(e['total'])} personas que se llaman {X}. ¿Cuántas se llaman como tú?"
    else:
        texto_compartir = f"En España hay {n(e[sexos[0]]['f'])} {SEXO[sexos[0]][1]} que se llaman {X}. ¿Cuántas personas se llaman como tú?"
    cuerpo = [f'<h1>¿Cuántas personas se llaman {escape(X)} en España?</h1>',
              f'<div class="respuesta"><p>Según el INE</p><p class="cifra">{cifra}</p><p>{respuesta}</p></div>',
              bloque_buscar_otro("nombre", ref),
              bloque_compartir(texto_compartir, f"/nombre/{e['slug']}/"),
              f'<p class="updated">Datos del INE a {referencia}. Solo cuenta a las personas cuyo nombre completo es «{escape(X)}» (no incluye nombres compuestos que lo contienen).</p>',
              ENLACE_COMO_TU,
              nota_variantes(e, "/nombre/", "", lambda v: v["total"]),
              nota_cruce(e["k"], "nombre")]

    # Significado opcional, escrito a mano
    md = SIGNIFICADOS / f"{e['slug']}.md"
    if md.exists():
        parrafos = [p.strip() for p in md.read_text(encoding="utf-8").split("\n\n") if p.strip() and not p.startswith("#")]
        cuerpo.append(f'<h2>Significado y origen de {escape(X)}</h2>' + "".join(f"<p>{escape(p)}</p>" for p in parrafos))

    faq = [(f"¿Cuántas personas se llaman {X} en España?", re.sub("<[^>]+>", "", respuesta) + f" Datos del INE a {referencia}.")]
    # Mucha gente lo busca en plural («cuántas Manuelas hay en España»): solo cuando el plural es claro
    if " " not in X and "-" not in X and X[-1] in "aeiou":
        s_pl = max(sexos, key=lambda x: e[x]["f"])
        faq.insert(1, (f"¿{'Cuántos' if s_pl == 'H' else 'Cuántas'} {X}s hay en España?",
                       f"En España hay {n(e[s_pl]['f'])} {SEXO[s_pl][1]} que se llaman {X}, según el INE (datos a {referencia})."))
    if edades:
        faq.append((f"¿Qué edad media tienen las personas que se llaman {X}?",
                    f"La edad media de las personas que se llaman {X} en España es de {' y '.join(edades)}."))

    # Provincias
    if e["prov"]:
        filas = sorted(e["prov"], key=lambda p: (p["pos"], -p["f"]))
        tabla = "".join(f'<tr><td><a href="/provincia/{slug(PROVINCIAS[p["cod"]])}/">{PROVINCIAS[p["cod"]]}</a></td>'
                        + (f'<td>{SEXO[p["s"]][1].capitalize()}</td>' if len(sexos) == 2 else "")
                        + f'<td class="num">{p["pos"]}.º</td><td class="num">{n(p["f"])}</td></tr>' for p in filas)
        cuerpo.append(f'<h2>Provincias donde {escape(X)} está entre los 50 nombres más comunes</h2>'
                      f'<div class="table-wrap"><table class="data"><thead><tr><th>Provincia</th>'
                      + ("<th>Sexo</th>" if len(sexos) == 2 else "") +
                      f'<th class="num">Puesto</th><th class="num">Personas</th></tr></thead><tbody>{tabla}</tbody></table></div>')
        mejores = ", ".join(f"{PROVINCIAS[p['cod']]} (puesto {p['pos']})" for p in filas[:3])
        faq.append((f"¿En qué provincias es más común el nombre {X}?",
                    f"{X} está entre los 50 nombres más frecuentes en {len({p['cod'] for p in filas})} provincias. "
                    f"Donde ocupa los primeros puestos es en {mejores}."))
    else:
        cuerpo.append(f'<h2>¿En qué provincias es más común?</h2><p>{escape(X)} no está entre los 50 nombres más frecuentes de ninguna provincia, '
                      f'que es el detalle que publica el INE por provincia. Consulta los <a href="/provincias/">nombres más comunes de cada provincia</a>.</p>')

    # Santo (data/santoral.json, solo confianza «alta»)
    santo = SANTOS.get(e["k"])
    if santo:
        S = santo["nombre"]
        anio = date.today().year
        if santo.get("fecha"):
            cuando = f'el <a href="{santoral.ruta_dia(santo["fecha"])}"><strong>{santoral.texto_dia(santo["fecha"])}</strong></a>'
            cuando_txt = f"el {santoral.texto_dia(santo['fecha'])}"
            variable = ""
        else:
            desc_var = santoral.variable(santo)[1]
            f1, f2 = santoral.fecha_variable(santo, anio), santoral.fecha_variable(santo, anio + 1)
            cuando = f"<strong>{desc_var}</strong>"
            cuando_txt = desc_var
            variable = (f" La fecha cambia cada año porque depende de la Pascua: en {anio} es el {f1.day} de {MESES[f1.month - 1]} "
                        f"y en {anio + 1}, el {f2.day} de {MESES[f2.month - 1]}.")
        otras_html = ""
        if santo["otras"]:
            otras_html = " También se celebra " + "; ".join(
                f'el <a href="{santoral.ruta_dia(d)}">{santoral.texto_dia(d)}</a> ({escape(t)})' for d, t in santo["otras"]) + "."
        nota = f" {escape(santo['nota'].rstrip('.'))}." if santo.get("nota") and not santoral.variable(santo) else ""
        cuerpo.append(f'<h2 id="santo">¿Cuándo es el santo de {escape(S)}?</h2><p>El santo de {escape(S)} es {cuando}: '
                      f'{escape(santo["santo"])}.{escape(variable)}{otras_html}{nota} <a href="/santoral/">Ver el santoral completo</a>.</p>')
        faq.append((f"¿Cuándo es el santo de {S}?", re.sub("<[^>]+>", "", f"El santo de {S} es {cuando_txt}: {santo['santo']}.{variable}"
                    + (" También se celebra " + "; ".join(f"el {santoral.texto_dia(d)} ({t})" for d, t in santo["otras"]) + "." if santo["otras"] else "")
                    + (f" {santo['nota'].rstrip('.')}." if santo.get("nota") and not santoral.variable(santo) else ""))))

    # Décadas
    if e["dec"]:
        cuerpo.append(f'<h2>{escape(X)} por década de nacimiento</h2><p>Personas que se llaman {escape(X)} según la década en que nacieron, '
                      f'cuando el nombre está entre los 50 más frecuentes de esa década.</p>')
        for s in sexos:
            filas_d = [(etiqueta_decada(c, d).capitalize(), e["dec"][c][s]["f"], f'{n(e["dec"][c][s]["f"])} · n.º {e["dec"][c][s]["pos"]}')
                       for c, d in decadas.items() if s in e["dec"].get(c, {})]
            if filas_d:
                fuera = len(decadas) - len(filas_d)
                cuerpo.append((f"<h3>{SEXO[s][1].capitalize()}</h3>" if len(sexos) == 2 else "") + barras(filas_d)
                              + (f'<p class="updated">En las otras {fuera} décadas no está entre los 50 nombres más frecuentes.</p>' if fuera else ""))
        mejor = max(((c, s, v) for c, ds in e["dec"].items() for s, v in ds.items()), key=lambda t: t[2]["f"])
        faq.append((f"¿En qué década fue más popular {X}?",
                    f"Entre las personas que viven hoy en España, la década con más {SEXO[mejor[1]][1]} llamados {X} es la de los nacidos "
                    f"{etiqueta_decada(mejor[0], decadas[mejor[0]]) if mejor[0] == 'antes-1930' else 'en los ' + etiqueta_decada(mejor[0], decadas[mejor[0]])}: "
                    f"{n(mejor[2]['f'])} personas, el puesto {mejor[2]['pos']} de esa década."))

    # Bebés
    if e["beb"]:
        anios = sorted(bebes)
        cuerpo.append(f'<h2>{escape(X)} entre los bebés</h2><p>Recién nacidos a los que se puso el nombre {escape(X)} cada año, '
                      f'cuando está entre los 100 más frecuentes de España.</p>')
        for s in sexos:
            filas_b = [(a, e["beb"][a][s]["f"], f'{n(e["beb"][a][s]["f"])} · n.º {e["beb"][a][s]["pos"]}')
                       for a in reversed(anios) if s in e["beb"].get(a, {})]
            if filas_b:
                fuera = len(anios) - len(filas_b)
                cuerpo.append((f"<h3>{SEXO[s][2].capitalize()}</h3>" if len(sexos) == 2 else "") + barras(filas_b)
                              + (f'<p class="updated">De {anios[0]} a {anios[-1]}, en los otros {fuera} años no estuvo entre los 100 nombres más puestos.</p>' if fuera else ""))
        ultimo = max(e["beb"])
        s_ult, v_ult = next((s, v) for s, v in e["beb"][ultimo].items())
        faq.append((f"¿Es {X} un nombre popular entre los bebés?",
                    f"Sí: en {ultimo} se registraron {n(v_ult['f'])} {SEXO[s_ult][2]} llamados {X} en España, el puesto {v_ult['pos']} "
                    f"entre los nombres de {SEXO[s_ult][2]} más puestos ese año."))

    # Similares
    variantes, cerca = similares(e, idx, por_total)
    if variantes:
        cuerpo.append(f'<h2>Nombres parecidos a {escape(X)}</h2><ul class="chips">' + "".join(
            f'<li><a href="/nombre/{v["slug"]}/">{escape(v["mostrar"])} <small>{n(v["total"])}</small></a></li>' for v in variantes) + "</ul>")
    if cerca:
        cuerpo.append(f'<h2>Nombres con una frecuencia parecida</h2><ul class="chips">' + "".join(
            f'<li><a href="/nombre/{v["slug"]}/">{escape(v["mostrar"])} <small>{n(v["total"])}</small></a></li>' for v in cerca) + "</ul>")

    # Preguntas frecuentes
    cuerpo.append('<div class="content"><h2>Preguntas frecuentes</h2>' + "".join(
        f"<details><summary>{escape(q)}</summary><p>{escape(r)}</p></details>" for q, r in faq) + "</div>")
    cuerpo.append(f'<p class="fuente">Fuente: Instituto Nacional de Estadística (INE), estadística de nombres y apellidos a partir de los Censos de población anuales, '
                  f'datos a {referencia}; y estadística de nacimientos. <a href="/sobre-los-datos/">Cómo se calculan estos datos</a>.</p>')
    if e["indexable"]:  # regalos de Amazon: al final de la página y solo en los nombres frecuentes
        cuerpo.append(bloque_regalos(e))

    total_txt = (f"{n(e['H']['f'])} hombres y {n(e['M']['f'])} mujeres" if len(sexos) == 2 else f"{n(e[sexos[0]]['f'])} {SEXO[sexos[0]][1]}")
    anio_ref = ref[:4]
    titulo = f"¿Cuántas personas se llaman {X} en España? (INE {anio_ref})"
    # Descripción para Google: qué se encuentra en la página, sin dar la cifra (si la da, nadie entra)
    extras = []
    if e["prov"]:
        extras.append("en qué provincias es más común")
    if edades:
        extras.append("su edad media")
    if e["dec"]:
        extras.append("en qué década se puso más")
    if e["beb"]:
        principal = max(sexos, key=lambda x: e[x]["f"])
        extras.append(f"{'cuántas' if principal == 'M' else 'cuántos'} {SEXO[principal][2]} lo reciben cada año")
    extras = extras or ["nombres parecidos"]
    lista = ", ".join(extras[:-1]) + " y " + extras[-1] if len(extras) > 1 else extras[0]
    desc = f"Mira cuántas personas se llaman {X} en España con el último dato oficial del INE: {lista}."
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": r}} for q, r in faq]}]
    return pagina(f"/nombre/{e['slug']}/", titulo, desc, "\n".join(cuerpo), [(X, None)], ld, indexable=e["indexable"])


# ------------------------------------------------------------------------------- Rankings e índices
def paginas_ranking(idx, nombres, provincias, decadas, bebes, ref_nombres, ref_prov, ref_dec):
    rutas = []
    # Provincias
    orden = sorted(provincias, key=lambda c: slug(PROVINCIAS[c]))
    for cod in orden:
        p, nombre = provincias[cod], PROVINCIAS[cod]
        ruta = f"/provincia/{slug(nombre)}/"
        cuerpo = (f"<h1>Nombres más comunes en {escape(nombre)}</h1>"
                  f'<p class="lead">Los 50 nombres de hombre y de mujer más frecuentes entre las personas que viven en {escape(nombre)}. '
                  f"El más común es {enlace(idx, p['H'][0][0])} entre los hombres ({n(p['H'][0][1])}) y {enlace(idx, p['M'][0][0])} entre las mujeres ({n(p['M'][0][1])}).</p>"
                  f'<p class="updated">Datos del INE a {fecha_larga(ref_prov)}, por provincia de residencia.</p>'
                  f'<div class="dos-col"><div><h2>Hombres</h2>{tabla_ranking(idx, p["H"], "H")}</div><div><h2>Mujeres</h2>{tabla_ranking(idx, p["M"], "M")}</div></div>'
                  f'<h2>Otras provincias</h2><ul class="columnas">' + "".join(
                      f'<li><a href="/provincia/{slug(PROVINCIAS[c])}/">{PROVINCIAS[c]}</a></li>' for c in orden if c != cod) + "</ul>")
        guardar(ruta, pagina(ruta, f"Nombres más comunes en {nombre}: los 50 más frecuentes",
                             f"¿Cuál es el nombre más común en {nombre}? Mira los 50 nombres de hombre y de mujer más frecuentes según el INE y en qué puesto está el tuyo.",
                             cuerpo, [("Provincias", "/provincias/"), (nombre, None)]))
        rutas.append(ruta)
    cuerpo = ('<h1>Nombres más comunes por provincia</h1><p class="lead">Los tres nombres de hombre y de mujer más frecuentes de cada provincia. Elige una para ver sus 50 primeros.</p>'
              '<div class="table-wrap"><table class="data"><thead><tr><th>Provincia</th><th>Hombres</th><th>Mujeres</th></tr></thead><tbody>'
              + "".join(f'<tr><td><a href="/provincia/{slug(PROVINCIAS[c])}/">{PROVINCIAS[c]}</a></td><td>{top3(idx, provincias[c]["H"])}</td>'
                        f'<td>{top3(idx, provincias[c]["M"])}</td></tr>' for c in orden) +
              f'</tbody></table></div><p class="updated">Datos del INE a {fecha_larga(ref_prov)}.</p>')
    guardar("/provincias/", pagina("/provincias/", "Nombres más comunes en cada provincia de España",
                                   "Los tres nombres más comunes de cada provincia y los 50 más frecuentes de hombre y de mujer, con datos del INE.",
                                   cuerpo, [("Provincias", None)]))
    rutas.append("/provincias/")

    # Décadas
    claves = list(decadas)
    for clave in claves:
        d = decadas[clave]
        ruta = f"/decada/{clave}/"
        titulo = titulo_decada(clave, d)
        nac = "antes de 1930" if clave == "antes-1930" else f"entre {d['desde']} y {d['hasta']}"
        cuerpo = (f"<h1>{escape(titulo)}</h1>"
                  f'<p class="lead">Los 50 nombres más frecuentes entre las personas nacidas {nac} que viven hoy en España. '
                  f"Encabezan la lista {enlace(idx, d['H'][0][0])} y {enlace(idx, d['M'][0][0])}.</p>"
                  f'<p class="updated">Datos del INE a {fecha_larga(ref_dec)}. Cuenta a quienes siguen viviendo en España en esa fecha.</p>'
                  f'<div class="dos-col"><div><h2>Hombres</h2>{tabla_ranking(idx, d["H"], "H")}</div><div><h2>Mujeres</h2>{tabla_ranking(idx, d["M"], "M")}</div></div>'
                  '<h2>Otras décadas</h2><ul class="chips">' + "".join(
                      f'<li><a href="/decada/{c}/">{etiqueta_decada(c, decadas[c]).capitalize()}</a></li>' for c in claves if c != clave) + "</ul>")
        guardar(ruta, pagina(ruta, titulo, f"{titulo} en España según el INE: los 50 más frecuentes de hombre y de mujer. "
                                           f"Encabezan {mostrar(d['H'][0][0])} y {mostrar(d['M'][0][0])}.",
                             cuerpo, [("Décadas", "/decadas/"), (etiqueta_decada(clave, d).capitalize(), None)]))
        rutas.append(ruta)
    # Nombres que encabezan alguna década, para contar el relevo generacional
    lideres = {s: [(c, decadas[c][s][0][0]) for c in claves] for s in "HM"}
    relevo = ""
    for s in "HM":
        cambios = [f"{enlace(idx, nom)} ({etiqueta_decada(c, decadas[c])})" for i, (c, nom) in enumerate(lideres[s]) if i == 0 or nom != lideres[s][i - 1][1]]
        relevo += f"<p><strong>{SEXO[s][1].capitalize()}:</strong> " + " → ".join(cambios) + ".</p>"
    cuerpo = ('<h1>Nombres más comunes por década de nacimiento</h1><p class="lead">Cómo han cambiado los nombres en España: los tres más frecuentes según la década en que nacieron las personas.</p>'
              '<div class="table-wrap"><table class="data"><thead><tr><th>Década</th><th>Hombres</th><th>Mujeres</th></tr></thead><tbody>'
              + "".join(f'<tr><td><a href="/decada/{c}/">{etiqueta_decada(c, decadas[c]).capitalize()}</a></td><td>{top3(idx, decadas[c]["H"])}</td>'
                        f'<td>{top3(idx, decadas[c]["M"])}</td></tr>' for c in claves) + "</tbody></table></div>"
              + f'<div class="content"><h2>El relevo de los nombres más comunes</h2><p>Qué nombre ha encabezado la lista en cada época, entre las personas que viven hoy en España:</p>{relevo}</div>')
    guardar("/decadas/", pagina("/decadas/", "Nombres más comunes por década en España",
                                "Los nombres más frecuentes de cada década de nacimiento, desde antes de 1930 hasta los años 2020, con datos del INE.",
                                cuerpo, [("Décadas", None)]))
    rutas.append("/decadas/")

    # Bebés
    anios = sorted(bebes, reverse=True)
    for anio in anios:
        z = bebes[anio]
        esp = z["espana"]
        ruta = f"/bebes/{anio}/"
        comunidades = "".join(
            f'<tr><td>{escape(v["nombre"].strip())}</td><td>{", ".join(enlace(idx, x) for x, _ in v["H"]["top"][:3])}</td>'
            f'<td>{", ".join(enlace(idx, x) for x, _ in v["M"]["top"][:3])}</td></tr>' for k, v in z.items() if k != "espana")
        cuerpo = (f"<h1>Nombres de bebé más puestos en {anio}</h1>"
                  f'<p class="lead">En {anio} nacieron en España {n(esp["H"]["total"])} niños y {n(esp["M"]["total"])} niñas. '
                  f"Los nombres más puestos fueron {enlace(idx, esp['H']['top'][0][0])} ({n(esp['H']['top'][0][1])} niños) y "
                  f"{enlace(idx, esp['M']['top'][0][0])} ({n(esp['M']['top'][0][1])} niñas).</p>"
                  f'<div class="dos-col"><div><h2>Niños</h2>{tabla_ranking(idx, esp["H"]["top"], "H")}</div><div><h2>Niñas</h2>{tabla_ranking(idx, esp["M"]["top"], "M")}</div></div>'
                  + (panel_movimientos(idx, bebes, anio, str(int(anio) - 1), f"Novedades respecto a {int(anio) - 1}")
                     if str(int(anio) - 1) in bebes else "")
                  + f'<h2>Los más puestos en cada comunidad autónoma</h2><div class="table-wrap"><table class="data"><thead><tr><th>Comunidad</th><th>Niños</th><th>Niñas</th></tr></thead><tbody>{comunidades}</tbody></table></div>'
                  '<h2>Otros años</h2><ul class="chips">' + "".join(f'<li><a href="/bebes/{a}/">{a}</a></li>' for a in anios if a != anio) + "</ul>"
                  '<p class="fuente">Fuente: INE, estadística de nacimientos (nombres de los recién nacidos). El INE publica los 100 nombres más puestos de España y los 10 más puestos de cada comunidad.</p>')
        guardar(ruta, pagina(ruta, f"Nombres de bebé más puestos en {anio} en España",
                             f"Los 100 nombres de niño y de niña más puestos en España en {anio} según el INE: {mostrar(esp['H']['top'][0][0])} y {mostrar(esp['M']['top'][0][0])}, los primeros.",
                             cuerpo, [("Bebés", "/bebes/"), (anio, None)]))
        rutas.append(ruta)
    ultimo, anterior = anios[0], anios[1] if len(anios) > 1 else None
    numero1 = ""
    for s, txt in (("H", "niños"), ("M", "niñas")):
        veces = {}
        for a in anios:
            veces.setdefault(bebes[a]["espana"][s]["top"][0][0], []).append(int(a))
        orden1 = sorted(veces.items(), key=lambda kv: (-len(kv[1]), -max(kv[1])))
        numero1 += f"<p><strong>{txt.capitalize()}:</strong> " + ", ".join(
            (f"{enlace(idx, nom)} ({len(a)} años seguidos, de {min(a)} a {max(a)})" if max(a) - min(a) + 1 == len(a)
             else f"{enlace(idx, nom)} ({len(a)} años entre {min(a)} y {max(a)})") if len(a) > 1 else f"{enlace(idx, nom)} (en {a[0]})"
            for nom, a in orden1) + ".</p>"
    novedades = ""
    if anterior:
        novedades = panel_movimientos(idx, bebes, ultimo, anterior, f"Qué ha cambiado en {ultimo}",
                                      f'<p><a href="/bebes/{ultimo}/">Ver los 100 nombres más puestos en {ultimo} →</a></p>')
    cuerpo = ('<h1>Nombres de bebé más puestos en España por año</h1><p class="lead">Los tres nombres de niño y de niña más puestos a los recién nacidos cada año desde '
              f'{anios[-1]}, según el INE.</p>{novedades}'
              '<div class="table-wrap"><table class="data"><thead><tr><th>Año</th><th>Niños</th><th>Niñas</th></tr></thead><tbody>'
              + "".join(f'<tr><td><a href="/bebes/{a}/">{a}</a></td><td>{top3(idx, bebes[a]["espana"]["H"]["top"])}</td>'
                        f'<td>{top3(idx, bebes[a]["espana"]["M"]["top"])}</td></tr>' for a in anios) + "</tbody></table></div>"
              + f'<div class="content"><h2>Los nombres que han sido número 1</h2><p>Cuántos años ha sido cada nombre el más puesto de España desde {anios[-1]}:</p>{numero1}</div>')
    guardar("/bebes/", pagina("/bebes/", "Nombres de bebé más puestos en España por año",
                              f"Los tres nombres más puestos a los bebés en España cada año desde {anios[-1]} hasta {anios[0]}, los que más suben y los que han sido número 1. Datos del INE.",
                              cuerpo, [("Bebés", None)]))
    rutas.append("/bebes/")
    return rutas



def bloque_como_yo(nombres, referencia):
    """Texto de la portada para «¿cuántas personas se llaman como yo?»: cómo se usa, ejemplos reales y preguntas."""
    H, M = {x["n"]: x["f"] for x in nombres["H"]}, {x["n"]: x["f"] for x in nombres["M"]}
    (h1, fh1), (m1, fm1) = nombres["top100"]["H"][0], nombres["top100"]["M"][0]
    ejemplos = [(k, H[k]) for k in ("ALBERT", "HUGO", "LEO") if k in H] + [(k, M[k]) for k in ("LUCIA", "CARMEN", "VERA") if k in M]
    lista = ", ".join(f'{escape(mostrar(k))} ({n(f)})' for k, f in ejemplos)
    total = len(H) + len(M)
    preguntas = [
        ("¿Cómo sé cuántas personas se llaman como yo?",
         "Escribe tu nombre en el buscador de arriba: te decimos cuántas personas lo llevan en España, su edad media y en qué provincias es más común. "
         "Si escribes también tus apellidos, calculamos cuántas personas se llaman exactamente igual que tú."),
        ("¿Cuál es el nombre más común de España?",
         f"{mostrar(m1)} entre las mujeres ({n(fm1)}) y {mostrar(h1)} entre los hombres ({n(fh1)}), según el INE a {fecha_larga(referencia)}."),
        ("¿Por qué no aparece mi nombre?",
         "El INE solo publica los nombres que llevan al menos 20 personas en toda España. Si el tuyo no sale, sois menos de 20: es uno de los nombres más raros del país."),
        ("¿Puedo saber cuántas personas tienen mi nombre y apellidos?",
         "Sí. Combinamos la frecuencia de tu nombre y de tus dos apellidos para estimar cuántas personas se llaman exactamente como tú en "
         "«¿Cuántos se llaman exactamente como tú?»."),
    ]
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in preguntas]}
    faq = "".join(f"<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>" for q, a in preguntas)
    return (f'''<div class="content">
  <h2>¿Cuántas personas se llaman como yo?</h2>
  <p>Es una de las preguntas que más gente se hace, y tiene respuesta exacta: el Instituto Nacional de Estadística (INE) cuenta cada año cuántas personas que viven en España tienen cada nombre y cada apellido. Aquí hemos ordenado esos datos para que lo consultes en un segundo: {n(total)} nombres distintos, con cuántas personas los llevan, su edad media y dónde son más frecuentes.</p>
  <p>Algunos ejemplos: {lista}. En el otro extremo están los nombres que lleva un puñado de personas, y los que no llegan a 20, que el INE no publica por privacidad.</p>
  <h3>Nombre, apellidos o nombre completo</h3>
  <p>Puedes buscar solo tu nombre, solo tu apellido, o tu nombre y tus dos apellidos. Con el nombre completo calculamos cuántas personas se llaman <a href="/cuantos-se-llaman-como-tu/">exactamente como tú</a>: casi siempre son muy pocas, y a veces solo una.</p>
  <h2>Preguntas frecuentes</h2>
  <div class="faq">{faq}</div>
  <script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</div>''')


def portada(idx, nombres, bebes, referencia, n_paginas):
    ultimo = max(bebes)
    esp = bebes[ultimo]["espana"]
    top = nombres["top100"]
    lista = lambda l: "".join(f"<li>{enlace(idx, x)} <small>{n(f)}</small></li>" for x, f in l[:10])  # noqa: E731
    cuerpo = f"""
<section class="hero">
  <h1>¿Cuántas personas se llaman como tú?</h1>
  <p>Escribe tu nombre, tu apellido o tu nombre completo y descubre cuánta gente se llama como tú en España, su edad media y dónde es más común. Datos oficiales del INE.</p>
  {formulario("nombre", referencia)}
</section>
<div class="grid">
  <a class="card" href="/apellidos/"><h3>Apellidos</h3><p>Cuántos se apellidan como tú y los apellidos más comunes de cada provincia.</p></a>
  <a class="card" href="/provincias/"><h3>Por provincia</h3><p>Los 50 nombres más comunes de cada provincia.</p></a>
  <a class="card" href="/decadas/"><h3>Por década</h3><p>De José y María a Hugo y Lucía: cómo han cambiado los nombres.</p></a>
  <a class="card destacada" href="/cuantos-se-llaman-como-tu/"><h3>¿Cuántos se llaman exactamente como tú?</h3><p>Con nombre y dos apellidos: calcula cuántas personas se llaman igual que tú.</p></a>
  <a class="card" href="/tu-nombre-el-ano-que-naciste/"><h3>Tu nombre el año que naciste</h3><p>¿Estaba de moda tu nombre cuando naciste? ¿Y ahora?</p></a>
  <a class="card" href="/nombres-en-peligro-de-extincion/"><h3>Nombres en peligro de extinción</h3><p>Josefa, Dolores, Saturnino… los que ya casi no se ponen.</p></a>
  <a class="card" href="/ideas/"><h3>Ideas para bebé</h3><p>Nombres de moda, poco comunes, cortos, por letra y clásicos que vuelven.</p></a>
  <a class="card" href="/nombres/"><h3>Todos los nombres de la A a la Z</h3><p>El índice completo de nombres, letra por letra.</p></a>
  <a class="card destacada" href="/juego/"><h3>🎮 Juego diario: ¿más o menos?</h3><p>¿Hay más Lucías o más Pilares? ¿Más García o más Fernández? Una partida nueva cada día.</p></a>
  <a class="card destacada" href="/articulos/"><h3>Artículos</h3><p>Los nombres de bebé que más suben, cómo han cambiado los nombres en un siglo, los apellidos más comunes y más.</p></a>
  <a class="card" href="/bebes/"><h3>Nombres de bebé</h3><p>Los más puestos cada año desde {min(bebes)}. En {ultimo}: {escape(mostrar(esp['H']['top'][0][0]))} y {escape(mostrar(esp['M']['top'][0][0]))}.</p></a>
</div>
<div class="dos-col">
  <div class="content"><h2>Nombres de hombre más comunes</h2><ol>{lista(top['H'])}</ol></div>
  <div class="content"><h2>Nombres de mujer más comunes</h2><ol>{lista(top['M'])}</ol></div>
</div>
{bloque_como_yo(nombres, referencia)}
<div class="content">
  <h2>¿De dónde salen estos datos?</h2>
  <p>Del Instituto Nacional de Estadística (INE), que cada año publica cuántas personas residentes en España tienen cada nombre. Los datos actuales son a {fecha_larga(referencia)}. Por privacidad, el INE solo publica los nombres que llevan al menos 20 personas en toda España: si un nombre no aparece, hay menos de 20 personas que lo llevan. <a href="/sobre-los-datos/">Más sobre los datos</a>.</p>
</div>
<script src="/assets/app.js?v={VERSION}" defer></script>"""
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": SITIO, "url": DOMINIO + "/",
           "potentialAction": {"@type": "SearchAction", "target": DOMINIO + "/?q={search_term_string}",
                               "query-input": "required name=search_term_string"}}]
    return pagina("/", "¿Cuántas personas se llaman como yo? Nombre y apellidos en España",
                  "¿Cuántas personas se llaman como tú en España? Busca tu nombre, tu apellido o tu nombre completo y míralo con los datos oficiales del INE: cuántos sois, edad media y provincias.",
                  cuerpo, None, ld)


# ---------------------------------------------------------------------------------- Ideas de nombres
# Listas de ideas para bebés sacadas solo de los datos del INE: nada de significados ni opiniones.
NINO = {"H": ("niño", "niños", "nino"), "M": ("niña", "niñas", "nina")}
LETRAS_MIN = 15      # nombres mínimos para que una letra tenga su página
POR_LETRA = 50       # nombres como máximo por letra


def enlace_idea(e):
    """Enlace a la página del nombre o, si no tiene, al buscador (que muestra su cifra)."""
    if e["pagina"]:
        return f'<a href="/nombre/{e["slug"]}/">{escape(e["mostrar"])}</a>'
    return f'<a href="/?q={quote(e["mostrar"])}">{escape(e["mostrar"])}</a>'


def tabla_ideas(filas, s, puestos, ultimo):
    """filas: entradas del índice. Columnas: nombre, personas, edad media, puesto entre los bebés del último año."""
    cuerpo = "".join(
        f'<tr><td>{enlace_idea(e)}</td><td class="num">{n(e[s]["f"])}</td>'
        f'<td class="num">{dec(e[s]["e"]) if e[s]["e"] is not None else "—"}</td>'
        f'<td class="num">{str(puestos[e["k"]]) + ".º" if e["k"] in puestos else "—"}</td></tr>' for e in filas)
    return (f'<div class="table-wrap"><table class="data"><thead><tr><th>Nombre</th><th class="num">Personas</th>'
            f'<th class="num">Edad media</th><th class="num">Bebés {ultimo}</th></tr></thead><tbody>{cuerpo}</tbody></table></div>')


def paginas_ideas(idx, decadas, bebes, referencia):
    rutas, tarjetas = [], []
    anios = sorted(bebes)
    ultimo = anios[-1]
    antes = str(int(ultimo) - 5) if str(int(ultimo) - 5) in bebes else anios[0]
    ref = fecha_larga(referencia)
    nota = (f'<p class="updated">Datos del INE: personas que viven en España a {ref} y nombres puestos a los recién nacidos en {ultimo}. '
            'La edad media es la de todas las personas que llevan el nombre: cuanto más baja, más reciente es la moda.</p>')
    explica = ('<p>«Personas» es cuántas mujeres u hombres se llaman así en España. «Edad media», la de todas ellas, en años. '
               f'«Bebés {ultimo}» es su puesto entre los 100 nombres más puestos a los recién nacidos ese año; si sale «—», no está entre ellos.</p>')
    migas = [("Ideas para bebé", "/ideas/")]

    def puestos(anio, s):
        return {normalizar(nom): i for i, (nom, _) in enumerate(bebes[anio]["espana"][s]["top"], 1)}

    def simple(e):
        return " " not in e["k"] and "-" not in e["k"]

    def guardar_idea(ruta, titulo, desc, h1, lead, cuerpo, tarjeta):
        guardar(ruta, pagina(ruta, titulo, desc, f'<h1>{h1}</h1><p class="lead">{lead}</p>{nota}{cuerpo}'
                             f'<p><a href="/ideas/">← Más ideas de nombres para bebé</a></p>', migas + [(h1, None)]))
        rutas.append(ruta)
        if tarjeta:
            tarjetas.append((ruta, *tarjeta))

    for s in "MH":
        nino, ninos, url = NINO[s]
        p_ult, p_ant = puestos(ultimo, s), puestos(antes, s)
        top_ult = bebes[ultimo]["espana"][s]["top"]

        # De moda: los que más suben y los nuevos en el top 100
        suben = sorted(((p_ant[k] - p, k) for k, p in p_ult.items() if k in p_ant and p_ant[k] - p >= 10), reverse=True)[:20]
        nuevos = [k for k, _ in sorted(p_ult.items(), key=lambda x: x[1]) if k not in p_ant]
        def fila_moda(k):
            e = idx.get(k)
            nombre = enlace_idea(e) if e else escape(mostrar(k.upper()))
            f = top_ult[p_ult[k] - 1][1]
            return (f'<tr><td>{nombre}</td><td class="num">{str(p_ant[k]) + ".º" if k in p_ant else "—"}</td>'
                    f'<td class="num">{p_ult[k]}.º</td><td class="num">{n(f)}</td></tr>')
        cab = (f'<div class="table-wrap"><table class="data"><thead><tr><th>Nombre</th><th class="num">Puesto en {antes}</th>'
               f'<th class="num">Puesto en {ultimo}</th><th class="num">{ninos.capitalize()} en {ultimo}</th></tr></thead><tbody>')
        ejemplos = ", ".join(escape(idx[k]["mostrar"]) for _, k in suben[:3] if k in idx)
        cuerpo = (f'<h2>Los que más suben desde {antes}</h2><p>Nombres de {nino} que estaban entre los 100 más puestos en {antes} y han ganado más puestos hasta {ultimo}.</p>'
                  + cab + "".join(fila_moda(k) for _, k in suben) + "</tbody></table></div>"
                  + f'<h2>Nuevos entre los 100 más puestos</h2><p>Nombres de {nino} que en {antes} no estaban entre los 100 más puestos y en {ultimo} sí.</p>'
                  + cab + "".join(fila_moda(k) for k in nuevos) + "</tbody></table></div>"
                  + f'<h2>Los más puestos en {ultimo}</h2>{top3(idx, top_ult, 10)}'
                  + f'<p><a href="/bebes/{ultimo}/">Ver los 100 nombres más puestos en {ultimo} →</a></p>')
        guardar_idea(f"/ideas/nombres-de-{url}-de-moda/", f"Nombres de {nino} de moda: los que más suben ({ultimo})",
                     f"Los nombres de {nino} que más puestos han ganado entre los bebés de {antes} a {ultimo} y los nuevos en el top 100, con datos del INE.",
                     f"Nombres de {nino} de moda", f"Los nombres de {nino} que más están subiendo entre los recién nacidos en España: {ejemplos}…",
                     cuerpo, (f"Nombres de {nino} de moda", f"Los que más suben entre los bebés desde {antes}."))

        # Poco comunes: entre 300 y 3.000 personas y edad media joven
        poco = sorted((e for e in idx.values() if e[s] and simple(e) and 300 <= e[s]["f"] <= 3000
                       and e[s]["e"] is not None and e[s]["e"] < 12), key=lambda e: -e[s]["f"])[:60]
        guardar_idea(f"/ideas/nombres-de-{url}-poco-comunes/", f"Nombres de {nino} poco comunes (pero reales): {len(poco)} ideas",
                     f"{len(poco)} nombres de {nino} poco comunes que se están poniendo ahora: los llevan entre 300 y 3.000 personas en España y su edad media es de menos de 12 años.",
                     f"Nombres de {nino} poco comunes", f"Nombres de {nino} que se están poniendo ahora pero que todavía son poco frecuentes: los llevan entre 300 y 3.000 {SEXO[s][1]} en España "
                     "y su edad media es de menos de 12 años. Ni raros ni repetidos.",
                     explica + tabla_ideas(poco, s, p_ult, ultimo),
                     (f"Nombres de {nino} poco comunes", "Entre 300 y 3.000 personas y de moda ahora."))

        # Cortos: hasta 4 letras, de personas jóvenes
        cortos = sorted((e for e in idx.values() if e[s] and simple(e) and len(e["k"]) <= 4 and e[s]["f"] >= 300
                         and e[s]["e"] is not None and e[s]["e"] < 20), key=lambda e: -e[s]["f"])[:60]
        guardar_idea(f"/ideas/nombres-cortos-de-{url}/", f"Nombres cortos de {nino}: {len(cortos)} ideas de 2, 3 y 4 letras",
                     f"Los nombres cortos de {nino} (hasta 4 letras) más puestos en los últimos años en España, con cuántas personas se llaman así.",
                     f"Nombres cortos de {nino}", f"Nombres de {nino} de hasta 4 letras que llevan sobre todo personas jóvenes (edad media de menos de 20 años), "
                     "ordenados de más a menos frecuentes.",
                     explica + tabla_ideas(cortos, s, p_ult, ultimo),
                     (f"Nombres cortos de {nino}", "De 2, 3 y 4 letras."))

        # Por letra
        letras = {}
        for e in sorted(idx.values(), key=lambda e: -(e[s]["f"] if e[s] else 0)):
            if e[s] and simple(e) and e[s]["f"] >= 200 and e[s]["e"] is not None and e[s]["e"] < 25 and "a" <= e["k"][0] <= "z":
                letras.setdefault(e["k"][0], []).append(e)
        letras = {l: v[:POR_LETRA] for l, v in sorted(letras.items()) if len(v) >= LETRAS_MIN}
        enlaces_letras = "".join(f'<li><a href="/ideas/nombres-de-{url}-con-{l}/">{l.upper()}</a></li>' for l in letras)
        for l, lista in letras.items():
            ruta = f"/ideas/nombres-de-{url}-con-{l}/"
            guardar_idea(ruta, f"Nombres de {nino} que empiezan por {l.upper()}: {len(lista)} ideas",
                         f"{len(lista)} nombres de {nino} que empiezan por {l.upper()} y se ponen ahora, con cuántas personas se llaman así en España. El más frecuente: {lista[0]['mostrar']}.",
                         f"Nombres de {nino} con {l.upper()}", f"Nombres de {nino} que empiezan por {l.upper()} y llevan sobre todo personas jóvenes (edad media de menos de 25 años), "
                         f"de más a menos frecuentes. El más común es {enlace_idea(lista[0])}.",
                         explica + tabla_ideas(lista, s, p_ult, ultimo)
                         + f'<h2>Nombres de {nino} con otras letras</h2><ul class="chips">{enlaces_letras}</ul>', None)
        tarjetas.append((f"/ideas/nombres-de-{url}-con-{next(iter(letras))}/", f"Nombres de {nino} por letra",
                         "De la " + " · ".join(l.upper() for l in letras) + "."))

    # Clásicos que vuelven: estaban entre los 50 más comunes antes de 1960, cayeron en los 90 y hoy están mejor entre los bebés
    filas = ""
    for s in "MH":
        p_ult = puestos(ultimo, s)
        def puesto_dec(k, c):
            return {normalizar(nom): i for i, (nom, _) in enumerate(decadas[c][s], 1)}.get(k) if c in decadas else None
        lista = []
        for k, p in p_ult.items():
            viejos = [x for x in (puesto_dec(k, c) for c in ("antes-1930", "1930", "1940", "1950")) if x]
            if not viejos:
                continue
            p90 = puesto_dec(k, "1990")
            if p90 is None or (p90 > min(viejos) + 15 and p < p90):
                lista.append((p, k, min(viejos), p90))
        for p, k, viejo, p90 in sorted(lista):
            e = idx[k]
            filas += (f'<tr><td>{enlace_idea(e)}</td><td>{NINO[s][0].capitalize()}</td><td class="num">{viejo}.º</td>'
                      f'<td class="num">{str(p90) + ".º" if p90 else "fuera del top 50"}</td><td class="num">{p}.º</td></tr>')
    guardar_idea("/ideas/nombres-clasicos-que-vuelven/", f"Nombres clásicos que vuelven: de los abuelos a los bebés de {ultimo}",
                 f"Nombres que eran de los más comunes antes de 1960, perdieron fuerza en los años 90 y hoy vuelven a estar entre los más puestos a los bebés.",
                 "Nombres clásicos que vuelven", "Nombres que estaban entre los 50 más comunes de quienes nacieron antes de 1960, que en los años 90 habían perdido fuerza "
                 f"y que en {ultimo} están mejor situados entre los bebés que entonces.",
                 '<div class="table-wrap"><table class="data"><thead><tr><th>Nombre</th><th>Sexo</th><th class="num">Mejor puesto antes de 1960</th>'
                 f'<th class="num">Puesto en los 90</th><th class="num">Puesto bebés {ultimo}</th></tr></thead><tbody>{filas}</tbody></table></div>'
                 '<p>Los puestos de cada década son entre las personas que viven hoy en España según su década de nacimiento. '
                 '<a href="/decadas/">Ver los nombres más comunes de cada década</a>.</p>',
                 ("Nombres clásicos que vuelven", "De los abuelos a los bebés de hoy."))

    # Nombres con ñ: los que llevan al menos 50 personas, de niña y de niño
    secc, ej = "", []
    for s in "MH":
        con = sorted((e for e in idx.values() if e[s] and simple(e) and "ñ" in e["k"] and e[s]["f"] >= 50), key=lambda e: -e[s]["f"])[:40]
        ej += [e["mostrar"] for e in con[:2]]
        secc += (f'<h2>Nombres con ñ de {SEXO[s][0]} ({len(con)})</h2>' + tabla_ideas(con, s, puestos(ultimo, s), ultimo))
    guardar_idea("/ideas/nombres-con-n/", "Nombres con ñ de mujer y de hombre: cuántos se llaman así",
                 "Los nombres con ñ más comunes en España, de mujer y de hombre: Begoña, Íñigo, Iñaki, Zuriñe… con cuántas personas se llaman así según el INE.",
                 "Nombres con ñ", f"Los nombres con ñ que más se llevan en España: {escape(', '.join(ej))}… "
                 "Aquí tienes los que llevan al menos 50 personas, ordenados de más a menos frecuentes.",
                 explica + secc, ("Nombres con ñ", "Begoña, Íñigo, Zuriñe, Beñat…"))

    cuerpo = ('<h1>Ideas de nombres para bebé</h1><p class="lead">Listas de nombres para tu bebé hechas con los datos oficiales del INE: '
              'cuántas personas se llaman así en España, su edad media y si se están poniendo ahora. Sin inventos: solo cifras reales.</p>'
              '<div class="grid">' + "".join(f'<a class="card" href="{r}"><h3>{escape(t)}</h3><p>{escape(d)}</p></a>' for r, t, d in tarjetas) + "</div>"
              f'<p>¿Ya tienes un nombre en mente? <a href="/">Búscalo</a> para ver cuántas personas se llaman así, o mira los <a href="/bebes/">nombres más puestos cada año</a>.</p>')
    guardar("/ideas/", pagina("/ideas/", "Ideas de nombres para bebé con datos reales del INE",
                              "Nombres de niña y de niño de moda, poco comunes, cortos, por letra y clásicos que vuelven, con cuántas personas se llaman así en España.",
                              cuerpo, [("Ideas para bebé", None)]))
    rutas.append("/ideas/")
    return rutas


# ------------------------------------------------------------------------------------ Curiosidades
EDAD_EXTINCION = {"M": 70, "H": 65}  # los hombres viven menos: con 70 casi no saldría ninguno


def paginas_curiosidades(idx, decadas, bebes, referencia):
    rutas = []
    anios = sorted(bebes)
    ultimo = anios[-1]
    ref = fecha_larga(referencia)
    en_bebes = {normalizar(nom) for a in anios for s in "HM" for nom, _ in bebes[a]["espana"][s]["top"]}

    # Nombres en peligro de extinción
    secciones, ejemplos = "", []
    for s in "MH":
        lista = sorted((e for e in idx.values() if e[s] and e[s]["e"] is not None and e[s]["e"] >= EDAD_EXTINCION[s]
                        and e[s]["f"] >= 3000 and " " not in e["k"] and e["k"] not in en_bebes), key=lambda e: -e[s]["f"])[:50]
        ejemplos += [e["mostrar"] for e in lista[:3]]
        filas = "".join(f'<tr><td>{enlace_idea(e)}</td><td class="num">{n(e[s]["f"])}</td><td class="num">{dec(e[s]["e"])}</td></tr>' for e in lista)
        secciones += (f'<h2>{SEXO[s][1].capitalize()}: edad media de {EDAD_EXTINCION[s]} años o más</h2>'
                      f'<div class="table-wrap"><table class="data"><thead><tr><th>Nombre</th><th class="num">{SEXO[s][1].capitalize()}</th>'
                      f'<th class="num">Edad media</th></tr></thead><tbody>{filas}</tbody></table></div>')
    ruta = "/nombres-en-peligro-de-extincion/"
    cuerpo = (f'<h1>Nombres en peligro de extinción</h1>'
              f'<p class="lead">Nombres que todavía llevan miles de personas en España, pero casi todas mayores: {", ".join(escape(x) for x in ejemplos)}… '
              f'Su edad media pasa de los {EDAD_EXTINCION["M"]} años en las mujeres o de los {EDAD_EXTINCION["H"]} en los hombres, y ninguno ha estado entre los 100 '
              f'nombres más puestos a los bebés desde {anios[0]}.</p>'
              f'<p class="updated">Datos del INE a {ref} (personas que viven en España) y nombres de los recién nacidos de {anios[0]} a {ultimo}. '
              'Solo nombres que llevan al menos 3.000 personas.</p>'
              + bloque_compartir(f"Josefa, Dolores, Consuelo… los nombres que están desapareciendo en España. ¿Conoces a alguien que se llame así?", ruta)
              + secciones
              + '<div class="content"><h2>¿Por qué desaparecen?</h2><p>Los nombres siguen modas. Hasta los años 60 se ponían sobre todo nombres de santos y de familiares, '
              'y muchos se repetían de abuelos a nietos. Desde los 80 se buscan nombres más cortos y distintos, y los de toda la vida dejaron de ponerse. '
              'Algunos vuelven: mira los <a href="/ideas/nombres-clasicos-que-vuelven/">nombres clásicos que vuelven</a>.</p></div>')
    guardar(ruta, pagina(ruta, "Nombres en peligro de extinción en España (datos del INE)",
                         f"Nombres que llevan miles de personas pero casi todas mayores y que ya no se ponen a los bebés: {', '.join(ejemplos[:4])}… Con datos del INE.",
                         cuerpo, [("Nombres en peligro de extinción", None)]))
    rutas.append(ruta)

    # Tu nombre el año que naciste: datos para la herramienta
    datos = {"anios": {a: {s: [normalizar(nom) for nom, _ in bebes[a]["espana"][s]["top"]] for s in "HM"} for a in anios},
             "decadas": {c: {"etiqueta": etiqueta_decada(c, d), "desde": d.get("desde"), "hasta": d.get("hasta"),
                             **{s: [normalizar(nom) for nom, _ in d[s]] for s in "HM"}} for c, d in decadas.items()}}
    (WEB / "datos").mkdir(parents=True, exist_ok=True)
    (WEB / "datos" / "rankings.json").write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ruta = "/tu-nombre-el-ano-que-naciste/"
    cuerpo = (f'<h1>¿Qué puesto tenía tu nombre el año que naciste?</h1>'
              f'<p class="lead">Escribe tu nombre y tu año de nacimiento y descubre si tu nombre estaba de moda entonces, y si se sigue poniendo hoy.</p>'
              '<form id="ano" class="card ano-form">'
              '<div class="ano-campos"><label>Nombre<input id="ano-nombre" required autocomplete="off" placeholder="Por ejemplo, Laura"></label>'
              f'<label>Año de nacimiento<input id="ano-anio" type="number" inputmode="numeric" min="1900" max="{ultimo}" required placeholder="1990"></label></div>'
              '<div class="tipo-busqueda" role="radiogroup" aria-label="Sexo"><label><input type="radio" name="ano-sexo" value="M" checked> Mujer</label>'
              '<label><input type="radio" name="ano-sexo" value="H"> Hombre</label></div>'
              '<button class="btn" type="submit">Ver mi nombre</button></form>'
              '<div id="ano-resultado" class="resultado" aria-live="polite"></div>'
              f'<p class="updated">Desde {anios[0]}, puesto entre los 100 nombres más puestos a los recién nacidos de cada año. Antes de {anios[0]}, puesto entre los 50 '
              f'nombres más comunes de las personas que viven hoy en España y nacieron en esa década (datos del INE a {ref}).</p>'
              + bloque_compartir("¿Qué puesto tenía tu nombre el año que naciste? Yo lo he mirado aquí:", ruta)
              + f'<div class="content"><h2>Cómo funciona</h2><p>Para los nacidos desde {anios[0]} usamos los nombres de los recién nacidos de cada año que publica el INE. '
              'Para los anteriores, el INE publica los nombres más comunes según la década de nacimiento de las personas que viven hoy en España: no es exactamente '
              'lo que se puso aquel año, pero se le parece mucho. Si tu nombre no aparece, es que no estaba entre los más puestos, no que no existiera.</p></div>'
              f'<script>window.REFERENCIA={json.dumps(ref)};</script><script src="/assets/ano.js?v={VERSION}" defer></script>')
    guardar(ruta, pagina(ruta, "¿Qué puesto tenía tu nombre el año que naciste?",
                         "Escribe tu nombre y tu año de nacimiento y descubre si estaba de moda y si se sigue poniendo hoy. Con datos del INE.",
                         cuerpo, [("Tu nombre el año que naciste", None)]))
    rutas.append(ruta)
    return rutas


JUEGO_INICIO = "2026-10-19"  # el juego #1


def pagina_juego(idx, idx_ape, referencia):
    """Juego diario «¿Más o menos?» con los nombres (hombres y mujeres juntos) y los apellidos (como primer apellido)
    que lleva más gente y tienen página propia."""
    nombres = sorted((e for e in idx.values() if e["pagina"] and e["total"] >= 5000), key=lambda e: -e["total"])
    apellidos = sorted((e for e in idx_ape.values() if e["pagina"] and e["p1"] >= 5000), key=lambda e: -e["p1"])
    (WEB / "datos").mkdir(parents=True, exist_ok=True)
    (WEB / "datos" / "juego.json").write_text(json.dumps({"inicio": JUEGO_INICIO,
                                                          "n": [[e["mostrar"], e["total"], e["slug"]] for e in nombres],
                                                          "a": [[e["mostrar"], e["p1"], e["slug"]] for e in apellidos]},
                                                         ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ruta = "/juego/"
    preguntas = [("¿Cómo se juega?", "Ves un nombre con el número de personas que lo llevan en España y otro sin la cifra. Adivina si el segundo lo llevan más o menos personas. Son 10 rondas y cada día hay una partida nueva, la misma para todo el mundo."),
                 ("¿De dónde salen las cifras?", f"Del INE, con datos a {fecha_larga(referencia)}. En los nombres, personas que viven en España con ese nombre, sumando hombres y mujeres. En los apellidos, personas que lo tienen como primer apellido. Solo entran nombres y apellidos que llevan al menos 5.000 personas."),
                 ("¿Puedo jugar con nombres y con apellidos el mismo día?", "Sí. Cada modo tiene su propia partida diaria y su propia racha."),
                 ("¿Cada cuánto cambia?", "Cada día a medianoche hay un juego nuevo. Si juegas varios días seguidos, sumas racha.")]
    cuerpo = (f'<h1>¿Más o menos? <span class="j-num" id="juego-numero"></span></h1>'
              '<p class="lead">El juego diario de los nombres y apellidos de España: ¿hay más Lucías o más Pilares? ¿Más García o más Fernández? Adivina si cada uno lo llevan más o menos personas que el anterior.</p>'
              '<div class="j-modos" role="group" aria-label="Modo de juego"><button type="button" class="btn-c" data-modo="n" aria-pressed="true">👤 Nombres</button>'
              '<button type="button" class="btn-c" data-modo="a" aria-pressed="false">👪 Apellidos</button></div>'
              '<div class="juego" id="juego" aria-live="polite"><p>Cargando el juego de hoy…</p></div>'
              f'<div class="content"><h2>Preguntas frecuentes</h2>'
              + "".join(f"<details><summary>{escape(q)}</summary><p>{escape(r)}</p></details>" for q, r in preguntas)
              + '<p>¿Y tu nombre? <a href="/">Busca cuántas personas se llaman como tú</a> o mira los <a href="/articulos/">artículos sobre nombres</a>.</p></div>'
              f'<script src="/assets/juego.js?v={VERSION}" defer></script>')
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": r}} for q, r in preguntas]}]
    guardar(ruta, pagina(ruta, "¿Más o menos? El juego diario de nombres y apellidos de España",
                         "Juego diario gratis: adivina qué nombre o apellido llevan más personas en España. 10 rondas, una partida nueva cada día y datos reales del INE.",
                         cuerpo, [("Juego diario", None)], ld))
    return [ruta]


def pagina_como_tu(apellidos):
    """Calculadora «¿cuántas personas se llaman exactamente como tú?» (estimación, explicada como tal)."""
    totales = {"primer": sum(x["p1"] for x in apellidos["lista"]), "segundo": sum(x["p2"] or 0 for x in apellidos["lista"])}
    (WEB / "datos").mkdir(parents=True, exist_ok=True)
    (WEB / "datos" / "totales.json").write_text(json.dumps(totales), encoding="utf-8")
    ruta = RUTA_COMO_TU
    faq = [("¿Cuántas personas se llaman igual que yo, con nombre y apellidos?",
            "El INE no publica cuántas personas tienen a la vez un nombre y unos apellidos concretos, así que nadie tiene la cifra exacta. "
            "Esta calculadora la estima a partir de cuántas personas llevan tu nombre y cuántas llevan cada uno de tus apellidos."),
           ("¿Cómo se calcula la estimación?",
            "Multiplicamos las personas que se llaman como tú por la proporción de personas con tu primer apellido y por la de personas con tu segundo apellido. "
            "Por ejemplo, si un 3 % de la gente tiene García como primer apellido, calculamos que un 3 % de las Lucías se apellidan García."),
           ("¿Es exacta?",
            "No: es una aproximación. Supone que nombres y apellidos se combinan al azar, y no siempre es así. Cuando el nombre y los apellidos son típicos "
            "de la misma zona (Jordi Puig, Iker Etxeberria, Xoán Varela), la cifra real suele ser más alta que la estimada."),
           ("¿Por qué dice que soy la única persona con mi nombre?",
            "Porque la estimación sale por debajo de una persona, o porque tu nombre o alguno de tus apellidos lo llevan menos de 20 personas en España. "
            "Es muy probable, aunque no seguro, que no haya nadie más con tu nombre completo.")]
    cuerpo = ('<h1>¿Cuántas personas se llaman exactamente como tú?</h1>'
              '<p class="lead">Escribe tu nombre y tus dos apellidos y calcula cuántas personas en España se llaman igual que tú. '
              'Es una estimación hecha con los datos oficiales del INE de nombres y apellidos.</p>'
              '<form id="como-tu" class="card ano-form" autocomplete="off">'
              '<div class="ano-campos ct-campos"><label>Nombre<input id="ct-nombre" required placeholder="Por ejemplo, Lucía"></label>'
              '<label>Primer apellido<input id="ct-ap1" required placeholder="García"></label>'
              '<label>Segundo apellido<input id="ct-ap2" placeholder="López (opcional)"></label></div>'
              '<button class="btn" type="submit">Calcular</button></form>'
              '<div id="como-tu-resultado" class="resultado ct-resultado" aria-live="polite"></div>'
              + bloque_compartir("¿Cuántas personas se llaman exactamente como tú, con nombre y apellidos? Yo lo he mirado aquí:", ruta)
              + '<div class="content"><h2>Cómo se calcula</h2>'
              '<p>El INE publica cuántas personas llevan cada nombre y cada apellido, pero no las combinaciones de nombre y apellidos: '
              'por eso nadie puede dar la cifra exacta. Lo que hacemos es estimarla: si un 3 % de la gente tiene García como primer apellido '
              'y un 2 % tiene López como segundo, calculamos que más o menos un 3 % de las Lucías se apellidan García, y de ellas un 2 % además López.</p>'
              '<p>Es una aproximación: supone que nombres y apellidos se combinan al azar. Cuando son de la misma zona (Jordi Puig, Iker Etxeberria) '
              'la cifra real suele ser más alta. Las cifras de cada <a href="/">nombre</a> y de cada <a href="/apellidos/">apellido</a> que ves en el resto de la web '
              'sí son exactas: son las que publica el INE.</p>'
              '<h2>Preguntas frecuentes</h2>' + "".join(f"<details><summary>{escape(q)}</summary><p>{escape(r)}</p></details>" for q, r in faq) + '</div>'
              f'<script src="/assets/como-tu.js?v={VERSION}" defer></script>')
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": r}} for q, r in faq]}]
    guardar(ruta, pagina(ruta, "¿Cuántas personas se llaman exactamente como tú? Nombre y apellidos",
                         "Calcula cuántas personas en España tienen tu mismo nombre y tus mismos apellidos. Estimación con los datos oficiales del INE.",
                         cuerpo, [("¿Cuántos se llaman como tú?", None)], ld))
    return [ruta]


def paginas_legales(referencia, umbral):
    t = TITULAR
    sobre = f"""<h1>Sobre los datos</h1>
<div class="content">
<h2>De dónde salen</h2>
<p>Todos los datos proceden del <strong>Instituto Nacional de Estadística (INE)</strong>:</p>
<ul>
<li><strong>Nombres de la población:</strong> estadística de nombres y apellidos más frecuentes, elaborada a partir de los Censos de población anuales. Los datos actuales son a {fecha_larga(referencia)}. Incluye todos los nombres que llevan al menos 20 personas en España, con su edad media, los 50 más frecuentes de cada provincia de residencia y los 50 más frecuentes de cada década de nacimiento.</li>
<li><strong>Apellidos:</strong> todos los apellidos que llevan al menos 20 personas como primer apellido, con cuántas lo tienen como primero, como segundo y en ambos, y los 50 más frecuentes de cada provincia de residencia y de nacimiento.</li>
<li><strong>Nombres de los bebés:</strong> estadística de nacimientos, con los 100 nombres más puestos cada año en España y los 10 más puestos en cada comunidad autónoma.</li>
</ul>
<p>El INE actualiza estos datos una vez al año, normalmente en mayo. Esta web los descarga y regenera sus páginas automáticamente.</p>
<h2>El límite de 20 personas</h2>
<p>Para proteger la privacidad, el INE no publica los nombres que llevan menos de 20 personas en toda España, ni los que llevan menos de 5 en una provincia. Con los apellidos ocurre lo mismo: solo se publican los que llevan al menos 20 personas como primer apellido, y algunas cifras (como el segundo apellido de los apellidos poco frecuentes) aparecen como no publicadas. Por eso, si buscas un nombre muy poco común, verás el mensaje «menos de 20 personas»: el número exacto no se conoce y aquí nunca lo estimamos ni lo inventamos.</p>
<h2>Cómo se cuenta un nombre</h2>
<p>El INE cuenta el nombre completo tal y como figura en el padrón. «María José» y «María» son nombres distintos: una persona que se llama María José no cuenta como María. Los nombres se publican en mayúsculas y sin tildes; las tildes que ves en esta web las hemos añadido para facilitar la lectura y pueden no coincidir con cómo escribe su nombre cada persona.</p>
<h2>Qué nombres tienen página propia</h2>
<p>Tienen página propia los nombres que llevan al menos {n(umbral)} personas en España (y los apellidos que llevan al menos {n(UMBRAL_APELLIDOS_POR_DEFECTO)} personas como primer apellido) y los que aparecen en alguna tabla de ranking (por provincia, por década o de bebés). Cualquier otro nombre con datos se puede consultar en el buscador de la portada.</p>
<h2>Condiciones de uso de los datos</h2>
<p>Los datos del INE se reutilizan conforme a su aviso legal, citando la fuente. {SITIO} no está vinculada ni avalada por el INE.</p>
</div>"""
    aviso = f"""<h1>Aviso legal</h1><div class="content">
<h2>Datos identificativos</h2>
<p>En cumplimiento de la Ley 34/2002 (LSSI-CE), se informa de los datos del titular de este sitio web:</p>
<p>Titular: {t['nombre']}<br>NIF: {t['nif']}<br>Domicilio: {t['domicilio']}<br>Correo electrónico: {t['email']}<br>Sitio web: {DOMINIO}</p>
<h2>Objeto y condiciones de uso</h2>
<p>{SITIO} ofrece de forma gratuita información estadística sobre la frecuencia de los nombres en España a partir de datos públicos del INE. El acceso es libre y no requiere registro. Al usar el sitio te comprometes a hacerlo de forma lícita.</p>
<h2>Responsabilidad</h2>
<p>Los datos se muestran tal y como los publica el INE, con fines informativos. El titular no se hace responsable de posibles errores en los datos de origen ni del contenido de sitios externos enlazados.</p>
<h2>Propiedad intelectual</h2>
<p>El diseño, los textos y el código de este sitio son del titular. Los datos estadísticos son del INE y se reutilizan citando la fuente.</p>
<h2>Legislación aplicable</h2>
<p>Estas condiciones se rigen por la legislación española.</p></div>"""
    privacidad = f"""<h1>Política de privacidad</h1><div class="content">
<h2>Responsable</h2><p>{t['nombre']} ({t['email']}).</p>
<h2>Qué datos tratamos</h2>
<p>Esta web no tiene formularios ni registro. Los nombres y apellidos que escribes en el buscador se buscan en tu propio navegador y no se envían ni se guardan en ningún servidor.</p>
<p>El proveedor de alojamiento (Cloudflare) puede registrar datos técnicos de la conexión, como la dirección IP, por motivos de seguridad y funcionamiento del servicio.</p>
<h2>Publicidad y cookies</h2>
<p>Esta web se financia con publicidad de Google AdSense, un servicio de Google Ireland Limited. Google, como proveedor externo, utiliza cookies para mostrar anuncios, medir su rendimiento y, si lo aceptas, personalizarlos según tus visitas a esta y otras webs.</p>
<p>La primera vez que entras se muestra el mensaje de consentimiento de Google, donde puedes aceptar, rechazar o elegir qué finalidades permites. Base legal: tu consentimiento. Mientras no lo des, no se usan cookies de publicidad y los anuncios que veas no serán personalizados. Puedes cambiar tu elección cuando quieras con el enlace «Configurar cookies» del pie de página.</p>
<p>Más información: <a href="https://policies.google.com/technologies/ads?hl=es" rel="noopener">cómo usa Google las cookies en la publicidad</a>. Puedes desactivar la publicidad personalizada en la <a href="https://adssettings.google.com/" rel="noopener">configuración de anuncios de Google</a>.</p>
<p>Esta web no tiene cookies propias ni herramientas de analítica.</p>
<h2>Enlaces de afiliado</h2>
<p>Las páginas de los nombres incluyen enlaces a búsquedas de regalos personalizados en Amazon.es. {SITIO} participa en el Programa de Afiliados de Amazon EU, un programa de publicidad para afiliados diseñado para ofrecer a sitios web un modo de obtener comisiones por publicidad, publicitando e incluyendo enlaces a Amazon.es. {AVISO_AMAZON} Al hacer clic en uno de estos enlaces, Amazon puede instalar cookies en tu navegador para atribuir la compra; su tratamiento se rige por la política de privacidad de Amazon. Comprar a través de estos enlaces no te supone ningún coste adicional.</p>
<h2>Destinatarios</h2>
<p>No cedemos datos a terceros salvo obligación legal. Google y Cloudflare pueden tratar datos como proveedores del servicio; algunos pueden estar fuera del Espacio Económico Europeo, con las garantías previstas en el RGPD.</p>
<h2>Tus derechos</h2>
<p>Puedes ejercer tus derechos de acceso, rectificación, supresión y demás escribiendo a {t['email']}. También puedes reclamar ante la Agencia Española de Protección de Datos (www.aepd.es).</p></div>"""
    guardar("/sobre-los-datos/", pagina("/sobre-los-datos/", "Sobre los datos: de dónde salen y el límite de 20 personas",
                                        "De dónde salen los datos de nombres (INE), cada cuánto se actualizan y por qué no se publican los nombres con menos de 20 personas.",
                                        sobre, [("Sobre los datos", None)]))
    nosotros = f"""<h1>Sobre nosotros</h1><div class="content">
<p>{SITIO} es un proyecto independiente que responde a una pregunta muy sencilla: <strong>¿cuántas personas se llaman como tú?</strong> Y de paso, cuántas comparten tu apellido, en qué provincias es más frecuente, en qué década se puso de moda y qué nombres eligen hoy los padres.</p>
<p>El Instituto Nacional de Estadística publica cada año cuántas personas llevan cada nombre y cada apellido en España, pero en tablas difíciles de consultar. Aquí las ordenamos por nombre, las comparamos por provincia y por década, y las acompañamos de artículos, ideas para elegir nombre de bebé, el santoral y un juego diario.</p>
<h2>Cómo trabajamos</h2>
<ul>
<li>Solo usamos datos oficiales del INE: nombres y apellidos de la población y nombres de los bebés nacidos cada año.</li>
<li>La web se actualiza automáticamente cuando el INE publica datos nuevos, normalmente en mayo.</li>
<li>Si un dato no se publica (por ejemplo, los nombres que llevan menos de 20 personas), lo decimos: nunca lo estimamos ni lo inventamos. Más detalles en <a href="/sobre-los-datos/">Sobre los datos</a>.</li>
</ul>
<h2>Contacto</h2>
<p>¿Has visto un error o echas algo en falta? Escríbenos desde la página de <a href="/contacto/">contacto</a>.</p></div>"""
    contacto = f"""<h1>Contacto</h1><div class="content">
<p>¿Has encontrado un error, quieres proponer una mejora o tienes una pregunta sobre los datos? Escríbenos a <a href="mailto:{t['email']}">{t['email']}</a> y te responderemos lo antes posible.</p>
<h2>Antes de escribir</h2>
<ul>
<li><strong>¿Tu nombre sale con «menos de 20 personas»?</strong> El INE no publica los nombres que llevan menos de 20 personas en España, así que el número exacto no se conoce.</li>
<li><strong>¿«María José» no cuenta como «María»?</strong> El INE cuenta el nombre completo tal como figura en el padrón: son nombres distintos.</li>
<li><strong>¿Echas en falta el santo de un nombre?</strong> Indícanos el nombre y la fecha en que lo celebras y, si puedes, la fuente.</li>
</ul></div>"""
    guardar("/sobre-nosotros/", pagina("/sobre-nosotros/", f"Sobre nosotros | {SITIO}", f"Qué es {SITIO}, de dónde salen sus datos y cómo trabajamos.", nosotros, [("Sobre nosotros", None)]))
    guardar("/contacto/", pagina("/contacto/", f"Contacto | {SITIO}", f"Cómo contactar con {SITIO} para avisar de un error o proponer una mejora.", contacto, [("Contacto", None)]))
    guardar("/aviso-legal/", pagina("/aviso-legal/", f"Aviso legal | {SITIO}", "Aviso legal y datos del titular de cuantossellaman.es.", aviso, [("Aviso legal", None)]))
    guardar("/privacidad/", pagina("/privacidad/", f"Política de privacidad | {SITIO}", "Política de privacidad y cookies de cuantossellaman.es.", privacidad, [("Privacidad", None)]))
    guardar("/404.html", pagina("/404.html", "Página no encontrada", "Esta página no existe.",
                                '<h1>Página no encontrada</h1><p>Prueba a buscar el nombre desde la <a href="/">portada</a>.</p>', indexable=False))
    return ["/sobre-nosotros/", "/contacto/", "/sobre-los-datos/", "/aviso-legal/", "/privacidad/"]


def indices_busqueda(idx):
    grupos = {}
    for e in sorted(idx.values(), key=lambda x: -x["total"]):
        c = e["k"][:1]
        g = c if "a" <= c <= "z" else "otros"
        grupos.setdefault(g, []).append([e["k"], e["mostrar"],
                                         e["H"]["f"] if e["H"] else 0, e["M"]["f"] if e["M"] else 0,
                                         e["H"]["r"] if e["H"] else 0, e["M"]["r"] if e["M"] else 0,
                                         e["H"]["e"] if e["H"] else 0, e["M"]["e"] if e["M"] else 0,
                                         e["slug"] if e["pagina"] else ""])
    (WEB / "indice").mkdir(parents=True, exist_ok=True)
    for g, lista in grupos.items():
        (WEB / "indice" / f"{g}.json").write_text(json.dumps(lista, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return grupos


# ------------------------------------------------------------------------------------- Apellidos
def construir_indice_apellidos(apellidos, umbral):
    idx = {}
    for x in apellidos["lista"]:
        k = normalizar(x["n"])
        if k in idx:  # dos filas del INE con la misma forma: no pisar una con otra sin avisar
            raise SystemExit(f"Apellido repetido en los datos del INE: {x['n']}")
        idx[k] = {"k": k, "mostrar": mostrar_apellido(x["n"]), "r": x["r"],
                  "p1": x["p1"], "p2": x["p2"], "ambos": x["ambos"], "res": [], "nac": []}
    asignar_slugs(idx.values(), lambda x: x["p1"])
    variantes(idx)
    en_listas = {normalizar(a) for a, _ in apellidos["top100"]}
    for cod, p in apellidos["provincias"].items():
        for clave in ("res", "nac"):
            for pos, (a, f, *pm) in enumerate(p[clave], 1):
                k = normalizar(a)
                en_listas.add(k)
                if k in idx:
                    idx[k][clave].append({"cod": cod, "pos": pos, "f": f, "pm": pm[0] if pm else None})
    for e in idx.values():
        e["pagina"] = e["p1"] >= umbral or e["k"] in en_listas
        e["total"] = (e["p1"] + e["p2"] - e["ambos"]) if e["p2"] is not None and e["ambos"] is not None else None
    marcar_indexables(list(idx.values()), "apellido", lambda x: x["p1"])
    return idx


def enlace_apellido(idx, ine, texto=None):
    e = idx.get(normalizar(ine))
    t = escape(texto or (e["mostrar"] if e else mostrar_apellido(ine)))
    return f'<a href="/apellido/{e["slug"]}/">{t}</a>' if e and e["pagina"] else t


# Mapa de casillas de España: (columna, fila) de cada provincia y abreviatura de matrícula
MAPA = {"15": (1, 0, "C"), "27": (2, 0, "LU"), "33": (3, 0, "O"), "39": (4, 0, "S"), "48": (5, 0, "BI"), "20": (6, 0, "SS"),
        "31": (7, 0, "NA"), "22": (8, 0, "HU"), "17": (10, 0, "GI"), "36": (1, 1, "PO"), "32": (2, 1, "OU"), "24": (3, 1, "LE"),
        "34": (4, 1, "P"), "09": (5, 1, "BU"), "01": (6, 1, "VI"), "26": (7, 1, "LO"), "25": (9, 1, "L"), "08": (10, 1, "B"),
        "49": (2, 2, "ZA"), "47": (3, 2, "VA"), "40": (4, 2, "SG"), "42": (5, 2, "SO"), "50": (7, 2, "Z"), "43": (9, 2, "T"),
        "37": (2, 3, "SA"), "05": (3, 3, "AV"), "28": (4, 3, "M"), "19": (5, 3, "GU"), "44": (7, 3, "TE"), "12": (8, 3, "CS"),
        "07": (10, 3, "PM"), "10": (2, 4, "CC"), "45": (3, 4, "TO"), "16": (5, 4, "CU"), "46": (7, 4, "V"), "06": (2, 5, "BA"),
        "13": (4, 5, "CR"), "02": (6, 5, "AB"), "03": (7, 5, "A"), "21": (1, 6, "H"), "41": (2, 6, "SE"), "14": (3, 6, "CO"),
        "23": (4, 6, "J"), "30": (6, 6, "MU"), "11": (2, 7, "CA"), "29": (3, 7, "MA"), "18": (4, 7, "GR"), "04": (5, 7, "AL"),
        "51": (3, 8, "CE"), "52": (5, 8, "ML"), "38": (0, 8, "TF"), "35": (1, 8, "GC")}


def mapa_apellido(e, X):
    """Mapa de casillas: cada provincia coloreada según cuántos habitantes de cada 1.000 llevan el apellido."""
    datos = {p["cod"]: p for p in e["res"] if p.get("pm") is not None}
    if not datos:
        return ""
    maximo = max(p["pm"] for p in datos.values())
    T, G = 40, 4  # tamaño de casilla y separación
    casillas = []
    for cod, (c, f, abr) in MAPA.items():
        x, y = c * (T + G), f * (T + G) + (8 if f == 8 else 0)
        p = datos.get(cod)
        if p:
            alfa = 0.18 + 0.82 * p["pm"] / maximo
            titulo = f"{PROVINCIAS[cod]}: {dec(p['pm'])} de cada 1.000 habitantes ({n(p['f'])} personas, puesto {p['pos']})"
            relleno, texto = f'fill="#3f51c4" fill-opacity="{alfa:.2f}"', "#fff" if alfa > 0.5 else "#1d2233"
        else:
            titulo = f"{PROVINCIAS[cod]}: no está entre sus 50 apellidos más comunes"
            relleno, texto = 'fill="#e3e6f0"', "#8a90a6"
        casillas.append(f'<g><title>{escape(titulo)}</title><rect x="{x}" y="{y}" width="{T}" height="{T}" rx="6" {relleno}/>'
                        f'<text x="{x + T / 2}" y="{y + T / 2 + 5}" text-anchor="middle" font-size="13" font-weight="700" fill="{texto}">{abr}</text></g>')
    ancho, alto = 11 * (T + G), 9 * (T + G) + 8
    mejor = max(datos.values(), key=lambda p: p["pm"])
    uno_de = round(1000 / mejor["pm"]) if mejor["pm"] else 0
    frase = (f"Donde más abunda en proporción es en <strong>{PROVINCIAS[mejor['cod']]}</strong>: {dec(mejor['pm'])} de cada 1.000 habitantes"
             + (f", más o menos <strong>1 de cada {n(uno_de)}</strong> personas," if uno_de >= 2 else ",")
             + f" tiene {escape(X)} como primer apellido.")
    return (f'<h2>Mapa del apellido {escape(X)}</h2><p>{frase}</p>'
            f'<figure class="mapa"><svg viewBox="0 0 {ancho} {alto}" role="img" aria-label="Mapa de España con la proporción del apellido {escape(X)} en cada provincia">'
            + "".join(casillas) + '</svg>'
            '<figcaption>Cada casilla es una provincia (con su abreviatura de matrícula). Cuanto más oscura, más habitantes de cada 1.000 tienen '
            f'{escape(X)} como primer apellido. En gris, las provincias donde no está entre los 50 más comunes (el INE solo publica esos).</figcaption></figure>')


def tabla_apellidos(idx, lista):
    con_pm = all(len(x) > 2 for x in lista)
    filas = "".join(f'<tr><td class="num">{i}</td><td>{enlace_apellido(idx, x[0])}</td><td class="num">{n(x[1])}</td>'
                    + (f'<td class="num">{dec(x[2])}</td>' if con_pm else "") + "</tr>"
                    for i, x in enumerate(lista, 1))
    return ('<div class="table-wrap"><table class="data"><thead><tr><th class="num">#</th><th>Primer apellido</th>'
            '<th class="num">Personas</th>' + ('<th class="num">Por 1.000 hab.</th>' if con_pm else "")
            + f'</tr></thead><tbody>{filas}</tbody></table></div>')


def formulario(tipo, referencia):
    marcado = lambda t: " checked" if t == tipo else ""  # noqa: E731
    texto = "Escribe un apellido, por ejemplo García" if tipo == "apellido" else "Escribe un nombre, por ejemplo Lucía"
    return f"""<form class="buscador" id="buscar" role="search" data-referencia="{fecha_larga(referencia)}" action="/" method="get">
    <input id="q" name="q" type="search" placeholder="{texto}" autocomplete="off" aria-label="Nombre o apellido" required>
    <button class="btn" type="submit">Buscar</button>
  </form>
  <div class="tipo-busqueda" role="radiogroup" aria-label="Qué quieres buscar">
    <label><input type="radio" name="tipo" value="nombre"{marcado("nombre")}> Nombre</label>
    <label><input type="radio" name="tipo" value="apellido"{marcado("apellido")}> Apellido</label>
    <label><input type="radio" name="tipo" value="completo"{marcado("completo")}> Nombre y apellidos</label>
  </div>
  <ul class="sugerencias" id="sugerencias" aria-live="polite"></ul>
  <div class="resultado" id="resultado" aria-live="polite"></div>"""


def bloque_buscar_otro(tipo, referencia):
    """Buscador en las páginas de nombre y apellido: quien llega desde Google a su nombre busca el de su familia o sus amigos."""
    titulo = "¿Y otro apellido?" if tipo == "apellido" else "¿Y otro nombre?"
    sub = ("Busca el apellido de tu pareja, de tu familia o de tus amigos." if tipo == "apellido"
           else "Busca el nombre de tu pareja, de tus hijos o de tus amigos.")
    return (f'<section class="buscar-otro"><div class="buscar-caja"><h2>{titulo}</h2><p>{sub}</p>{formulario(tipo, referencia)}</div></section>'
            f'<script src="/assets/app.js?v={VERSION}" defer></script>')


def pagina_apellido(e, idx, por_p1, referencia):
    X = e["mostrar"]
    ref = fecha_larga(referencia)
    p2 = f"{n(e['p2'])}" if e["p2"] is not None else None
    respuesta = (f"En España hay <strong>{n(e['p1'])} personas</strong> que tienen {escape(X)} como primer apellido"
                 + (f" y <strong>{p2}</strong> que lo tienen como segundo." if p2 else ". El INE no publica la cifra del segundo apellido.")
                 + (" Es el apellido más frecuente de España." if e["r"] == 1 else f" Es el apellido número {n(e['r'])} más frecuente."))
    # Los dobles y el total van en una frase dentro del recuadro azul (no en recuadros aparte): así el buscador queda a la vista
    if e["ambos"] is not None and e["total"] is not None:
        respuesta += (f" <strong>{n(e['ambos'])}</strong> personas se apellidan {escape(X)} {escape(X)} y <strong>{n(e['total'])}</strong> "
                      "lo tienen como primero, segundo o en los dos.")
    elif e["ambos"] is not None:
        respuesta += f" <strong>{n(e['ambos'])}</strong> personas se apellidan {escape(X)} {escape(X)}."
    elif e["total"] is not None:
        respuesta += f" <strong>{n(e['total'])}</strong> personas lo tienen como primero, segundo o en los dos."
    cuerpo = [f"<h1>¿Cuántas personas se apellidan {escape(X)} en España?</h1>",
              f'<div class="respuesta"><p>Según el INE, como primer apellido</p><p class="cifra">{n(e["p1"])}</p><p>{respuesta}</p></div>',
              bloque_buscar_otro("apellido", referencia),
              bloque_compartir(f"En España hay {n(e['p1'])} personas que tienen {X} como primer apellido. ¿Y el tuyo?", f"/apellido/{e['slug']}/"),
              f'<p class="updated">Datos del INE a {ref}. El INE publica los apellidos sin tildes; aquí las añadimos para facilitar la lectura.</p>',
              ENLACE_COMO_TU,
              nota_variantes(e, "/apellido/", "tipo=apellido&amp;", lambda v: v["p1"]),
              nota_cruce(e["k"], "apellido")]
    md = ORIGENES_APELLIDOS / f"{e['slug']}.md"
    if md.exists():
        parrafos = [p.strip() for p in md.read_text(encoding="utf-8").split("\n\n") if p.strip() and not p.startswith("#")]
        cuerpo.append(f"<h2>Origen del apellido {escape(X)}</h2>" + "".join(f"<p>{escape(p)}</p>" for p in parrafos))

    faq = [(f"¿Cuántas personas se apellidan {X} en España?", re.sub("<[^>]+>", "", respuesta) + f" Datos del INE a {ref}.")]
    if e["ambos"] is not None:
        faq.append((f"¿Cuántas personas se apellidan {X} {X}?",
                    f"{n(e['ambos'])} personas tienen {X} como primer y como segundo apellido en España."))
    for clave, titulo, verbo in (("res", "viven", "residencia"), ("nac", "nacieron", "nacimiento")):
        if not e[clave]:
            continue
        filas = sorted(e[clave], key=lambda p: (p["pos"], -p["f"]))
        tabla = "".join(f'<tr><td><a href="/apellidos/provincia/{slug(PROVINCIAS[p["cod"]])}/">{PROVINCIAS[p["cod"]]}</a></td>'
                        f'<td class="num">{p["pos"]}.º</td><td class="num">{n(p["f"])}</td>'
                        f'<td class="num">{dec(p["pm"]) if p.get("pm") is not None else "—"}</td></tr>' for p in filas)
        if clave == "res":
            cuerpo.append(mapa_apellido(e, X))
        cuerpo.append(f"<h2>Provincias donde {escape(X)} está entre los 50 apellidos más comunes (por provincia de {verbo})</h2>"
                      f'<div class="table-wrap"><table class="data"><thead><tr><th>Provincia</th><th class="num">Puesto</th>'
                      f'<th class="num">Personas</th><th class="num">Por 1.000 hab.</th></tr></thead><tbody>{tabla}</tbody></table></div>')
        if clave == "res":
            mejores = ", ".join(f"{PROVINCIAS[p['cod']]} (puesto {p['pos']})" for p in filas[:3])
            faq.append((f"¿Dónde es más común el apellido {X}?",
                        f"{X} está entre los 50 primeros apellidos más frecuentes en {len(filas)} provincias. Donde ocupa los primeros puestos es en {mejores}."))
    if not e["res"] and not e["nac"]:
        cuerpo.append(f'<h2>¿Dónde es más común?</h2><p>{escape(X)} no está entre los 50 apellidos más frecuentes de ninguna provincia, '
                      f'que es el detalle que publica el INE por provincia. Consulta los <a href="/apellidos/">apellidos más comunes de cada provincia</a>.</p>')

    raiz = e["k"].split()[0][:4]
    variantes = [x for x in por_p1 if x is not e and x["pagina"] and x["k"].split()[0][:4] == raiz][:8]
    pos = por_p1.index(e)
    cerca = [x for x in por_p1[max(0, pos - 6):pos + 7] if x is not e and x["pagina"] and x not in variantes][:8]
    if variantes:
        cuerpo.append(f"<h2>Apellidos parecidos a {escape(X)}</h2><ul class=\"chips\">" + "".join(
            f'<li><a href="/apellido/{v["slug"]}/">{escape(v["mostrar"])} <small>{n(v["p1"])}</small></a></li>' for v in variantes) + "</ul>")
    if cerca:
        cuerpo.append('<h2>Apellidos con una frecuencia parecida</h2><ul class="chips">' + "".join(
            f'<li><a href="/apellido/{v["slug"]}/">{escape(v["mostrar"])} <small>{n(v["p1"])}</small></a></li>' for v in cerca) + "</ul>")
    cuerpo.append('<div class="content"><h2>Preguntas frecuentes</h2>' + "".join(
        f"<details><summary>{escape(q)}</summary><p>{escape(r)}</p></details>" for q, r in faq) + "</div>")
    cuerpo.append(f'<p class="fuente">Fuente: Instituto Nacional de Estadística (INE), estadística de apellidos a partir de los Censos de población anuales, '
                  f'datos a {ref}. <a href="/sobre-los-datos/">Cómo se calculan estos datos</a>.</p>')
    titulo = f"¿Cuántas personas se apellidan {X} en España? (INE {referencia[:4]})"
    # Descripción para Google: qué se encuentra en la página, sin dar la cifra (si la da, nadie entra)
    extras = []
    if any(p.get("pm") is not None for p in e["res"]):
        extras.append("el mapa por provincias")
    if e["ambos"]:
        extras.append(f"cuántos se apellidan {X} {X}")
    if e["res"] or e["nac"]:
        extras.append("dónde es más común")
    extras.append("apellidos parecidos")
    lista = ", ".join(extras[:-1]) + " y " + extras[-1]
    desc = f"Mira cuántas personas se apellidan {X} en España con el último dato oficial del INE: {lista}."
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": r}} for q, r in faq]}]
    return pagina(f"/apellido/{e['slug']}/", titulo, desc, "\n".join(cuerpo), [("Apellidos", "/apellidos/"), (X, None)], ld, indexable=e["indexable"])


def letras_html(base, letras, actual=None):
    return '<ul class="chips">' + "".join(
        f'<li><a href="{base}{l}/"{" aria-current=\"page\"" if l == actual else ""}>{l.upper()}</a></li>' for l in letras) + "</ul>"


def paginas_directorio(idx, idx_ape):
    """Índices de la A a la Z con todos los nombres y apellidos que tienen página propia: así cualquier página
    queda a dos clics de la portada y Google las encuentra antes."""
    rutas = []
    for tipo, entradas, base, cifra, singular, plural, texto in (
            ("nombres", [e for e in idx.values() if e["pagina"]], "/nombres/", lambda e: e["total"], "nombre", "Nombres",
             "personas se llaman así"),
            ("apellidos", [e for e in idx_ape.values() if e["pagina"]], "/apellidos/", lambda e: e["p1"], "apellido", "Apellidos",
             "personas lo tienen como primer apellido")):
        grupos = {}
        for e in entradas:
            l = e["slug"][:1]
            if l.isalpha() and l.isascii():
                grupos.setdefault(l, []).append(e)
        letras = sorted(grupos)
        ruta_pag = "/nombre/" if tipo == "nombres" else "/apellido/"
        for l in letras:
            lista = sorted(grupos[l], key=lambda e: e["slug"])
            items = "".join(f'<li><a href="{ruta_pag}{e["slug"]}/">{escape(e["mostrar"])}</a> <small>{n(cifra(e))}</small></li>'
                            for e in lista)
            ruta = f"{base}{l}/"
            cuerpo = (f"<h1>{plural} que empiezan por {l.upper()}</h1>"
                      f'<p class="lead">Los {n(len(lista))} {plural.lower()} que empiezan por {l.upper()} con página propia, por orden alfabético. '
                      f"Al lado de cada uno, cuántas {texto} en España.</p>"
                      + letras_html(base, letras, l)
                      + f'<ul class="columnas">{items}</ul>'
                      + f'<p>¿No está el tuyo? Búscalo en {"la <a href=\"/\">portada</a>" if tipo == "nombres" else "<a href=\"/apellidos/\">apellidos</a>"}: '
                      "ahí salen todos los que publica el INE, aunque no tengan página propia.</p>")
            guardar(ruta, pagina(ruta, f"{plural} que empiezan por {l.upper()} en España",
                                 f"Lista de los {len(lista)} {plural.lower()} que empiezan por {l.upper()} y cuántas {texto} en España, según el INE.",
                                 cuerpo, [(plural, base if tipo == "nombres" else "/apellidos/"), (l.upper(), None)]))
            rutas.append(ruta)
        if tipo == "nombres":
            cuerpo = ("<h1>Todos los nombres de la A a la Z</h1>"
                      f'<p class="lead">Elige una letra para ver todos los nombres con página propia ({n(len(entradas))}) y cuántas personas se llaman así en España.</p>'
                      + letras_html(base, letras)
                      + '<p>También puedes ver <a href="/apellidos/a/">todos los apellidos de la A a la Z</a>.</p>')
            guardar(base, pagina(base, "Todos los nombres de la A a la Z | ¿Cuántos se llaman?",
                                 "Índice alfabético de todos los nombres con página propia y cuántas personas se llaman así en España, según el INE.",
                                 cuerpo, [("Nombres", None)]))
            rutas.append(base)
    return rutas


def paginas_apellidos(idx, apellidos):
    ref = apellidos["referencia"]
    provincias = apellidos["provincias"]
    orden = sorted(provincias, key=lambda c: slug(PROVINCIAS[c]))
    rutas = []
    for cod in orden:
        nombre, p = PROVINCIAS[cod], provincias[cod]
        ruta = f"/apellidos/provincia/{slug(nombre)}/"
        cuerpo = (f"<h1>Apellidos más comunes en {escape(nombre)}</h1>"
                  f'<p class="lead">Los 50 primeros apellidos más frecuentes entre las personas que viven en {escape(nombre)} y entre las nacidas allí. '
                  f"El más común es {enlace_apellido(idx, p['res'][0][0])}, con {n(p['res'][0][1])} personas.</p>"
                  f'<p class="updated">Datos del INE a {fecha_larga(ref)}.</p>'
                  f'<div class="dos-col"><div><h2>Por provincia de residencia</h2>{tabla_apellidos(idx, p["res"])}</div>'
                  f'<div><h2>Por provincia de nacimiento</h2>{tabla_apellidos(idx, p["nac"])}</div></div>'
                  f'<p>Consulta también los <a href="/provincia/{slug(nombre)}/">nombres más comunes en {escape(nombre)}</a>.</p>'
                  '<h2>Otras provincias</h2><ul class="columnas">' + "".join(
                      f'<li><a href="/apellidos/provincia/{slug(PROVINCIAS[c])}/">{PROVINCIAS[c]}</a></li>' for c in orden if c != cod) + "</ul>")
        guardar(ruta, pagina(ruta, f"Apellidos más comunes en {nombre}: los 50 más frecuentes",
                             f"¿Cuál es el apellido más común en {nombre}? Mira los 50 apellidos más frecuentes según el INE, por provincia de residencia y de nacimiento, y busca el tuyo.",
                             cuerpo, [("Apellidos", "/apellidos/"), (nombre, None)]))
        rutas.append(ruta)
    # Apellidos característicos de cada comunidad: de los 50 más frecuentes de sus provincias, los que allí son al menos 3 veces
    # más comunes que en el conjunto de España. Los habitantes de cada provincia salen de las propias tasas por 1.000 del INE.
    nac = {normalizar(x["n"]): x["p1"] for x in apellidos["lista"]}
    hab = {c: sum(r[1] / r[2] * 1000 for r in provincias[c]["res"][:5]) / 5 for c in provincias}
    total = sum(hab.values())
    tipicos = {}
    for cc, (nombre_cc, gentilicio, cods) in COMUNIDADES_APE.items():
        hab_cc = sum(hab[c] for c in cods)
        suma = {}
        for c in cods:
            for a, f, _ in provincias[c]["res"]:
                suma[a] = suma.get(a, 0) + f
        filas = []
        for a, f in suma.items():
            k = normalizar(a)
            if k in nac and nac[k] >= f:
                veces = (f / hab_cc) / (nac[k] / total)
                if veces >= 3:
                    filas.append((veces, a, f, f / nac[k]))
        filas.sort(reverse=True)
        if len(filas) >= 8:
            tipicos[cc] = filas
    tarjetas_cc = [(k, COMUNIDADES_APE[k][1]) for k in tipicos]
    for cc, filas in tipicos.items():
        nombre_cc, gentilicio, cods = COMUNIDADES_APE[cc]
        de_cc = "del " + nombre_cc[3:] if nombre_cc.startswith("el ") else "de " + nombre_cc
        ruta = f"/apellidos/comunidad/{cc}/"
        ej = [mostrar_apellido(a) for _, a, _, _ in filas[:3]]
        varias = len(cods) > 1
        tabla = ('<div class="table-wrap"><table class="data"><thead><tr><th>Apellido</th><th class="num">Personas en ' + escape(nombre_cc)
                 + '</th><th class="num">Veces más común que en España</th><th class="num">De todos los de España, viven aquí</th></tr></thead><tbody>'
                 + "".join(f'<tr><td>{enlace_apellido(idx, a)}</td><td class="num">{"≥ " if varias else ""}{n(f)}</td>'
                           f'<td class="num">{"≥ " if varias else ""}{dec(v)}</td><td class="num">{"≥ " if varias else ""}{round(q * 100)} %</td></tr>' for v, a, f, q in filas)
                 + "</tbody></table></div>")
        cuerpo = (f"<h1>Apellidos {gentilicio}: los más típicos {escape(de_cc)}</h1>"
                  f'<p class="lead">Los apellidos mucho más frecuentes en {escape(nombre_cc)} que en el resto de España: {escape(", ".join(ej))}… '
                  f'Son {len(filas)} apellidos que allí son al menos tres veces más comunes que en el conjunto del país.</p>'
                  f'<p class="updated">Datos del INE a {fecha_larga(ref)}, por provincia de residencia y primer apellido.</p>'
                  + tabla
                  + "<h2>Cómo se ha calculado</h2>"
                  f"<p>El INE publica los 50 apellidos más frecuentes de cada provincia. De esos, aquí salen los que en {escape(nombre_cc)} llevan, en proporción a sus habitantes, "
                  "al menos tres veces más personas que en el conjunto de España. «Veces más común» compara esas dos proporciones; la última columna dice qué parte de todas "
                  "las personas de España con ese primer apellido vive aquí.</p>"
                  + (f"<p>Como {escape(nombre_cc)} tiene varias provincias y el INE solo da los 50 primeros de cada una, cuando un apellido no está en el top de alguna "
                     "provincia no se suman sus personas de allí: por eso las cifras son mínimas (≥).</p>" if varias else "")
                  + "<p>Que un apellido sea típico de un lugar no quiere decir que naciera allí: dice dónde vive hoy la gente que lo lleva.</p>"
                  + "<h2>Los más comunes, provincia a provincia</h2><ul class=\"columnas\">"
                  + "".join(f'<li><a href="/apellidos/provincia/{slug(PROVINCIAS[c])}/">Apellidos más comunes en {PROVINCIAS[c]}</a></li>' for c in cods) + "</ul>"
                  + "<h2>Apellidos típicos de otras comunidades</h2><ul class=\"columnas\">"
                  + "".join(f'<li><a href="/apellidos/comunidad/{k}/">Apellidos {g}</a></li>' for k, g in tarjetas_cc if k != cc) + "</ul>")
        guardar(ruta, pagina(ruta, f"Apellidos {gentilicio}: los más típicos {de_cc}",
                             f"Los apellidos más típicos {de_cc} según el INE: {', '.join(ej)}… Cuántas personas los llevan y cuántas veces más comunes son que en el resto de España.",
                             cuerpo, [("Apellidos", "/apellidos/"), (f"Apellidos {gentilicio}", None)]))
        rutas.append(ruta)
    cuerpo = ("<h1>¿Cuánta gente se apellida como tú?</h1>"
              '<p class="lead">Busca un apellido y descubre cuántas personas lo llevan en España como primer y como segundo apellido, y dónde es más común.</p>'
              f'<section class="hero" style="padding-top:8px">{formulario("apellido", ref)}</section>'
              f'<script src="/assets/app.js?v={VERSION}" defer></script>'
              f'<div class="dos-col"><div><h2>Los 100 apellidos más comunes de España</h2>{tabla_apellidos(idx, apellidos["top100"])}</div>'
              '<div><h2>El apellido más común de cada provincia</h2><div class="table-wrap"><table class="data"><thead><tr><th>Provincia</th><th>Apellido</th></tr></thead><tbody>'
              + "".join(f'<tr><td><a href="/apellidos/provincia/{slug(PROVINCIAS[c])}/">{PROVINCIAS[c]}</a></td>'
                        f'<td>{enlace_apellido(idx, provincias[c]["res"][0][0])}</td></tr>' for c in orden)
              + '</tbody></table></div></div></div><h2>Apellidos típicos de cada comunidad</h2><p>' + " · ".join(f'<a href="/apellidos/comunidad/{k}/">Apellidos {g}</a>' for k, g in tarjetas_cc) + '</p><h2>Todos los apellidos de la A a la Z</h2>'
              + "".join(f'<a class="btn-c" style="margin:0 6px 6px 0" href="/apellidos/{l}/">{l.upper()}</a>' for l in sorted({e["slug"][:1] for e in idx.values() if e["pagina"] and e["slug"][:1].isalpha() and e["slug"][:1].isascii()}))
              + f'<p class="fuente">Fuente: INE, estadística de apellidos a partir de los Censos de población anuales, datos a {fecha_larga(ref)}. '
              'Solo se publican los apellidos que llevan al menos 20 personas como primer apellido.</p>')
    guardar("/apellidos/", pagina("/apellidos/", "¿Cuánta gente se apellida como tú? Apellidos en España",
                                  "Busca tu apellido y descubre cuántas personas se apellidan como tú en España, los 100 apellidos más comunes y el más frecuente de cada provincia. Datos del INE.",
                                  cuerpo, [("Apellidos", None)]))
    rutas.append("/apellidos/")
    return rutas


def indices_apellidos(idx):
    grupos = {}
    for e in sorted(idx.values(), key=lambda x: -x["p1"]):
        c = e["k"][:1]
        g = c if "a" <= c <= "z" else "otros"
        grupos.setdefault(g, []).append([e["k"], e["mostrar"], e["p1"], e["p2"] or 0, e["ambos"] or 0, e["r"],
                                         e["slug"] if e["pagina"] else ""])
    (WEB / "indice-apellidos").mkdir(parents=True, exist_ok=True)
    for g, lista in grupos.items():
        (WEB / "indice-apellidos" / f"{g}.json").write_text(json.dumps(lista, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return grupos


# ------------------------------------------------------------------------------- Santoral
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def enlace_santo(idx, e):
    """El nombre del santoral enlazado a su página de nombre si la tiene (bien escrito, como en el JSON)."""
    x = idx.get(normalizar(e["nombre"]))
    return f'<a href="/nombre/{x["slug"]}/#santo">{escape(e["nombre"])}</a>' if x and x["pagina"] else escape(e["nombre"])


def personas(idx, e):
    x = idx.get(normalizar(e["nombre"]))
    return n(x["total"]) if x else "—"


def paginas_santoral(idx):
    """Una página por cada día que tenga algún santo verificado (los días sin datos no se crean: serían páginas vacías)
    y el índice /santoral/ con los 12 meses y las fechas variables."""
    dias = santoral.por_dia(SANTOS)
    if not dias:
        return []
    claves = list(dias)
    rutas = []
    for i, mmdd in enumerate(claves):
        lista = dias[mmdd]
        dia = santoral.texto_dia(mmdd)
        nombres = list(dict.fromkeys(e["nombre"] for e, _, _ in lista))
        santos = list(dict.fromkeys(s for _, s, _ in lista))
        filas = "".join(f'<tr><td>{enlace_santo(idx, e)}</td><td>{escape(s)}{"" if principal else " <small>(otra fecha)</small>"}</td>'
                        f'<td class="num">{personas(idx, e)}</td></tr>' for e, s, principal in lista)
        ant, sig = claves[i - 1], claves[(i + 1) % len(claves)]
        frase_nombres = ", ".join(nombres[:-1]) + " y " + nombres[-1] if len(nombres) > 1 else nombres[0]
        preguntas = [(f"¿Qué santo es el {dia}?", f"El {dia} se celebra {'; '.join(santos)}."),
                     (f"¿Quién celebra su santo el {dia}?", f"El {dia} celebran su santo {frase_nombres}.")]
        cuerpo = f"""<h1>Santos del {dia}</h1>
<p class="lead">El {dia} celebran su santo <strong>{escape(frase_nombres)}</strong>: {escape('; '.join(santos))}.</p>
<div class="table-wrap"><table class="data"><thead><tr><th>Nombre</th><th>Santo</th><th class="num">Personas en España</th></tr></thead><tbody>{filas}</tbody></table></div>
<p class="saltos"><a href="{santoral.ruta_dia(ant)}">← {santoral.texto_dia(ant)}</a> · <a href="/santoral/">Santoral completo</a> · <a href="{santoral.ruta_dia(sig)}">{santoral.texto_dia(sig)} →</a></p>
<div class="content"><h2>Preguntas frecuentes</h2>{"".join(f"<details><summary>{escape(q)}</summary><p>{escape(r)}</p></details>" for q, r in preguntas)}</div>
<p class="fuente">Cuántas personas se llaman así: Instituto Nacional de Estadística (INE). El santoral recoge la fecha más habitual en España; algunos nombres se celebran también otros días, que verás en la página de cada nombre.</p>"""
        ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": r}} for q, r in preguntas]}]
        ruta = santoral.ruta_dia(mmdd)
        guardar(ruta, pagina(ruta, f"Santos del {dia}: qué nombres celebran su santo | {SITIO}",
                             f"El {dia} celebran su santo {frase_nombres}. Qué santo es y cuántas personas se llaman así en España.",
                             cuerpo, [("Santoral", "/santoral/"), (dia.capitalize(), None)], ld))
        rutas.append(ruta)
    # Índice
    meses = ""
    for m in range(1, 13):
        del_mes = [(k, v) for k, v in dias.items() if int(k[:2]) == m]
        if not del_mes:
            continue
        items = "".join(f'<li><a href="{santoral.ruta_dia(k)}"><strong>{int(k[3:])}</strong> · '
                        f'{escape(", ".join(dict.fromkeys(e["nombre"] for e, _, _ in v)))}</a></li>' for k, v in del_mes)
        meses += f'<h2>{santoral.MESES[m - 1].capitalize()}</h2><ul class="santoral-mes">{items}</ul>'
    anio = date.today().year
    variables = "".join(
        f'<li>{enlace_santo(idx, e)}: {escape(santoral.variable(e)[1])} ({escape(e["santo"])}). En {anio}, el '
        f'{santoral.fecha_variable(e, anio).day} de {MESES[santoral.fecha_variable(e, anio).month - 1]}; en {anio + 1}, el '
        f'{santoral.fecha_variable(e, anio + 1).day} de {MESES[santoral.fecha_variable(e, anio + 1).month - 1]}.</li>'
        for e in sorted(SANTOS.values(), key=lambda x: x["nombre"]) if not e.get("fecha"))
    alfabetico = "".join(f'<li>{enlace_santo(idx, e)} <small>{santoral.texto_dia(e["fecha"]) if e.get("fecha") else "variable"}</small></li>'
                         for e in sorted(SANTOS.values(), key=lambda x: normalizar(x["nombre"])))
    cuerpo = f"""<h1>Santoral: cuándo es el santo de cada nombre</h1>
<p class="lead">El día del santo de {n(len(SANTOS))} nombres, ordenado por fecha y de la A a la Z, con cuántas personas se llaman así en España. Pulsa un día para ver quién lo celebra.</p>
{meses}
{f'<h2>Fechas variables</h2><p>Algunos santos dependen de la Pascua y cambian de fecha cada año:</p><ul>{variables}</ul>' if variables else ''}
<h2>Nombres de la A a la Z</h2><ul class="santoral-az">{alfabetico}</ul>
<p class="fuente">El santoral recoge la fecha más habitual en España. Algunos nombres se celebran también otros días: los verás en la página de cada nombre.</p>"""
    guardar("/santoral/", pagina("/santoral/", f"Santoral: cuándo es el santo de cada nombre | {SITIO}",
                                 f"Cuándo es el santo de {n(len(SANTOS))} nombres: el santoral de cada día del año y de la A a la Z, con cuántas personas se llaman así en España.",
                                 cuerpo, [("Santoral", None)]))
    return ["/santoral/"] + rutas


VERSION = "16"


def main():
    parser = argparse.ArgumentParser(description="Genera la web de cuantossellaman.es")
    parser.add_argument("--umbral-apellidos", type=int, default=UMBRAL_APELLIDOS_POR_DEFECTO,
                        help=f"personas con ese primer apellido para que tenga página propia (por defecto {UMBRAL_APELLIDOS_POR_DEFECTO})")
    parser.add_argument("--umbral", type=int, default=UMBRAL_POR_DEFECTO,
                        help=f"personas mínimas para que un nombre tenga página propia (por defecto {UMBRAL_POR_DEFECTO})")
    args = parser.parse_args()

    nombres, prov, dec, beb, ape = cargar()
    idx = construir_indice(nombres, prov["provincias"], dec["decadas"], beb["anios"], args.umbral)
    con_pagina = [e for e in idx.values() if e["pagina"]]
    if len(con_pagina) < MIN_PAGINAS:
        sys.exit(f"ERROR: solo {len(con_pagina)} nombres tienen página (mínimo {MIN_PAGINAS}). No se publica.")

    if WEB.exists():
        shutil.rmtree(WEB)
    (WEB / "assets").mkdir(parents=True)
    shutil.copy(PLANTILLA / "style.css", WEB / "assets" / "style.css")
    shutil.copy(PLANTILLA / "app.js", WEB / "assets" / "app.js")
    shutil.copy(PLANTILLA / "compartir.js", WEB / "assets" / "compartir.js")
    shutil.copy(PLANTILLA / "ano.js", WEB / "assets" / "ano.js")
    shutil.copy(PLANTILLA / "como-tu.js", WEB / "assets" / "como-tu.js")
    shutil.copy(PLANTILLA / "juego.js", WEB / "assets" / "juego.js")
    shutil.copy(PLANTILLA / "og.png", WEB / "og.png")
    for icono in ("favicon.svg", "favicon.ico", "favicon-48.png", "favicon-96.png", "favicon-192.png", "apple-touch-icon.png"):
        shutil.copy(PLANTILLA / icono, WEB / icono)

    por_total = sorted(idx.values(), key=lambda x: -x["total"])
    idx_ape = construir_indice_apellidos(ape, args.umbral_apellidos)
    CRUCE["nombres"], CRUCE["apellidos"] = idx, idx_ape
    SANTOS.update(santoral.cargar())
    for e in con_pagina:
        guardar(f"/nombre/{e['slug']}/", pagina_nombre(e, idx, por_total, nombres["referencia"], prov["provincias"], dec["decadas"], beb["anios"]))
    rutas = paginas_ranking(idx, nombres, prov["provincias"], dec["decadas"], beb["anios"],
                            nombres["referencia"], prov["referencia"], dec["referencia"])
    rutas += paginas_legales(nombres["referencia"], args.umbral)
    rutas += paginas_ideas(idx, dec["decadas"], beb["anios"], nombres["referencia"])
    rutas += paginas_curiosidades(idx, dec["decadas"], beb["anios"], nombres["referencia"])
    rutas += pagina_como_tu(ape)
    rutas += articulos.paginas_articulos(sys.modules[__name__], idx, idx_ape, nombres, dec["decadas"], beb["anios"], ape)[0]
    ape_pagina = [e for e in idx_ape.values() if e["pagina"]]
    if len(ape_pagina) < MIN_PAGINAS:
        sys.exit(f"ERROR: solo {len(ape_pagina)} apellidos tienen página (mínimo {MIN_PAGINAS}). No se publica.")
    por_p1 = sorted(idx_ape.values(), key=lambda x: -x["p1"])
    for e in ape_pagina:
        guardar(f"/apellido/{e['slug']}/", pagina_apellido(e, idx_ape, por_p1, ape["referencia"]))
    rutas += paginas_apellidos(idx_ape, ape)
    rutas += pagina_juego(idx, idx_ape, nombres["referencia"])
    rutas += paginas_santoral(idx)
    rutas += paginas_directorio(idx, idx_ape)
    indices_apellidos(idx_ape)
    guardar("/", portada(idx, nombres, beb["anios"], nombres["referencia"], len(con_pagina)))
    grupos = indices_busqueda(idx)

    hoy = date.today().isoformat()
    urls = (["/"] + rutas + [f"/nombre/{e['slug']}/" for e in sorted(con_pagina, key=lambda x: x["slug"]) if e["indexable"]]
            + [f"/apellido/{e['slug']}/" for e in sorted(ape_pagina, key=lambda x: x["slug"]) if e["indexable"]])
    (WEB / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"  <url><loc>{DOMINIO}{u}</loc><lastmod>{hoy}</lastmod></url>\n" for u in urls) + "</urlset>\n",
                                     encoding="utf-8")
    (WEB / "ads.txt").write_text(f"google.com, {ADSENSE.replace('ca-', '')}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")
    (WEB / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /indice/\nDisallow: /indice-apellidos/\n\nSitemap: {DOMINIO}/sitemap.xml\n", encoding="utf-8")
    print(f"Indexables (Search Console o top {TOP_INDEXABLES}, ≥{UMBRAL_INDEXABLE} personas): {sum(e['indexable'] for e in con_pagina)} nombres y {sum(e['indexable'] for e in ape_pagina)} apellidos.")
    print(f"Web generada: {len(con_pagina)} páginas de nombre (umbral {args.umbral}), "
          f"{len(ape_pagina)} de apellido (umbral {args.umbral_apellidos}), {len(rutas)} páginas más, "
          f"{len(idx)} nombres en el buscador ({len(grupos)} ficheros de índice). Datos a {nombres['referencia']}.")


if __name__ == "__main__":
    main()
