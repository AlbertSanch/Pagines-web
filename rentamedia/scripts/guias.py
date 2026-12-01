"""Guías de rentamedia.es: explican qué significa cada cifra de renta, con los datos del INE y de Hacienda ya calculados.

Se llama desde generar_web.py: guias.generar(g, T, con_dato, anios), donde g es el propio módulo generar_web
(para usar su plantilla, sus formatos y sus rutas). Todas las cifras salen de rentamedia/data/: no hay ninguna escrita a mano.
"""
from html import escape

INE_ATLAS = ("https://www.ine.es/dyngs/INEbase/es/operacion.htm?c=Estadistica_C&cid=1254736177088&menu=ultiDatos&idp=1254735976608",
             "INE, Atlas de Distribución de Renta de los Hogares")
AEAT_IRPF = ("https://sede.agenciatributaria.gob.es/Sede/estadisticas.html",
             "Agencia Tributaria, Estadística de los declarantes del IRPF por municipios")

GUIAS = [
    ("que-es-la-renta-neta-media", "¿Qué es la renta neta media y cómo se calcula?",
     "Qué significa la renta neta media por persona, en qué se diferencia de la bruta y de la mediana, y cómo la calcula el INE."),
    ("renta-media-por-comunidades", "Renta media en España por comunidades autónomas",
     "Renta neta media por persona y por hogar de cada comunidad autónoma, ordenadas de mayor a menor, con datos del INE."),
    ("renta-por-persona-o-por-hogar", "Renta por persona o por hogar: ¿cuál hay que mirar?",
     "Por qué una comunidad puede estar arriba en renta por hogar y abajo en renta por persona: el tamaño de los hogares."),
    ("renta-y-salario", "Renta y salario no son lo mismo: de dónde salen los ingresos",
     "Qué parte de la renta de los hogares viene del salario, de las pensiones y de las prestaciones, por comunidades."),
    ("desigualdad-de-renta", "Desigualdad de renta en España: índice de Gini por comunidades",
     "Qué es el índice de Gini y la ratio P80/P20, cuánta desigualdad hay en cada comunidad y la distancia entre municipios."),
    ("donde-estan-los-municipios-mas-ricos", "Dónde están los municipios más ricos y los más pobres de España",
     "En qué provincias y comunidades se concentran los 100 municipios con más renta por persona y los 100 con menos, según el INE."),
    ("renta-de-las-capitales-de-provincia", "La renta de las 50 capitales de provincia, de mayor a menor",
     "Ranking de las capitales de provincia por renta neta media por persona y cuánto más ganan que el resto de su provincia."),
    ("renta-pueblos-y-ciudades", "¿Hay más renta en los pueblos o en las ciudades?",
     "La renta por persona y por hogar según el tamaño del municipio, y por qué los pueblos más pequeños salen mejor de lo que parece."),
    ("cuanto-ha-subido-la-renta", "Cuánto ha subido la renta desde 2021 en cada comunidad y municipio",
     "La evolución de la renta neta media por persona desde 2021: comunidades, y los municipios de más de 10.000 habitantes donde más y menos ha subido."),
    ("cuanto-se-lleva-el-alquiler", "Qué parte de la renta de un hogar se lleva el alquiler",
     "El alquiler mediano comparado con la renta media de los hogares en cada municipio: dónde pesa más y dónde menos, con datos de Hacienda y del INE."),
    ("pensiones-o-salarios", "Los municipios que viven más de pensiones que de salarios",
     "Dónde las pensiones aportan más renta a los hogares que el trabajo asalariado: cuántos municipios son, en qué provincias están y cómo son."),
    ("cuanto-se-paga-en-impuestos", "Cuánto se paga en impuestos y cotizaciones en cada municipio",
     "La diferencia entre la renta bruta y la neta de cada municipio: dónde se lleva más el IRPF y la Seguridad Social, y por qué."),
]


CAPITALES = {"01": "Vitoria", "02": "Albacete", "03": "Alicante", "04": "Almería", "05": "Ávila", "06": "Badajoz", "07": "Palma",
             "08": "Barcelona", "09": "Burgos", "10": "Cáceres", "11": "Cádiz", "12": "Castelló", "13": "Ciudad Real",
             "14": "Córdoba", "15": "Coruña", "16": "Cuenca", "17": "Girona", "18": "Granada", "19": "Guadalajara", "20": "Donostia",
             "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León", "25": "Lleida", "26": "Logroño", "27": "Lugo", "28": "Madrid",
             "29": "Málaga", "30": "Murcia", "31": "Pamplona", "32": "Ourense", "33": "Oviedo", "34": "Palencia", "35": "Las Palmas de Gran Canaria",
             "36": "Pontevedra", "37": "Salamanca", "38": "Santa Cruz de Tenerife", "39": "Santander", "40": "Segovia", "41": "Sevilla",
             "42": "Soria", "43": "Tarragona", "44": "Teruel", "45": "Toledo", "46": "València", "47": "Valladolid", "48": "Bilbao",
             "49": "Zamora", "50": "Zaragoza"}


def g_lista(xs):
    return ", ".join(xs[:-1]) + " y " + xs[-1] if len(xs) > 1 else "".join(xs)


def _norm(t):
    import unicodedata
    return unicodedata.normalize("NFD", t.lower()).encode("ascii", "ignore").decode()


def generar(g, T, con_dato, anios):
    """Crea /guias/ y las guías. Devuelve sus rutas para el sitemap."""
    u = anios[-1]
    es = lambda ind, tabla="agr_renta": g.agregado(T, "es", ind, tabla)[-1]
    ccaa = []
    for ine, nombre in g.COMUNIDADES.items():
        if ine in ("Ceuta", "Melilla"):
            continue
        k = "ccaa:" + ine
        ccaa.append({"ine": ine, "nombre": nombre, "ruta": g.ruta_ccaa(ine),
                     "persona": g.agregado(T, k)[-1], "hogar": g.agregado(T, k, g.HOGAR)[-1],
                     "serie": g.agregado(T, k), "bruta": g.agregado(T, k, g.BRUTA_PERSONA)[-1],
                     "mediana_uc": g.agregado(T, k, g.MEDIANA_UC)[-1],
                     "tam": g.agregado(T, k, "Tamaño medio del hogar", "agr_demografia")[-1],
                     "gini": g.agregado(T, k, "Índice de Gini", "agr_gini")[-1],
                     "p80": g.agregado(T, k, "Distribución de la renta P80/P20", "agr_gini")[-1],
                     "fuentes": {corto: g.agregado(T, k, largo, "agr_fuentes")[-1] for largo, corto in g.FUENTES}})
    ccaa = [c for c in ccaa if c["persona"]]
    d = {"u": u, "persona": es(g.PERSONA), "hogar": es(g.HOGAR), "bruta": es(g.BRUTA_PERSONA),
         "bruta_hogar": es("Renta bruta media por hogar"), "media_uc": es(g.MEDIA_UC), "mediana_uc": es(g.MEDIANA_UC),
         "tam": es("Tamaño medio del hogar", "agr_demografia"), "gini": es("Índice de Gini", "agr_gini"),
         "p80": es("Distribución de la renta P80/P20", "agr_gini"),
         "fuentes": {corto: es(largo, "agr_fuentes") for largo, corto in g.FUENTES}}
    serie_es = g.agregado(T, "es")
    d["anio_ant"], d["persona_ant"] = next(((a, v) for a, v in zip(anios, serie_es) if v), (None, None))
    grandes = [m for m in con_dato if (m["poblacion"] or 0) >= g.MIN_HAB_RANKING]
    rutas = []

    def fuentes_html(extra=()):
        return ('<p class="fuente">Fuentes: ' + " · ".join(f'<a href="{url}" rel="noopener">{escape(t)}</a>'
                                                       for url, t in (INE_ATLAS,) + tuple(extra))
                + f'. Datos de {u}, los últimos publicados. <a href="/sobre-los-datos/">Sobre los datos</a>.</p>')

    def publicar(slug_g, titulo, desc, cuerpo, preguntas, extra_fuentes=()):
        ruta = f"/guias/{slug_g}/"
        otras = "".join(f'<li><a href="/guias/{s}/">{escape(t)}</a></li>' for s, t, _ in GUIAS if s != slug_g)
        html = (f'<article class="guia"><h1>{escape(titulo)}</h1>{cuerpo}'
                f'<div class="content"><h2>Preguntas frecuentes</h2>{g.faq_html(preguntas)}</div>'
                f'{fuentes_html(extra_fuentes)}<h2>Otras guías</h2><ul>{otras}</ul></article>')
        g.guardar(ruta, g.pagina(ruta, f"{titulo} | {g.SITIO}", desc, html, [("Guías", "/guias/"), (titulo, None)],
                                 extra_ld=[g.faq_ld(preguntas)]))
        rutas.append(ruta)

    # ------------------------------------------------ 1. qué es la renta neta media
    uc = 1 + 0.5 + 0.3 + 0.3
    cuerpo = f"""<p class="lead">La renta neta media por persona es lo que ingresa de media cada habitante de un lugar en un año, después de pagar impuestos y cotizaciones. En España fue de <strong>{g.euros(d['persona'])}</strong> en {u}, según el INE.</p>
<div class="content">
<h2>Cómo se calcula</h2>
<p>El INE suma todos los ingresos de los hogares de un municipio (sueldos, pensiones, prestaciones, alquileres, intereses…) a partir de los datos fiscales de la Agencia Tributaria y de las haciendas forales del País Vasco y Navarra, les resta el IRPF y las cotizaciones sociales y divide el resultado entre todas las personas que viven en esos hogares, <strong>niños incluidos</strong>. Por eso la cifra parece baja comparada con un sueldo: un hogar de dos adultos que ganan 25.000 € netos cada uno y tienen dos hijos sale a 12.500 € por persona.</p>
<h2>Las cifras de España en {u}</h2>
<div class="table-wrap"><table class="data"><thead><tr><th>Indicador</th><th class="num">España {u}</th><th>Qué mide</th></tr></thead><tbody>
<tr><td>Renta neta media por persona</td><td class="num">{g.euros(d['persona'])}</td><td>Ingresos después de impuestos, divididos entre todos los habitantes.</td></tr>
<tr><td>Renta neta media por hogar</td><td class="num">{g.euros(d['hogar'])}</td><td>Lo mismo, dividido entre los hogares.</td></tr>
<tr><td>Renta bruta media por persona</td><td class="num">{g.euros(d['bruta'])}</td><td>Antes de restar el IRPF y las cotizaciones.</td></tr>
<tr><td>Renta bruta media por hogar</td><td class="num">{g.euros(d['bruta_hogar'])}</td><td>Ingresos brutos de un hogar medio.</td></tr>
<tr><td>Media por unidad de consumo</td><td class="num">{g.euros(d['media_uc'])}</td><td>Renta del hogar ajustada por cuántas personas viven en él.</td></tr>
<tr><td>Mediana por unidad de consumo</td><td class="num">{g.euros(d['mediana_uc'])}</td><td>La mitad de las personas está por encima y la otra mitad por debajo.</td></tr>
</tbody></table></div>
<h2>Neta y bruta</h2>
<p>La diferencia entre la renta bruta ({g.euros(d['bruta'])}) y la neta ({g.euros(d['persona'])}) por persona son los impuestos y cotizaciones que se pagan de media: unos {g.euros(d['bruta'] - d['persona'])} al año por habitante, el {g.pct((d['bruta'] - d['persona']) / d['bruta'] * 100)} de la renta bruta.</p>
<h2>Media y mediana</h2>
<p>La media se dispara con unos pocos hogares muy ricos; la mediana no. Por eso la mediana por unidad de consumo ({g.euros(d['mediana_uc'])}) es menor que la media ({g.euros(d['media_uc'])}): hay más hogares por debajo de la media que por encima. Si quieres saber si tu hogar «está en la media», la cifra buena es la mediana.</p>
<h2>Qué es una unidad de consumo</h2>
<p>Para comparar hogares de distinto tamaño, el INE usa la escala de la OCDE modificada: el primer adulto cuenta 1, cada adulto más 0,5 y cada menor de 14 años 0,3. Una pareja con dos niños pequeños suma {g.dec(uc)} unidades de consumo: si ingresa 42.000 € netos, su renta por unidad de consumo es de {g.euros(42000 / uc)}. Con esa cifra puedes compararte en el <a href="/comparar-renta/">comparador de renta</a>.</p>
<h2>Por qué los datos son de {u}</h2>
<p>El INE necesita las declaraciones de la renta de cada año, que se presentan al año siguiente, así que publica el Atlas con unos dos años de retraso. {f"Desde {d['anio_ant']}, la renta neta por persona en España ha pasado de {g.euros(d['persona_ant'])} a {g.euros(d['persona'])} ({g.pct((d['persona'] - d['persona_ant']) / d['persona_ant'] * 100)} más), sin descontar la inflación." if d['persona_ant'] and d['anio_ant'] != u else ''}</p>
</div>"""
    publicar(*GUIAS[0][:1], GUIAS[0][1], GUIAS[0][2], cuerpo, [
        ("¿Cuál es la renta neta media por persona en España?",
         f"Fue de {g.euros(d['persona'])} al año en {u}, según el Atlas de Distribución de Renta de los Hogares del INE."),
        ("¿La renta media es lo mismo que el sueldo medio?",
         "No. La renta incluye también pensiones, prestaciones y otros ingresos, se calcula después de impuestos y se divide entre todas las personas del hogar, también los niños y los jubilados."),
        ("¿Qué es mejor para compararse, la media o la mediana?",
         f"La mediana: deja a la mitad de las personas por encima y a la mitad por debajo. En España, la mediana por unidad de consumo fue de {g.euros(d['mediana_uc'])} en {u}."),
    ])

    # ------------------------------------------------ 2. por comunidades
    orden = sorted(ccaa, key=lambda c: -c["persona"])
    # año base común: el primero en que todas las comunidades tienen dato
    i0 = max(next(i for i, v in enumerate(c["serie"]) if v) for c in ccaa)
    a0 = anios[i0]
    filas = "".join(f'<tr><td>{i}</td><td><a href="{c["ruta"]}">{escape(c["nombre"])}</a></td><td class="num">{g.euros(c["persona"])}</td>'
                    f'<td class="num">{g.euros(c["hogar"])}</td><td class="num">{g.variacion(c["serie"][i0], c["persona"])}</td></tr>'
                    for i, c in enumerate(orden, 1))
    alto, bajo = orden[0], orden[-1]
    cuerpo = f"""<p class="lead">En {u}, la renta neta media por persona en España fue de {g.euros(d['persona'])}. La comunidad con más renta es <strong>{escape(alto['nombre'])}</strong> ({g.euros(alto['persona'])}) y la que menos, <strong>{escape(bajo['nombre'])}</strong> ({g.euros(bajo['persona'])}): {g.pct((alto['persona'] / bajo['persona'] - 1) * 100, 0)} de diferencia.</p>
<div class="table-wrap"><table class="data ranking"><thead><tr><th>#</th><th>Comunidad</th><th class="num">Por persona</th><th class="num">Por hogar</th><th class="num">Desde {a0}</th></tr></thead><tbody>{filas}</tbody></table></div>
<div class="content">
<h2>Qué explica las diferencias</h2>
<p>La renta de cada comunidad depende de cuánta gente trabaja, de los sueldos y del peso de las pensiones y las prestaciones: en la guía de <a href="/guias/renta-y-salario/">renta y salario</a> está de dónde salen los ingresos en cada una. Las diferencias dentro de cada comunidad son mucho mayores que entre comunidades: en la página de cada una están sus municipios ordenados de más a menos renta.</p>
<h2>Cuidado con el coste de la vida</h2>
<p>Estas cifras no descuentan lo que cuesta vivir en cada sitio. La vivienda, sobre todo, es mucho más cara en Madrid, Barcelona, Baleares o el País Vasco, así que una renta más alta no siempre significa más poder de compra. Puedes comparar con el <a href="/alquiler/">precio del alquiler</a> de cada municipio.</p>
<p>Ceuta y Melilla no aparecen en la tabla: el INE las publica como ciudades autónomas y están en sus propias páginas.</p>
</div>"""
    publicar(GUIAS[1][0], GUIAS[1][1], GUIAS[1][2], cuerpo, [
        (f"¿Qué comunidad tiene la renta más alta de España?",
         f"{alto['nombre']}, con {g.euros(alto['persona'])} netos por persona en {u}, según el INE."),
        (f"¿Qué comunidad tiene la renta más baja?",
         f"{bajo['nombre']}, con {g.euros(bajo['persona'])} netos por persona en {u}."),
        ("¿Estas cifras tienen en cuenta el coste de la vida?",
         "No. Son ingresos netos sin ajustar por precios: la vivienda y otros gastos varían mucho entre comunidades."),
    ])

    # ------------------------------------------------ 3. por persona o por hogar
    por_hogar = sorted(ccaa, key=lambda c: -c["hogar"])
    puesto_p = {c["ine"]: i for i, c in enumerate(orden, 1)}
    puesto_h = {c["ine"]: i for i, c in enumerate(por_hogar, 1)}
    filas = "".join(f'<tr><td><a href="{c["ruta"]}">{escape(c["nombre"])}</a></td><td class="num">{g.dec(c["tam"], 1) if c["tam"] else "—"}</td>'
                    f'<td class="num">{puesto_p[c["ine"]]}.º</td><td class="num">{puesto_h[c["ine"]]}.º</td></tr>'
                    for c in sorted(ccaa, key=lambda c: -(c["tam"] or 0)))
    salto = max(ccaa, key=lambda c: puesto_p[c["ine"]] - puesto_h[c["ine"]])
    cuerpo = f"""<p class="lead">La renta por hogar suma lo que ingresan todos los que viven juntos; la renta por persona la reparte entre todos ellos. Cuanta más gente vive en cada casa, más se separan las dos cifras. En España, el hogar medio tiene {g.dec(d['tam'], 1)} personas: {g.euros(d['hogar'])} por hogar y {g.euros(d['persona'])} por persona en {u}.</p>
<div class="content">
<h2>Cuándo mirar cada una</h2>
<ul>
<li><strong>Por persona</strong>: para comparar el nivel de vida de dos lugares. Es la que usa el INE en sus notas de prensa y la principal de esta web.</li>
<li><strong>Por hogar</strong>: para hacerse una idea de cuánto entra en una casa al año. Sale más alta en los sitios con familias grandes.</li>
<li><strong>Por unidad de consumo</strong>: para compararte tú. Ajusta por el tamaño del hogar y por si hay niños (ver <a href="/guias/que-es-la-renta-neta-media/">qué es la renta neta media</a>).</li>
</ul>
<h2>El ranking cambia según la cifra</h2>
<p>Las comunidades con hogares más grandes suben en el ranking por hogar y bajan en el de por persona. El caso más claro en {u} es {escape(salto['nombre'])}: {puesto_p[salto['ine']]}.ª por persona y {puesto_h[salto['ine']]}.ª por hogar, con {g.dec(salto['tam'], 1)} personas por hogar de media.</p>
</div>
<div class="table-wrap"><table class="data"><thead><tr><th>Comunidad</th><th class="num">Personas por hogar</th><th class="num">Puesto por persona</th><th class="num">Puesto por hogar</th></tr></thead><tbody>{filas}</tbody></table></div>"""
    publicar(GUIAS[2][0], GUIAS[2][1], GUIAS[2][2], cuerpo, [
        ("¿Por qué la renta por hogar es mucho más alta que la renta por persona?",
         f"Porque en un hogar viven de media {g.dec(d['tam'], 1)} personas en España: los ingresos de la casa se reparten entre todas, incluidos niños y jubilados."),
        ("¿Qué cifra sirve para comparar el nivel de vida?",
         "La renta por persona o, mejor aún, la renta por unidad de consumo, que tiene en cuenta el tamaño del hogar."),
        ("¿Cuántas personas viven de media en un hogar en España?",
         f"{g.dec(d['tam'], 1)} personas en {u}, según el INE."),
    ])

    # ------------------------------------------------ 4. renta y salario
    f = d["fuentes"]
    nombres_f = [corto for _, corto in g.FUENTES]
    filas = "".join(f'<tr><td><a href="{c["ruta"]}">{escape(c["nombre"])}</a></td>'
                    + "".join(f'<td class="num">{g.pct(c["fuentes"][x]) if c["fuentes"].get(x) is not None else "—"}</td>' for x in nombres_f[:3])
                    + "</tr>" for c in sorted(ccaa, key=lambda c: -(c["fuentes"].get("Salarios") or 0)))
    mas_pens = max(ccaa, key=lambda c: c["fuentes"].get("Pensiones") or 0)
    hac = g.HACIENDA.get("espana") or {}
    bloque_hac = ""
    extra = ()
    if hac.get("bruta_media"):
        extra = (AEAT_IRPF,)
        bloque_hac = f"""<h2>Lo que dice Hacienda</h2>
<p>La Agencia Tributaria publica otra cifra: la renta media <em>por declaración</em> del IRPF. En {g.HACIENDA.get('anio_municipios')} hubo {g.n(hac['declaraciones'])} declaraciones en España, con una renta bruta media de {g.euros(hac['bruta_media'])} y una renta disponible (después de impuestos) de {g.euros(hac['disponible_media'])}. La mediana bruta fue de {g.euros(hac['bruta_mediana'])}. Son cifras más altas que las del INE porque se dividen entre declarantes, no entre todos los habitantes: los niños y muchas personas sin ingresos no declaran.</p>"""
    cuerpo = f"""<p class="lead">Mucha gente compara la renta media de su municipio con su sueldo y no le cuadra. Es normal: la renta de los hogares no es solo salario. En España, en {u}, el {g.pct(f['Salarios'])} de la renta bruta de los hogares venía del trabajo asalariado y el {g.pct(f['Pensiones'])} de las pensiones.</p>
<div class="content">
<h2>De dónde salen los ingresos de los hogares</h2>
<div class="table-wrap"><table class="data"><thead><tr><th>Fuente</th><th class="num">España {u}</th></tr></thead><tbody>
{"".join(f'<tr><td>{x}</td><td class="num">{g.pct(f[x]) if f.get(x) is not None else "—"}</td></tr>' for x in nombres_f)}
</tbody></table></div>
<p>«Otros ingresos» incluye el trabajo por cuenta propia, los alquileres, los intereses y los dividendos.</p>
<h2>Tres diferencias con un sueldo</h2>
<ul>
<li><strong>Se reparte entre todos</strong>: la renta por persona divide los ingresos del hogar también entre los niños y quienes no trabajan.</li>
<li><strong>Incluye pensiones y prestaciones</strong>: en los municipios con mucha población mayor, las pensiones pesan más que los salarios.</li>
<li><strong>Es neta</strong>: ya están restados el IRPF y las cotizaciones a la Seguridad Social.</li>
</ul>
{bloque_hac}
<h2>Por comunidades</h2>
<p>{escape(mas_pens['nombre'])} es la comunidad donde más pesan las pensiones: el {g.pct(mas_pens['fuentes']['Pensiones'])} de la renta bruta de sus hogares.</p>
</div>
<div class="table-wrap"><table class="data"><thead><tr><th>Comunidad</th>{"".join(f'<th class="num">{x}</th>' for x in nombres_f[:3])}</tr></thead><tbody>{filas}</tbody></table></div>"""
    publicar(GUIAS[3][0], GUIAS[3][1], GUIAS[3][2], cuerpo, [
        ("¿Por qué la renta media de mi municipio es más baja que mi sueldo?",
         "Porque la renta por persona reparte los ingresos del hogar entre todos los que viven en él, también los niños y quienes no trabajan, y ya tiene restados los impuestos."),
        ("¿Qué parte de la renta de los hogares viene del salario?",
         f"El {g.pct(f['Salarios'])} de la renta bruta en España en {u}; las pensiones aportan el {g.pct(f['Pensiones'])}."),
        ("¿Qué diferencia hay entre los datos del INE y los de Hacienda?",
         "Hacienda divide la renta entre las declaraciones del IRPF; el INE, entre todos los habitantes. Por eso las cifras de Hacienda son más altas."),
    ], extra)

    # ------------------------------------------------ 5. desigualdad
    filas = "".join(f'<tr><td><a href="{c["ruta"]}">{escape(c["nombre"])}</a></td><td class="num">{g.dec(c["gini"]) if c["gini"] else "—"}</td>'
                    f'<td class="num">{g.dec(c["p80"]) if c["p80"] else "—"}</td></tr>'
                    for c in sorted(ccaa, key=lambda c: -(c["gini"] or 0)))
    mas_d = max(ccaa, key=lambda c: c["gini"] or 0)
    menos_d = min(ccaa, key=lambda c: c["gini"] or 100)
    rico, pobre = grandes[0], grandes[-1]
    cuerpo = f"""<p class="lead">El índice de Gini mide cómo de repartida está la renta: 0 sería que todos ingresan lo mismo y 100, que una sola persona lo tiene todo. En España fue de <strong>{g.dec(d['gini'])}</strong> en {u}, según el INE.</p>
<div class="content">
<h2>Dos formas de medirla</h2>
<ul>
<li><strong>Índice de Gini</strong>: resume toda la distribución en una cifra. Cuanto más alto, más desigual.</li>
<li><strong>Ratio P80/P20</strong>: cuántas veces más ingresa una persona en el 20 % más rico que una en el 20 % más pobre. En España, {g.dec(d['p80'])} veces.</li>
</ul>
<h2>Por comunidades</h2>
<p>La comunidad más desigual en {u} es {escape(mas_d['nombre'])} (Gini {g.dec(mas_d['gini'])}) y la menos, {escape(menos_d['nombre'])} ({g.dec(menos_d['gini'])}). La desigualdad no va siempre de la mano de la renta: hay comunidades ricas con mucha desigualdad y otras con menos renta y más igualdad.</p>
</div>
<div class="table-wrap"><table class="data"><thead><tr><th>Comunidad</th><th class="num">Índice de Gini</th><th class="num">P80/P20</th></tr></thead><tbody>{filas}</tbody></table></div>
<div class="content">
<h2>Entre municipios, la distancia es mucho mayor</h2>
<p>Entre los municipios de más de {g.n(g.MIN_HAB_RANKING)} habitantes, el de más renta por persona es <a href="{g.ruta_mun(rico)}">{escape(rico['nombre'])}</a> ({g.euros(rico['renta'])}) y el de menos, <a href="{g.ruta_mun(pobre)}">{escape(pobre['nombre'])}</a> ({g.euros(pobre['renta'])}): {g.dec(rico['renta'] / pobre['renta'])} veces más. Puedes ver los extremos en los rankings de <a href="/municipios-mas-ricos-de-espana/">municipios más ricos</a> y <a href="/municipios-mas-pobres-de-espana/">más pobres</a>, y dentro de las grandes ciudades en los <a href="/barrios/">barrios</a>.</p>
</div>"""
    publicar(GUIAS[4][0], GUIAS[4][1], GUIAS[4][2], cuerpo, [
        ("¿Qué es el índice de Gini?",
         "Un indicador de desigualdad de 0 a 100: 0 si todos tienen la misma renta y 100 si una sola persona lo tiene todo."),
        ("¿Cuál es el índice de Gini de España?",
         f"{g.dec(d['gini'])} en {u}, según el Atlas de Distribución de Renta de los Hogares del INE."),
        ("¿Qué comunidad es la más desigual?",
         f"{mas_d['nombre']}, con un índice de Gini de {g.dec(mas_d['gini'])} en {u}."),
    ])


    # ================================================= análisis (datos del INE y de Hacienda ya cruzados)
    import statistics as st
    P = g.PROVINCIAS
    Dm, Fm = T["mun_demografia"], T["mun_fuentes"]
    nombre_cc = {ine: nombre for ine, nombre in g.COMUNIDADES.items()}
    cc_de = lambda m: nombre_cc.get(P[m["prov"]][2], P[m["prov"]][2])  # noqa: E731
    enl = lambda m: f'<a href="{g.ruta_mun(m)}">{escape(m["nombre"])}</a>'  # noqa: E731

    def contar(lista, clave):
        c = {}
        for m in lista:
            c[clave(m)] = c.get(clave(m), 0) + 1
        return sorted(c.items(), key=lambda x: -x[1])

    # ------------------------------------------------ 6. dónde están los más ricos y los más pobres
    top, cola = grandes[:100], grandes[-100:]
    cc_top, cc_cola = contar(top, cc_de), contar(cola, cc_de)
    art = lambda c: ("la " if c.startswith(("Comunidad", "Comunitat", "Región")) else "el " if c == "País Vasco" else "") + c  # noqa: E731
    pv_top, pv_cola = contar(top, lambda m: P[m["prov"]][1]), contar(cola, lambda m: P[m["prov"]][1])
    tres = sum(v for _, v in cc_top[:3])
    lista_cc = lambda c: ", ".join(f"{escape(k)} ({v})" for k, v in c)  # noqa: E731
    sin_top = sorted(set(nombre_cc[c] for c in nombre_cc if c not in ("Ceuta", "Melilla")) - {k for k, _ in cc_top})
    tabla = lambda ms: "".join(f'<tr><td>{i}</td><td>{enl(m)}</td><td>{escape(P[m["prov"]][1])}</td><td class="num">{g.euros(m["renta"])}</td></tr>' for i, m in enumerate(ms, 1))  # noqa: E731
    cuerpo = f"""<p class="lead">De los 100 municipios de más de {g.n(g.MIN_HAB_RANKING)} habitantes con más renta neta por persona en {u}, <strong>{tres} están en {escape(art(cc_top[0][0]))}, {escape(art(cc_top[1][0]))} y {escape(art(cc_top[2][0]))}</strong>. En el otro extremo, {cc_cola[0][1]} de los 100 con menos renta están en {escape(art(cc_cola[0][0]))}.</p>
<div class="content">
<h2>Los 100 más ricos, por comunidades</h2>
<p>{lista_cc(cc_top)}. {f"No hay ninguno en {', '.join(escape(x) for x in sin_top)}." if sin_top else ""}</p>
<p>Por provincias, los que más ponen en la lista son {lista_cc(pv_top[:5])}. Muchos son municipios de las afueras de las grandes ciudades, como los del norte y el oeste de Madrid, los del entorno de Barcelona o los del Gran Bilbao, y otros tantos son pueblos de Gipuzkoa.</p>
<h2>Los 100 más pobres, por comunidades</h2>
<p>{lista_cc(cc_cola)}. Por provincias: {lista_cc(pv_cola[:6])}.</p>
<p>La distancia entre los dos extremos es grande: el primero de la lista, {enl(top[0])}, tiene {g.euros(top[0]['renta'])} por persona, y el último, {enl(cola[-1])}, {g.euros(cola[-1]['renta'])}. Son {g.dec(top[0]['renta'] / cola[-1]['renta'])} veces más.</p>
<h2>Ojo: no es lo mismo renta que riqueza</h2>
<p>Estas cifras miden ingresos anuales (sueldos, pensiones, prestaciones, rentas del capital) después de impuestos, divididos entre todos los habitantes. No miden el patrimonio, como las casas, las tierras o los ahorros, ni descuentan el coste de la vida: un municipio puede tener menos renta pero también una vivienda mucho más barata.</p>
</div>
<h2>Los 25 primeros</h2>
<div class="table-wrap"><table class="data ranking"><thead><tr><th>#</th><th>Municipio</th><th>Provincia</th><th class="num">Por persona</th></tr></thead><tbody>{tabla(top[:25])}</tbody></table></div>
<div class="content"><p>La lista completa está en los <a href="/municipios-mas-ricos-de-espana/">municipios más ricos</a> y los <a href="/municipios-mas-pobres-de-espana/">más pobres de España</a>.</p></div>"""
    publicar(GUIAS[5][0], GUIAS[5][1], GUIAS[5][2], cuerpo, [
        ("¿Dónde están los municipios más ricos de España?",
         f"Sobre todo en {cc_top[0][0]}, {cc_top[1][0]} y {cc_top[2][0]}: {tres} de los 100 municipios de más de {g.n(g.MIN_HAB_RANKING)} habitantes con más renta por persona en {u}."),
        ("¿Y los más pobres?", f"{cc_cola[0][1]} de los 100 con menos renta por persona están en {art(cc_cola[0][0])}, según el INE ({u})."),
        ("¿La renta mide la riqueza?", "No. Mide los ingresos de un año después de impuestos; el patrimonio (viviendas, ahorros) no entra."),
    ])

    # ------------------------------------------------ 7. capitales de provincia
    caps = []
    for p, nom in CAPITALES.items():
        cands = [m for m in con_dato if m["prov"] == p and _norm(nom)[:5] in _norm(m["nombre"])]
        if cands:
            m = max(cands, key=lambda m: m["poblacion"] or 0)
            prov = g.agregado(T, g.clave_prov(p))[-1]
            if prov:
                caps.append((m, prov))
    caps.sort(key=lambda x: -x[0]["renta"])
    debajo = [m for m, pv in caps if m["renta"] < pv]
    mas_dif = max(caps, key=lambda x: x[0]["renta"] / x[1])
    menos_dif = sorted(caps, key=lambda x: x[0]["renta"] / x[1])[:3]
    filas = "".join(f'<tr><td>{i}</td><td>{enl(m)}</td><td class="num">{g.euros(m["renta"])}</td><td class="num">{g.euros(pv)}</td>'
                    f'<td class="num">{"+" if m["renta"] >= pv else ""}{g.pct((m["renta"] / pv - 1) * 100)}</td></tr>' for i, (m, pv) in enumerate(caps, 1))
    cuerpo = f"""<p class="lead">La capital de provincia con más renta neta por persona en {u} es <strong>{escape(caps[0][0]['nombre'])}</strong> ({g.euros(caps[0][0]['renta'])}) y la que menos, <strong>{escape(caps[-1][0]['nombre'])}</strong> ({g.euros(caps[-1][0]['renta'])}). {"Y todas, sin excepción, superan la media de su provincia." if not debajo else f"{len(debajo)} quedan por debajo de la media de su provincia."}</p>
<div class="content">
<h2>Por qué la capital suele tener más renta</h2>
<p>En las capitales se concentran la administración pública, los hospitales, las universidades y buena parte de los servicios, y en los pueblos de alrededor suele vivir más gente mayor, con más peso de las pensiones en los ingresos. La diferencia es mayor en las provincias con muchos municipios rurales: en {escape(mas_dif[0]['nombre'])} la renta por persona es un {g.pct((mas_dif[0]['renta'] / mas_dif[1] - 1) * 100, 0)} más alta que la media de su provincia.</p>
<p>En cambio, donde hay otras zonas con mucha renta fuera de la capital, la diferencia casi desaparece: {g_lista([f"{escape(m['nombre'])} ({'+' if m['renta'] >= pv else ''}{g.pct((m['renta'] / pv - 1) * 100)})" for m, pv in menos_dif])} apenas superan la media de su provincia.</p>
</div>
<div class="table-wrap"><table class="data ranking"><thead><tr><th>#</th><th>Capital</th><th class="num">Renta por persona</th><th class="num">Media de la provincia</th><th class="num">Diferencia</th></tr></thead><tbody>{filas}</tbody></table></div>
<div class="content"><p>Ceuta y Melilla no están en la tabla porque son a la vez ciudad y territorio. Para comparar con otras ciudades grandes, mira el ranking de <a href="/ciudades-mas-ricas-de-espana/">ciudades más ricas de España</a>.</p></div>"""
    publicar(GUIAS[6][0], GUIAS[6][1], GUIAS[6][2], cuerpo, [
        ("¿Cuál es la capital de provincia más rica de España?", f"{caps[0][0]['nombre']}, con {g.euros(caps[0][0]['renta'])} netos por persona en {u}, según el INE."),
        ("¿Y la que tiene menos renta?", f"{caps[-1][0]['nombre']}, con {g.euros(caps[-1][0]['renta'])} por persona en {u}."),
        ("¿Las capitales tienen más renta que su provincia?",
         "Sí, todas las capitales de provincia superan la renta media de su provincia." if not debajo else f"La mayoría; {len(debajo)} quedan por debajo."),
    ])

    # ------------------------------------------------ 8. pueblos y ciudades
    bandas = [(0, 1000, "Menos de 1.000"), (1000, 5000, "De 1.000 a 5.000"), (5000, 20000, "De 5.000 a 20.000"),
              (20000, 100000, "De 20.000 a 100.000"), (100000, 10 ** 9, "Más de 100.000")]
    filas_b, B = "", []
    for a, b, et in bandas:
        xs = [m for m in con_dato if m["poblacion"] and a <= m["poblacion"] < b]
        med = lambda f: st.median(v for m in xs if (v := f(m)) is not None)  # noqa: E731
        fila = {"et": et, "n": len(xs), "pob": sum(m["poblacion"] for m in xs), "persona": med(lambda m: m["renta"]),
                "hogar": med(lambda m: m["hogar"]), "edad": med(lambda m: Dm.ultimo(m["cod"], "Edad media de la población")),
                "mayores": med(lambda m: Dm.ultimo(m["cod"], "Porcentaje de población de 65 y más años")),
                "tam": med(lambda m: Dm.ultimo(m["cod"], "Tamaño medio del hogar")),
                "pens": med(lambda m: Fm.ultimo(m["cod"], "Fuente de ingreso: pensiones"))}
        B.append(fila)
        filas_b += (f'<tr><td>{et}</td><td class="num">{g.n(fila["n"])}</td><td class="num">{g.euros(fila["persona"])}</td><td class="num">{g.euros(fila["hogar"])}</td>'
                    f'<td class="num">{g.dec(fila["edad"])}</td><td class="num">{g.pct(fila["mayores"])}</td><td class="num">{g.dec(fila["tam"])}</td><td class="num">{g.pct(fila["pens"])}</td></tr>')
    peq, med2, gran = B[0], B[1], B[-1]
    total_pob = sum(x["pob"] for x in B)
    cuerpo = f"""<p class="lead">El municipio típico de más de 100.000 habitantes tiene una renta de {g.euros(gran['persona'])} por persona, y el de menos de 1.000, {g.euros(peq['persona'])}. {"Los pueblos más pequeños salen por encima de los de 1.000 a 5.000 habitantes (" + g.euros(med2['persona']) + "): no es que se gane más, es que viven pocas personas por casa y muchas son jubiladas." if peq['persona'] > med2['persona'] else ""}</p>
<div class="table-wrap"><table class="data"><thead><tr><th>Habitantes</th><th class="num">Municipios</th><th class="num">Renta por persona</th><th class="num">Renta por hogar</th><th class="num">Edad media</th><th class="num">Mayores de 65</th><th class="num">Personas por hogar</th><th class="num">Peso de las pensiones</th></tr></thead><tbody>{filas_b}</tbody></table></div>
<div class="content">
<p>Cada cifra es la del municipio mediano de su grupo: la mitad de los municipios está por encima y la otra mitad por debajo. Así un pueblo con unos pocos vecinos muy ricos no mueve el resultado.</p>
<h2>La trampa de la renta por persona en los pueblos</h2>
<p>En los municipios de menos de 1.000 habitantes la edad media es de {g.dec(peq['edad'])} años, el {g.pct(peq['mayores'])} de los vecinos tiene más de 65 y en cada casa viven {g.dec(peq['tam'])} personas de media. Hay muy pocos niños, que cuentan como personas pero no tienen ingresos, y muchas pensiones, que son ingresos fijos: el {g.pct(peq['pens'])} de la renta de estos hogares viene de pensiones, frente al {g.pct(gran['pens'])} en las ciudades grandes.</p>
<p>Por eso, si miramos la renta <strong>por hogar</strong>, el orden cambia: el hogar típico de un pueblo pequeño ingresa {g.euros(peq['hogar'])} al año y el de una ciudad de más de 100.000 habitantes, {g.euros(gran['hogar'])}. Las dos formas de medir son correctas, pero responden a preguntas distintas (lo explicamos en <a href="/guias/renta-por-persona-o-por-hogar/">renta por persona o por hogar</a>).</p>
<h2>Muchos pueblos, poca gente</h2>
<p>Los {g.n(peq['n'])} municipios de menos de 1.000 habitantes son más de la mitad de los de España, pero en ellos vive solo el {g.pct(peq['pob'] / total_pob * 100)} de la población. En las {g.n(gran['n'])} ciudades de más de 100.000 vive el {g.pct(gran['pob'] / total_pob * 100)}.</p>
</div>"""
    publicar(GUIAS[7][0], GUIAS[7][1], GUIAS[7][2], cuerpo, [
        ("¿Se gana más en las ciudades que en los pueblos?",
         f"Por hogar, sí: el hogar típico de una ciudad de más de 100.000 habitantes ingresa {g.euros(gran['hogar'])} netos al año y el de un pueblo de menos de 1.000, {g.euros(peq['hogar'])} ({u})."),
        ("¿Por qué algunos pueblos pequeños tienen una renta por persona alta?",
         "Porque viven pocas personas por hogar, hay pocos niños y muchas pensiones: la renta se reparte entre menos gente."),
        ("¿Cuánta gente vive en pueblos de menos de 1.000 habitantes?", f"El {g.pct(peq['pob'] / total_pob * 100)} de la población de los municipios con datos del INE."),
    ])

    # ------------------------------------------------ 9. cuánto ha subido la renta
    i_ini = next(i for i, v in enumerate(serie_es) if v)  # primer año con el total de España (y de las comunidades)
    a_ini = anios[i_ini]
    sube = []
    for c in ccaa:
        v0 = c["serie"][i_ini]
        if v0:
            sube.append((c, (c["persona"] / v0 - 1) * 100, v0))
    sube.sort(key=lambda x: -x[1])
    es0 = serie_es[i_ini]
    crec_es = (d["persona"] / es0 - 1) * 100 if es0 else None
    diez = [m for m in con_dato if (m["poblacion"] or 0) >= 10000 and m["serie"][i_ini]]
    for m in diez:
        m["_crec"] = (m["renta"] / m["serie"][i_ini] - 1) * 100
    diez.sort(key=lambda m: -m["_crec"])
    med_crec = st.median(m["_crec"] for m in diez)
    filas_c = "".join(f'<tr><td><a href="{c["ruta"]}">{escape(c["nombre"])}</a></td><td class="num">{g.euros(v0)}</td><td class="num">{g.euros(c["persona"])}</td><td class="num">+{g.pct(x)}</td></tr>' for c, x, v0 in sube)
    tabla_m = lambda ms: "".join(f'<tr><td>{enl(m)}</td><td>{escape(P[m["prov"]][1])}</td><td class="num">{g.euros(m["serie"][i_ini])}</td><td class="num">{g.euros(m["renta"])}</td><td class="num">{"+" if m["_crec"] >= 0 else ""}{g.pct(m["_crec"])}</td></tr>' for m in ms)  # noqa: E731
    islas = sum(1 for m in diez[:20] if P[m["prov"]][1] in ("Illes Balears", "Las Palmas", "Santa Cruz de Tenerife"))
    cab_m = f'<thead><tr><th>Municipio</th><th>Provincia</th><th class="num">{a_ini}</th><th class="num">{u}</th><th class="num">Subida</th></tr></thead>'
    cuerpo = f"""<p class="lead">Entre {a_ini} y {u}, la renta neta media por persona en España pasó de {g.euros(es0)} a {g.euros(d['persona'])}: un <strong>{g.pct(crec_es)} más</strong>. Son euros de cada año, sin descontar la subida de los precios.</p>
<div class="content">
<h2>Por comunidades</h2>
<p>La que más ha subido es {escape(sube[0][0]['nombre'])} ({g.pct(sube[0][1])}) y la que menos, {escape(sube[-1][0]['nombre'])} ({g.pct(sube[-1][1])}).</p>
</div>
<div class="table-wrap"><table class="data"><thead><tr><th>Comunidad</th><th class="num">{a_ini}</th><th class="num">{u}</th><th class="num">Subida</th></tr></thead><tbody>{filas_c}</tbody></table></div>
<div class="content">
<h2>Los municipios donde más ha subido</h2>
<p>Entre los {g.n(len(diez))} municipios de más de 10.000 habitantes, la subida típica ha sido del {g.pct(med_crec)}. {f"De los 20 que más han subido, {islas} están en Baleares o Canarias, casi todos municipios muy turísticos." if islas >= 8 else ""}</p>
</div>
<div class="table-wrap"><table class="data">{cab_m}<tbody>{tabla_m(diez[:15])}</tbody></table></div>
<div class="content"><h2>Y donde menos</h2></div>
<div class="table-wrap"><table class="data">{cab_m}<tbody>{tabla_m(list(reversed(diez[-15:])))}</tbody></table></div>
<div class="content">
<h2>¿Por qué desde {a_ini}?</h2>
<p>El INE publica el Atlas de renta desde 2015, pero los totales de España y de cada comunidad con la metodología actual empiezan en {a_ini}. Para comparar todo con la misma base, usamos ese año también en los municipios.</p>
</div>"""
    publicar(GUIAS[8][0], GUIAS[8][1], GUIAS[8][2], cuerpo, [
        (f"¿Cuánto ha subido la renta en España desde {a_ini}?", f"Un {g.pct(crec_es)}: de {g.euros(es0)} a {g.euros(d['persona'])} netos por persona en {u}, sin descontar la inflación."),
        ("¿Qué comunidad ha subido más?", f"{sube[0][0]['nombre']}, un {g.pct(sube[0][1])} entre {a_ini} y {u}."),
        ("¿Dónde ha subido más la renta?", f"Entre los municipios de más de 10.000 habitantes, en {diez[0]['nombre']} ({P[diez[0]['prov']][1]}): un {g.pct(diez[0]['_crec'])}."),
    ])

    # ------------------------------------------------ 10. cuánto se lleva el alquiler
    A = g.ALQ
    esf = []
    if A:
        anio_a = A["anios"][-1]
        for m in con_dato:
            f = g.alq_ultimo(A["mun"].get(m["cod"]))
            if f and (f[g.I_N] or 0) >= g.MIN_VIV_ALQUILER_ANALISIS and m["hogar"]:
                esf.append((f[g.I_EUR] * 12 / m["hogar"] * 100, m, f[g.I_EUR]))
        esf.sort(key=lambda x: x[0])
    if esf:
        med_e = st.median(e for e, _, _ in esf)
        grandes_c = sorted((x for x in esf if (x[1]["poblacion"] or 0) >= 200000), key=lambda x: -x[0])
        fila_e = lambda x: f'<tr><td>{enl(x[1])}</td><td class="num">{g.euros(x[2])}</td><td class="num">{g.euros(x[1]["hogar"])}</td><td class="num">{g.pct(x[0])}</td></tr>'  # noqa: E731
        cab_e = '<thead><tr><th>Municipio</th><th class="num">Alquiler mediano al mes</th><th class="num">Renta media por hogar al año</th><th class="num">Alquiler / renta</th></tr></thead>'
        cuerpo = f"""<p class="lead">En el municipio típico con datos suficientes, pagar un año del alquiler mediano equivale al <strong>{g.pct(med_e)}</strong> de la renta neta media de sus hogares. Donde más pesa es en {enl(esf[-1][1])} ({g.pct(esf[-1][0])}) y donde menos, en {enl(esf[0][1])} ({g.pct(esf[0][0])}).</p>
<div class="content">
<h2>Cómo lo hemos calculado</h2>
<p>Dividimos lo que cuesta un año del alquiler mediano de un piso en cada municipio (datos de Hacienda de {anio_a}, a partir de los contratos declarados) entre la renta neta media por hogar del INE de {u}. Solo entran los {g.n(len(esf))} municipios con al menos {g.n(g.MIN_VIV_ALQUILER_ANALISIS)} pisos alquilados declarados, para que la cifra sea fiable.</p>
<p>Es una aproximación: la renta media es la de todos los hogares, también los que tienen casa en propiedad, y los inquilinos suelen ingresar menos que la media. El esfuerzo real de quien alquila es, por tanto, mayor que el de la tabla. Pero sirve para comparar municipios entre sí.</p>
<h2>Las ciudades de más de 200.000 habitantes</h2>
</div>
<div class="table-wrap"><table class="data">{cab_e}<tbody>{"".join(fila_e(x) for x in grandes_c)}</tbody></table></div>
<div class="content"><h2>Donde el alquiler pesa más</h2>
<p>Muchos de los municipios de esta lista están en la costa o junto a las grandes ciudades, donde los alquileres son altos sin que la renta de los vecinos lo sea tanto.</p></div>
<div class="table-wrap"><table class="data">{cab_e}<tbody>{"".join(fila_e(x) for x in reversed(esf[-15:]))}</tbody></table></div>
<div class="content"><h2>Donde pesa menos</h2></div>
<div class="table-wrap"><table class="data">{cab_e}<tbody>{"".join(fila_e(x) for x in esf[:15])}</tbody></table></div>
<div class="content"><p>El precio del alquiler de cada municipio está en su página y en la sección de <a href="/alquiler/">alquiler</a>.</p></div>"""
        publicar(GUIAS[9][0], GUIAS[9][1], GUIAS[9][2], cuerpo, [
            ("¿Qué parte de la renta se va en el alquiler?", f"En el municipio típico, un año de alquiler mediano equivale al {g.pct(med_e)} de la renta neta media de los hogares ({anio_a} y {u})."),
            ("¿En qué gran ciudad pesa más el alquiler?", f"En {grandes_c[0][1]['nombre']}: el alquiler mediano ({g.euros(grandes_c[0][2])} al mes) equivale al {g.pct(grandes_c[0][0])} de la renta media de un hogar." if grandes_c else "No hay datos suficientes."),
            ("¿Es el esfuerzo real de quien alquila?", "Es una aproximación por lo bajo: la renta media incluye a los propietarios, y quienes alquilan suelen ingresar menos."),
        ], (AEAT_IRPF,))

    # ------------------------------------------------ 11. pensiones o salarios
    sal = lambda m: Fm.ultimo(m["cod"], "Fuente de ingreso: salario")  # noqa: E731
    pen = lambda m: Fm.ultimo(m["cod"], "Fuente de ingreso: pensiones")  # noqa: E731
    con_f = [m for m in con_dato if sal(m) is not None and pen(m) is not None]
    pm = [m for m in con_f if pen(m) > sal(m)]
    if pm:
        pv_pm = contar(pm, lambda m: P[m["prov"]][1])
        pob_pm = sum(m["poblacion"] or 0 for m in pm)
        med_pm = lambda f: st.median(v for m in pm if (v := f(m)) is not None)  # noqa: E731
        edad_pm = med_pm(lambda m: Dm.ultimo(m["cod"], "Edad media de la población"))
        may_pm = med_pm(lambda m: Dm.ultimo(m["cod"], "Porcentaje de población de 65 y más años"))
        pob_med = st.median(m["poblacion"] for m in pm if m["poblacion"])
        mayores5 = sorted((m for m in pm if (m["poblacion"] or 0) >= 5000), key=lambda m: -(m["poblacion"] or 0))
        filas_p = "".join(f'<tr><td>{enl(m)}</td><td>{escape(P[m["prov"]][1])}</td><td class="num">{g.n(m["poblacion"])}</td><td class="num">{g.pct(pen(m))}</td><td class="num">{g.pct(sal(m))}</td></tr>'
                          for m in sorted(pm, key=lambda m: -(m["poblacion"] or 0))[:25])
        cuerpo = f"""<p class="lead">En España, el {g.pct(d['fuentes']['Salarios'])} de la renta bruta de los hogares viene de los salarios y el {g.pct(d['fuentes']['Pensiones'])} de las pensiones. Pero hay <strong>{g.n(len(pm))} municipios</strong> (de {g.n(len(con_f))} con datos) donde las pensiones aportan más que el trabajo asalariado.</p>
<div class="content">
<h2>Cómo son estos municipios</h2>
<p>Son casi todos pueblos pequeños: el mediano tiene {g.n(pob_med)} habitantes, una edad media de {g.dec(edad_pm)} años y un {g.pct(may_pm)} de vecinos mayores de 65. Entre todos suman {g.n(pob_pm)} habitantes, el {g.pct(pob_pm / sum(m['poblacion'] or 0 for m in con_f) * 100)} de la población. {f"Solo {len(mayores5)} pasan de 5.000 habitantes: {g_lista([escape(m['nombre']) for m in mayores5])}." if mayores5 else "Ninguno pasa de 5.000 habitantes."}</p>
<h2>En qué provincias están</h2>
<p>{", ".join(f"{escape(k)} ({v})" for k, v in pv_pm[:8])}. Son sobre todo provincias del interior y del noroeste, con muchos pueblos envejecidos.</p>
<h2>Qué significa para la renta</h2>
<p>Que vivan de pensiones no quiere decir que su renta por persona sea baja: como viven pocas personas por hogar y casi no hay niños, la renta se reparte entre menos gente (lo explicamos en <a href="/guias/renta-pueblos-y-ciudades/">pueblos y ciudades</a>). Lo que sí indica es una población muy envejecida.</p>
</div>
<h2>Los más poblados</h2>
<div class="table-wrap"><table class="data"><thead><tr><th>Municipio</th><th>Provincia</th><th class="num">Habitantes</th><th class="num">Pensiones</th><th class="num">Salarios</th></tr></thead><tbody>{filas_p}</tbody></table></div>
<div class="content"><p>Los porcentajes son la parte de la renta bruta de los hogares que viene de cada fuente, según el INE ({u}). El resto son otras prestaciones, como el paro, y otros ingresos, como el trabajo por cuenta propia, los alquileres o los intereses. Más detalle en <a href="/guias/renta-y-salario/">renta y salario</a>.</p></div>"""
        publicar(GUIAS[10][0], GUIAS[10][1], GUIAS[10][2], cuerpo, [
            ("¿En cuántos municipios pesan más las pensiones que los salarios?", f"En {g.n(len(pm))} de los {g.n(len(con_f))} municipios con datos del INE ({u})."),
            ("¿En qué provincias hay más?", f"{pv_pm[0][0]} ({pv_pm[0][1]} municipios), {pv_pm[1][0]} ({pv_pm[1][1]}) y {pv_pm[2][0]} ({pv_pm[2][1]})."),
            ("¿Qué parte de la renta viene de las pensiones en España?", f"El {g.pct(d['fuentes']['Pensiones'])} de la renta bruta de los hogares en {u}; los salarios, el {g.pct(d['fuentes']['Salarios'])}."),
        ])

    # ------------------------------------------------ 12. impuestos y cotizaciones
    xs = [m for m in con_dato if m["bruta"] and m["renta"] and (m["poblacion"] or 0) >= 10000]
    for m in xs:
        m["_imp"] = (1 - m["renta"] / m["bruta"]) * 100
    xs.sort(key=lambda m: -m["_imp"])
    med_imp = st.median(m["_imp"] for m in xs)
    imp_es = (d["bruta"] - d["persona"]) / d["bruta"] * 100
    quint = sorted(xs, key=lambda m: m["bruta"])
    k = len(quint) // 5
    q_bajo, q_alto = st.median(m["_imp"] for m in quint[:k]), st.median(m["_imp"] for m in quint[-k:])
    fila_i = lambda m: f'<tr><td>{enl(m)}</td><td>{escape(P[m["prov"]][1])}</td><td class="num">{g.euros(m["bruta"])}</td><td class="num">{g.euros(m["renta"])}</td><td class="num">{g.pct(m["_imp"])}</td></tr>'  # noqa: E731
    cab_i = '<thead><tr><th>Municipio</th><th>Provincia</th><th class="num">Bruta por persona</th><th class="num">Neta por persona</th><th class="num">Se va en impuestos</th></tr></thead>'
    cm = [m for m in xs if m["prov"] in ("51", "52")]
    cuerpo = f"""<p class="lead">La renta bruta es lo que se ingresa antes de pagar el IRPF y las cotizaciones a la Seguridad Social; la neta, lo que queda después. En España, la diferencia es del <strong>{g.pct(imp_es)}</strong>: de {g.euros(d['bruta'])} brutos por persona quedan {g.euros(d['persona'])} netos ({u}).</p>
<div class="content">
<h2>Cuanta más renta, más porcentaje</h2>
<p>El IRPF es progresivo: el tipo sube a medida que sube la renta. Se ve muy claro municipio a municipio. Entre los de más de 10.000 habitantes, en el 20 % con menos renta bruta se va de media el {g.pct(q_bajo)} en impuestos y cotizaciones, y en el 20 % con más, el {g.pct(q_alto)}. El municipio típico se queda en el {g.pct(med_imp)}.</p>
{f"<p>Ceuta y Melilla salen con los porcentajes más bajos porque sus residentes tienen una bonificación especial en el IRPF.</p>" if cm else ""}
</div>
<h2>Donde más se paga</h2>
<div class="table-wrap"><table class="data">{cab_i}<tbody>{"".join(fila_i(m) for m in xs[:15])}</tbody></table></div>
<div class="content"><p>Son los mismos que encabezan los <a href="/municipios-mas-ricos-de-espana/">municipios más ricos</a>: no pagan más porque haya otros impuestos, sino porque ingresan más y les toca un tipo de IRPF más alto.</p></div>
<h2>Donde menos</h2>
<div class="table-wrap"><table class="data">{cab_i}<tbody>{"".join(fila_i(m) for m in reversed(xs[-15:]))}</tbody></table></div>
<div class="content">
<h2>Qué entra en la cuenta</h2>
<p>La diferencia entre bruta y neta incluye el IRPF y las cotizaciones sociales que paga el trabajador. No incluye el IVA ni otros impuestos sobre el consumo o el patrimonio, como el IBI. Tampoco las cotizaciones que paga la empresa, que no llegan a aparecer en la renta de los hogares.</p>
</div>"""
    publicar(GUIAS[11][0], GUIAS[11][1], GUIAS[11][2], cuerpo, [
        ("¿Cuánto se paga de media en impuestos sobre la renta en España?", f"Entre IRPF y cotizaciones, el {g.pct(imp_es)} de la renta bruta de los hogares en {u}, según el INE."),
        ("¿Dónde se paga más?", f"Entre los municipios de más de 10.000 habitantes, en {xs[0]['nombre']}: el {g.pct(xs[0]['_imp'])} de su renta bruta."),
        ("¿Incluye el IVA?", "No. Solo el IRPF y las cotizaciones sociales del trabajador, que son lo que separa la renta bruta de la neta."),
    ])

    # ------------------------------------------------ índice
    tarjetas = "".join(f'<a class="card" href="/guias/{s}/"><h3>{escape(t)}</h3><p>{escape(ds)}</p></a>' for s, t, ds in GUIAS)
    g.guardar("/guias/", g.pagina("/guias/", f"Guías sobre la renta en España | {g.SITIO}",
                                  "Guías para entender la renta media: qué es, cómo se calcula, por comunidades, por hogar, salarios y desigualdad.",
                                  f'<h1>Guías sobre la renta</h1><p class="lead">Qué significan las cifras de renta del INE y cómo leerlas, con los datos de {u} ya calculados.</p><div class="grid">{tarjetas}</div>',
                                  [("Guías", None)]))
    return ["/guias/"] + rutas
