"""Genera la web estática de festivosde.es a partir de festivos/data/ (lo crea procesar.py).

Páginas:
  /                              portada: buscador, próximos festivos nacionales y comunidades
  /<municipio>/                  festivos de cada municipio (nacionales, autonómicos y locales) de cada año
  /comunidad/<slug>/             calendario laboral de la comunidad y sus provincias
  /provincia/<slug>/             festivos locales de todos sus municipios
  /calendario-laboral-<año>/     calendario de toda España: qué fiesta tiene cada comunidad
  /es-festivo/<día>-de-<mes>/    dónde es festivo cada día del año (y /es-festivo/: ¿es festivo hoy?)
  /cuanto-falta/<fecha>/         cuentas atrás (Navidad, Semana Santa, cole, cambio de hora…) y la tuya propia
  /planificador-vacaciones/      qué días pedir de vacaciones para encadenar más días libres en tu municipio
  /sobre-los-datos/, /aviso-legal/, /privacidad/

Todo sale del BOE y de los boletines oficiales de cada comunidad. Si un municipio todavía no tiene
sus fiestas locales publicadas, se dice así: nunca se inventa ni se supone una fecha.

Uso: python festivos/scripts/generar_web.py
"""
import datetime as dt
import json
import os
import re
import shutil
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import COMUNIDADES, DATA, PROVINCIAS, MESES, DIAS, municipios, slug  # noqa: E402
from cuanto_falta import EVENTOS, pascua, proxima, proximo_cambio_de_hora  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "web"
PLANTILLA = RAIZ / "plantilla"
DOMINIO = "https://festivosde.es"
INDEXNOW = "d418f6cc1aa95fb9fcbf7e59ae160dd8"  # clave pública de IndexNow: el robot avisa a Bing de las páginas que cambian
CUANTOS_DIAS = "https://cuantosdiasfaltan.es"
SITIO = "Festivos de"
VERSION = "19"
HOY = dt.date.fromisoformat(os.environ["FESTIVOS_HOY"]) if os.environ.get("FESTIVOS_HOY") else dt.date.today()  # FESTIVOS_HOY: para probar
ADSENSE = "ca-pub-8810566450749484"  # la misma cuenta que las otras webs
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
CONFIGURAR_COOKIES = ('<a href="#" onclick="window.googlefc=window.googlefc||{};googlefc.callbackQueue=googlefc.callbackQueue||[];'
                      'googlefc.callbackQueue.push(function(){googlefc.showRevocationMessage()});return false">Configurar cookies</a>')
TITULAR = {"nombre": "Albert Sanchez Guiu", "nif": "48167483D", "domicilio": "La Roca del Vallès (Barcelona), España",
           "email": "contacto@festivosde.es"}
RESERVADOS = {"comunidad", "provincia", "assets", "sobre-los-datos", "aviso-legal", "privacidad", "sobre-nosotros", "contacto", "indice", "datos",
              "calculadora-dias-laborables", "planificador-vacaciones", "calendario-escolar", "es-festivo", "cuanto-falta"}
TIPOS = {"nacional": "Nacional", "autonomico": "Autonómica", "local": "Local"}
# Val d'Aran: el BOE recoge una sustitución solo para este territorio
ARAN = {"Arres", "Bausen", "Bossòst", "Canejan", "Bòrdes, Es", "Les", "Naut Aran", "Vielha e Mijaran", "Vilamòs"}

ARTICULO = re.compile(r"^(.*), (el|la|los|las|l'|lo|les|els|o|a|os|as|es|sa|ses|s')$", re.I)


def bonito(nombre_ine):
    """«Rozas de Madrid, Las» → «Las Rozas de Madrid»; «Elx/Elche» → «Elx / Elche»."""
    partes = []
    for p in nombre_ine.split("/"):
        p = p.strip()
        m = ARTICULO.match(p)
        if m:
            art = m.group(2)
            p = f"{art}{m.group(1)}" if art.endswith("'") else f"{art} {m.group(1)}"
        partes.append(p[:1].upper() + p[1:])
    return " / ".join(partes)


def corto(nombre_ine):
    """Nombre para títulos: la parte en castellano de los bilingües si la hay («Elx/Elche» → «Elche»)."""
    partes = [p.strip() for p in bonito(nombre_ine).split("/")]
    return partes[-1] if len(partes) > 1 else partes[0]


def de(nombre):
    """«de la Comunidad de Madrid», «de las Illes Balears», «de Andalucía»."""
    if nombre.startswith(("Comunidad", "Región", "Comunitat")):
        return f"de la {nombre}"
    if nombre.startswith("Illes"):
        return f"de las {nombre}"
    return f"de {nombre}"


def en(nombre):
    """«en la Comunidad de Madrid», «en las Illes Balears», «en Andalucía»."""
    return "en " + de(nombre)[3:]


def fecha_larga(f, con_dia=True):
    d = dt.date.fromisoformat(f) if isinstance(f, str) else f
    texto = f"{d.day} de {MESES[d.month - 1]}"
    return f"{DIAS[d.weekday()]} {texto}" if con_dia else texto


def cargar():
    datos = {}
    for ruta in sorted(DATA.glob("festivos_*.json")):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        datos[d["anio"]] = d
    if not datos:
        sys.exit("No hay datos: ejecuta antes procesar.py")
    return datos


def festivos_de(datos, anio, cod):
    """Lista ordenada de festivos de un municipio en un año: [{f, n, t}]."""
    d = datos[anio]
    ccaa = PROVINCIAS[cod[:2]][1]
    lista = [dict(x) for x in d["nacionales_autonomicos"].get(ccaa, [])]
    for x in d.get("comunes", {}).get(cod[:2], []):  # p. ej. San Prudencio en Álava, Día de Navarra
        lista.append({"f": x["f"], "n": x["n"] or "Fiesta local", "t": "local"})
    for x in d["locales"].get(cod, []):
        lista.append({"f": x["f"], "n": x["n"] or "Fiesta local", "t": "local"})
    return sorted(lista, key=lambda x: x["f"])


def tiene_locales(datos, anio, cod):
    return cod in datos[anio]["locales"]


def calcular_puentes(lista):
    """Para cada festivo entre semana: el bloque de días libres seguidos (fines de semana y festivos)
    y la mejor forma de alargarlo cogiendo 1 o 2 días de vacaciones."""
    libres = {dt.date.fromisoformat(x["f"]) for x in lista}
    nombres = {}
    for x in lista:
        nombres.setdefault(dt.date.fromisoformat(x["f"]), []).append(x["n"])
    un_dia = dt.timedelta(days=1)

    def libre(d):
        return d.weekday() >= 5 or d in libres

    def bloque(d):
        ini, fin = d, d
        while libre(ini - un_dia):
            ini -= un_dia
        while libre(fin + un_dia):
            fin += un_dia
        return ini, fin

    vistos, res = set(), []
    for d in sorted(libres):
        if d.weekday() >= 5:
            continue
        ini, fin = bloque(d)
        if (ini, fin) in vistos:
            continue
        vistos.add((ini, fin))
        opciones = []
        for lado in (-1, 1):  # alargar hacia atrás o hacia delante
            vac, x = [], (ini - un_dia if lado < 0 else fin + un_dia)
            while not libre(x) and len(vac) < 2:
                vac.append(x)
                x += un_dia * lado
            if vac and libre(x):
                i2, f2 = bloque(x)
                nuevo_ini, nuevo_fin = (i2, fin) if lado < 0 else (ini, f2)
                opciones.append(((nuevo_fin - nuevo_ini).days + 1, sorted(vac), nuevo_ini, nuevo_fin))
        opciones.sort(key=lambda o: (len(o[1]), -o[0]))
        mejor = next((o for o in opciones if o[0] - ((fin - ini).days + 1) >= 2), None)
        fiestas = [n for f in sorted(libres) if ini <= f <= fin for n in nombres[f]]
        res.append({"ini": ini, "fin": fin, "dias": (fin - ini).days + 1, "fiestas": fiestas, "mejor": mejor})
    return res


def rango(ini, fin):
    if ini.month == fin.month:
        return f"del {DIAS[ini.weekday()]} {ini.day} al {DIAS[fin.weekday()]} {fin.day} de {MESES[fin.month - 1]}"
    return f"del {DIAS[ini.weekday()]} {ini.day} de {MESES[ini.month - 1]} al {DIAS[fin.weekday()]} {fin.day} de {MESES[fin.month - 1]}"


def texto_puente(p):
    """Frase de un puente: sin coger vacaciones o cogiendo 1-2 días."""
    fiesta = escape(" y ".join(dict.fromkeys(p["fiestas"])))
    partes = []
    if p["dias"] >= 3:
        partes.append(f'<span class="largo">{p["dias"]} días libres sin coger vacaciones</span>, {rango(p["ini"], p["fin"])}')
    if p["mejor"]:
        total, vac, i2, f2 = p["mejor"]
        dias_vac = " y ".join(f"{DIAS[v.weekday()]} {v.day}" for v in vac)
        partes.append(f'<span class="puente">coge el {dias_vac} y tendrás {total} días libres</span>, {rango(i2, f2)}')
    if not partes:
        return ""
    return f"<li><b>{fiesta}</b>: " + "; o ".join(partes) + ".</li>"


# ---------------------------------------------------------------- plantilla de página

def buscador(titulo, texto):
    """Buscador de municipios (el mismo de la portada: app.js lo activa por el id «q»). Uno por página como mucho."""
    return (f'<section class="buscar-otro"><h2>{titulo}</h2><p>{texto}</p>'
            '<form class="buscador" role="search" action="/" onsubmit="return false"><label for="q" class="oculto">Municipio</label>'
            '<input id="q" type="search" placeholder="Escribe tu municipio: Getafe, Elche, Reus…" autocomplete="off">'
            '<ul id="sugerencias" class="sugerencias"></ul></form></section>')


def temporada(ruta):
    """Enlaces de lo que más se busca según la época del año (la web se regenera cada día)."""
    y = HOY.year
    sig = y + 1 if HOY.month >= 10 else y
    pascua_d = pascua(y)
    cand = []
    if (HOY.month == 11 and HOY.day >= 10) or (HOY.month == 12 and HOY.day <= 8):
        cand.append(("🌉", f"Puente de diciembre {y}", f"/puente-de-diciembre-{y}/"))
    if (HOY.month == 11 and HOY.day >= 15) or (HOY.month == 12 and HOY.day <= 25):
        cand.append(("🎄", "¿Cuánto falta para Navidad?", "/cuanto-falta/navidad/"))
    if (HOY.month == 12 and HOY.day >= 26) or (HOY.month == 1 and HOY.day <= 6):
        cand.append(("👑", "¿Cuánto falta para Reyes?", "/cuanto-falta/reyes/"))
    if HOY.month in (10, 11, 12, 1, 2) and sig in ANIOS:
        cand.append(("📅", f"Calendario laboral {sig}", f"/calendario-laboral-{sig}/"))
    if dt.date(y, 1, 15) <= HOY <= pascua_d:
        cand.append(("🌸", "¿Cuánto falta para Semana Santa?", "/cuanto-falta/semana-santa/"))
    if HOY.month in (5, 6) and HOY.year in ANIOS:
        cand.append(("☀️", "¿Cuánto falta para las vacaciones del cole?", "/cuanto-falta/fin-de-curso/"))
    cand += [("❓", "¿Es festivo hoy?", "/es-festivo/"), ("🌉", f"Puentes {max(ANIOS)}", f"/puentes-{max(ANIOS)}/"),
             ("🖨️", "Calendario para imprimir", "/calendario-laboral-para-imprimir/")]
    vistos, items = set(), []
    for ico, t, r in cand:
        if r != ruta and r not in vistos:
            vistos.add(r)
            items.append(f'<li><a href="{r}">{ico} {escape(t)}</a></li>')
    return f'<section class="temporada"><h2>Ahora se consulta mucho</h2><ul class="chips">{"".join(items[:4])}</ul></section>'


def pagina(ruta, titulo, descripcion, cuerpo, migas=None, extra_ld=None, indexable=True, scripts=""):
    url = DOMINIO + ruta
    migas = migas or []
    ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": t, "item": DOMINIO + (r or ruta)}
        for i, (t, r) in enumerate([("Inicio", "/")] + migas)]}] if migas else []
    ld += extra_ld or []
    migas_html = ""
    if migas:
        partes = ['<a href="/">Inicio</a>'] + [f'<a href="{r}">{escape(t)}</a>' if r else escape(t) for t, r in migas]
        migas_html = f'<nav class="migas" aria-label="Ruta">{" › ".join(partes)}</nav>'
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titulo)}</title>
<meta name="description" content="{escape(descripcion)}">
<link rel="canonical" href="{url}">
{'' if indexable else '<meta name="robots" content="noindex">'}
<meta name="theme-color" content="#c2410c">
<meta property="og:type" content="website">
<meta property="og:site_name" content="festivosde.es">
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
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
{CABECERA_ANUNCIOS}
</head>
<body>
<header class="cabecera">
  <div class="contenedor">
    <a href="/" class="logo"><span class="logo-hoja"><b id="logo-dia"></b><i id="logo-mes"></i></span><script>(function(){{var d=new Date();document.getElementById("logo-dia").textContent=d.getDate();document.getElementById("logo-mes").textContent={json.dumps([m[:3] for m in MESES])}[d.getMonth()]}})()</script><span>festivos<span class="de">de</span>.es</span></a>
    <nav class="menu">
      <a href="/calendario-laboral-{max(ANIOS)}/">Calendario {max(ANIOS)}</a>
      <a href="/puentes-{max(ANIOS)}/">Puentes {max(ANIOS)}</a>
      <a href="/calendario-escolar/">Calendario escolar</a>
      <a href="/planificador-vacaciones/">Vacaciones</a>
      <a href="/cuanto-falta/">Cuánto falta</a>
      <a href="/calendario-laboral-para-imprimir/">Para imprimir</a>
      <a href="/calculadora-dias-laborables/">Días laborables</a>
      <a href="/guias/">Guías</a>
    </nav>
  </div>
</header>
<main class="contenedor">
{migas_html}
{cuerpo}
{temporada(ruta) if indexable and ruta not in ("/aviso-legal/", "/privacidad/", "/contacto/") else ""}
</main>
<footer class="pie">
  <div class="contenedor">
    <p><strong>festivosde.es</strong> reúne los días festivos de cada municipio de España a partir del Boletín Oficial del Estado y de los boletines oficiales de cada comunidad autónoma.</p>
    <div class="enlaces"><a href="/">Buscar un municipio</a>{''.join(f'<a href="/calendario-laboral-{a}/">Calendario laboral {a}</a><a href="/puentes-{a}/">Puentes {a}</a>' for a in ANIOS)}<a href="/es-festivo/">¿Es festivo hoy?</a><a href="/cuanto-falta/">Cuánto falta para…</a><a href="/eclipse-2027/">Eclipse 2027</a><a href="/calculadora-dias-laborables/">Calculadora de días laborables</a><a href="/planificador-vacaciones/">Planificador de vacaciones</a><a href="/calendario-escolar/">Calendario escolar</a><a href="/calendario-laboral-para-imprimir/">Calendario para imprimir</a><a href="/guias/">Guías</a><a href="/#comunidades">Comunidades autónomas</a><a href="/provincias-de-espana/">Provincias de España</a><a href="/sobre-nosotros/">Sobre nosotros</a><a href="/sobre-los-datos/">De dónde salen los datos</a><a href="/contacto/">Contacto</a><a href="/aviso-legal/">Aviso legal</a><a href="/privacidad/">Privacidad y cookies</a>{CONFIGURAR_COOKIES}</div>
    <p>Las fechas se toman de las publicaciones oficiales. Si ves un error, escríbenos a {TITULAR['email']}.</p>
  </div>
</footer>
<script src="/assets/app.js?v={VERSION}" defer></script>
{scripts}
</body>
</html>
"""


def guardar(ruta, html):
    destino = WEB / ruta.strip("/") / "index.html" if ruta.endswith("/") else WEB / ruta.lstrip("/")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html, encoding="utf-8")


def faq_ld(preguntas):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub("<[^>]+>", "", r)}} for q, r in preguntas]}


def faq_html(preguntas):
    return "".join(f"<details><summary>{escape(q)}</summary><p>{r}</p></details>" for q, r in preguntas)


def tabla_festivos(lista):
    filas = "".join(
        f'<tr class="t-{x["t"]}"><td><a href="{ruta_dia(dt.date.fromisoformat(x["f"]))}"><time datetime="{x["f"]}">{fecha_larga(x["f"], False)}</time></a></td>'
        f'<td>{DIAS[dt.date.fromisoformat(x["f"]).weekday()]}</td><td>{escape(x["n"])}</td>'
        f'<td><span class="marca {x["t"]}">{TIPOS[x["t"]]}</span></td></tr>' for x in lista)
    return ('<div class="tabla-envoltorio"><table class="festivos"><thead><tr><th>Fecha</th><th>Día</th><th>Fiesta</th>'
            f'<th>Ámbito</th></tr></thead><tbody>{filas}</tbody></table></div>')


def hojas_html(lista, clase="hojas"):
    """Fechas como hojas de calendario: [{f, n}]."""
    return f'<ul class="{clase}">' + "".join(
        f'<li class="hoja"><span class="hoja-mes">{MESES[int(x["f"][5:7]) - 1][:3]}</span><b>{int(x["f"][8:])}</b>'
        f'<span class="hoja-dia">{DIAS[dt.date.fromisoformat(x["f"]).weekday()]}</span><small>{escape(x["n"])}</small></li>' for x in lista) + "</ul>"


def bloque_puentes(lista, anio, titulo=None):
    items = "".join(texto_puente(p) for p in calcular_puentes(lista))
    if not items:
        return ""
    return f'<h3>{titulo or f"Puentes de {anio}"}</h3><ul class="puentes">{items}</ul>'


def fuentes_html(datos, anio, ccaa, con_locales):
    d = datos[anio]
    partes = [f'<a href="{d["boe"]["url"]}" rel="nofollow noopener">{escape(d["boe"]["titulo"])}</a> (BOE de {fecha_larga(d["boe"]["publicado"], False)} de {d["boe"]["publicado"][:4]})']
    f = d["fuentes"].get(ccaa)
    if con_locales and f:
        partes.append(f'<a href="{escape(f["url"])}" rel="nofollow noopener">fiestas locales {escape(de(COMUNIDADES[ccaa][0]))} para {anio}</a>'
                      + (f' ({escape(f["titulo"])})' if f.get("titulo") else ""))
    return '<p class="fuente">Fuente: ' + "; ".join(partes) + ".</p>"


def notas_html(datos, anio, cod):
    ccaa = PROVINCIAS[cod[:2]][1]
    notas = []
    for t in datos[anio]["notas"].get(ccaa, []):
        if ccaa == "cataluna" and "Arán" in t and municipios()[cod] not in ARAN:
            continue
        notas.append(t)
    return "".join(f'<p class="nota">{escape(t)}</p>' for t in notas)


# ---------------------------------------------------------------- páginas de municipio

def pagina_municipio(datos, cod, m, vecinos):
    ccaa = PROVINCIAS[cod[:2]][1]
    prov_nombre = PROVINCIAS[cod[:2]][0]
    ccaa_nombre = COMUNIDADES[ccaa][0]
    N = m["nombre"]
    secciones, preguntas, embebido = [], [], {}
    for anio in ANIOS:
        lista = festivos_de(datos, anio, cod)
        embebido[anio] = [[x["f"], x["n"], x["t"][0]] for x in lista]
        locales = [x for x in lista if x["t"] == "local"]
        aviso_varias = ""
        if len(datos[anio]["locales"].get(cod, [])) > 2:
            aviso_varias = (f'<p class="nota">En {escape(N)} algunas fiestas locales solo se celebran en determinadas parroquias, '
                            'pedanías o núcleos. Comprueba en el boletín oficial enlazado abajo cuáles se aplican en tu localidad.</p>')
        if tiene_locales(datos, anio, cod):
            loc_txt = " y ".join(f"el {fecha_larga(x['f'])}" + (f" ({escape(x['n'])})" if x["n"] != "Fiesta local" else "") for x in locales)
            resumen = f"<p>Las <strong>fiestas locales de {escape(N)} en {anio}</strong> son {loc_txt}. En total, {len(lista)} días festivos en el año.</p>"
            preguntas.append((f"¿Cuáles son las fiestas locales de {N} en {anio}?",
                              f"Las fiestas locales de {escape(N)} en {anio} son " + " y ".join(fecha_larga(x["f"]) for x in locales)
                              + f". Además, hay {len(lista) - len(locales)} festivos nacionales y {escape(de(ccaa_nombre))}."))
        else:
            resto = datos[anio]["fuentes"].get(ccaa, {}).get("resto")
            if cod in datos[anio].get("sin_propuesta", []):
                pendiente = (f"Según la resolución oficial de fiestas locales {escape(de(ccaa_nombre))} para {anio}, el Ayuntamiento de "
                             f"{escape(N)} no propuso fiestas locales para ese año, así que en {escape(N)} no hay fiestas locales en {anio}.")
            elif resto:
                pendiente = (f"El boletín oficial {escape(de(ccaa_nombre))} no indica fechas concretas para {escape(N)}: dice «{escape(resto)}». "
                             "Consulta las fechas exactas en tu ayuntamiento.")
            else:
                pendiente = (f"Las dos fiestas locales de {escape(N)} para {anio} todavía no están publicadas en nuestros datos. "
                             f"Las aprueba cada año el boletín oficial {escape(de(ccaa_nombre))} y las añadiremos en cuanto salgan.")
            intro = "Estos son" if cod in datos[anio].get("sin_propuesta", []) else "De momento, estos son"
            resumen = f'<p class="pendiente">{pendiente}</p><p>{intro} los {len(lista)} festivos nacionales y {escape(de(ccaa_nombre))} que también se celebran en {escape(N)}:</p>'
        n_puentes = sum(1 for p in calcular_puentes(lista) if p["dias"] >= 3 or p["mejor"])
        cifras = (f'<ul class="cifras"><li><b>{len(lista)}</b><span>festivos en {anio}</span></li>'
                  f'<li><b>{len(locales) if tiene_locales(datos, anio, cod) else "–"}</b><span>fiestas locales</span></li>'
                  f'<li><b>{n_puentes}</b><span>puentes y fines de semana largos</span></li></ul>')
        destacadas = (f'<h3>Fiestas locales de {escape(N)} en {anio}</h3>' + hojas_html(locales, "hojas locales")) if tiene_locales(datos, anio, cod) else ""
        secciones.append(f"""<section class="anio" id="festivos-{anio}" data-anio="{anio}">
<h2>Festivos de {escape(N)} en {anio}</h2>
{cifras}
{destacadas}
{resumen}
{aviso_varias}
{tabla_festivos(lista)}
<div class="calendario" data-anio="{anio}"></div>
<p class="acciones"><button class="boton-imprimir" type="button" data-anio="{anio}">🖨️ Imprimir calendario {anio}</button>
<a class="boton-sec" href="/calendario-laboral-para-imprimir/?m={cod}&amp;a={anio}">📄 Calendario {anio} en PDF</a>
<a class="boton-sec" href="/planificador-vacaciones/?m={cod}&amp;a={anio}">🏖️ Planificar mis vacaciones {anio}</a>
<a class="boton-sec" href="/calculadora-dias-laborables/?m={cod}">🧮 Calcular días laborables en {escape(N)}</a></p>
{bloque_puentes(lista, anio)}
{notas_html(datos, anio, cod)}
{fuentes_html(datos, anio, ccaa, tiene_locales(datos, anio, cod))}
</section>""")
        preguntas.append((f"¿Cuántos festivos hay en {N} en {anio}?",
                          f"En {escape(N)} hay {len(lista)} días festivos en {anio}: "
                          f"{sum(1 for x in lista if x['t'] == 'nacional')} nacionales, {sum(1 for x in lista if x['t'] == 'autonomico')} {escape(de(ccaa_nombre))}"
                          + (f" y {len(locales)} locales." if locales else ". Las fiestas locales aún no están publicadas.")))
    lista_vecinos = "".join(f'<li><a href="{v["url"]}">{escape(v["nombre"])}</a></li>' for v in vecinos)
    proximos = [x for a in ANIOS for x in festivos_de(datos, a, cod) if x["f"] >= HOY.isoformat()][:4]
    cuerpo = f"""<section class="cabecera-muni">
<div><h1>Calendario laboral {escape(N)} {max(ANIOS)}</h1>
<p class="lead">Calendario laboral de {escape(N)} ({escape(prov_nombre)}): fiestas locales, {escape(de(ccaa_nombre))} y nacionales de {' y '.join(map(str, ANIOS))}.</p>
<ul class="chips"><li><a href="/planificador-vacaciones/?m={cod}&amp;a={max(ANIOS)}">🏖️ Planificar vacaciones</a></li><li><a href="/calculadora-dias-laborables/?m={cod}">🧮 Días laborables</a></li><li><a href="/puentes-{max(ANIOS)}/">🌉 Puentes {max(ANIOS)}</a></li><li><a href="{RUTAS_PROV[cod[:2]]}">Provincia de {escape(prov_nombre)}</a></li><li><a href="/comunidad/{ccaa}/">{escape(ccaa_nombre)}</a></li></ul></div>
<div class="hoy" id="hoy" data-municipio="{escape(N)}"></div>
</section>
<section><h2>Próximos festivos en {escape(N)}</h2><div id="proximos">{hojas_html(proximos)}</div></section>
<nav class="pestanas" aria-label="Año">{''.join(f'<a href="#festivos-{a}" data-anio="{a}">{a}</a>' for a in ANIOS)}<button class="boton-ics" type="button">📅 Añadir a mi calendario</button></nav>
{''.join(secciones)}
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>
{buscador("¿Buscas otro municipio?", "Mira los festivos de donde trabajas, de tu pueblo o de donde vas de vacaciones: cada municipio tiene sus dos fiestas locales.")}
<section><h2>Otros municipios de {escape(prov_nombre)}</h2><ul class="lista-municipios">{lista_vecinos}</ul>
<p><a href="{RUTAS_PROV[cod[:2]]}">Todos los festivos locales de la provincia de {escape(prov_nombre)} →</a> · <a href="/comunidad/{ccaa}/">Calendario laboral {escape(de(ccaa_nombre))} →</a></p></section>
<script type="application/json" id="datos-festivos">{json.dumps({"municipio": N, "festivos": embebido, "locales": [a for a in ANIOS if tiene_locales(datos, a, cod)]}, ensure_ascii=False, separators=(",", ":"))}</script>"""
    anio_tit = max(a for a in ANIOS)
    # Desde mediados de diciembre se busca «calendario laboral <municipio> <año siguiente>»: el título lo dice así
    titulo = f"Calendario laboral {corto(m['nombre_ine'])} {anio_tit}: festivos locales"
    if len(titulo) > 65:
        titulo = f"Calendario laboral {corto(m['nombre_ine'])} {anio_tit}: festivos"
    if len(titulo) > 65:
        titulo = f"Calendario laboral {corto(m['nombre_ine'])} {anio_tit}"
    con_locales = [a for a in ANIOS if tiene_locales(datos, a, cod)]
    # Descripción para Google: qué hay en la página, sin dar las fechas (si las da, nadie entra)
    desc = (f"Cuáles son las fiestas locales de {N} en {' y '.join(map(str, ANIOS))}, el próximo festivo, "
            f"los puentes y todos los festivos {de(ccaa_nombre)}, con el boletín oficial. Añádelos a tu calendario.")
    migas = [(ccaa_nombre, f"/comunidad/{ccaa}/"), (prov_nombre, RUTAS_PROV[cod[:2]]), (N, None)]
    if ccaa_nombre == prov_nombre:
        migas = migas[1:]
    return pagina(m["url"], titulo, desc, cuerpo, migas, [faq_ld(preguntas)], indexable=bool(con_locales))


# ---------------------------------------------------------------- provincias, comunidades y España

# ---------------------------------------------------------------- provincias de España (mapa, capitales y población)
CAPITALES = {"01": "Vitoria-Gasteiz", "02": "Albacete", "03": "Alicante", "04": "Almería", "05": "Ávila", "06": "Badajoz", "07": "Palma",
             "08": "Barcelona", "09": "Burgos", "10": "Cáceres", "11": "Cádiz", "12": "Castellón de la Plana", "13": "Ciudad Real",
             "14": "Córdoba", "15": "A Coruña", "16": "Cuenca", "17": "Girona", "18": "Granada", "19": "Guadalajara", "20": "San Sebastián",
             "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León", "25": "Lleida", "26": "Logroño", "27": "Lugo", "28": "Madrid",
             "29": "Málaga", "30": "Murcia", "31": "Pamplona", "32": "Ourense", "33": "Oviedo", "34": "Palencia", "35": "Las Palmas de Gran Canaria",
             "36": "Pontevedra", "37": "Salamanca", "38": "Santa Cruz de Tenerife", "39": "Santander", "40": "Segovia", "41": "Sevilla",
             "42": "Soria", "43": "Tarragona", "44": "Teruel", "45": "Toledo", "46": "Valencia", "47": "Valladolid", "48": "Bilbao",
             "49": "Zamora", "50": "Zaragoza", "51": "Ceuta", "52": "Melilla"}
COLORES_CCAA = ["#e9c46a", "#f4a261", "#e76f51", "#2a9d8f", "#8ab17d", "#b5838d", "#6d9dc5", "#cdb4db", "#ffafcc", "#a3c4f3",
                "#90be6d", "#f9c74f", "#f8961e", "#43aa8b", "#c9ada7", "#9a8c98", "#ffd6a5", "#bdb2ff", "#caffbf"]


def pagina_provincias_espana():
    pob = json.loads((RAIZ / "data" / "poblacion.json").read_text(encoding="utf-8"))
    mapa = json.loads((RAIZ / "data" / "mapa_provincias.json").read_text(encoding="utf-8"))
    P = pob["provincias"]
    ccaa_de = {k: PROVINCIAS[k][1] for k in CAPITALES}
    lista_cc = sorted(set(ccaa_de.values()), key=lambda c: COMUNIDADES[c][0])
    color = {c: COLORES_CCAA[i % len(COLORES_CCAA)] for i, c in enumerate(lista_cc)}
    provs = [k for k in CAPITALES if k not in ("51", "52")]
    total = sum(P.values())
    mas, menos = max(provs, key=lambda k: P[k]), min(provs, key=lambda k: P[k])
    por_cc = {c: sorted((k for k in provs if ccaa_de[k] == c), key=lambda k: slug(PROVINCIAS[k][0])) for c in lista_cc if c not in ("ceuta", "melilla")}
    uni = sorted((c for c, ks in por_cc.items() if len(ks) == 1), key=lambda c: COMUNIDADES[c][0])
    mas_cc = max(por_cc, key=lambda c: len(por_cc[c]))
    distinto = sorted((k for k in provs if slug(CAPITALES[k]) not in slug(PROVINCIAS[k][0]) and slug(PROVINCIAS[k][0]) not in slug(CAPITALES[k])),
                      key=lambda k: slug(PROVINCIAS[k][0]))
    # mapa: cada provincia enlaza a sus festivos; Ceuta y Melilla, con un punto
    x, y, w, h = mapa["canarias"]
    svg = [f'<svg class="mapa-provincias" viewBox="0 0 {mapa["ancho"]} {mapa["alto"]}" role="img" aria-label="Mapa de las provincias de España por comunidades autónomas">',
           f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="#b9ad9f" stroke-dasharray="6 4"/>']
    for k in mapa["orden"]:
        d = mapa["provincias"][k]
        nombre = f"{PROVINCIAS[k][0]} ({COMUNIDADES[ccaa_de[k]][0]})"
        if k in ("51", "52"):
            forma = f'<circle cx="{d["cx"]}" cy="{d["cy"]}" r="9" fill="{color[ccaa_de[k]]}" stroke="#2b2118" stroke-width="1.5"/>'
        else:
            forma = f'<path d="{d["d"]}" fill="{color[ccaa_de[k]]}" stroke="#fff" stroke-width="1.6"/>'
        svg.append(f'<a href="{RUTAS_PROV[k]}"><title>{escape(nombre)}</title>{forma}</a>')
    svg.append("</svg>")
    leyenda = "".join(f'<li><span class="muestra" style="background:{color[c]}"></span><a href="/comunidad/{c}/">{escape(COMUNIDADES[c][0])}</a></li>' for c in lista_cc)
    filas = "".join(
        f'<tr><td><a href="{RUTAS_PROV[k]}">{escape(PROVINCIAS[k][0])}</a></td><td>{escape(CAPITALES[k])}</td>'
        f'<td><a href="/comunidad/{ccaa_de[k]}/">{escape(COMUNIDADES[ccaa_de[k]][0])}</a></td><td class="num">{miles(P[k])}</td></tr>'
        for k in sorted(CAPITALES, key=lambda k: slug(PROVINCIAS[k][0])))
    bloques_cc = "".join(
        f'<li><a href="/comunidad/{c}/">{escape(COMUNIDADES[c][0])}</a>: {len(ks)} {"provincia" if len(ks) == 1 else "provincias"} '
        f'({lista_y([f"<a href=\"{RUTAS_PROV[k]}\">{escape(PROVINCIAS[k][0])}</a>" for k in ks])})</li>'
        for c, ks in sorted(por_cc.items(), key=lambda x: (-len(x[1]), COMUNIDADES[x[0]][0])))
    preguntas = [
        ("¿Cuántas provincias tiene España?", f"España tiene 50 provincias, repartidas en 17 comunidades autónomas. Además están Ceuta y Melilla, que son ciudades autónomas y no forman parte de ninguna provincia."),
        ("¿Desde cuándo hay 50 provincias?", "La división provincial actual viene del Real Decreto de 30 de noviembre de 1833, impulsado por Javier de Burgos, que creó 49 provincias. En 1927 Canarias se dividió en dos, Las Palmas y Santa Cruz de Tenerife, y desde entonces son 50."),
        ("¿Cuál es la provincia más poblada y cuál la menos?", f"La más poblada es {PROVINCIAS[mas][0]}, con {miles(P[mas])} habitantes, y la menos poblada, {PROVINCIAS[menos][0]}, con {miles(P[menos])} (padrón a 1 de enero de {pob['anio']})."),
        ("¿Qué comunidades tienen una sola provincia?", f"{len(uni)}: {lista_y([COMUNIDADES[c][0] for c in uni])}. En ellas la comunidad y la provincia ocupan el mismo territorio."),
        ("¿Qué comunidad tiene más provincias?", f"{COMUNIDADES[mas_cc][0]}, con {len(por_cc[mas_cc])}: {lista_y([PROVINCIAS[k][0] for k in por_cc[mas_cc]])}."),
        ("¿En qué provincias la capital no se llama como la provincia?", lista_y([f"{PROVINCIAS[k][0]} (capital: {CAPITALES[k]})" for k in distinto]) + "."),
    ]
    cuerpo = f"""<h1>Provincias de España</h1>
<p class="lead">España tiene <strong>50 provincias</strong>, agrupadas en 17 comunidades autónomas, y dos ciudades autónomas, Ceuta y Melilla. Aquí tienes el mapa, la lista con la capital, la comunidad y la población de cada una (padrón del INE a 1 de enero de {pob['anio']}) y, al pulsar en cada provincia, sus festivos.</p>
<section><h2>Mapa de las provincias de España</h2>
<div class="mapa-envoltorio">{''.join(svg)}</div>
<p class="leyenda-titulo">Colores por comunidad autónoma · Canarias, en el recuadro · Ceuta y Melilla, con un punto. Pulsa una provincia para ver sus festivos.</p>
<ul class="leyenda-mapa">{leyenda}</ul></section>
<section><h2>Lista de las provincias, capitales y población</h2>
<div class="tabla-envoltorio"><table class="festivos tabla-provincias"><thead><tr><th>Provincia</th><th>Capital</th><th>Comunidad autónoma</th><th>Habitantes</th></tr></thead>
<tbody>{filas}</tbody><tfoot><tr><td colspan="3"><strong>España</strong></td><td class="num"><strong>{miles(total)}</strong></td></tr></tfoot></table></div>
<p class="fuente">Población: {escape(pob['fuente'])}, a 1 de enero de {pob['anio']}; el total es la suma de todos los municipios. Mapa: contornos municipales del INE unidos por provincia.</p></section>
<section><h2>Las provincias de cada comunidad autónoma</h2><ul class="puentes">{bloques_cc}</ul></section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    return pagina("/provincias-de-espana/", "Provincias de España: mapa, lista de las 50 y sus capitales",
                  f"Las 50 provincias de España en un mapa por comunidades, con su capital y su población según el INE ({pob['anio']}). Y cuántas tiene cada comunidad.",
                  cuerpo, [("Provincias de España", None)], [faq_ld(preguntas)])


def pagina_provincia(datos, codp, muni_prov):
    nombre, ccaa = PROVINCIAS[codp]
    secciones = []
    for anio in ANIOS:
        filas = []
        for cod, m in muni_prov:
            loc = [x for x in festivos_de(datos, anio, cod) if x["t"] == "local"]
            celda = ", ".join(fecha_larga(x["f"], False) for x in loc) if loc else '<span class="gris">Pendiente de publicar</span>'
            filas.append(f'<tr><td><a href="{m["url"]}">{escape(m["nombre"])}</a></td><td>{celda}</td></tr>')
        con = sum(1 for cod, _ in muni_prov if tiene_locales(datos, anio, cod))
        secciones.append(f"""<section id="festivos-{anio}"><h2>Fiestas locales de la provincia de {escape(nombre)} en {anio}</h2>
<p>{'Con fechas publicadas: ' + str(con) + ' de ' + str(len(muni_prov)) + ' municipios.' if con else 'Las fiestas locales de ' + str(anio) + ' todavía no están publicadas.'}</p>
<div class="tabla-envoltorio"><table class="festivos"><thead><tr><th>Municipio</th><th>Fiestas locales</th></tr></thead><tbody>{''.join(filas)}</tbody></table></div></section>""")
    cuerpo = f"""<h1>Festivos en la provincia de {escape(nombre)}</h1>
<p class="lead">Las dos fiestas locales de cada municipio de {escape(nombre)} y el <a href="/comunidad/{ccaa}/">calendario laboral {escape(de(COMUNIDADES[ccaa][0]))}</a>.</p>
{''.join(secciones)}"""
    alguno = any(tiene_locales(datos, a, c) for a in ANIOS for c, _ in muni_prov)
    return pagina(RUTAS_PROV[codp], f"Festivos locales de la provincia de {nombre} {min(ANIOS)} y {max(ANIOS)}",
                  f"Fiestas locales de todos los municipios de la provincia de {nombre} en {' y '.join(map(str, ANIOS))}, según el boletín oficial.",
                  cuerpo, [(COMUNIDADES[ccaa][0], f"/comunidad/{ccaa}/"), (nombre, None)],
                  indexable=alguno and len(muni_prov) > 1)  # Ceuta y Melilla: la página del municipio ya lo dice todo


IMPRIMIBLES = "https://imprimibles.es"


def _imprimibles():
    """Qué calendarios para imprimir hay en imprimibles.es (misma web del autor): comunidades del calendario 2027 y
    territorios del calendario escolar. Si falta algún fichero, no se enlaza nada."""
    base = RAIZ.parent / "imprimibles" / "content" / "datos"
    try:
        cal = json.loads((base / "festivos-2027.json").read_text(encoding="utf-8"))["comunidades"]
        esc = json.loads((base / "escolar-2026-2027.json").read_text(encoding="utf-8"))
        return set(cal), esc["curso"], [(t["ccaa"], t["slug"], t["nombre"]) for t in esc["territorios"]]
    except (OSError, KeyError, ValueError):
        return set(), "", []


IMP_CAL, IMP_CURSO, IMP_ESC = _imprimibles()


def pagina_comunidad(datos, ccaa, provs):
    nombre = COMUNIDADES[ccaa][0]
    secciones = []
    for anio in ANIOS:
        lista = datos[anio]["nacionales_autonomicos"][ccaa]
        notas = "".join(f'<p class="nota">{escape(t)}</p>' for t in datos[anio]["notas"].get(ccaa, []))
        secciones.append(f"""<section id="festivos-{anio}"><h2>Calendario laboral {escape(de(nombre))} {anio}</h2>
<p>{len(lista)} festivos comunes a toda la comunidad, más las dos fiestas locales de cada municipio.</p>
{tabla_festivos(lista)}{bloque_puentes(lista, anio)}{notas}
<p class="fuente">Fuente: <a href="{datos[anio]['boe']['url']}" rel="nofollow noopener">{escape(datos[anio]['boe']['titulo'])}</a>.</p></section>""")
    enlaces = "".join(f'<li><a href="{RUTAS_PROV[p]}">{escape(PROVINCIAS[p][0])}</a></li>' for p in provs)
    cuerpo = f"""<h1>Calendario laboral {escape(nombre)} {max(ANIOS)}</h1>
<p class="lead">Festivos de {escape(nombre)} en {' y '.join(map(str, ANIOS))}: festivos nacionales y autonómicos. Busca tu municipio para ver también sus fiestas locales.</p>
{''.join(secciones)}
<section><h2>Fiestas locales por provincia</h2><ul class="lista-municipios">{enlaces}</ul></section>
{f'<section><h2>Calendario 2027 para imprimir</h2><p>¿Lo quieres en papel? En imprimibles.es tienes el <a href="{IMPRIMIBLES}/calendarios/2027-{ccaa}/" rel="noopener">calendario 2027 {escape(de(nombre))} para imprimir</a>, con estos festivos ya marcados, en PDF y en Excel. Gratis.</p></section>' if ccaa in IMP_CAL else ''}"""
    return pagina(f"/comunidad/{ccaa}/", f"Calendario laboral {nombre} {max(ANIOS)}: festivos y puentes",
                  f"Festivos de {nombre} en {' y '.join(map(str, ANIOS))} según el BOE: fiestas nacionales y autonómicas, puentes y fiestas locales por provincia.",
                  cuerpo, [(nombre, None)])


def pagina_espana(datos, anio):
    d = datos[anio]["nacionales_autonomicos"]
    fechas = {}
    for ccaa, lista in d.items():
        for x in lista:
            fechas.setdefault((x["f"], x["n"]), []).append((ccaa, x["t"]))
    filas = []
    todas = len(COMUNIDADES)
    for (f, n), cc in sorted(fechas.items()):
        if len(cc) == todas:
            donde = "<strong>Toda España</strong>"
        else:
            donde = ", ".join(f'<a href="/comunidad/{c}/">{escape(COMUNIDADES[c][0])}</a>' for c, _ in sorted(cc))
        tipo = "nacional" if all(t == "nacional" for _, t in cc) else "autonomico"
        filas.append(f'<tr class="t-{tipo}"><td><a href="{ruta_dia(dt.date.fromisoformat(f))}"><time datetime="{f}">{fecha_larga(f, False)}</time></a></td><td>{DIAS[dt.date.fromisoformat(f).weekday()]}</td>'
                     f'<td>{escape(n)}</td><td>{donde}</td></tr>')
    comunes = [f for (f, n), cc in fechas.items() if len(cc) == todas]
    cuerpo = f"""<h1>Calendario laboral {anio}</h1>
<p class="lead">Todos los festivos de {anio} en España según el BOE: {len(comunes)} fiestas comunes a todo el país y las de cada comunidad autónoma. Busca tu municipio para ver también sus dos fiestas locales.</p>
<div class="tabla-envoltorio"><table class="festivos"><thead><tr><th>Fecha</th><th>Día</th><th>Fiesta</th><th>Dónde es festivo</th></tr></thead><tbody>{''.join(filas)}</tbody></table></div>
<p class="fuente">Fuente: <a href="{datos[anio]['boe']['url']}" rel="nofollow noopener">{escape(datos[anio]['boe']['titulo'])}</a>, publicada en el BOE el {fecha_larga(datos[anio]['boe']['publicado'], False)} de {datos[anio]['boe']['publicado'][:4]}.</p>
<p class="acciones"><a class="boton-sec" href="/calendario-laboral-para-imprimir/?a={anio}">🖨️ Calendario laboral {anio} para imprimir con tus fiestas locales</a></p>
<section id="comunidades"><h2>Calendario laboral {anio} por comunidad</h2>{lista_comunidades()}</section>
{extra_espana(datos, anio, fechas, comunes)}"""
    preguntas = preguntas_espana(datos, anio, comunes)
    return pagina(f"/calendario-laboral-{anio}/", f"Calendario laboral {anio}: festivos de España, por comunidades y puentes",
                  f"Festivos de {anio} en España según el BOE: las {len(comunes)} fiestas nacionales, las de cada comunidad autónoma, los puentes y las fiestas locales de cada municipio.",
                  cuerpo + f'<section><h2>Preguntas frecuentes</h2>{faq_html(preguntas)}</section>',
                  [(f"Calendario laboral {anio}", None)], [faq_ld(preguntas)])


def extra_espana(datos, anio, fechas, comunes):
    """Lo que busca quien escribe «calendario laboral {año}»: cuántos festivos tiene cada comunidad, cuáles caen
    en fin de semana o forman puente y en qué punto están las fiestas locales. Todo sale de los datos del BOE y los boletines."""
    d = datos[anio]["nacionales_autonomicos"]
    filas = []
    for ccaa in sorted(COMUNIDADES, key=lambda c: COMUNIDADES[c][0]):
        propios = sorted((x for x in d.get(ccaa, []) if x["f"] not in comunes), key=lambda x: x["f"])
        lista = ", ".join(f'{escape(x["n"])} ({fecha_larga(x["f"], False)})' for x in propios) or "—"
        filas.append(f'<tr><td><a href="/comunidad/{ccaa}/">{escape(COMUNIDADES[ccaa][0])}</a></td><td class="num">{len(d.get(ccaa, []))}</td><td>{lista}</td></tr>')
    dia = lambda f: dt.date.fromisoformat(f).weekday()
    nombre = {f: n for (f, n), cc in fechas.items() if f in comunes}
    largos = [f for f in sorted(comunes) if dia(f) in (0, 4)]
    puente = [f for f in sorted(comunes) if dia(f) in (1, 3)]
    finde = [f for f in sorted(comunes) if dia(f) in (5, 6)]
    txt = lambda fs: ", ".join(f"{escape(nombre[f])} ({DIAS[dia(f)]} {fecha_larga(f, False)})" for f in fs)
    partes = []
    if largos:
        partes.append(f"<li><strong>Fines de semana largos en toda España</strong>: {txt(largos)}.</li>")
    if puente:
        partes.append(f"<li><strong>Posibles puentes</strong> (festivo en martes o jueves): {txt(puente)}.</li>")
    if finde:
        partes.append(f"<li><strong>Caen en fin de semana</strong>: {txt(finde)}. Cuando una fiesta nacional cae en domingo, cada comunidad puede pasarla al lunes; en sábado no se traslada (lo explicamos en <a href=\"/guias/festivo-en-domingo/\">qué pasa si un festivo cae en domingo</a>).</li>")
    n_loc = len(datos[anio].get("locales", {}))
    total = len(municipios())
    publicadas = sorted(COMUNIDADES[c][0] for c in datos[anio].get("fuentes", {}) if c in COMUNIDADES)
    if n_loc >= total * 0.8:
        estado = f"Ya están publicadas las fiestas locales de {miles(n_loc)} de los {miles(total)} municipios de España: búscalo arriba o en la página de tu comunidad."
    else:
        estado = (f"Las fiestas locales de {anio} se publican entre octubre y enero en el boletín de cada comunidad. De momento tenemos las de "
                  f"{miles(n_loc)} municipios ({', '.join(publicadas) if publicadas else 'ninguna comunidad todavía'}); las demás las añadimos en cuanto salen. "
                  f"Busca tu municipio para ver si ya están.")
    laborables = (f' Cuántos días laborables tiene cada comunidad está en la guía de <a href="/guias/dias-laborables-{anio}/">días laborables de {anio}</a>.'
                  if anio == max(ANIOS) else "")  # la guía de días laborables es la del año que viene
    return f"""<section><h2>Cuántos festivos tiene cada comunidad en {anio}</h2>
<p>Cada trabajador tiene como máximo 14 festivos al año: 12 entre nacionales y autonómicos, y 2 locales de su municipio. Estos son los festivos de cada comunidad, sin contar los locales, y los que tiene propios además de los {len(comunes)} comunes a toda España.{laborables}</p>
<div class="tabla-envoltorio"><table class="festivos completa"><thead><tr><th>Comunidad</th><th class="num">Festivos</th><th>Propios de la comunidad</th></tr></thead><tbody>{''.join(filas)}</tbody></table></div></section>
<section><h2>Puentes y fines de semana largos de {anio}</h2>
<ul>{''.join(partes)}</ul>
<p>Los puentes de cada comunidad, con los días que hay que pedir, están en <a href="/puentes-{anio}/">puentes de {anio}</a>, y puedes calcular los tuyos con el <a href="/planificador-vacaciones/">planificador de vacaciones</a>.</p></section>
<section><h2>Fiestas locales de {anio}</h2><p>{estado}</p></section>"""


def preguntas_espana(datos, anio, comunes):
    d = datos[anio]["nacionales_autonomicos"]
    cuentas = sorted({len(v) for v in d.values()})
    lista = ", ".join(fecha_larga(f, False) for f in sorted(comunes))
    return [
        (f"¿Cuántos festivos hay en {anio}?",
         f"En {anio} hay {len(comunes)} fiestas comunes a toda España ({lista}). Cada comunidad completa su calendario hasta "
         f"{' o '.join(map(str, cuentas))} festivos, y cada municipio añade dos fiestas locales, hasta un máximo de 14."),
        (f"¿Cuándo se publica el calendario laboral de {anio}?",
         f"El BOE publica cada otoño la lista de fiestas nacionales y autonómicas; la de {anio} salió el {fecha_larga(datos[anio]['boe']['publicado'], False)} "
         f"de {datos[anio]['boe']['publicado'][:4]}. Las fiestas locales las publica cada comunidad en su boletín, entre octubre y enero."),
        (f"¿Las fiestas locales de {anio} ya están publicadas?",
         f"Tenemos las de {miles(len(datos[anio].get('locales', {})))} municipios. Busca el tuyo en festivosde.es: si aún no están, lo indicamos y las añadimos en cuanto salen."),
        ("¿Qué pasa si un festivo cae en domingo?",
         'Si es una fiesta nacional, cada comunidad puede trasladarla al lunes siguiente. Lo explicamos en <a href="/guias/festivo-en-domingo/">qué pasa si un festivo cae en domingo</a>.'),
    ]


def pagina_puentes(datos, anio):
    d = datos[anio]["nacionales_autonomicos"]
    fechas_comunes = set.intersection(*[{x["f"] for x in lista} for lista in d.values()])
    comunes = [x for x in d["madrid"] if x["f"] in fechas_comunes]
    secciones = []
    for ccaa, (nombre, _) in sorted(COMUNIDADES.items(), key=lambda x: x[1][0]):
        items = "".join(texto_puente(p) for p in calcular_puentes(d[ccaa]))
        if items:
            secciones.append(f'<h3 id="{ccaa}"><a href="/comunidad/{ccaa}/">{escape(nombre)}</a></h3><ul class="puentes">{items}</ul>')
    resumen = calcular_puentes(comunes)
    largos = sum(1 for p in resumen if p["dias"] >= 3)
    cuerpo = f"""<h1>Puentes {anio}</h1>
<p class="lead">Todos los puentes de {anio} en España y en cada comunidad autónoma, según el calendario laboral publicado en el BOE: cuándo tienes fines de semana largos y qué días te conviene pedir de vacaciones para encadenar más días libres.</p>
<p>Las fiestas locales de cada municipio pueden añadir más puentes: <a href="/">busca tu municipio</a> para verlos todos, o usa el <a href="/planificador-vacaciones/?a={anio}">planificador de vacaciones</a> para que te diga qué días pedir con tus días de vacaciones.</p>
<p class="acciones"><a class="boton-sec" href="/puente-de-diciembre-{anio}/">🌉 Puente de diciembre {anio} por comunidad</a></p>
<h2>Puentes en toda España</h2>
<p>Con las fiestas que se celebran en todas las comunidades hay {largos} fines de semana largos sin coger vacaciones.</p>
<ul class="puentes">{''.join(texto_puente(p) for p in resumen)}</ul>
<h2>Puentes de {anio} por comunidad autónoma</h2>
{''.join(secciones)}
<p class="fuente">Fuente: <a href="{datos[anio]['boe']['url']}" rel="nofollow noopener">{escape(datos[anio]['boe']['titulo'])}</a>.</p>"""
    return pagina(f"/puentes-{anio}/", f"Puentes {anio}: todos los puentes y festivos de España",
                  f"Cuándo hay puente en {anio} en España y en cada comunidad, qué días pedir de vacaciones para tener más días libres y los fines de semana largos.",
                  cuerpo, [(f"Puentes {anio}", None)])


def mapa_comunidades(color_ccaa, titulo_ccaa, aria):
    """Mapa de provincias (data/mapa_provincias.json) con un color por comunidad; cada provincia enlaza a su página."""
    mapa = json.loads((RAIZ / "data" / "mapa_provincias.json").read_text(encoding="utf-8"))
    x, y, w, h = mapa["canarias"]
    svg = [f'<svg class="mapa-provincias" viewBox="0 0 {mapa["ancho"]} {mapa["alto"]}" role="img" aria-label="{escape(aria)}">',
           f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="#b9ad9f" stroke-dasharray="6 4"/>']
    for k in mapa["orden"]:
        d, c = mapa["provincias"][k], PROVINCIAS[k][1]
        forma = (f'<circle cx="{d["cx"]}" cy="{d["cy"]}" r="9" fill="{color_ccaa[c]}" stroke="#2b2118" stroke-width="1.5"/>' if k in ("51", "52")
                 else f'<path d="{d["d"]}" fill="{color_ccaa[c]}" stroke="#fff" stroke-width="1.6"/>')
        svg.append(f'<a href="{RUTAS_PROV[k]}"><title>{escape(PROVINCIAS[k][0])}: {escape(titulo_ccaa(c))}</title>{forma}</a>')
    return '<div class="mapa-envoltorio">' + "".join(svg) + "</svg></div>"


def pagina_puente_diciembre(datos, anio):
    """El puente de la Constitución y la Inmaculada (6 y 8 de diciembre) en cada comunidad: «puente de diciembre 2026»
    4.400 búsquedas al mes, «8 de diciembre festivo» 2.400 (Keyword Planner, noviembre de 2026)."""
    d = datos[anio]["nacionales_autonomicos"]
    ruta = f"/puente-de-diciembre-{anio}/"
    seis, ocho = dt.date(anio, 12, 6), dt.date(anio, 12, 8)
    filas, grupos = [], {}
    for ccaa, (nombre, _) in sorted(COMUNIDADES.items(), key=lambda x: x[1][0]):
        dic = [x for x in d[ccaa] if dt.date(anio, 12, 4) <= dt.date.fromisoformat(x["f"]) <= dt.date(anio, 12, 10)]
        puente = next((p for p in calcular_puentes(d[ccaa]) if p["ini"] <= ocho <= p["fin"] or p["ini"] <= seis <= p["fin"]), None)
        festivos = ", ".join(f'<a href="{ruta_dia(dt.date.fromisoformat(x["f"]))}">{DIAS[dt.date.fromisoformat(x["f"]).weekday()]} {dt.date.fromisoformat(x["f"]).day}</a>' for x in dic)
        sin = f'{puente["dias"]} días ({rango(puente["ini"], puente["fin"])})' if puente and puente["dias"] >= 3 else "—"
        con = ""
        if puente and puente["mejor"]:
            total, vac, i2, f2 = puente["mejor"]
            con = f'coge el {" y ".join(f"{DIAS[v.weekday()]} {v.day}" for v in vac)}: {total} días ({rango(i2, f2)})'
        filas.append(f'<tr><td><a href="/comunidad/{ccaa}/">{escape(nombre)}</a></td><td>{festivos}</td><td>{sin}</td><td>{con or "—"}</td></tr>')
        grupos.setdefault((sin, con), []).append(nombre)
    lunes7 = sorted(COMUNIDADES[c][0] for c in d if any(x["f"] == f"{anio}-12-07" for x in d[c]))
    # fiestas locales esos días
    locales = {}
    for cod, lista in datos[anio]["locales"].items():
        for x in lista:
            f = dt.date.fromisoformat(x["f"])
            if dt.date(anio, 12, 1) <= f <= dt.date(anio, 12, 12):
                locales.setdefault(f, []).append(cod)
    texto_locales = "".join(f'<li><a href="{ruta_dia(f)}">{DIAS[f.weekday()]} {f.day} de diciembre</a>: fiesta local en {plural(len(c), "municipio", "municipios")}.</li>'
                            for f, c in sorted(locales.items()))
    resumen = (f"En {anio}, el Día de la Constitución (6 de diciembre) cae en {DIAS[seis.weekday()]} y la Inmaculada (8 de diciembre), en {DIAS[ocho.weekday()]}.")
    if lunes7:
        resumen += (f" {len(lunes7)} comunidades pasan el festivo del domingo al lunes 7 ({lista_y(lunes7)}): allí el puente es de "
                    f"4 días, del sábado 5 al martes 8, sin pedir vacaciones. En el resto solo es festivo el martes 8, y cogiendo el lunes 7 también tienes 4 días.")
    if not lunes7:
        (sin, con), quienes = max(grupos.items(), key=lambda g: len(g[1]))
        partes = ([f"sin pedir días tienes {sin}"] if sin != "—" else []) + ([con] if con else [])
        if partes:
            resumen += (" En toda España" if len(quienes) == len(COMUNIDADES) else f" En {len(quienes)} comunidades") + ": " + "; o ".join(partes) + "."
    preguntas = [(f"¿Cuándo es el puente de diciembre de {anio}?", re.sub(r"<[^>]+>", "", resumen))]
    if lunes7:
        preguntas.append((f"¿Es festivo el 7 de diciembre de {anio}?", f"Sí en {lista_y(lunes7)}, que trasladan al lunes 7 el Día de la Constitución por caer en domingo. En el resto de España es laborable, salvo fiesta local."))
    preguntas.append((f"¿Es festivo el 8 de diciembre de {anio}?", f"Sí, la Inmaculada Concepción es festivo en toda España; en {anio} cae en {DIAS[ocho.weekday()]}."))
    preguntas.append(("¿Y las fiestas locales?", "Algunos municipios tienen fiesta local esos días y su puente es aún más largo: búscalo en el buscador de la portada para ver sus festivos."))
    mapa = ""
    if lunes7:
        con7 = {c for c in d if any(x["f"] == f"{anio}-12-07" for x in d[c])}
        mapa = (f'<section><h2>¿Dónde es festivo el lunes 7 de diciembre?</h2>'
                + mapa_comunidades({c: ("#c0392b" if c in con7 else "#d9cfc3") for c in COMUNIDADES},
                                   lambda c: "festivo el lunes 7 (puente de 4 días)" if c in con7 else "laborable el lunes 7",
                                   f"Mapa de las comunidades con festivo el lunes 7 de diciembre de {anio}")
                + '<p class="leyenda"><span><span class="muestra" style="background:#c0392b"></span> Festivo el lunes 7: puente de 4 días</span>'
                  '<span><span class="muestra" style="background:#d9cfc3"></span> Laborable el lunes 7 (solo es festivo el martes 8)</span></p></section>')
    cuerpo = f"""<h1>Puente de diciembre {anio}: la Constitución y la Inmaculada en cada comunidad</h1>
<p class="lead">{resumen}</p>
{mapa}
<div class="tabla-envoltorio"><table class="festivos"><thead><tr><th>Comunidad</th><th>Festivos</th><th>Sin pedir días</th><th>Pidiendo vacaciones</th></tr></thead><tbody>{''.join(filas)}</tbody></table></div>
{f'<section><h2>Fiestas locales esos días</h2><ul class="puentes">{texto_locales}</ul></section>' if texto_locales else ''}
{buscador("¿Tu municipio tiene más puente?", "Algunos pueblos tienen fiesta local esos días y su puente es aún más largo. Busca el tuyo para ver todos sus festivos de diciembre.")}
<p>Todos los puentes del año en <a href="/puentes-{anio}/">puentes {anio}</a>, y qué días pedir con tus vacaciones en el <a href="/planificador-vacaciones/?a={anio}">planificador de vacaciones</a>.</p>
<p class="fuente">Fuente: <a href="{datos[anio]['boe']['url']}" rel="nofollow noopener">{escape(datos[anio]['boe']['titulo'])}</a> y los boletines oficiales de cada comunidad.</p>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    desc = (f"Puente de diciembre {anio}: qué comunidades tienen festivo el lunes 7 y 4 días seguidos sin pedir vacaciones, y qué día coger en el resto." if lunes7
            else f"Puente de diciembre {anio} en cada comunidad: cuándo caen la Constitución y la Inmaculada y qué días pedir para tener más días libres.")
    titulo = f"Puente de diciembre {anio}: ¿hay festivo el lunes 7? Por comunidades" if lunes7 else f"Puente de diciembre {anio}: festivos y días libres por comunidad"
    return pagina(ruta, titulo, desc, cuerpo,
                  [(f"Puentes {anio}", f"/puentes-{anio}/"), ("Puente de diciembre", None)], [faq_ld(preguntas)])


def pagina_calculadora(datos):
    anios = " y ".join(map(str, ANIOS))
    preguntas = [
        ("¿Qué son los días laborables?", "Los días en los que se trabaja: de lunes a viernes, sin contar los festivos nacionales, autonómicos y locales. Si trabajas los sábados, marca la casilla para contarlos."),
        ("¿Qué son los días hábiles?", "En los plazos administrativos (Ley 39/2015) son hábiles todos los días menos los sábados, los domingos y los festivos. Para un plazo de un trámite, cuenta de lunes a viernes y elige el municipio de la administración donde lo presentas."),
        ("¿Cuántos días laborables tiene un año?", "Depende del municipio, porque las fiestas locales cambian. Con 52 o 53 fines de semana y 14 festivos, suelen salir entre 248 y 252 días laborables de lunes a viernes."),
    ]
    cuerpo = f"""<h1>Calculadora de días laborables y días hábiles</h1>
<p class="lead">Cuenta los días laborables entre dos fechas, o suma días hábiles a una fecha, descontando los fines de semana y los festivos nacionales, autonómicos y locales de tu municipio ({anios}).</p>
<form class="calc" id="calc" onsubmit="return false">
  <div class="campo"><label for="municipio">Municipio</label>
    <input id="municipio" type="search" autocomplete="off" placeholder="Escribe tu municipio"><ul id="sug-municipio" class="sugerencias"></ul></div>
  <div class="campo"><label for="modo">¿Qué quieres calcular?</label>
    <select id="modo"><option value="entre">Días laborables entre dos fechas</option><option value="sumar">Sumar días hábiles a una fecha</option></select></div>
  <div class="fila">
    <div class="campo"><label for="desde">Desde</label><input id="desde" type="date"></div>
    <div class="campo" id="campo-hasta"><label for="hasta">Hasta (incluido)</label><input id="hasta" type="date"></div>
    <div class="campo" id="campo-n" hidden><label for="n">Días hábiles a sumar</label><input id="n" type="number" min="1" max="400" value="10"></div>
  </div>
  <label class="check"><input id="sabados" type="checkbox"> Contar los sábados como laborables</label>
  <div class="resultado" id="resultado" aria-live="polite"></div>
</form>
<section class="contenido"><h2>Cómo se calcula</h2>
<p>Se recorren todos los días del periodo y se descuentan los domingos (y los sábados, salvo que marques la casilla) y los festivos de tu municipio: los nacionales y autonómicos del BOE y las dos fiestas locales del boletín oficial de tu comunidad. Si las fiestas locales de un año aún no están publicadas, te lo avisamos.</p>
<p>Al sumar días hábiles a una fecha, el primer día que cuenta es el siguiente a la fecha de inicio, como en los plazos administrativos.</p></section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    return pagina("/calculadora-dias-laborables/", f"Calculadora de días laborables y hábiles {anios} por municipio",
                  "Calcula cuántos días laborables o hábiles hay entre dos fechas, o suma días hábiles a una fecha, con los festivos de tu municipio.",
                  cuerpo, [("Calculadora de días laborables", None)], [faq_ld(preguntas)],
                  scripts=f'<script src="/assets/calculadora.js?v={VERSION}" defer></script>')


def pagina_imprimible(datos):
    ult = max(ANIOS)
    opciones = "".join(f'<option value="{a}"{" selected" if a == ult else ""}>{a}</option>' for a in sorted(ANIOS, reverse=True))
    preguntas = [
        ("¿Cómo guardo el calendario en PDF?", "Pulsa «Imprimir o guardar en PDF» y, en la ventana de impresión, elige «Guardar como PDF» en lugar de tu impresora. En el móvil, la opción aparece al compartir o imprimir la página."),
        ("¿Qué festivos incluye?", "Los festivos nacionales y los de tu comunidad autónoma que publica el BOE, y las dos fiestas locales de tu municipio que publica el boletín oficial de tu comunidad o provincia."),
        (f"¿Cuándo se publican las fiestas locales de {ult}?", "Cada comunidad las publica en su boletín oficial, normalmente entre octubre y enero. Si las de tu municipio aún no están, el calendario te lo avisa y solo incluye los festivos nacionales y autonómicos."),
        ("¿Se puede imprimir en blanco y negro?", "Sí. Marca «Blanco y negro» y los festivos se distinguen por el relleno (locales en negro, autonómicos en gris y nacionales con un recuadro), sin gastar tinta de color."),
    ]
    cuerpo = f"""<style>@page {{ size: A4 landscape; margin: 8mm; }}</style>
<h1>Calendario laboral {ult} para imprimir</h1>
<p class="lead">Elige tu municipio y descarga en PDF o imprime el calendario de todo el año en una sola hoja, con los festivos nacionales, autonómicos y las fiestas locales de tu pueblo o ciudad. Gratis y sin registrarte.</p>
<form class="calc" onsubmit="return false">
  <div class="campo"><label for="municipio">Municipio</label>
    <input id="municipio" type="search" autocomplete="off" placeholder="Escribe tu municipio"><ul id="sug-municipio" class="sugerencias"></ul></div>
  <div class="opciones-hoja">
    <label>Año <select id="anio">{opciones}</select></label>
    <label class="check"><input id="bn" type="checkbox"> Blanco y negro (ahorra tinta)</label>
    <label class="check"><input id="lista" type="checkbox" checked> Con la lista de festivos</label>
  </div>
  <p><button class="boton-imprimir" id="imprimir" type="button" disabled>🖨️ Imprimir o guardar en PDF</button> <span id="resumen" class="fuente"></span></p>
</form>
<div id="hoja" class="hoja-a4" hidden></div>
<section class="contenido"><h2>Un calendario para la nevera, la oficina o la agenda</h2>
<p>El calendario ocupa una hoja A4 apaisada: los doce meses con los festivos marcados por colores y, debajo, la lista de todos los festivos con su día de la semana. Los datos son los mismos que en la página de cada municipio: el BOE para los festivos nacionales y autonómicos y el boletín oficial de cada comunidad para las fiestas locales.</p>
<p>Si quieres organizar las vacaciones, usa el <a href="/planificador-vacaciones/">planificador de vacaciones</a>, mira los <a href="/puentes-{ult}/">puentes de {ult}</a> o cuenta los <a href="/calculadora-dias-laborables/">días laborables</a> entre dos fechas.</p></section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    return pagina("/calendario-laboral-para-imprimir/", f"Calendario laboral {ult} para imprimir (PDF) con tus festivos locales",
                  f"Descarga en PDF o imprime el calendario laboral de {ult} de tu municipio en una hoja: festivos nacionales, autonómicos y fiestas locales.",
                  cuerpo, [("Calendario para imprimir", None)], [faq_ld(preguntas)],
                  scripts=f'<script src="/assets/imprimible.js?v={VERSION}" defer></script>')


def pagina_planificador(datos):
    ult = max(ANIOS)
    opciones = "".join(f'<option value="{a}"{" selected" if a == ult else ""}>{a}</option>' for a in sorted(ANIOS, reverse=True))
    meses = "".join(f'<option value="{i}"{" selected" if i == 7 else ""}>En {m}</option>' for i, m in enumerate(MESES))
    preguntas = [
        ("¿Cómo elige el planificador los días de vacaciones?", "Primero busca los puentes: los días laborables entre un festivo y un fin de semana, que con uno o dos días de vacaciones te dan cuatro o cinco días libres seguidos. Elige los que más días libres dan por cada día de vacaciones. Con el resto de días arma unas vacaciones largas en el mes que elijas, juntándolas con los fines de semana y los festivos de ese mes."),
        ("¿Cuántos días de vacaciones tengo al año?", "El Estatuto de los Trabajadores fija un mínimo de 30 días naturales al año, que en la práctica suelen ser 22 días laborables (de lunes a viernes). Tu convenio colectivo o tu contrato pueden darte más."),
        ("¿Tiene en cuenta las fiestas locales de mi municipio?", "Sí: usa los festivos nacionales y autonómicos del BOE y las dos fiestas locales que publica el boletín oficial de tu comunidad o provincia. Si las fiestas locales del año aún no están publicadas, te avisa y planifica solo con las nacionales y autonómicas."),
        ("¿Puedo guardar o imprimir mi plan?", "Sí. Pulsa «Imprimir o guardar en PDF» para tener el calendario con los días marcados en una hoja, o «Copiar enlace a mi plan» para guardarlo o enviárselo a quien quieras."),
    ]
    cuerpo = f"""<style>@page {{ size: A4 landscape; margin: 8mm; }}</style>
<h1>Planificador de vacaciones {ult}</h1>
<p class="lead">Dinos tu municipio y cuántos días de vacaciones tienes, y te decimos qué días pedir para encadenar el máximo de días libres con los puentes, los fines de semana y los festivos de tu pueblo o ciudad.</p>
<form class="calc" onsubmit="return false">
  <div class="campo"><label for="municipio">Municipio</label>
    <input id="municipio" type="search" autocomplete="off" placeholder="Escribe tu municipio"><ul id="sug-municipio" class="sugerencias"></ul></div>
  <div class="fila">
    <div class="campo"><label for="anio">Año</label><select id="anio">{opciones}</select></div>
    <div class="campo"><label for="dias">Días de vacaciones (laborables)</label><input id="dias" type="number" min="1" max="40" value="22"></div>
    <div class="campo"><label for="mes">Vacaciones largas</label><select id="mes">{meses}<option value="-1">Sin vacaciones largas: todo en puentes y escapadas</option></select></div>
  </div>
</form>
<div id="plan" hidden aria-live="polite"></div>
<section class="contenido"><h2>Cómo sacar más días libres de tus vacaciones</h2>
<p>El truco está en los puentes: cuando un festivo cae en martes o jueves, pedir el lunes o el viernes te da cuatro días libres seguidos por un solo día de vacaciones. Si cae en miércoles, con dos días tienes cinco. El planificador busca todos esos huecos con los festivos de tu municipio, elige los que más rinden y deja el resto de días para unas vacaciones largas en el mes que prefieras.</p>
<p>Los festivos son los mismos que en la página de cada municipio: el BOE para los nacionales y autonómicos y el boletín oficial de cada comunidad para las fiestas locales. Antes de pedir los días, confirma con tu empresa el calendario laboral y si tu convenio tiene días de libre disposición o fiestas propias.</p>
<p>Mira también los <a href="/puentes-{ult}/">puentes de {ult}</a> en cada comunidad, el <a href="/calendario-laboral-para-imprimir/">calendario laboral para imprimir</a> o cuenta los <a href="/calculadora-dias-laborables/">días laborables</a> entre dos fechas.</p></section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    return pagina("/planificador-vacaciones/", f"Planificador de vacaciones {ult}: qué días pedir para tener más días libres",
                  f"Elige tu municipio y tus días de vacaciones y te decimos qué días pedir en {ult} para aprovechar los puentes y los festivos locales. Gratis.",
                  cuerpo, [("Planificador de vacaciones", None)], [faq_ld(preguntas)],
                  scripts=f'<script src="/assets/planificador.js?v={VERSION}" defer></script>')


# ---------------------------------------------------------------- ¿es festivo el...?

def ruta_dia(d):
    return f"/es-festivo/{d.day}-de-{MESES[d.month - 1]}/"


def indice_fechas(datos, anio):
    """Para cada fecha de un año: dónde es festivo.
    {f: {"ccaa": {fiesta: [ccaa]}, "prov": [(codp, fiesta)], "mun": {codp: [(cod, fiesta)]}}}"""
    d, idx = datos[anio], {}

    def de_fecha(f):
        return idx.setdefault(f, {"ccaa": {}, "prov": [], "mun": {}})
    for c, lista in d["nacionales_autonomicos"].items():
        for x in lista:
            de_fecha(x["f"])["ccaa"].setdefault(x["n"], []).append(c)
    for p, lista in d.get("comunes", {}).items():
        for x in lista:
            de_fecha(x["f"])["prov"].append((p, x["n"] or "Fiesta local"))
    for cod, lista in d["locales"].items():
        if cod not in INFO:
            continue
        for f in sorted({x["f"] for x in lista}):
            nombres = [x["n"] for x in lista if x["f"] == f and x["n"]]
            de_fecha(f)["mun"].setdefault(cod[:2], []).append((cod, nombres[0] if nombres else ""))
    return idx


def regiones(donde):
    return {c for cc in donde["ccaa"].values() for c in cc}


def plural(n, uno, varios):
    return f"{n} {uno if n == 1 else varios}"


def lista_y(partes):
    return ", ".join(partes[:-1]) + " y " + partes[-1] if len(partes) > 1 else "".join(partes)


def resumen_dia(donde, con_enlaces=False):
    """«en toda España (Todos los Santos)», «en Andalucía y Madrid (…)», «fiesta local en 12 municipios»."""
    partes = []
    for fiesta, cc in sorted(donde["ccaa"].items(), key=lambda x: -len(x[1])):
        if len(cc) == len(COMUNIDADES):
            partes.append(f"en toda España ({escape(fiesta)})")
        else:
            nombres = [f'<a href="/comunidad/{c}/">{escape(COMUNIDADES[c][0])}</a>' if con_enlaces else escape(COMUNIDADES[c][0])
                       for c in sorted(cc, key=lambda c: COMUNIDADES[c][0])]
            partes.append(f"en {lista_y(nombres)} ({escape(fiesta)})")
    for p, fiesta in donde["prov"]:
        partes.append(f"en toda la provincia de {escape(PROVINCIAS[p][0])} ({escape(fiesta)})")
    n_mun = sum(len(v) for v in donde["mun"].values())
    if n_mun:
        partes.append(f"fiesta local en {n_mun} {'municipio' if n_mun == 1 else 'municipios'}")
    return lista_y(partes)


def miles(n):
    return f"{n:,}".replace(",", ".")


def respuesta_dia(datos, anio, d, donde):
    """Respuesta a «¿es festivo el …?»: (sí/no, html)."""
    publicados = len(datos[anio]["locales"])
    fecha = f"{fecha_larga(d)} de {anio}"
    if donde and (donde["ccaa"] or donde["prov"] or donde["mun"]):
        todas = len(regiones(donde)) == len(COMUNIDADES)
        if donde["ccaa"] or donde["prov"]:
            texto = f"{'Sí' if todas else 'Sí, pero no en toda España'}: el {fecha} es festivo {resumen_dia(donde, True)}."
        else:
            texto = f"Solo en algunos municipios: el {fecha} es {resumen_dia(donde)}."
        si = True
    else:
        texto = (f"No: el {fecha} no es fiesta nacional ni autonómica en ninguna comunidad, ni fiesta local en ninguno de los "
                 f"{miles(publicados)} municipios de los que tenemos las fiestas locales de {anio}.")
        si = False
    pendientes = len(INFO) - publicados
    if pendientes > 0:
        texto += (f" Faltan en nuestros datos las fiestas locales de {anio} de {miles(pendientes)} municipios"
                  + (": la mayoría de comunidades aún no las han publicado." if pendientes > len(INFO) / 2 else "."))
    if d.weekday() >= 5:
        texto += f" Además, cae en {DIAS[d.weekday()]}."
    return si, texto


def municipios_dia(donde):
    bloques = []
    for p in sorted(donde["mun"], key=lambda p: slug(PROVINCIAS[p][0])):
        cods = sorted(donde["mun"][p], key=lambda x: slug(INFO[x[0]]["nombre"]))
        enlaces = "".join(f'<li><a href="{INFO[c]["url"]}">{escape(INFO[c]["nombre"])}</a>{f" <small>({escape(n)})</small>" if n else ""}</li>'
                          for c, n in cods)
        bloques.append(f'<details><summary>Provincia de {escape(PROVINCIAS[p][0])}: {len(cods)} '
                       f'{"municipio" if len(cods) == 1 else "municipios"}</summary><ul class="lista-municipios">{enlaces}</ul></details>')
    return f'<div class="faq">{"".join(bloques)}</div>'


def mes_enlazado(anio, mes, idx, marcado=None):
    """Hoja de un mes con cada día enlazado a su página: azul si es festivo en toda España, verde si en alguna comunidad."""
    d = dt.date(anio, mes, 1)
    celdas = [f'<span class="cab">{x[:2]}</span>' for x in DIAS] + ["<span></span>"] * d.weekday()
    while d.month == mes:
        donde = idx.get(d.isoformat())
        r = regiones(donde) if donde else set()
        clase = "n" if len(r) == len(COMUNIDADES) else "a" if r else "finde" if d.weekday() >= 5 else ""
        if d == marcado:
            clase += " sel"
        celdas.append(f'<a class="{clase.strip()}" href="{ruta_dia(d)}">{d.day}</a>')
        d += dt.timedelta(days=1)
    return f'<div class="mes"><h4>{MESES[mes - 1]} {anio}</h4><div class="dias">{"".join(celdas)}</div></div>'


def anio_proximo(mes, dia):
    """Año de la próxima vez que llega esta fecha (o el último año con datos)."""
    return next((a for a in ANIOS if dt.date(a, mes, dia) >= HOY), max(ANIOS))


def descripcion_dia(d, donde, nombre_dia):
    """Descripción para Google con la respuesta ya dentro («Sí, en 10 comunidades: …»), que es lo que hace clicar."""
    cuando = f"el {fecha_larga(d)} de {d.year}"
    r = regiones(donde) if donde else set()
    n_mun = sum(len(v) for v in donde["mun"].values()) if donde else 0
    if len(r) == len(COMUNIDADES):
        fiesta = next(f for f, cc in donde["ccaa"].items() if len(cc) == len(COMUNIDADES))
        texto = f"Sí: {cuando} es festivo en toda España ({fiesta}). Fuente: BOE. Mira también los puentes y las fiestas locales de tu municipio."
    elif r:
        nombres = sorted((COMUNIDADES[c][0] for c in r), key=slug)
        texto = f"Sí, pero no en toda España: {cuando} es festivo en {lista_y(nombres)}"
        if len(texto) > 140:
            texto = f"Sí, pero no en toda España: {cuando} es festivo en {len(nombres)} comunidades: {', '.join(nombres[:4])} y {len(nombres) - 4} más"
        texto += "." + (f" Y fiesta local en {plural(n_mun, 'municipio', 'municipios')}." if n_mun else "")
    elif donde and donde["prov"]:  # festivo en toda una provincia (Navarra el 3 de diciembre, por ejemplo)
        provs = [f"toda {PROVINCIAS[p][0]} ({f})" for p, f in donde["prov"]]
        texto = f"Sí, pero no en toda España: {cuando} es festivo en {lista_y(provs)}"
        if len(texto) > 140:
            texto = f"Sí, pero no en toda España: {cuando} es festivo en {plural(len(provs), 'provincia', 'provincias')} enteras"
        texto += "." + (f" Y fiesta local en {plural(n_mun, 'municipio', 'municipios')} más." if n_mun else "")
    elif n_mun:
        texto = (f"{cuando[0].upper()}{cuando[1:]} no es festivo nacional ni autonómico, pero es fiesta local en "
                 f"{plural(n_mun, 'municipio', 'municipios')}. Mira si el tuyo es uno de ellos.")
    else:
        texto = (f"Comprueba si el {nombre_dia} es festivo en tu comunidad o en tu municipio en {' y '.join(map(str, ANIOS))}: "
                 "fiestas nacionales, autonómicas y locales según el BOE y los boletines oficiales.")
    return texto


NOCHES = {(12, 24): "Nochebuena", (12, 31): "Nochevieja"}


def seccion_noche(idx, d):
    """24 y 31 de diciembre: no son fiesta laboral, pero mucha gente lo pregunta. Se trabaja, puente y colegios."""
    noche = NOCHES[(d.month, d.day)]
    nombre_dia = f"{d.day} de {MESES[d.month - 1]}"
    donde = idx[d.year].get(d.isoformat())
    n_mun = sum(len(v) for v in donde["mun"].values()) if donde else 0
    texto = [f"<p>Sí, salvo excepciones. La {noche} no es fiesta laboral: no está entre las fiestas de {d.year} que publica el BOE para ninguna comunidad, "
             "así que es un día laborable normal" + (f", menos en los {n_mun} municipios que la han elegido como fiesta local" if n_mun > 1 else
                                                    ", menos en el municipio que la ha elegido como fiesta local" if n_mun else "") + ". "
             "El Estatuto de los Trabajadores (artículo 37.2) fija un máximo de 14 fiestas laborales al año, y la " + noche + " no es una de ellas. "
             "Si tu empresa da el día libre o la tarde, es por el convenio colectivo o por su calendario laboral, no porque sea festivo.</p>"]
    # Puente: días sin trabajar seguidos si se libra este día (fines de semana y festivos en toda España)
    sig = d + dt.timedelta(days=1)
    libres = []
    while sig.weekday() >= 5 or (idx[sig.year].get(sig.isoformat()) and len(regiones(idx[sig.year][sig.isoformat()])) == len(COMUNIDADES) if sig.year in idx else False):
        libres.append(sig)
        sig += dt.timedelta(days=1)
    if libres:
        fin = libres[-1]
        texto.append(f"<p>En {d.year} cae en {DIAS[d.weekday()]} y después vienen {len(libres)} días sin trabajo en toda España: si te coges el {nombre_dia}, "
                     f"tienes <strong>{len(libres) + 1} días seguidos</strong>, del {fecha_larga(d)} al {fecha_larga(fin)}"
                     + (f" de {fin.year}" if fin.year != d.year else "") + f". Mira más ideas en los <a href=\"/puentes-{d.year}/\">puentes de {d.year}</a>.</p>")
    try:
        esc = json.loads(ESCOLAR.read_text(encoding="utf-8"))
        a0 = int(esc["curso"][:4])
        inicios = sorted(v["desde"] for t in esc["territorios"] for v in t["vacaciones"] if "avidad" in v["nombre"])
        if a0 == d.year and inicios:
            ini, fin = dt.date.fromisoformat(inicios[0]), dt.date.fromisoformat(inicios[-1])
            texto.append(f"<p>Los colegios ya están de vacaciones: en el curso {esc['curso']} las de Navidad empiezan entre el {ini.day} y el {fin.day} de diciembre, "
                         f"según la comunidad. Mira <a href=\"/cuanto-falta/vacaciones-de-navidad/\">cuándo empiezan y acaban las vacaciones de Navidad en cada comunidad</a>.</p>")
    except (OSError, KeyError, ValueError):
        pass
    return f'<section><h2>¿Se trabaja el {nombre_dia} ({noche})?</h2>{"".join(texto)}</section>'


def pagina_dia(datos, idx, mes, dia):
    nombre_dia = f"{dia} de {MESES[mes - 1]}"
    a_prox = anio_proximo(mes, dia)
    orden = [a_prox] + [a for a in ANIOS if a != a_prox]
    secciones, preguntas = [], []
    for anio in orden:
        d = dt.date(anio, mes, dia)
        donde = idx[anio].get(d.isoformat())
        si, texto = respuesta_dia(datos, anio, d, donde)
        pregunta = f"¿Es festivo el {fecha_larga(d)} de {anio}?"
        preguntas.append((pregunta, texto))
        detalle = municipios_dia(donde) if donde and donde["mun"] else ""
        if detalle:
            detalle = f"<h3>Municipios donde el {nombre_dia} de {anio} es fiesta local</h3>{detalle}"
        secciones.append(f"""<section id="festivo-{anio}"><h2>{escape(pregunta)}</h2>
<div class="hoy"><div class="tarjeta{' si' if si else ''}"><span class="etq">{fecha_larga(d)} de {anio}</span>
<p class="gran">{('No es festivo' if len(datos[anio]["locales"]) > len(INFO) / 2 else 'No es festivo nacional ni autonómico') if not si else 'Sí, es festivo en toda España' if len(regiones(donde)) == len(COMUNIDADES) else 'Festivo en algunas comunidades' if regiones(donde) else 'Festivo solo en algunos municipios'}</p></div></div>
<p>{texto}</p>
{buscador("¿Y en tu municipio?", f"Escribe tu pueblo o ciudad para ver si el {nombre_dia} es festivo allí, con sus fiestas locales y todos sus festivos del año.") if anio == orden[0] else ""}
{detalle}
<p class="fuente">Fuente: <a href="{datos[anio]['boe']['url']}" rel="nofollow noopener">{escape(datos[anio]['boe']['titulo'])}</a> y los boletines oficiales de cada comunidad con las fiestas locales.</p></section>""")
    # Próximos festivos nacionales o autonómicos después de esta fecha
    base = dt.date(a_prox, mes, dia).isoformat()
    siguientes = sorted((f, a) for a in ANIOS for f, dn in idx[a].items() if f > base and dn["ccaa"])[:4]
    proximos = "".join(f'<li><a href="{ruta_dia(dt.date.fromisoformat(f))}">{fecha_larga(f)} de {a}</a>: festivo {resumen_dia(idx[a][f])}.</li>'
                       for f, a in siguientes)
    hoy_d = dt.date(a_prox, mes, dia)
    ayer, manana = hoy_d - dt.timedelta(days=1), hoy_d + dt.timedelta(days=1)
    if (ayer.month, ayer.day) == (2, 29):
        ayer -= dt.timedelta(days=1)
    cuerpo = f"""<h1>¿Es festivo el {nombre_dia}?</h1>
<p class="lead">Dónde es festivo el {nombre_dia} en {' y '.join(map(str, orden))}: fiestas nacionales y autonómicas del BOE y fiestas locales de cada municipio según los boletines oficiales.</p>
<p class="saltos"><a href="{ruta_dia(ayer)}">← {ayer.day} de {MESES[ayer.month - 1]}</a><a href="/es-festivo/">¿Es festivo hoy?</a><a href="{ruta_dia(manana)}">{manana.day} de {MESES[manana.month - 1]} →</a></p>
{f'<p class="acciones"><a class="boton-sec" href="/puente-de-diciembre-{a_prox}/">🌉 Puente de diciembre {a_prox}: qué comunidades tienen 4 días</a></p>' if mes == 12 and 4 <= dia <= 9 else ''}
{secciones[0]}
{seccion_noche(idx, dt.date(a_prox, mes, dia)) if (mes, dia) in NOCHES else ''}
{''.join(secciones[1:])}
{f'<section><h2>Próximos festivos después del {nombre_dia} de {a_prox}</h2><ul class="puentes">{proximos}</ul><p>Las fiestas locales cambian en cada municipio: <a href="/">busca el tuyo</a> para ver todos sus festivos.</p></section>' if proximos else ''}
<section><h2>Otros días de {MESES[mes - 1]}</h2><div class="calendario">{mes_enlazado(a_prox, mes, idx[a_prox], hoy_d)}</div>
<p class="leyenda"><span><span class="muestra n"></span> Festivo en toda España</span><span><span class="muestra a"></span> Festivo en alguna comunidad</span></p>
<p>Mira también el <a href="/calendario-laboral-{a_prox}/">calendario laboral de {a_prox}</a>, los <a href="/puentes-{a_prox}/">puentes de {a_prox}</a> o planifica tus días libres con el <a href="/planificador-vacaciones/">planificador de vacaciones</a>.</p></section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    d = dt.date(a_prox, mes, dia)
    donde_p = idx[a_prox].get(d.isoformat())
    parcial = bool(donde_p and regiones(donde_p)) and len(regiones(donde_p)) < len(COMUNIDADES)
    if parcial:  # «donde es festivo el 7 de diciembre de 2026» (nov. 2026): festivo solo en algunas comunidades
        titulo = f"¿Dónde es festivo el {fecha_larga(d)} de {a_prox}? Comunidades"
        if len(titulo) > 65:
            titulo = f"¿Dónde es festivo el {fecha_larga(d)} de {a_prox}?"
        cuerpo = cuerpo.replace(f"<h1>¿Es festivo el {nombre_dia}?</h1>", f"<h1>¿Dónde es festivo el {nombre_dia}?</h1>", 1)
    elif (mes, dia) in NOCHES:
        titulo = f"¿Es festivo el {fecha_larga(d)} de {a_prox}? {NOCHES[(mes, dia)]}"
    else:
        titulo = f"¿Es festivo el {fecha_larga(d)} de {a_prox}? Dónde es festivo"
        if len(titulo) > 65:
            titulo = f"¿Es festivo el {fecha_larga(d)} de {a_prox}?"
    desc = descripcion_dia(d, donde_p, nombre_dia)
    if (mes, dia) in NOCHES and not parcial:
        n_mun = sum(len(v) for v in donde_p["mun"].values()) if donde_p else 0
        desc = (f"La {NOCHES[(mes, dia)]} es laborable: el {fecha_larga(d)} de {a_prox} no es festivo en ninguna comunidad"
                + (f", solo fiesta local en {plural(n_mun, 'municipio', 'municipios')}" if n_mun else "") + ". Y cómo hacer puente.")
    return pagina(ruta_dia(d), titulo, desc, cuerpo, [("¿Es festivo hoy?", "/es-festivo/"), (nombre_dia.capitalize(), None)], [faq_ld(preguntas)])


def caja_dia(id_, etiqueta, d, resumen):
    """Respuesta de hoy o mañana tal como la escribe el script de /es-festivo/ (que la recalcula con la fecha del navegador)."""
    r = resumen.get(d.isoformat())
    texto = (("Festivo " if r.startswith("en ") else "Es ") + r) if r else "No es festivo en ninguna comunidad"
    return (f'<div class="tarjeta{" si" if r else ""}" id="{id_}"><span class="etq">{etiqueta}, {fecha_larga(d)}</span>'
            f'<p class="gran">{texto}</p><a href="{ruta_dia(d)}">Ver dónde es festivo →</a></div>')


def seccion_donde(datos, idx, d, cuando):
    """Dónde es festivo hoy o mañana, escrito en la página (el robot la regenera cada día). Si alguien la ve otro día
    (la web no se ha regenerado), el script la oculta y quedan las tarjetas, que se calculan en el navegador."""
    if d.year not in ANIOS:
        return ""
    donde = idx[d.year].get(d.isoformat())
    _, texto = respuesta_dia(datos, d.year, d, donde)
    regs = sorted(regiones(donde), key=lambda c: COMUNIDADES[c][0]) if donde else []
    lista_cc = ""
    if regs and len(regs) < len(COMUNIDADES):
        lista_cc = ('<h3>Comunidades autónomas donde es festivo</h3><ul class="lista-municipios">'
                    + "".join(f'<li><a href="/comunidad/{c}/">{escape(COMUNIDADES[c][0])}</a></li>' for c in regs) + "</ul>")
    muni = f"<h3>Municipios donde es fiesta local</h3>{municipios_dia(donde)}" if donde and donde["mun"] else ""
    return (f'<section class="donde-dia" data-fecha="{d.isoformat()}"><h2>¿Dónde es festivo {cuando}, {fecha_larga(d)}?</h2>'
            f'<p>{texto}</p>{lista_cc}{muni}<p><a href="{ruta_dia(d)}">Todo sobre el {d.day} de {MESES[d.month - 1]} →</a></p></section>')


def pagina_es_festivo(datos, idx):
    a = anio_proximo(HOY.month, HOY.day) if HOY.year in ANIOS else max(ANIOS)
    # Resumen corto de cada fecha para la respuesta de hoy y mañana (se calcula en el navegador con su fecha)
    resumen = {f: re.sub("<[^>]+>", "", resumen_dia(dn)) for an in ANIOS for f, dn in idx[an].items()}
    meses = "".join(mes_enlazado(a, m, idx[a]) for m in range(1, 13))
    preguntas = [
        ("¿Cómo sé si hoy es festivo en mi municipio?", "Busca tu municipio en el buscador de la portada: verás sus fiestas locales, las de tu comunidad y las nacionales, y si hoy o mañana es festivo allí."),
        ("¿Por qué un día es festivo en unas comunidades y en otras no?", "El Estado fija las fiestas nacionales, pero cada comunidad puede cambiar algunas por fiestas propias. Además, cada ayuntamiento elige dos fiestas locales al año."),
        ("¿Cuántos festivos hay al año en España?", "Como máximo 14 fiestas laborales retribuidas al año: 12 nacionales y autonómicas, que fija el BOE para cada comunidad, y 2 locales, que elige cada ayuntamiento."),
    ]
    script = ("<script>(function(){var R=" + json.dumps(resumen, ensure_ascii=False, separators=(",", ":")) + ",M="
              + json.dumps(MESES) + ",D=" + json.dumps(DIAS, ensure_ascii=False) + ";"
              "function iso(d){return d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2)}"
              "function caja(id,et,d){var e=document.getElementById(id);if(!e)return;var r=R[iso(d)],f=D[(d.getDay()+6)%7]+' '+d.getDate()+' de '+M[d.getMonth()];"
              "e.className='tarjeta'+(r?' si':'');e.innerHTML='<span class=\"etq\">'+et+', '+f+'</span><p class=\"gran\">'+(r?(r.indexOf('en ')===0?'Festivo ':'Es ')+r:'No es festivo en ninguna comunidad')+'</p>"
              "<a href=\"/es-festivo/'+d.getDate()+'-de-'+M[d.getMonth()]+'/\">Ver dónde es festivo →</a>'}"
              "var p={};try{new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Madrid',year:'numeric',month:'numeric',day:'numeric'}).formatToParts(new Date()).forEach(function(x){p[x.type]=+x.value})}catch(e){}"
              "var h=p.year?new Date(p.year,p.month-1,p.day):new Date();"  # el día de hoy en España, no el del reloj del visitante
              "caja('f-hoy','Hoy',h);caja('f-manana','Mañana',new Date(h.getFullYear(),h.getMonth(),h.getDate()+1));"
              "var ok=[iso(h),iso(new Date(h.getFullYear(),h.getMonth(),h.getDate()+1))];"
              "document.querySelectorAll('.donde-dia').forEach(function(s){if(ok.indexOf(s.getAttribute('data-fecha'))<0)s.hidden=true})})();</script>")
    donde_hoy = seccion_donde(datos, idx, HOY, "hoy")
    donde_manana = seccion_donde(datos, idx, HOY + dt.timedelta(days=1), "mañana")
    hoy_txt = resumen.get(HOY.isoformat())
    preguntas.insert(0, (f"¿Dónde es festivo hoy, {fecha_larga(HOY)}?",
                         f"Hoy es festivo {hoy_txt}." if hoy_txt else "Hoy no es festivo en ninguna comunidad ni en ninguno de los municipios de los que tenemos las fiestas locales."))
    cuerpo = f"""<h1>¿Dónde es festivo hoy?</h1>
<p class="lead">Dónde es festivo hoy y mañana en España: en toda España, en qué comunidades autónomas y en qué municipios, con los datos del BOE y de los boletines oficiales de cada comunidad. Y elige cualquier día del año para ver dónde es festivo.</p>
<div class="hoy">{caja_dia("f-hoy", "Hoy", HOY, resumen)}{caja_dia("f-manana", "Mañana", HOY + dt.timedelta(days=1), resumen)}</div>
{donde_hoy}{donde_manana}
<p>Las fiestas locales cambian en cada pueblo y ciudad: <a href="/">busca tu municipio</a> para ver exactamente sus festivos.</p>
<section><h2>Elige un día de {a}</h2>
<p class="leyenda"><span><span class="muestra n"></span> Festivo en toda España</span><span><span class="muestra a"></span> Festivo en alguna comunidad</span></p>
<div class="calendario">{meses}</div></section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    # CTR del 0,2 % con 11.800 impresiones en una semana (Search Console, nov. 2026): título y descripción que dicen qué
    # se encuentra (la respuesta de hoy y mañana, por comunidad y municipio). Sin fecha: Google guarda el título varios días.
    # Nov. 2026: 20.665 impresiones en dos semanas en posición ~10 con «dónde es festivo hoy», «comunidades autónomas festivo hoy»
    # y «mañana es festivo»: la página responde ahí mismo dónde es festivo (comunidades y municipios), sin obligar a otro clic.
    return pagina("/es-festivo/", "¿Dónde es festivo hoy? Comunidades y municipios, hoy y mañana",
                  "Dónde es festivo hoy y mañana en España: en qué comunidades autónomas y en qué municipios, con las fiestas locales "
                  "de cada municipio según el BOE y los boletines oficiales. Y dónde es festivo cualquier día del año.",
                  cuerpo, [("¿Es festivo hoy?", None)], [faq_ld(preguntas)], scripts=script)


# ---------------------------------------------------------------- calendario escolar

ESCOLAR = RAIZ / "data" / "escolar.json"
CLASES_FUERA = "fuera"


def cargar_escolar():
    return json.loads(ESCOLAR.read_text(encoding="utf-8")) if ESCOLAR.exists() else None


def rango_escolar(desde, hasta):
    a, b = dt.date.fromisoformat(desde), dt.date.fromisoformat(hasta)
    if a == b:
        return f"el {fecha_larga(a)}"
    return rango(a, b)


def rango_corto(desde, hasta):
    a, b = dt.date.fromisoformat(desde), dt.date.fromisoformat(hasta)
    return f"{a.day} {MESES[a.month - 1][:3]} – {b.day} {MESES[b.month - 1][:3]}"


def fecha_corta(f):
    d = dt.date.fromisoformat(f)
    return f"{d.day} {MESES[d.month - 1][:3]}"


def principal(lista):
    """La fila de Infantil y Primaria (la que más gente busca) o, si no hay, la primera."""
    return next((x for x in lista if "Primaria" in x["etapas"]), lista[0]) if lista else None


def resumen_escolar(t):
    vac = {k: next((v for v in t["vacaciones"] if k in v["nombre"].lower()), None) for k in ("navidad", "semana santa")}
    if not vac["semana santa"]:
        vac["semana santa"] = next((v for v in t["vacaciones"] if "pascua" in v["nombre"].lower() or "pasqua" in v["nombre"].lower()), None)
    return principal(t["inicio"]), principal(t["fin"]), vac["navidad"], vac["semana santa"]


def calendario_escolar(t, datos):
    """Septiembre a junio con los días sin clase marcados (vacaciones, no lectivos y festivos de la comunidad)."""
    ini, fin, _, _ = resumen_escolar(t)
    d0, d1 = dt.date.fromisoformat(ini["fecha"]), dt.date.fromisoformat(fin["fecha"])
    festivos = {}
    for anio in (2026, 2027):
        if anio in datos:
            for x in datos[anio]["nacionales_autonomicos"].get(t["ccaa"], []):
                festivos[x["f"]] = ("n" if x["t"] == "nacional" else "a", x["n"])
    marcas = {}
    for v in t["vacaciones"]:
        d, h = dt.date.fromisoformat(v["desde"]), dt.date.fromisoformat(v["hasta"])
        while d <= h:
            marcas.setdefault(d.isoformat(), ("vac", v["nombre"]))
            d += dt.timedelta(days=1)
    for x in t["no_lectivos"]:
        marcas.setdefault(x["fecha"], ("nl", x["motivo"]))
    html = []
    for anio, mes in [(2026, m) for m in range(9, 13)] + [(2027, m) for m in range(1, 7)]:
        primero = dt.date(anio, mes, 1)
        celdas = ['<span class="cab">' + c + "</span>" for c in "LMXJVSD"] + ["<span></span>"] * primero.weekday()
        d = primero
        while d.month == mes:
            f = d.isoformat()
            clase, titulo = "", ""
            if f in festivos:
                clase, titulo = festivos[f]
            elif d.weekday() >= 5:
                clase = "finde"
            elif d < d0 or d > d1:
                clase, titulo = CLASES_FUERA, "Sin clase (fuera del curso)"
            elif f in marcas:
                clase, titulo = marcas[f]
            celdas.append(f'<span class="{clase}"' + (f' title="{escape(titulo)}"' if titulo else "") + f">{d.day}</span>")
            d += dt.timedelta(days=1)
        html.append(f'<div class="mes"><h4>{MESES[mes - 1]} {anio}</h4><div class="dias">{"".join(celdas)}</div></div>')
    leyenda = ('<div class="leyenda"><span><i class="vac"></i>Vacaciones</span><span><i class="nl"></i>Día no lectivo</span>'
               '<span><i class="n"></i>Festivo nacional</span><span><i class="a"></i>Festivo autonómico</span></div>')
    return leyenda + '<div class="calendario">' + "".join(html) + "</div>"


def fuente_escolar(t):
    enlaces = " · ".join(f'<a href="{escape(u)}" rel="nofollow noopener">documento oficial{"" if i == 0 else f" ({i + 1})"}</a>'
                         for i, u in enumerate(dict.fromkeys(u for u in t["urls"].values() if u)))
    return f'<p class="fuente">Fuente: {escape(t["norma"] or "norma oficial de la consejería de educación")}. {enlaces}.</p>'


def seccion_escolar(t, datos, titulo):
    filas = []
    for etiqueta, lista in (("Empiezan las clases", t["inicio"]), ("Terminan las clases", t["fin"])):
        for x in lista:
            filas.append(f"<tr><td>{etiqueta}</td><td>{escape(x['etapas'])}</td><td><b>{fecha_larga(x['fecha'])} de {x['fecha'][:4]}</b></td></tr>")
    vac = "".join(f"<li><b>{escape(v['nombre'])}</b>: {rango_escolar(v['desde'], v['hasta'])}.</li>" for v in t["vacaciones"])
    nl = "".join(f"<li>{fecha_larga(x['fecha'])} de {x['fecha'][:4]}: {escape(x['motivo'])}.</li>" for x in sorted(t["no_lectivos"], key=lambda x: x["fecha"]))
    locales = f'<p class="nota"><b>Días locales:</b> {escape(t["locales"])}</p>' if t.get("locales") else ""
    return f"""<section class="escolar" id="{t['id']}"><h2>{escape(titulo)}</h2>
<div class="tabla-envoltorio"><table class="festivos tabla-escolar"><thead><tr><th></th><th>Enseñanzas</th><th>Fecha</th></tr></thead><tbody>{''.join(filas)}</tbody></table></div>
<h3>Vacaciones</h3><ul>{vac}</ul>
{f'<h3>Otros días sin clase</h3><ul>{nl}</ul>' if nl else ''}
{locales}
<h3>El curso de un vistazo</h3>
{calendario_escolar(t, datos)}
{fuente_escolar(t)}
</section>"""


def imprimir_escolar(ccaa, nombre):
    """Enlace al calendario escolar para imprimir de imprimibles.es (uno por comunidad o por provincia)."""
    ts = [(sl, n) for c, sl, n in IMP_ESC if c == ccaa]
    if not ts:
        return ""
    url = lambda sl: f"{IMPRIMIBLES}/calendarios/escolar-{IMP_CURSO}-{sl}/"  # noqa: E731
    if len(ts) == 1:
        enlace = f'el <a href="{url(ts[0][0])}" rel="noopener">calendario escolar {IMP_CURSO} {escape(de(nombre))} para imprimir</a>'
    else:
        enlace = ("el calendario escolar para imprimir de cada provincia: "
                  + lista_y([f'<a href="{url(sl)}" rel="noopener">{escape(n)}</a>' for sl, n in ts]))
    return (f'<section><h2>Calendario escolar para imprimir</h2><p>Para tenerlo en la nevera: en imprimibles.es tienes {enlace}, '
            "de septiembre a junio en una hoja A4, con las vacaciones y los días sin clase ya marcados. PDF gratis.</p></section>")


def pagina_escolar_ccaa(esc, ccaa, datos):
    nombre = COMUNIDADES[ccaa][0]
    ts = [t for t in esc["territorios"] if t["ccaa"] == ccaa]
    curso = esc["curso"]
    ini, fin, nav, ss = resumen_escolar(ts[0])
    varias = len(ts) > 1
    if varias:
        filas = "".join(
            f'<tr><td><a href="#{t["id"]}">{escape(t["provincia"])}</a></td><td>{fecha_corta(r[0]["fecha"])}</td>'
            f'<td>{fecha_corta(r[1]["fecha"])}</td><td>{rango_corto(r[2]["desde"], r[2]["hasta"]) if r[2] else "—"}</td>'
            f'<td>{rango_corto(r[3]["desde"], r[3]["hasta"]) if r[3] else "—"}</td></tr>'
            for t, r in ((t, resumen_escolar(t)) for t in ts))
        cabeza = (f'<p>En {escape(nombre)} cada provincia aprueba su propio calendario escolar. Este es el resumen para Infantil y Primaria; '
                  f'pulsa en tu provincia para ver todas las etapas y los días sin clase.</p>'
                  f'<div class="tabla-envoltorio"><table class="festivos tabla-escolar"><thead><tr><th>Provincia</th><th>Empiezan</th><th>Terminan</th>'
                  f'<th>Navidad</th><th>Semana Santa</th></tr></thead><tbody>{filas}</tbody></table></div>')
    else:
        cabeza = f"""<ul class="cifras escolar-cifras">
<li><span>Empiezan las clases</span><b>{fecha_larga(ini['fecha'], False)}</b><span>{escape(ini['etapas'])}</span></li>
<li><span>Terminan</span><b>{fecha_larga(fin['fecha'], False)}</b><span>{escape(fin['etapas'])}</span></li>
<li><span>Navidad</span><b>{rango_escolar(nav['desde'], nav['hasta']) if nav else '—'}</b><span>vacaciones</span></li></ul>"""
    secciones = "".join(seccion_escolar(t, datos, f"Calendario escolar en {t['provincia']}" if varias else "Fechas del curso por etapas") for t in ts)
    pendientes = [p["provincia"] for p in esc["pendientes"] if p["ccaa"] == ccaa and p.get("provincia")]
    aviso = (f'<p class="pendiente">Todavía no tenemos comprobado el calendario de {", ".join(pendientes)}: lo añadiremos en cuanto lo tengamos del documento oficial.</p>'
             if pendientes else "")
    preguntas = [(f"¿Cuándo empiezan las clases en {nombre} en el curso {curso}?",
                  f"Infantil y Primaria empiezan el {fecha_larga(ini['fecha'])} de {ini['fecha'][:4]}" + (" (según la provincia puede variar; mira la tabla)" if varias else "") + "."),
                 (f"¿Cuándo terminan las clases en {nombre}?", f"Infantil y Primaria terminan el {fecha_larga(fin['fecha'])} de {fin['fecha'][:4]}.")]
    if nav:
        preguntas.append((f"¿Cuándo son las vacaciones de Navidad {curso} en {nombre}?", f"Las vacaciones de Navidad son {rango_escolar(nav['desde'], nav['hasta'])}."))
    if ss:
        preguntas.append((f"¿Cuándo son las vacaciones de Semana Santa 2027 en {nombre}?", f"Las vacaciones de Semana Santa son {rango_escolar(ss['desde'], ss['hasta'])}."))
    cuerpo = f"""<h1>Calendario escolar {curso} {escape(de(nombre))}</h1>
<p class="lead">Cuándo empiezan y terminan las clases, las vacaciones de Navidad y Semana Santa y los días sin cole del curso {curso} {escape(en(nombre))}, sacados de la norma oficial de la consejería de educación.</p>
{cabeza}{aviso}
{secciones}
<section class="contenido"><h2>Organiza las vacaciones con las de los niños</h2>
<p>Mira los <a href="/comunidad/{ccaa}/">festivos {escape(de(nombre))}</a> y las fiestas locales de tu municipio, que también son días sin clase, o usa el <a href="/planificador-vacaciones/">planificador de vacaciones</a> para encadenar puentes. Puedes ver el <a href="/calendario-escolar/">calendario escolar de todas las comunidades</a>.</p>
<p>Cada centro puede tener además días de libre disposición o fiestas propias: confírmalos siempre con el colegio o el instituto.</p></section>
{imprimir_escolar(ccaa, nombre)}
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    return pagina(f"/calendario-escolar/{ccaa}/", f"Calendario escolar {curso} {de(nombre)}: inicio de curso y vacaciones",
                  f"Cuándo empiezan las clases en {nombre} en el curso {curso}, las vacaciones de Navidad y Semana Santa y los días no lectivos, según la norma oficial.",
                  cuerpo, [("Calendario escolar", "/calendario-escolar/"), (nombre, None)], [faq_ld(preguntas)])


def pagina_escolar_indice(esc):
    curso = esc["curso"]
    por_ccaa = {}
    for t in esc["territorios"]:
        por_ccaa.setdefault(t["ccaa"], []).append(t)
    filas = []
    for ccaa, (nombre, _) in sorted(COMUNIDADES.items(), key=lambda x: x[1][0]):
        if ccaa not in por_ccaa:
            continue
        ts = por_ccaa[ccaa]
        res = [resumen_escolar(t) for t in ts]
        def celda(i, fmt):
            vals = sorted({fmt(r[i]) for r in res if r[i]})
            return " / ".join(vals) if len(vals) <= 2 else "según la provincia"
        def dias(i):
            fs = sorted({r[i]["fecha"] for r in res if r[i]})
            return fecha_corta(fs[0]) if len(fs) == 1 else f"{fecha_corta(fs[0])} – {fecha_corta(fs[-1])}"
        filas.append(f'<tr><td><a href="/calendario-escolar/{ccaa}/">{escape(nombre)}</a></td>'
                     f'<td>{dias(0)}</td><td>{dias(1)}</td>'
                     f'<td>{celda(2, lambda v: rango_corto(v["desde"], v["hasta"]))}</td><td>{celda(3, lambda v: rango_corto(v["desde"], v["hasta"]))}</td></tr>')
    faltan = sorted({COMUNIDADES[c][0] for c in COMUNIDADES if c not in por_ccaa})
    cuerpo = f"""<h1>Calendario escolar {curso} por comunidades</h1>
<p class="lead">Cuándo empiezan las clases, las vacaciones de Navidad y Semana Santa y cuándo acaba el curso {curso} en cada comunidad autónoma, sacado de la orden o resolución oficial de cada consejería de educación.</p>
<div class="tabla-envoltorio"><table class="festivos tabla-escolar"><thead><tr><th>Comunidad</th><th>Empiezan (Primaria)</th><th>Terminan</th><th>Navidad</th><th>Semana Santa</th></tr></thead>
<tbody>{''.join(filas)}</tbody></table></div>
<p class="acciones"><a class="boton-sec" href="/cuanto-falta/vacaciones-de-navidad/">🎄 Cuándo empiezan las vacaciones de Navidad y la vuelta a clase</a><a class="boton-sec" href="/cuanto-falta/vacaciones-de-semana-santa/">🐣 Vacaciones de Semana Santa</a></p>
{f'<p class="pendiente">Estamos comprobando con el documento oficial el calendario de {", ".join(faltan)}. Lo añadiremos en cuanto esté verificado: no publicamos fechas sacadas de la prensa.</p>' if faltan else ''}
<section class="contenido"><h2>Cómo leer el calendario escolar</h2>
<p>Cada comunidad aprueba cada primavera el calendario del curso siguiente: el primer y el último día de clase de cada etapa, las vacaciones de Navidad y Semana Santa y otros días no lectivos. En algunas, como Andalucía, Aragón o Castilla-La Mancha, cada provincia tiene su propio calendario.</p>
<p>Además, las dos fiestas locales de cada municipio son días sin clase, y muchos centros tienen días de libre disposición que fija su consejo escolar. Consulta los <a href="/">festivos de tu municipio</a> y confirma siempre los días propios con el colegio.</p></section>"""
    return pagina("/calendario-escolar/", f"Calendario escolar {curso}: inicio de curso y vacaciones por comunidades",
                  f"Cuándo empiezan las clases del curso {curso} en cada comunidad autónoma, las vacaciones de Navidad y Semana Santa y el fin de curso, según las normas oficiales.",
                  cuerpo, [("Calendario escolar", None)])


# ---------------------------------------------------------------- cuánto falta: cuentas atrás

COLE = {  # slug -> (nombre, función territorio escolar -> fecha ISO o None)
    "vacaciones-de-navidad": ("las vacaciones de Navidad", lambda t: (resumen_escolar(t)[2] or {}).get("desde")),
    "vacaciones-de-semana-santa": ("las vacaciones de Semana Santa", lambda t: (resumen_escolar(t)[3] or {}).get("desde")),
    "fin-de-curso": ("el fin de curso", lambda t: (resumen_escolar(t)[1] or {}).get("fecha")),
}


def faltan(d):
    n = (d - HOY).days
    return "¡Es hoy!" if n == 0 else "Mañana" if n == 1 else f"Faltan {n} días"


def caja_cuenta(d, pie=""):
    """Cuenta atrás: los días calculados al generar la web y, con el script, en directo hasta las 0:00 de ese día."""
    n = (d - HOY).days
    return (f'<div class="cuenta" data-objetivo="{d.isoformat()}"><div class="cuenta-num"><b>{n}</b><span>{"día" if n == 1 else "días"}</span></div>'
            f'<div class="cuenta-vivo" aria-live="off"></div><p class="cuenta-pie">{pie}</p></div>')


def titulo_evento(nombre):
    return nombre[0].upper() + nombre[1:]


def territorio_escolar(t):
    nombre = COMUNIDADES[t["ccaa"]][0]
    return f"{nombre} ({t['provincia']})" if t.get("provincia") else nombre


def proximas_cuentas(datos, esc):
    """Todas las cuentas atrás con su próxima fecha: [(fecha, nombre, ruta)]: fechas señaladas, cambio de hora y cole."""
    lista = [(proxima(s, HOY)[0], titulo_evento(n), f"/cuanto-falta/{s}/") for s, (n, *_) in EVENTOS.items()]
    cambio = proximo_cambio_de_hora(HOY)
    if cambio:
        lista.append((cambio[0][0], "Cambio de hora", "/cuanto-falta/cambio-de-hora/"))
    if dt.date(2027, 8, 2) >= HOY:
        lista.append((dt.date(2027, 8, 2), "Eclipse total de Sol", "/eclipse-2027/"))
    for s, (nombre, f) in COLE.items():
        fechas = sorted(dt.date.fromisoformat(x) for t in (esc or {}).get("territorios", []) if (x := f(t)) and x >= HOY.isoformat())
        if fechas:
            lista.append((fechas[0], titulo_evento(nombre) + " (cole)", f"/cuanto-falta/{s}/"))
    return sorted(lista)


def tarjetas_cuenta(lista):
    return '<ul class="tarjetas-cuenta">' + "".join(
        f'<li><a href="{r}"><b>{(d - HOY).days}</b><span>{"día" if (d - HOY).days == 1 else "días"}</span><em>{escape(n)}</em>'
        f'<small>{fecha_larga(d)}{f" de {d.year}" if d.year != HOY.year else ""}</small></a></li>' for d, n, r in lista) + "</ul>"


VAC_COLE = {"vacaciones-de-navidad": ("Navidad", 2), "vacaciones-de-semana-santa": ("Semana Santa", 3)}  # slug -> (fiesta, índice en resumen_escolar)


def pagina_cuenta_cole(slug, datos, esc):
    nombre, f = COLE[slug]
    vac = VAC_COLE.get(slug)
    filas, opciones, finales = [], [], []
    for t in sorted(esc["territorios"], key=territorio_escolar):
        x = f(t)
        etiqueta = territorio_escolar(t)
        if not x:
            continue
        d = dt.date.fromisoformat(x)
        if vac:  # si los días de antes son no lectivos, las vacaciones empiezan de verdad ese día (Murcia: el 23 de diciembre)
            sin_clase0 = {y["fecha"] for y in t["no_lectivos"]}
            while (d - dt.timedelta(days=1)).isoformat() in sin_clase0:
                d -= dt.timedelta(days=1)
            x = d.isoformat()
        futuro = d >= HOY
        hasta = (resumen_escolar(t)[vac[1]] or {}).get("hasta") if vac else None
        col_fin = ""
        if hasta:  # vuelta a clase: el primer día lectivo después (sin fines de semana ni días no lectivos)
            sin_clase = {x["fecha"] for x in t["no_lectivos"]}
            vuelta = dt.date.fromisoformat(hasta) + dt.timedelta(days=1)
            while vuelta.weekday() >= 5 or vuelta.isoformat() in sin_clase:
                vuelta += dt.timedelta(days=1)
            finales.append(vuelta.isoformat())
            col_fin = f'<td>{DIAS[vuelta.weekday()]}, {fecha_larga(vuelta, False)}</td>'
        elif vac:
            col_fin = "<td>—</td>"
        filas.append(f'<tr><td><a href="/calendario-escolar/{t["ccaa"]}/">{escape(etiqueta)}</a></td><td>{DIAS[d.weekday()]}, {fecha_larga(d, False)} de {d.year}</td>'
                     f'{col_fin}<td>{faltan(d) if futuro else "ya ha pasado este curso"}</td></tr>')
        if futuro:
            opciones.append({"id": t["id"], "nombre": etiqueta, "fecha": x})
    fechas = sorted(o["fecha"] for o in opciones)
    if fechas:
        d0, d1 = dt.date.fromisoformat(fechas[0]), dt.date.fromisoformat(fechas[-1])
        resumen = (f"Según la comunidad, faltan entre {(d0 - HOY).days} y {(d1 - HOY).days} días para {nombre} del curso {esc['curso']}."
                   if d0 != d1 else f"Faltan {(d0 - HOY).days} días para {nombre} del curso {esc['curso']}.")
    else:
        resumen = f"Las fechas de {nombre} de este curso ya han pasado. Añadiremos las del curso siguiente cuando se publiquen."
    pendientes = sorted({territorio_escolar(p) for p in esc.get("pendientes", [])})
    selector = "".join(f'<option value="{o["id"]}">{escape(o["nombre"])}</option>' for o in opciones)
    caja = (f'<form class="calc" onsubmit="return false"><div class="campo"><label for="territorio">Tu comunidad</label><select id="territorio" data-cole="{slug}">'
            f'<option value="">Elige tu comunidad</option>{selector}</select></div><div id="cuenta-cole"></div></form>'
            f'<script type="application/json" id="datos-cole">{json.dumps(opciones, ensure_ascii=False, separators=(",", ":"))}</script>') if opciones else ""
    t_nom = titulo_evento(nombre)
    preguntas = [(f"¿Cuánto falta para {nombre} del cole?", resumen),
                 ("¿De dónde salen las fechas?", "De la orden o resolución oficial del calendario escolar de cada comunidad (o de cada provincia, donde lo aprueba la delegación provincial). En cada comunidad enlazamos el documento oficial.")]
    cuerpo = f"""<h1>¿Cuánto falta para {escape(nombre)} del cole?</h1>
<p class="lead">{escape(resumen)} Elige tu comunidad para ver la cuenta atrás exacta, según el calendario escolar oficial.</p>
{caja}
<section><h2>{escape(t_nom)} por comunidades</h2><p>Para Infantil y Primaria; en algunas comunidades, ESO y Bachillerato tienen otras fechas: mira el <a href="/calendario-escolar/">calendario escolar</a> de cada una.</p>
<div class="tabla-envoltorio"><table class="festivos tabla-escolar"><thead><tr><th>Comunidad</th><th>{'Empiezan' if vac else 'Fecha'}</th>{'<th>Vuelta a clase</th>' if vac else ''}<th>Faltan</th></tr></thead><tbody>{''.join(filas)}</tbody></table></div>
{f'<p class="pendiente">Estamos verificando con el documento oficial el calendario de {escape(", ".join(pendientes))}.</p>' if pendientes else ''}</section>
<section><h2>Otras cuentas atrás</h2>{tarjetas_cuenta([x for x in proximas_cuentas(datos, esc) if slug not in x[2]][:8])}</section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    titulo = f"¿Cuánto falta para {nombre} del cole? Por comunidades"
    desc = f"Cuenta atrás para {nombre} del colegio en cada comunidad autónoma, según el calendario escolar oficial del curso {esc['curso']}."
    todas = sorted(o["fecha"] for o in opciones) or sorted(x for t in esc["territorios"] if (x := f(t)))
    if vac and todas and finales:
        a, b = dt.date.fromisoformat(todas[0]), dt.date.fromisoformat(todas[-1])
        c, e = dt.date.fromisoformat(min(finales)), dt.date.fromisoformat(max(finales))
        rango = lambda x, y: (f"el {x.day} de {MESES[x.month - 1]}" if x == y else  # noqa: E731
                              f"entre el {x.day} y el {y.day} de {MESES[y.month - 1]}" if x.month == y.month else
                              f"entre el {x.day} de {MESES[x.month - 1]} y el {y.day} de {MESES[y.month - 1]}")
        respuesta = (f"Las vacaciones de {vac[0]} del cole empiezan {rango(a, b)} de {a.year}, según la comunidad, "
                     f"y se vuelve a clase {rango(c, e)} de {e.year}.")
        titulo = f"¿Cuándo empiezan las vacaciones de {vac[0]} {a.year}? Por comunidades"
        desc = respuesta
        preguntas.insert(0, (f"¿Cuándo empiezan las vacaciones de {vac[0]} {a.year}?",
                             respuesta + " La fecha exacta de cada comunidad está en la tabla, sacada de su calendario escolar oficial."))
        cuerpo = cuerpo.replace(f"<h1>¿Cuánto falta para {escape(nombre)} del cole?</h1>\n<p class=\"lead\">",
                                f"<h1>¿Cuándo empiezan las vacaciones de {vac[0]} del cole?</h1>\n<p class=\"lead\">{escape(respuesta)} ", 1)
        cuerpo = cuerpo.replace('<div class="faq">', f'<div class="faq">{faq_html(preguntas[:1])}', 1)
    return pagina(f"/cuanto-falta/{slug}/", titulo,
                  desc,
                  cuerpo, [("Cuánto falta", "/cuanto-falta/"), (t_nom + " (cole)", None)], [faq_ld(preguntas)],
                  scripts=f'<script src="/assets/cuenta.js?v={VERSION}" defer></script>')


def pagina_cuanto_falta(datos, esc):
    lista = proximas_cuentas(datos, esc)
    grupos = {"fiestas": "Fiestas y fechas señaladas", "estaciones": "Estaciones"}
    secciones = ('<h3>Cole</h3><ul class="lista-municipios">' + "".join(f'<li><a href="/cuanto-falta/{s}/">{escape(titulo_evento(n))}</a></li>' for s, (n, _) in COLE.items())
                  + '</ul><h3>Calendario</h3><ul class="lista-municipios"><li><a href="/es-festivo/">¿Es festivo hoy?</a></li><li><a href="/puentes-' + str(max(ANIOS)) + '/">Puentes ' + str(max(ANIOS)) + '</a></li></ul>')
    secciones += "".join(f'<h3>{t}</h3><ul class="lista-municipios">' + "".join(
        f'<li><a href="/cuanto-falta/{s}/">{escape(titulo_evento(n))}</a></li>' for s, (n, c, *_) in EVENTOS.items() if c == g)
        + ('<li><a href="/cuanto-falta/cambio-de-hora/">Cambio de hora</a></li>' if g == "estaciones" else "") + "</ul>" for g, t in grupos.items())
    preguntas = [
        ("¿Cómo creo una cuenta atrás para mi cumpleaños o mi boda?", "Escribe el nombre y la fecha en «Tu cuenta atrás» y pulsa «Crear». Te sale la cuenta atrás en directo y un enlace para compartirla por WhatsApp o guardarla. Si marcas «Se repite cada año», cuenta siempre hasta la próxima vez."),
        ("¿Hasta qué hora cuenta?", "Hasta las 0:00 del día elegido, con la hora de tu móvil u ordenador."),
    ]
    cuerpo = f"""<h1>¿Cuánto falta para…?</h1>
<p class="lead">Cuentas atrás en directo para Navidad, Reyes, Semana Santa, las vacaciones del cole, el próximo festivo de tu municipio o lo que tú quieras: tu cumpleaños, tu boda o tus vacaciones.</p>
<section><h2>Lo próximo</h2>{tarjetas_cuenta(lista[:12])}</section>
<section id="tu-cuenta"><h2>Tu cuenta atrás</h2>
<form class="calc" id="form-cuenta" onsubmit="return false">
<div class="fila"><div class="campo"><label for="c-nombre">¿Para qué?</label><input id="c-nombre" type="text" maxlength="60" placeholder="Mi cumpleaños, la boda, las vacaciones…"></div>
<div class="campo"><label for="c-fecha">Fecha</label><input id="c-fecha" type="date"></div></div>
<label class="check"><input id="c-anual" type="checkbox"> Se repite cada año (cumpleaños, aniversario…)</label>
<p><button class="boton-imprimir" id="c-crear" type="button">Crear cuenta atrás</button></p>
<div id="c-resultado" aria-live="polite"></div></form></section>
<section id="proximo-festivo"><h2>¿Cuánto falta para el próximo festivo en tu municipio?</h2>
<form class="calc" onsubmit="return false"><div class="campo"><label for="municipio">Municipio</label>
<input id="municipio" type="search" autocomplete="off" placeholder="Escribe tu municipio"><ul id="sug-municipio" class="sugerencias"></ul></div><div id="m-resultado" aria-live="polite"></div></form></section>
<section><h2>Todas las cuentas atrás</h2>{secciones}</section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    return pagina("/cuanto-falta/", "¿Cuánto falta para Navidad, Reyes o el próximo festivo?",
                  "Cuántos días faltan para Navidad, Nochevieja, Reyes, Semana Santa, las vacaciones del cole o el próximo festivo de tu municipio, y crea tu propia cuenta atrás.",
                  cuerpo, [("Cuánto falta", None)], [faq_ld(preguntas)],
                  scripts=f'<script src="/assets/cuenta.js?v={VERSION}" defer></script>')


TEXTOS_CUENTA = json.loads((RAIZ / "data" / "cuanto_falta_textos.json").read_text(encoding="utf-8"))
NAVIDENAS = {"nochebuena", "navidad", "nochevieja", "ano-nuevo", "reyes", "loteria-de-navidad", "loteria-del-nino"}


def fechas_senaladas():
    """slug -> (nombre, próxima fecha, fechas siguientes, explicación). Desde el 23 nov 2026 vuelven a vivir aquí
    (antes estaban en cuantosdiasfaltan.es, que redirige a estas páginas)."""
    res = {s: (n, *proxima(s, HOY), texto) for s, (n, _, _, texto) in EVENTOS.items()}
    cambios = proximo_cambio_de_hora(HOY)
    if cambios:
        res["cambio-de-hora"] = ("el cambio de hora", cambios[0][0], [c[0] for c in cambios[1:5]],
                                 "En España la hora cambia dos veces al año: el último domingo de marzo se adelanta (a las 2:00 pasan a ser las 3:00) "
                                 "y el último domingo de octubre se atrasa (a las 3:00 vuelven a ser las 2:00).")
    return res


def pagina_cuenta_fecha(slug, info, datos, esc, idx):
    nombre, d, siguientes, explicacion = info
    t_nom = titulo_evento(nombre)
    n = (d - HOY).days
    cuando = f"{DIAS[d.weekday()]} {fecha_larga(d, False)} de {d.year}"
    lead = (f"¡Es hoy! Hoy, {cuando}, es {nombre}." if n == 0 else
            f"Falta 1 día para {nombre}: mañana, {cuando}." if n == 1 else f"Faltan {n} días para {nombre}: el {cuando}.")
    # ¿es festivo ese día? (con los mismos datos que el resto de la web)
    festivo = ""
    if d.year in idx:
        donde = idx[d.year].get(d.isoformat())
        si, texto = respuesta_dia(datos, d.year, d, donde)
        festivo = (f'<section><h2>¿Es festivo el {fecha_larga(d, False)}?</h2><p>{texto}</p>'
                   f'<p><a href="{ruta_dia(d)}">Mira en qué comunidades y municipios es festivo el {fecha_larga(d, False)}</a>.</p></section>')
    textos = TEXTOS_CUENTA.get(slug) or [escape(explicacion)]
    proximos = "".join(f"<li>{DIAS[x.weekday()]} {fecha_larga(x, False)} de {x.year}</li>" for x in siguientes)
    extra = []
    if slug in NAVIDENAS:
        extra.append('<a href="/cuanto-falta/vacaciones-de-navidad/">Cuánto falta para las vacaciones de Navidad del cole</a>')
    extra += [f'<a href="/puentes-{d.year}/">Puentes de {d.year}</a>' if d.year in ANIOS else "",
              f'<a href="/calendario-laboral-{d.year}/">Calendario laboral {d.year}</a>' if d.year in ANIOS else ""]
    extra = [x for x in extra if x]
    preguntas = [(f"¿Cuánto falta para {nombre}?", lead),
                 (f"¿Qué día cae {nombre} en {d.year}?", f"En {d.year}, {nombre} es el {cuando}."
                  + (f" En {siguientes[0].year} será el {DIAS[siguientes[0].weekday()]} {fecha_larga(siguientes[0], False)}." if siguientes else ""))]
    cuerpo = f"""<h1>¿Cuánto falta para {escape(nombre)}?</h1>
<p class="lead">{escape(lead)}</p>
{caja_cuenta(d, f"Cuenta atrás hasta las 0:00 del {cuando}, con la hora de tu dispositivo.")}
{festivo}
<section><h2>Sobre {escape(nombre)}</h2>{''.join(f'<p>{p}</p>' for p in textos)}</section>
{f'<section><h2>Los próximos años</h2><ul class="lista-municipios">{proximos}</ul></section>' if proximos else ''}
{f'<p class="acciones">{" · ".join(extra)}</p>' if extra else ''}
<section><h2>Otras cuentas atrás</h2>{tarjetas_cuenta([x for x in proximas_cuentas(datos, esc) if x[2] != f"/cuanto-falta/{slug}/"][:8])}</section>
<section><h2>Preguntas frecuentes</h2><div class="faq">{faq_html(preguntas)}</div></section>"""
    titulo = f"¿Cuánto falta para {nombre} {d.year}? Cuenta atrás"
    if len(titulo) > 65:
        titulo = f"¿Cuánto falta para {nombre} {d.year}?"
    desc = f"{lead} Cuenta atrás en directo" + (", y dónde es festivo ese día." if festivo else ".")
    return pagina(f"/cuanto-falta/{slug}/", titulo, desc, cuerpo, [("Cuánto falta", "/cuanto-falta/"), (t_nom, None)], [faq_ld(preguntas)],
                  scripts=f'<script src="/assets/cuenta.js?v={VERSION}" defer></script>')


def generar_cuentas(datos, esc, idx):
    rutas = ["/cuanto-falta/"]
    guardar("/cuanto-falta/", pagina_cuanto_falta(datos, esc))
    for slug, info in fechas_senaladas().items():
        guardar(f"/cuanto-falta/{slug}/", pagina_cuenta_fecha(slug, info, datos, esc, idx))
        rutas.append(f"/cuanto-falta/{slug}/")
    if esc:
        for slug in COLE:
            guardar(f"/cuanto-falta/{slug}/", pagina_cuenta_cole(slug, datos, esc))
            rutas.append(f"/cuanto-falta/{slug}/")
    return rutas


def datos_provincias(datos, info):
    """Un JSON por provincia para la calculadora: festivos de cada municipio y año."""
    (WEB / "datos").mkdir(exist_ok=True)
    for codp, (_, ccaa) in PROVINCIAS.items():
        salida = {"anios": ANIOS, "comunidad": {}, "comunes": {}, "locales": {}}
        for anio in ANIOS:
            d = datos[anio]
            salida["comunidad"][anio] = [[x["f"], x["n"], x["t"][0]] for x in d["nacionales_autonomicos"][ccaa]]
            salida["comunes"][anio] = [[x["f"], x["n"] or "Fiesta local"] for x in d.get("comunes", {}).get(codp, [])]
            salida["locales"][anio] = {c: [[x["f"], x["n"] or "Fiesta local"] for x in v] for c, v in d["locales"].items() if c[:2] == codp}
        (WEB / "datos" / f"{codp}.json").write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def lista_comunidades():
    return '<ul class="lista-municipios">' + "".join(f'<li><a href="/comunidad/{c}/">{escape(n)}</a></li>' for c, (n, _) in
                                                       sorted(COMUNIDADES.items(), key=lambda x: x[1][0])) + "</ul>"


def portada(datos):
    anio_sig = max(ANIOS)
    d_sig = datos[anio_sig]["nacionales_autonomicos"]
    comunes_sig = set.intersection(*[{x["f"] for x in l} for l in d_sig.values()])
    nacionales = [x for x in d_sig["madrid"] if x["f"] in comunes_sig]
    # Festivos comunes a toda España de todos los años, para la cuenta atrás y las hojas de calendario
    todos = []
    for a in ANIOS:
        da = datos[a]["nacionales_autonomicos"]
        com = set.intersection(*[{x["f"] for x in l} for l in da.values()])
        todos += [[x["f"], x["n"]] for x in da["madrid"] if x["f"] in com]
    proximos = [x for x in todos if x[0] >= HOY.isoformat()][:4]
    hojas = "".join(
        f'<li class="hoja"><span class="hoja-mes">{MESES[int(f[5:7]) - 1][:3]}</span><b>{int(f[8:])}</b>'
        f'<span class="hoja-dia">{DIAS[dt.date.fromisoformat(f).weekday()]}</span><small>{escape(n)}</small></li>' for f, n in proximos)
    populares = ["28079", "08019", "46250", "41091", "50297", "29067", "30030", "03065", "03014", "48020", "28065", "14021", "47186", "36057", "33024", "26089"]
    chips = "".join(f'<li><a href="{INFO[c]["url"]}">{escape(INFO[c]["nombre"].split(" / ")[-1])}</a></li>' for c in populares if c in INFO)
    tarjetas_ccaa = "".join(
        f'<li><a href="/comunidad/{c}/"><b>{escape(n)}</b><span>{len(d_sig[c])} festivos en {anio_sig}</span></a></li>'
        for c, (n, _) in sorted(COMUNIDADES.items(), key=lambda x: x[1][0]))
    n_primero = f"{len(datos[min(ANIOS)]['locales']):,}".replace(",", ".")
    n_ultimo = f"{len(datos[anio_sig]['locales']):,}".replace(",", ".")
    embebido = {"municipio": "España", "festivos": {anio_sig: [[x["f"], x["n"], "n"] for x in nacionales]}, "locales": [], "proximos": todos}
    cuerpo = f"""<section class="portada">
<div class="portada-texto">
<h1>Los festivos de tu municipio</h1>
<p class="lead">Fiestas locales, autonómicas y nacionales de los más de 8.000 municipios de España, con los puentes y el próximo festivo. Sacadas del BOE y de los boletines oficiales de cada comunidad.</p>
<form class="buscador" role="search" action="/" onsubmit="return false"><label for="q" class="oculto">Municipio</label>
<input id="q" type="search" placeholder="Busca tu municipio: Getafe, Elche, Reus…" autocomplete="off"><ul id="sugerencias" class="sugerencias"></ul></form>
<ul class="chips">{chips}</ul>
</div>
<div class="hoy-portada" id="hoy-portada"><span class="etq">Hoy es</span><b id="hoy-fecha">{fecha_larga(HOY)}</b>
<span class="etq">Próximo festivo en toda España</span><b id="prox-fecha">{fecha_larga(proximos[0][0]) if proximos else ''}</b>
<span id="prox-nombre">{escape(proximos[0][1]) if proximos else ''}</span><span class="cuenta" id="prox-cuenta"></span></div>
</section>
<section><h2>Próximos festivos nacionales</h2><ul class="hojas">{hojas}</ul></section>
<section class="accesos">
<a class="acceso" href="/calendario-laboral-{anio_sig}/"><span class="ico">📅</span><b>Calendario laboral {anio_sig}</b><span>Todos los festivos de España y qué se celebra en cada comunidad.</span></a>
<a class="acceso" href="/puentes-{anio_sig}/"><span class="ico">🌉</span><b>Puentes {anio_sig}</b><span>Qué días pedir de vacaciones para encadenar más días libres.</span></a>
<a class="acceso" href="/cuanto-falta/"><span class="ico">⏳</span><b>¿Cuánto falta?</b><span>Cuenta atrás para las vacaciones del cole, el próximo festivo o lo que tú quieras.</span></a>
<a class="acceso" href="/es-festivo/"><span class="ico">❓</span><b>¿Es festivo hoy?</b><span>Si hoy o mañana es festivo y dónde es festivo cualquier día del año.</span></a>
<a class="acceso" href="/calendario-escolar/"><span class="ico">🎒</span><b>Calendario escolar</b><span>Cuándo empiezan las clases y las vacaciones de Navidad y Semana Santa en cada comunidad.</span></a>
<a class="acceso" href="/planificador-vacaciones/"><span class="ico">🏖️</span><b>Planificador de vacaciones</b><span>Qué días pedir en tu municipio para tener más días libres con tus días de vacaciones.</span></a>
<a class="acceso" href="/calendario-laboral-para-imprimir/"><span class="ico">🖨️</span><b>Calendario para imprimir</b><span>El año entero en una hoja A4, con las fiestas de tu pueblo. En PDF.</span></a>
<a class="acceso" href="/calculadora-dias-laborables/"><span class="ico">🧮</span><b>Días laborables</b><span>Cuenta días laborables o hábiles con los festivos de tu municipio.</span></a>
</section>
<section><h2>{anio_sig} de un vistazo</h2>
<p>Los {len(nacionales)} festivos nacionales que se celebran en toda España. Busca tu municipio para ver también los de tu comunidad y tus fiestas locales.</p>
<div class="calendario" data-anio="{anio_sig}"></div></section>
<section id="comunidades"><h2>Festivos por comunidad autónoma</h2><ul class="tarjetas-ccaa">{tarjetas_ccaa}</ul></section>
<section><h2>Guías: dudas frecuentes sobre festivos</h2>
<ul class="guias">
<li><a href="/guias/festivo-en-domingo/"><strong>¿Qué pasa si un festivo cae en domingo?</strong><span>Cuándo se pasa al lunes y qué comunidades lo aplican.</span></a></li>
<li><a href="/guias/trabajar-en-festivo/"><strong>¿Cuánto se cobra por trabajar un festivo?</strong><span>El mínimo legal, un ejemplo y qué revisar en tu convenio.</span></a></li>
<li><a href="/guias/como-se-fijan-los-festivos/"><strong>¿Cómo se deciden los festivos?</strong><span>Nacionales, autonómicos y locales: quién decide cada uno.</span></a></li>
<li><a href="/guias/dias-laborables-{anio_sig}/"><strong>Días laborables de {anio_sig}</strong><span>Cuántos días de trabajo tiene el año en cada comunidad.</span></a></li>
</ul><p><a href="/guias/">Ver todas las guías →</a></p></section>
<section class="contenido"><h2>Datos oficiales, municipio a municipio</h2>
<p>Recogemos las fiestas de las publicaciones oficiales: la relación de fiestas laborales que publica cada año el BOE y las resoluciones de fiestas locales de cada comunidad autónoma y provincia. Ahora mismo tenemos las fiestas locales de {n_primero} municipios para {min(ANIOS)}{f' y de {n_ultimo} para {anio_sig}, a medida que las comunidades las publican' if anio_sig != min(ANIOS) else ''}.</p>
<p>Cada página de municipio enlaza el boletín del que salen sus fechas y nunca ponemos una fecha que no esté publicada. Te contamos cómo lo hacemos en <a href="/sobre-los-datos/">de dónde salen los datos</a>.</p></section>
<section class="faq"><h2>Preguntas frecuentes</h2>{faq_html(PREGUNTAS_PORTADA)}</section>
<section class="contenido"><h2>¿Cuántos festivos hay al año?</h2>
<p>En España hay como máximo 14 fiestas laborales al año: 12 las fija el Estado y cada comunidad autónoma, que puede cambiar algunas fiestas nacionales por otras propias, y 2 son locales, elegidas por cada ayuntamiento. Por eso los festivos cambian de un municipio a otro aunque estén en la misma provincia.</p>
<p>El calendario nacional y autonómico se publica en el BOE en otoño del año anterior. Las fiestas locales las publica cada comunidad en su boletín oficial, normalmente entre el verano y el final del año anterior.</p></section>
<script type="application/json" id="datos-festivos">{json.dumps(embebido, ensure_ascii=False, separators=(",", ":"))}</script>"""
    return pagina("/", f"Festivos de tu municipio {min(ANIOS)} y {max(ANIOS)}: calendario laboral de España",
                  "Busca tu municipio y consulta sus festivos locales, autonómicos y nacionales, los puentes y el próximo festivo. Datos del BOE y de los boletines oficiales.",
                  cuerpo, extra_ld=[faq_ld(PREGUNTAS_PORTADA)], scripts="")


PREGUNTAS_PORTADA = [
    ("¿Cuántos días festivos hay al año en España?",
     "Como máximo 14: doce nacionales y autonómicos y dos locales de cada municipio (artículo 37.2 del Estatuto de los Trabajadores). "
     "Por eso los festivos cambian de un pueblo a otro aunque estén en la misma provincia."),
    ("¿Dónde se publican las fiestas locales de mi municipio?",
     "En el boletín oficial de tu comunidad autónoma o de tu provincia, normalmente entre el verano y el final del año anterior. "
     "En la página de cada municipio enlazamos la publicación de la que salen sus fechas."),
    ("¿Qué pasa si un festivo cae en domingo?",
     "Para las fiestas nacionales, el descanso pasa al lunes siguiente, salvo que la comunidad autónoma lo cambie por otra fiesta propia. "
     "Lo explicamos en la guía <a href=\"/guias/festivo-en-domingo/\">festivo en domingo</a>."),
]


def legales():
    t = TITULAR
    sobre = f"""<h1>De dónde salen los datos</h1><div class="contenido">
<p>festivosde.es recoge los días festivos de cada municipio de España de las publicaciones oficiales:</p>
<ul><li><strong>Fiestas nacionales y autonómicas:</strong> la resolución anual de la Dirección General de Trabajo con la relación de fiestas laborales, publicada en el Boletín Oficial del Estado (BOE).</li>
<li><strong>Fiestas locales:</strong> las resoluciones u órdenes de cada comunidad autónoma con las dos fiestas locales de cada municipio, publicadas en su boletín oficial. Cuando una comunidad publica correcciones, se aplican.</li></ul>
<p>Cada página enlaza la publicación oficial de la que salen sus fechas. Si las fiestas locales de un municipio todavía no se han publicado, lo indicamos: nunca ponemos una fecha que no esté en un boletín oficial.</p>
<p>En algunas comunidades hay además fiestas de una isla o de un territorio concreto (por ejemplo, en Canarias); las indicamos con la nota del BOE.</p>
<p>Los datos se actualizan automáticamente cuando se publican nuevas resoluciones. Si encuentras un error, escríbenos a {t['email']}.</p></div>"""
    aviso = f"""<h1>Aviso legal</h1><div class="contenido">
<h2>Datos identificativos</h2>
<p>En cumplimiento de la Ley 34/2002 (LSSI-CE), se informa de los datos del titular de este sitio web:</p>
<p>Titular: {t['nombre']}<br>NIF: {t['nif']}<br>Domicilio: {t['domicilio']}<br>Correo electrónico: {t['email']}<br>Sitio web: {DOMINIO}</p>
<h2>Objeto y condiciones de uso</h2>
<p>festivosde.es ofrece de forma gratuita información sobre los días festivos de los municipios de España a partir de publicaciones oficiales. El acceso es libre y no requiere registro.</p>
<h2>Responsabilidad</h2>
<p>La información se muestra con fines informativos. Aunque se toma de los boletines oficiales, puede haber cambios o correcciones posteriores: para cuestiones laborales o legales, consulta siempre la publicación oficial enlazada. El titular no se hace responsable del contenido de sitios externos enlazados.</p>
<h2>Propiedad intelectual</h2>
<p>El diseño, los textos y el código de este sitio son del titular. Las publicaciones oficiales se citan y enlazan como fuente.</p>
<h2>Legislación aplicable</h2><p>Estas condiciones se rigen por la legislación española.</p></div>"""
    privacidad = f"""<h1>Política de privacidad</h1><div class="contenido">
<h2>Responsable</h2><p>{t['nombre']} ({t['email']}).</p>
<h2>Qué datos tratamos</h2>
<p>Esta web no tiene formularios de registro. Lo que escribes en el buscador se procesa en tu propio navegador y no se envía ni se guarda en ningún servidor. El archivo de calendario se genera también en tu navegador.</p>
<p>El proveedor de alojamiento (Cloudflare) puede registrar datos técnicos de la conexión, como la dirección IP, por motivos de seguridad y funcionamiento del servicio, y ofrece estadísticas de visitas sin cookies.</p>
<h2>Publicidad y cookies</h2>
<p>Esta web se financia con publicidad de Google AdSense, un servicio de Google Ireland Limited. Google, como proveedor externo, utiliza cookies para mostrar anuncios, medir su rendimiento y, si lo aceptas, personalizarlos según tus visitas a esta y otras webs.</p>
<p>La primera vez que entras se muestra el mensaje de consentimiento de Google, donde puedes aceptar, rechazar o elegir qué finalidades permites. Base legal: tu consentimiento. Mientras no lo des, no se usan cookies de publicidad. Puedes cambiar tu elección con el enlace «Configurar cookies» del pie de página.</p>
<p>Más información: <a href="https://policies.google.com/technologies/ads?hl=es" rel="noopener">cómo usa Google las cookies en la publicidad</a>.</p>
<h2>Destinatarios</h2>
<p>No cedemos datos a terceros salvo obligación legal. Google y Cloudflare pueden tratar datos como proveedores del servicio; algunos pueden estar fuera del Espacio Económico Europeo, con las garantías previstas en el RGPD.</p>
<h2>Tus derechos</h2>
<p>Puedes ejercer tus derechos de acceso, rectificación, supresión y demás escribiendo a {t['email']}. También puedes reclamar ante la Agencia Española de Protección de Datos (www.aepd.es).</p></div>"""
    nosotros = f"""<h1>Sobre nosotros</h1><div class="contenido">
<p>festivosde.es es un proyecto independiente que responde a una pregunta muy concreta: <strong>¿qué días son festivos en mi municipio?</strong></p>
<p>Las fiestas de cada pueblo y ciudad se publican cada año en el BOE y en los boletines oficiales de las comunidades autónomas, repartidas en resoluciones largas y difíciles de consultar. Aquí las reunimos por municipio, junto con los puentes, el calendario escolar de cada comunidad y herramientas para calcular días laborables o planificar las vacaciones.</p>
<h2>Cómo trabajamos</h2>
<ul>
<li>Solo usamos publicaciones oficiales: el BOE para las fiestas nacionales y autonómicas, y los boletines de cada comunidad o provincia para las fiestas locales y el calendario escolar. Cada página enlaza su fuente.</li>
<li>Un programa revisa los boletines y actualiza la web cuando se publican fiestas nuevas o correcciones.</li>
<li>Si las fiestas de un municipio aún no se han publicado, lo decimos: nunca ponemos una fecha que no esté en un boletín oficial. Más detalles en <a href="/sobre-los-datos/">de dónde salen los datos</a>.</li>
</ul>
<h2>Contacto</h2>
<p>¿Has visto un error o falta tu municipio? Escríbenos desde la página de <a href="/contacto/">contacto</a>.</p></div>"""
    contacto = f"""<h1>Contacto</h1><div class="contenido">
<p>¿Has encontrado un error, falta alguna fiesta de tu municipio o quieres proponer una mejora? Escríbenos a <a href="mailto:{t['email']}">{t['email']}</a> y te responderemos lo antes posible.</p>
<p>Si nos avisas de una fecha que crees que está mal, indica el municipio y el año y, si puedes, el boletín donde la has visto. Revisamos cada aviso con la publicación oficial.</p>
<h2>Antes de escribir</h2>
<ul>
<li><strong>¿Faltan las fiestas locales del año que viene?</strong> Cada comunidad publica las de sus municipios entre octubre y enero; las añadimos en cuanto salen en su boletín. En <a href="/sobre-los-datos/">de dónde salen los datos</a> está el estado de cada comunidad.</li>
<li><strong>¿Dudas sobre si te toca trabajar o cobrar más un festivo?</strong> Lo explicamos, con la ley citada, en las <a href="/guias/">guías</a>.</li>
<li><strong>¿Tu empresa tiene otro calendario?</strong> Los convenios colectivos pueden añadir días libres; aquí solo aparecen los festivos oficiales.</li>
</ul></div>"""
    guardar("/sobre-nosotros/", pagina("/sobre-nosotros/", "Sobre nosotros | festivosde.es",
                                       "Qué es festivosde.es, de dónde salen sus datos y cómo trabajamos.", nosotros, [("Sobre nosotros", None)]))
    guardar("/contacto/", pagina("/contacto/", "Contacto | festivosde.es",
                                 "Cómo contactar con festivosde.es para avisar de un error o proponer una mejora.", contacto, [("Contacto", None)]))
    guardar("/sobre-los-datos/", pagina("/sobre-los-datos/", "De dónde salen los datos de festivos | festivosde.es",
                                        "Los festivos de cada municipio salen del BOE y de los boletines oficiales de cada comunidad autónoma.",
                                        sobre, [("Sobre los datos", None)]))
    guardar("/aviso-legal/", pagina("/aviso-legal/", "Aviso legal | festivosde.es", "Aviso legal y datos del titular de festivosde.es.", aviso, [("Aviso legal", None)]))
    guardar("/privacidad/", pagina("/privacidad/", "Política de privacidad | festivosde.es", "Política de privacidad y cookies de festivosde.es.", privacidad, [("Privacidad", None)]))
    guardar("/404.html", pagina("/404.html", "Página no encontrada", "Esta página no existe.",
                                '<h1>Página no encontrada</h1><p>Busca tu municipio desde la <a href="/">portada</a>.</p>', indexable=False))
    return ["/sobre-nosotros/", "/contacto/", "/sobre-los-datos/", "/aviso-legal/", "/privacidad/"]


# ---------------------------------------------------------------- main

def main():
    global ANIOS, RUTAS_PROV, INFO
    datos = cargar()
    ANIOS = sorted(datos)
    muni = municipios()
    if len(muni) < 8000:
        sys.exit(f"ERROR: solo {len(muni)} municipios. No se publica.")

    # Rutas: /<slug>/ y, si el nombre se repite o choca con una ruta reservada, /<slug>-<provincia>/
    RUTAS_PROV = {p: f"/provincia/{slug(n)}/" for p, (n, _) in PROVINCIAS.items()}
    cuenta = {}
    for cod, nom in muni.items():
        cuenta[slug(corto(nom))] = cuenta.get(slug(corto(nom)), 0) + 1
    info = {}
    for cod, nom in muni.items():
        s = slug(corto(nom))
        if cuenta[s] > 1 or s in RESERVADOS or s.startswith(("calendario-laboral", "puentes-")):
            s = f"{s}-{slug(PROVINCIAS[cod[:2]][0])}"
        info[cod] = {"nombre": bonito(nom), "nombre_ine": nom, "url": f"/{s}/"}
    assert len({m["url"] for m in info.values()}) == len(info), "rutas repetidas"
    INFO = info

    if WEB.exists():
        shutil.rmtree(WEB)
    (WEB / "assets").mkdir(parents=True)
    for f in ("style.css", "app.js", "calculadora.js", "imprimible.js", "planificador.js", "cuenta.js"):
        shutil.copy(PLANTILLA / f, WEB / "assets" / f)
    for f in ("og.png", "favicon.svg", "favicon.ico", "apple-touch-icon.png"):
        if (PLANTILLA / f).exists():
            shutil.copy(PLANTILLA / f, WEB / f)

    rutas_sitemap = ["/"]
    por_prov = {}
    for cod, m in sorted(info.items(), key=lambda x: x[1]["nombre"]):
        por_prov.setdefault(cod[:2], []).append((cod, m))
    indexables = 0
    for codp, lista in por_prov.items():
        for i, (cod, m) in enumerate(lista):
            vecinos = [v for _, v in lista[max(0, i - 6):i + 7] if v is not m][:12]
            html = pagina_municipio(datos, cod, m, vecinos)
            guardar(m["url"], html)
            if 'name="robots" content="noindex"' not in html:
                rutas_sitemap.append(m["url"])
                indexables += 1
        html = pagina_provincia(datos, codp, lista)
        guardar(RUTAS_PROV[codp], html)
        if 'content="noindex"' not in html:
            rutas_sitemap.append(RUTAS_PROV[codp])
    for ccaa in COMUNIDADES:
        provs = sorted((p for p, (_, c) in PROVINCIAS.items() if c == ccaa), key=lambda p: PROVINCIAS[p][0])
        guardar(f"/comunidad/{ccaa}/", pagina_comunidad(datos, ccaa, provs))
        rutas_sitemap.append(f"/comunidad/{ccaa}/")
    for anio in ANIOS:
        guardar(f"/calendario-laboral-{anio}/", pagina_espana(datos, anio))
        guardar(f"/puentes-{anio}/", pagina_puentes(datos, anio))
        guardar(f"/puente-de-diciembre-{anio}/", pagina_puente_diciembre(datos, anio))
        rutas_sitemap += [f"/calendario-laboral-{anio}/", f"/puentes-{anio}/", f"/puente-de-diciembre-{anio}/"]
    guardar("/calculadora-dias-laborables/", pagina_calculadora(datos))
    rutas_sitemap.append("/calculadora-dias-laborables/")
    guardar("/calendario-laboral-para-imprimir/", pagina_imprimible(datos))
    rutas_sitemap.append("/calendario-laboral-para-imprimir/")
    guardar("/planificador-vacaciones/", pagina_planificador(datos))
    rutas_sitemap.append("/planificador-vacaciones/")
    esc = cargar_escolar()
    if esc:
        guardar("/calendario-escolar/", pagina_escolar_indice(esc))
        rutas_sitemap.append("/calendario-escolar/")
        for ccaa in sorted({t["ccaa"] for t in esc["territorios"]}):
            guardar(f"/calendario-escolar/{ccaa}/", pagina_escolar_ccaa(esc, ccaa, datos))
            rutas_sitemap.append(f"/calendario-escolar/{ccaa}/")
    idx = {a: indice_fechas(datos, a) for a in ANIOS}
    guardar("/es-festivo/", pagina_es_festivo(datos, idx))
    rutas_sitemap.append("/es-festivo/")
    guardar("/provincias-de-espana/", pagina_provincias_espana())
    rutas_sitemap.append("/provincias-de-espana/")
    rutas_sitemap += generar_cuentas(datos, cargar_escolar(), idx)
    import eclipse_web  # noqa: E402  (eclipse total del 2 de agosto de 2027: /eclipse-2027/…)
    rutas_sitemap += eclipse_web.generar(sys.modules[__name__], info)
    for mes in range(1, 13):
        for dia in range(1, 32):
            try:
                dt.date(2027, mes, dia)  # año no bisiesto: sin 29 de febrero
            except ValueError:
                continue
            html = pagina_dia(datos, idx, mes, dia)
            guardar(f"/es-festivo/{dia}-de-{MESES[mes - 1]}/", html)
            rutas_sitemap.append(f"/es-festivo/{dia}-de-{MESES[mes - 1]}/")
    import guias  # noqa: E402  (guías con base legal: /guias/…)
    rutas_sitemap += guias.generar(datos, ANIOS, COMUNIDADES, pagina, guardar, faq_html, faq_ld, de)
    datos_provincias(datos, info)
    guardar("/", portada(datos))
    rutas_sitemap += legales()
    cfg = json.loads((DATA.parent / "fuentes.json").read_text(encoding="utf-8"))
    guias.sobre_datos(datos, ANIOS, COMUNIDADES, PROVINCIAS, cfg, municipios(), pagina, guardar)  # sustituye a la versión breve

    # Índice del buscador: [nombre para buscar, nombre visible, ruta, provincia]
    indice = [[re.sub(r"[^a-z0-9ñ/ ]", " ", m["nombre"].lower()), m["nombre"], m["url"], PROVINCIAS[c[:2]][0], c] for c, m in info.items()]
    (WEB / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    hoy = HOY.isoformat()
    (WEB / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"<url><loc>{DOMINIO}{r}</loc><lastmod>{hoy}</lastmod></url>\n" for r in rutas_sitemap)
                                     + "</urlset>\n", encoding="utf-8")
    (WEB / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {DOMINIO}/sitemap.xml\n", encoding="utf-8")
    (WEB / f"{INDEXNOW}.txt").write_text(INDEXNOW + "\n", encoding="utf-8")  # clave de IndexNow (Bing, Yandex…)
    (WEB / "ads.txt").write_text(f"google.com, {ADSENSE.replace('ca-', '')}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")
    print(f"Web generada: {len(info)} municipios ({indexables} con fiestas locales, indexables), "
          f"{len(por_prov)} provincias, {len(COMUNIDADES)} comunidades, años {ANIOS}.")


ANIOS = []
RUTAS_PROV = {}
INFO = {}

if __name__ == "__main__":
    main()
