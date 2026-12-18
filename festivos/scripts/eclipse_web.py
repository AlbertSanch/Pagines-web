"""Páginas del eclipse total de Sol del 2 de agosto de 2027 en festivosde.es.

Lee festivos/data/eclipses.json (lo calcula scripts/eclipses.py) y crea:
  /eclipse-2027/               qué es, dónde será total, horas en las capitales, seguridad y buscador
  /eclipse-2027/<municipio>/   hora, cuánto se tapa el Sol, duración de la totalidad y altura del Sol en cada municipio
Solo son indexables los municipios donde el eclipse es total y los de 10.000 habitantes o más: el resto existe para el
buscador, con noindex, para no llenar Google de páginas casi iguales.

Se llama desde generar_web.py: eclipse_web.generar(g, info) con g el propio módulo generar_web.
"""
import datetime as dt
import json
import math
from html import escape
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FECHA = "2027-08-02"
RUTA = "/eclipse-2027/"
MIN_HAB = 10000
CANARIAS = ("35", "38")
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def cargar():
    ruta = RAIZ / "data" / "eclipses.json"
    if not ruta.exists():
        return None
    return json.loads(ruta.read_text(encoding="utf-8"))


def poblacion():
    """Habitantes de cada municipio (INE, padrón que usa rentamedia). Vacío si no está el fichero."""
    ruta = RAIZ.parent / "rentamedia" / "data" / "mun_demografia.json"
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        i = d["indicadores"].index("Población")
        return {c: next((v for v in reversed(f[i]) if v), 0) for c, f in d["datos"].items()}
    except (OSError, KeyError, ValueError):
        return {}


def hora(iso, cod):
    """Hora oficial en España (verano: península UTC+2, Canarias UTC+1; invierno, una menos)."""
    t = dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")
    verano = t.month in (4, 5, 6, 7, 8, 9)
    return t + dt.timedelta(hours=(1 if verano else 0) + (0 if cod[:2] in CANARIAS else 1))


def hm(iso, cod, seg=False):
    return hora(iso, cod).strftime("%H:%M:%S" if seg else "%H:%M")


def dur(s):
    m, s = divmod(int(s), 60)
    return f"{m} min {s} s" if m else f"{s} s"


def dur_larga(s):
    h, m = divmod(round(s / 60), 60)
    return f"{h} h {m} min" if h else f"{m} min"


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def dibujo(r, total):
    """El Sol en el máximo, con la Luna encima (dibujo aproximado: la Luna se ve un 3 % mayor que el Sol)."""
    k = 1.03
    d = max(0.0, 1 + k - 2 * r["mag"]) if not total else 0.0
    cx = 100 + d * 46 * 0.75
    cy = 100 - d * 46 * 0.66
    corona = '<circle cx="100" cy="100" r="70" fill="url(#corona)"/>' if total else ""
    pie = "Totalidad: la Luna tapa todo el Sol y se ve la corona" if total else "En el máximo, la Luna tapa el {:.0f} % del Sol".format(r["tapado"])
    return (f'<figure class="eclipse-dibujo"><svg viewBox="0 0 200 200" role="img" aria-label="Así se verá el Sol en el máximo">'
            '<defs><radialGradient id="corona"><stop offset="60%" stop-color="#fff8d6"/><stop offset="100%" stop-color="#fff8d600"/></radialGradient></defs>'
            f'<rect width="200" height="200" rx="16" fill="{"#0b1026" if total else "#7fb3e6"}"/>{corona}'
            f'<circle cx="100" cy="100" r="46" fill="#ffcf33"/><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{46 * k:.1f}" fill="#1b1b2f"/></svg>'
            f'<figcaption>{pie}. Dibujo aproximado.</figcaption></figure>')


def mapa(E, coords, info):
    """Un punto por municipio coloreado por la parte del Sol tapada; en negro, donde es total. Canarias en un recuadro."""
    import math as m
    escalas = [(97, "#3b1f5c"), (92, "#7a2e8a"), (87, "#c2448a"), (82, "#ee6b5e"), (77, "#f8a64b"), (0, "#fcd86b")]
    capas = {c: [] for _, c in escalas}
    capas["#000"] = []
    for cod, r in E.items():
        if cod not in coords or cod not in info:
            continue
        lat, lon = coords[cod]
        if cod[:2] in CANARIAS:
            x, y = 22 + (lon + 18.3) * 44 * m.cos(m.radians(28.3)), 545 + (29.5 - lat) * 44
        else:
            x, y = (lon + 9.6) * 60 * m.cos(m.radians(40)), (44.0 - lat) * 60
        color = "#000" if "dur" in r else next(c for umbral, c in escalas if r["tapado"] >= umbral)
        capas[color].append(f"M{x:.0f} {y:.0f}h0")
    trazos = "".join(f'<path d="{"".join(v)}" stroke="{c}" stroke-width="{5 if c == "#000" else 3.4}" stroke-linecap="round"/>' for c, v in capas.items() if v)
    leyenda = "".join(f'<li><i style="background:{c}"></i>{"total" if c == "#000" else ("más del " + str(u) + " %" if u else "menos del 77 %")}</li>'
                      for u, c in [(None, "#000")] + escalas)
    return (f'<figure class="mapa-eclipse"><svg viewBox="0 0 700 640" role="img" aria-label="Mapa de España con la parte del Sol tapada en cada municipio el 2 de agosto de 2027">'
            '<rect x="10" y="530" width="215" height="100" rx="10" fill="none" stroke="#c9bfae"/>'
            f'{trazos}</svg><figcaption>Parte del Sol que tapará la Luna en el máximo, municipio a municipio. Canarias, en el recuadro.</figcaption>'
            f'<ul class="leyenda-eclipse">{leyenda}</ul></figure>')


AVISO = ('<div class="aviso-seguridad"><strong>⚠️ Nunca mires al Sol sin protección</strong>, ni con gafas de sol normales, radiografías o cristales ahumados: '
         'puede dañar la vista para siempre. Usa gafas de eclipse homologadas (norma ISO 12312-2) o un proyector casero. '
         'Solo durante la totalidad, en la franja donde el eclipse es total, se puede mirar sin gafas, y hay que volver a ponérselas en cuanto reaparece el Sol.</div>')


def generar(g, info):
    """Crea las páginas y devuelve las rutas indexables para el sitemap."""
    datos = cargar()
    if not datos or FECHA not in datos["eclipses"]:
        return []
    E = datos["eclipses"][FECHA]["municipios"]
    coords = json.loads((RAIZ / "data" / "municipios_coord.json").read_text(encoding="utf-8"))
    hab = poblacion()
    anular = datos["eclipses"].get("2028-01-26", {}).get("municipios", {})
    totales = {c: r for c, r in E.items() if "dur" in r and c in info}
    rutas = []
    url = lambda c: RUTA + info[c]["url"].strip("/") + "/"  # noqa: E731
    nombre = lambda c: info[c]["nombre"]  # noqa: E731
    prov = lambda c: g.PROVINCIAS[c[:2]][0]  # noqa: E731

    def cerca_total(c):
        if c not in coords:
            return None
        return min(((km(coords[c], coords[t]), t) for t in totales if t in coords and totales[t]["dur"] >= 60), default=None)

    # ------------------------------------------------ una página por municipio
    for c, r in sorted(E.items()):
        if c not in info:
            continue
        N, P = nombre(c), prov(c)
        total = "dur" in r
        maxh = hm(r["max"], c)
        canarias = c[:2] in CANARIAS
        if total:
            resp = (f"En {escape(N)} el eclipse será <strong>total</strong>: la Luna tapará el Sol por completo durante <strong>{dur(r['dur'])}</strong>, "
                    f"de {hm(r['c2'], c, True)} a {hm(r['c3'], c, True)} (hora oficial).")
            titulo = f"Eclipse total del 2 de agosto de 2027 en {N}: hora y duración"
            desc = (f"En {N} el eclipse del 2 de agosto de 2027 será total durante {dur(r['dur'])}, a las {hm(r['c2'], c)}. "
                    f"Empieza a las {hm(r['c1'], c)} y acaba a las {hm(r['c4'], c)}.")
        else:
            resp = (f"En {escape(N)} el eclipse será <strong>parcial</strong>: en el momento máximo, a las <strong>{maxh}</strong>, "
                    f"la Luna tapará el <strong>{r['tapado']:.0f} %</strong> del Sol.")
            titulo = f"Eclipse del 2 de agosto de 2027 en {N}: a qué hora y cuánto se verá"
            desc = (f"En {N} la Luna tapará el {r['tapado']:.0f} % del Sol el 2 de agosto de 2027 a las {maxh}. "
                    f"Empieza a las {hm(r['c1'], c)} y acaba a las {hm(r['c4'], c)}. Dónde verlo total.")
        if len(titulo) > 70:
            titulo = f"Eclipse 2027 en {N}: hora y {'duración' if total else 'cuánto se verá'}"
        filas = [("Empieza (la Luna toca el Sol)", r["c1"], r["alt_c1"])]
        if total:
            filas.append(("Empieza la totalidad", r["c2"], None))
        filas.append(("Máximo del eclipse", r["max"], r["alt_max"]))
        if total:
            filas.append(("Termina la totalidad", r["c3"], None))
        filas.append(("Termina", r["c4"], r["alt_c4"]))
        tabla = "".join(f'<tr><td>{t}</td><td class="num"><strong>{hm(x, c, True)}</strong></td><td class="num">{f"{a:.0f}°" if a is not None else ""}</td></tr>'
                        for t, x, a in filas)
        cerca = None if total else cerca_total(c)
        extra = ""
        if cerca:
            t = cerca[1]
            extra = (f'<p>Para verlo <strong>total</strong> al menos un minuto, lo más cerca es <a href="{url(t)}">{escape(nombre(t))}</a> ({escape(prov(t))}), '
                     f'a unos {cerca[0]:.0f} km en línea recta, con {dur(totales[t]["dur"])} de totalidad. Mira <a href="{RUTA}">todos los municipios donde será total</a>.</p>')
        a28 = anular.get(c)
        bloque_28 = ""
        if a28:
            visible = a28["alt_max"] > 0
            bloque_28 = ("<h2>Y el eclipse anular del 26 de enero de 2028</h2><p>"
                         + (f"Al año siguiente hay otro eclipse, esta vez anular. En {escape(N)} el máximo será a las {hm(a28['max'], c)}, "
                            f"con el {a28['tapado']:.0f} % del Sol tapado y el Sol a {a28['alt_max']:.0f}° de altura"
                            + (", muy bajo: hará falta un horizonte despejado hacia el suroeste." if a28['alt_max'] < 10 else ".")
                            if visible else
                            f"Al año siguiente hay otro eclipse, anular, pero en {escape(N)} el Sol ya se habrá puesto en el momento máximo: solo se verá el principio, con el Sol muy bajo.")
                         + "</p>")
        poca_altura = r["alt_max"] < 20
        cuerpo = f"""<h1>Eclipse del 2 de agosto de 2027 en {escape(N)}</h1>
<div class="respuesta"><p>{resp}</p></div>
{dibujo(r, total)}
<h2>Horario del eclipse en {escape(N)}</h2>
<div class="tabla-envoltorio"><table class="festivos eclipse"><thead><tr><th>Fase</th><th>Hora ({"Canarias" if canarias else "peninsular"})</th><th>Altura del Sol</th></tr></thead><tbody>{tabla}</tbody></table></div>
<p>El eclipse dura en total {dur_larga((hora(r['c4'], c) - hora(r['c1'], c)).total_seconds())}. En el máximo, el Sol estará a {r['alt_max']:.0f}° sobre el horizonte{", bastante bajo: busca un sitio con el horizonte despejado" if poca_altura else ""}.</p>
{extra}
{AVISO}
{bloque_28}
<h2>Más sobre el eclipse</h2>
<p>Cómo será en toda España, dónde es total y a qué hora en cada capital: <a href="{RUTA}">eclipse del 2 de agosto de 2027</a>. Los festivos y el calendario laboral de {escape(N)}: <a href="{info[c]['url']}">festivos en {escape(N)}</a>.</p>
<p class="fuente">Cálculo propio con las efemérides DE421 del JPL (NASA) para el centro del término municipal de {escape(N)} ({escape(P)}). Las horas pueden variar unos segundos por el relieve de la Luna y según el punto exacto del municipio.</p>"""
        indexable = total or hab.get(c, 0) >= MIN_HAB
        preguntas = [(f"¿Será total el eclipse de 2027 en {N}?",
                      f"Sí, durante {dur(r['dur'])}, de {hm(r['c2'], c, True)} a {hm(r['c3'], c, True)}." if total else
                      f"No. En {N} será parcial: la Luna tapará como máximo el {r['tapado']:.0f} % del Sol, a las {maxh}."),
                     (f"¿A qué hora es el eclipse en {N}?", f"Empieza a las {hm(r['c1'], c)}, el máximo es a las {maxh} y acaba a las {hm(r['c4'], c)} (hora oficial).")]
        cuerpo += f'<section><h2>Preguntas frecuentes</h2><div class="faq">{g.faq_html(preguntas)}</div></section>'
        g.guardar(url(c), g.pagina(url(c), titulo, desc, cuerpo, [("Eclipse 2027", RUTA), (N, None)], [g.faq_ld(preguntas)], indexable=indexable))
        if indexable:
            rutas.append(url(c))

    # ------------------------------------------------ página principal
    capitales = []
    for p, (pn, _) in sorted(g.PROVINCIAS.items(), key=lambda x: x[1][0]):
        cands = [c for c in E if c[:2] == p and c in info and hab.get(c)]
        if cands:
            c = max(cands, key=lambda c: hab.get(c, 0))  # la ciudad más poblada de la provincia
            capitales.append(c)
    filas_cap = "".join(
        f'<tr><td><a href="{url(c)}">{escape(nombre(c))}</a></td><td class="num">{hm(E[c]["max"], c)}</td>'
        f'<td class="num">{"<strong>total</strong> (" + dur(E[c]["dur"]) + ")" if "dur" in E[c] else str(round(E[c]["tapado"])) + " %"}</td></tr>'
        for c in sorted(capitales, key=lambda c: -E[c]["tapado"] - (100 if "dur" in E[c] else 0)))
    por_prov = {}
    for c in totales:
        por_prov.setdefault(prov(c), []).append(c)
    lista_tot = "".join(
        f'<li><strong>{escape(p)}</strong> ({len(cs)}): ' + ", ".join(f'<a href="{url(c)}">{escape(nombre(c))}</a>' for c in sorted(cs, key=lambda c: -totales[c]["dur"])[:12])
        + (" y más" if len(cs) > 12 else "") + "</li>"
        for p, cs in sorted(por_prov.items(), key=lambda x: -len(x[1])))
    mas_largo = max(totales, key=lambda c: totales[c]["dur"]) if totales else None
    hab_total = sum(hab.get(c, 0) for c in totales)
    pen = [c for c in E if c in info and c[:2] not in CANARIAS]
    min_pen = min(E[c]["tapado"] for c in pen)
    ini_pen = (min(hm(E[c]["c1"], c) for c in pen), max(hm(E[c]["c1"], c) for c in pen))
    fin_pen = (min(hm(E[c]["c4"], c) for c in pen), max(hm(E[c]["c4"], c) for c in pen))
    buscador = ('<form class="buscador" role="search" onsubmit="return false"><label for="qe">Busca tu municipio</label>'
                '<input id="qe" type="search" autocomplete="off" placeholder="Escribe tu pueblo o ciudad">'
                '<ul id="sug-eclipse" class="sugerencias"></ul></form>'
                "<script>(function(){var I=null,q=document.getElementById('qe'),u=document.getElementById('sug-eclipse');"
                "function n(t){return t.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'')}"
                "q.addEventListener('input',function(){var v=n(q.value.trim());if(v.length<2){u.innerHTML='';return}"
                "function p(){var r=I.filter(function(x){return n(x[1]).indexOf(v)===0}).slice(0,8);"
                "u.innerHTML=r.map(function(x){var e=document.createElement('a');e.href='/eclipse-2027/'+x[2].replace(/^\\/|\\/$/g,'')+'/';e.textContent=x[1]+' ('+x[3]+')';return '<li>'+e.outerHTML+'</li>'}).join('')}"
                "if(I)p();else fetch('/indice.json').then(function(r){return r.json()}).then(function(d){I=d;p()})})})();</script>")
    cuerpo = f"""<h1>Eclipse total de Sol del 2 de agosto de 2027 en España</h1>
<p class="lead">El lunes 2 de agosto de 2027 la Luna tapará el Sol por completo en el sur de España. En el resto del país será parcial: en la península, la Luna tapará como mínimo el {min_pen:.0f} % del Sol. Busca tu municipio para ver la hora exacta y cuánto se verá.</p>
{g.caja_cuenta(dt.date(2027, 8, 2), "para el eclipse del 2 de agosto de 2027") if hasattr(g, "caja_cuenta") else ""}
{buscador}
<h2>Dónde será total</h2>
{mapa(E, coords, info)}
<p>La franja de totalidad entra por el estrecho de Gibraltar y cruza el sur de Andalucía. Según nuestro cálculo, el eclipse será total en <strong>{len(totales)} municipios</strong>, donde viven {"unos " + f"{hab_total / 1e6:.1f}".replace(".", ",") + " millones de personas" if hab_total >= 1e6 else "unas " + g.miles(round(hab_total, -3)) + " personas"}. {f"La totalidad más larga de España será en {escape(nombre(mas_largo))}{'' if nombre(mas_largo) == prov(mas_largo) else ' (' + escape(prov(mas_largo)) + ')'}: {dur(totales[mas_largo]['dur'])}." if mas_largo else ""}</p>
<ul class="lista-tot">{lista_tot}</ul>
<h2>A qué hora en cada provincia</h2>
<p>En la ciudad más poblada de cada provincia, hora del máximo y cuánto se tapará el Sol. En la península el eclipse empieza entre las {ini_pen[0]} y las {ini_pen[1]} y acaba entre las {fin_pen[0]} y las {fin_pen[1]}, según el sitio; en Canarias, una hora menos en el reloj.</p>
<div class="tabla-envoltorio"><table class="festivos eclipse"><thead><tr><th>Ciudad</th><th>Máximo</th><th>Sol tapado</th></tr></thead><tbody>{filas_cap}</tbody></table></div>
{AVISO}
<h2>Por qué este eclipse es especial</h2>
<p>Es el segundo de una serie de tres eclipses visibles en España en apenas 18 meses: el total del 12 de agosto de 2026, que cruzó el norte de la península, este del 2 de agosto de 2027 en el sur, y un eclipse anular el 26 de enero de 2028, al atardecer. El de 2027 es además uno de los eclipses totales más largos del siglo: en Egipto la totalidad pasará de los 6 minutos.</p>
<p class="fuente">Cálculo propio para el centro de cada término municipal con la librería Skyfield y las efemérides DE421 del JPL (NASA), con los radios de la Luna que usa la NASA para sus predicciones. Comprobado con la duración máxima publicada por la NASA. Las horas pueden variar unos segundos según el punto exacto y el relieve lunar.</p>"""
    preguntas = [("¿Cuándo es el eclipse total de Sol en España?", f"El lunes 2 de agosto de 2027, por la mañana: en la península empieza entre las {ini_pen[0]} y las {ini_pen[1]} y acaba entre las {fin_pen[0]} y las {fin_pen[1]} (hora oficial), según el sitio."),
                 ("¿Dónde se verá total el eclipse de 2027?", f"En el sur de Andalucía, en una franja que entra por el estrecho de Gibraltar: {len(totales)} municipios, según nuestro cálculo. En el resto de España se verá parcial."),
                 ("¿Se puede mirar el eclipse sin gafas?", "No. Hay que usar gafas homologadas para eclipses (ISO 12312-2). Solo durante los segundos o minutos de totalidad, y solo dentro de la franja total, se puede mirar sin protección.")]
    cuerpo += f'<section><h2>Preguntas frecuentes</h2><div class="faq">{g.faq_html(preguntas)}</div></section>'
    g.guardar(RUTA, g.pagina(RUTA, "Eclipse total 2 de agosto de 2027 en España: hora y dónde verlo",
                             f"El 2 de agosto de 2027 hay un eclipse total de Sol en el sur de España. Dónde será total ({len(totales)} municipios), a qué hora en tu municipio y cuánto se verá.",
                             cuerpo, [("Eclipse 2027", None)], [g.faq_ld(preguntas)], scripts=f'<script src="/assets/cuenta.js?v={g.VERSION}" defer></script>'))
    rutas.append(RUTA)
    return rutas
