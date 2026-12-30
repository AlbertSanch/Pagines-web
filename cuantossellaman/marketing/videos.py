"""Genera vídeos verticales (1080x1920, MP4) para TikTok, Reels y Shorts con los colores de la web.

Cada vídeo es una lista de escenas; cada escena, una lista de elementos que aparecen uno detrás de otro
(con un pequeño deslizamiento hacia arriba). Sin voz ni música: el sonido se elige en TikTok.
El texto se mantiene en la zona central, lejos de los botones de TikTok (derecha y abajo).

Con --voz MODELO.onnx añade una voz en off (Piper, https://github.com/rhasspy/piper) con las frases de VOCES:
cada escena dura lo que haga falta para que la voz termine su frase.

Uso: python cuantossellaman/marketing/videos.py CARPETA_DE_SALIDA [--voz MODELO.onnx] [nombre_del_video ...]
Necesita Pillow, numpy, ffmpeg y la fuente Inter (/usr/share/fonts/opentype/inter/); para la voz, pip install piper-tts.
"""
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FUENTES = "/usr/share/fonts/opentype/inter/"
AZUL, AZUL_OSCURO, BLANCO, CLARO, NARANJA = (63, 81, 196), (38, 50, 140), (255, 255, 255), (214, 220, 250), (232, 163, 61)
MARGEN = 90            # margen izquierdo
ANCHO = W - 2 * MARGEN - 60   # un poco menos por la derecha (botones de TikTok)
ENTRADA = 0.45         # segundos que tarda en aparecer cada elemento
DESLIZ = 60            # píxeles que sube al aparecer


def fuente(peso, tam):
    return ImageFont.truetype(f"{FUENTES}Inter-{peso}.otf", tam)


def partir(texto, f, ancho):
    """Parte el texto en líneas que caben en el ancho."""
    lineas = []
    for parrafo in texto.split("\n"):
        actual = ""
        for palabra in parrafo.split():
            prueba = (actual + " " + palabra).strip()
            if f.getlength(prueba) <= ancho:
                actual = prueba
            else:
                if actual:
                    lineas.append(actual)
                actual = palabra
        lineas.append(actual)
    return lineas


def bloque(texto, peso, tam, color, interlinea=1.18, fondo=None):
    """Imagen RGBA con el texto (y una píldora de fondo si se pide)."""
    f = fuente(peso, tam)
    lineas = partir(texto, f, ANCHO - (60 if fondo else 0))
    alto_linea = int(tam * interlinea)
    ancho = int(max(f.getlength(l) for l in lineas)) + (60 if fondo else 0)
    alto = alto_linea * len(lineas) + (36 if fondo else 0) + int(tam * 0.25)
    img = Image.new("RGBA", (ancho + 4, alto), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if fondo:
        d.rounded_rectangle((0, 0, ancho, alto - int(tam * 0.25)), radius=alto // 2, fill=fondo)
    for i, l in enumerate(lineas):
        d.text((30 if fondo else 0, (18 if fondo else 0) + i * alto_linea), l, font=f, fill=color)
    return img


def fila(izq, der, tam=58):
    """Fila de lista: texto a la izquierda y cifra a la derecha, sobre una tarjeta translúcida."""
    fi, fd = fuente("Bold", tam), fuente("ExtraBold", tam)
    alto = int(tam * 1.9)
    img = Image.new("RGBA", (ANCHO, alto), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, ANCHO, alto), radius=24, fill=(255, 255, 255, 34))
    d.text((32, alto // 2), izq, font=fi, fill=BLANCO, anchor="lm")
    if der:
        d.text((ANCHO - 32, alto // 2), der, font=fd, fill=NARANJA, anchor="rm")
    return img


def elemento(tipo, *args):
    if tipo == "gancho":
        return bloque(args[0], "ExtraBold", 104, BLANCO, 1.12)
    if tipo == "titulo":
        return bloque(args[0], "ExtraBold", 82, BLANCO, 1.15)
    if tipo == "texto":
        return bloque(args[0], "SemiBold", 56, CLARO, 1.3)
    if tipo == "cifra":
        return bloque(args[0], "ExtraBold", 190, NARANJA, 1.0)
    if tipo == "fila":
        return fila(*args)
    if tipo == "web":
        return bloque("cuantossellaman.es", "ExtraBold", 64, AZUL_OSCURO, 1.0, fondo=NARANJA)
    raise ValueError(tipo)


def fondo():
    """Degradado vertical azul con la marca arriba."""
    y = np.linspace(0, 1, H)[:, None, None]
    arr = (np.array(AZUL) * (1 - y) + np.array(AZUL_OSCURO) * y).astype(np.uint8)
    img = Image.fromarray(np.broadcast_to(arr, (H, W, 3)).copy())
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((MARGEN, 150, MARGEN + 76, 226), radius=18, fill=BLANCO)
    d.text((MARGEN + 38, 189), "?", font=fuente("ExtraBold", 54), fill=AZUL, anchor="mm")
    d.text((MARGEN + 100, 188), "¿Cuántos se llaman?", font=fuente("Bold", 44), fill=BLANCO, anchor="lm")
    return img


def suave(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def sintetizar(texto, modelo, velocidad):
    """Devuelve (muestras int16, frecuencia) de la frase dicha por la voz de Piper."""
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        subprocess.run([sys.executable, "-m", "piper", "-m", modelo, "-f", tmp.name, "--length-scale", str(velocidad)],
                       input=texto.encode("utf-8"), check=True, capture_output=True)
        with wave.open(tmp.name) as w:
            audio, frecuencia = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16), w.getframerate()
    return acortar_pausas(audio, frecuencia), frecuencia


def acortar_pausas(audio, frecuencia, maximo=0.18, umbral=600):
    """Las voces de Piper hacen pausas largas en cada coma: las deja en `maximo` segundos como mucho."""
    ventana = frecuencia // 100  # trozos de 10 ms
    trozos = [audio[i:i + ventana] for i in range(0, len(audio), ventana)]
    salida, seguidos = [], 0
    for t in trozos:
        silencio = np.abs(t.astype(np.int32)).max(initial=0) < umbral
        seguidos = seguidos + 1 if silencio else 0
        if seguidos * 0.01 <= maximo:
            salida.append(t)
    return np.concatenate(salida) if salida else audio


def pista_de_voz(nombre, escenas, modelo, velocidad=1.0):
    """Sintetiza la frase de cada escena, alarga las escenas que se quedan cortas y monta la pista de audio."""
    lineas = VOCES[nombre]
    assert len(lineas) == len(escenas), f"{nombre}: {len(lineas)} frases para {len(escenas)} escenas"
    nuevas, trozos, frecuencia = [], [], 16000
    for (dur, sep, elems), linea in zip(escenas, lineas):
        audio = np.zeros(0, dtype=np.int16)
        if linea:
            audio, frecuencia = sintetizar(linea, modelo, velocidad)
        dur = max(dur, 0.25 + len(audio) / frecuencia + 0.5)
        dur = round(dur * FPS) / FPS
        hueco = np.zeros(int(0.25 * frecuencia), dtype=np.int16)
        trozo = np.concatenate([hueco, audio])
        trozo = np.concatenate([trozo, np.zeros(max(0, int(dur * frecuencia) - len(trozo)), dtype=np.int16)])
        trozos.append(trozo[:int(dur * frecuencia)])
        nuevas.append((dur, sep, elems))
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    with wave.open(tmp.name, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frecuencia)
        w.writeframes(np.concatenate(trozos).tobytes())
    return nuevas, tmp.name


def render(nombre, escenas, salida, voz=None):
    """escenas: [(duración, separación entre elementos, [elementos])]"""
    base = fondo()
    ruta = Path(salida) / f"{nombre}.mp4"
    audio = ["-f", "lavfi", "-t", str(sum(d for d, _, _ in escenas)), "-i", "anullsrc=r=44100:cl=stereo"]
    if voz:
        escenas, wav = pista_de_voz(nombre, escenas, voz)
        audio = ["-i", wav]
    total = sum(d for d, _, _ in escenas)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           *audio, "-ar", "44100", "-ac", "2",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
           "-movflags", "+faststart", str(ruta)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for duracion, sep, elems in escenas:
        imgs = [elemento(*e) for e in elems]
        # colocar los elementos centrados en vertical en la zona útil (entre la marca y los botones de abajo)
        huecos = 34
        alto_total = sum(i.height for i in imgs) + huecos * (len(imgs) - 1)
        y = 300 + max(0, (1350 - alto_total) // 2)
        posiciones = []
        for i in imgs:
            posiciones.append(y)
            y += i.height + huecos
        for k in range(int(duracion * FPS)):
            t = k / FPS
            frame = base.copy()
            salida_esc = suave((t - (duracion - 0.3)) / 0.3)  # se desvanece al final de la escena
            for n_el, (img, py) in enumerate(zip(imgs, posiciones)):
                p = suave((t - n_el * sep) / ENTRADA)
                if p <= 0:
                    continue
                alfa = p * (1 - salida_esc)
                capa = img.copy()
                capa.putalpha(capa.getchannel("A").point(lambda a: int(a * alfa)))
                frame.paste(capa, (MARGEN, int(py + (1 - p) * DESLIZ)), capa)
            ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    ff.wait()
    print(ruta, f"{total:.0f} s")


CIERRE = lambda pregunta: (4.0, 0.5, [("titulo", pregunta), ("texto", "Busca el tuyo:"), ("web",)])  # noqa: E731

VIDEOS = {
    "1-lucia-destronada": [
        (3.0, 0.0, [("gancho", "Lucía ha perdido el trono")]),
        (4.5, 0.6, [("texto", "Fue el nombre más puesto a las niñas en España"), ("cifra", "21 años"), ("texto", "seguidos… hasta 2024")]),
        (5.5, 0.55, [("titulo", "Bebés de 2024"), ("fila", "1. Sofía", "3.325"), ("fila", "2. Lucía", "2.830"), ("fila", "3. Martina", "2.364"),
                     ("fila", "4. María", "2.189"), ("fila", "5. Vega", "2.129")]),
        CIERRE("¿Conoces a alguna Sofía de menos de 5 años?"),
    ],
    "2-nombres-en-extincion": [
        (3.0, 0.0, [("gancho", "Estos nombres van a desaparecer")]),
        (3.5, 0.5, [("texto", "Los llevan miles de personas en España…"), ("titulo", "pero casi todas mayores")]),
        (7.0, 0.7, [("fila", "Josefa", "71,6 años"), ("fila", "Dolores", "70,1 años"), ("fila", "Consuelo", "70,1 años"),
                    ("fila", "Vicenta", "73,9 años"), ("fila", "Saturnino", "70,1 años"), ("texto", "Edad media de quienes se llaman así")]),
        (4.0, 0.6, [("cifra", "225.853"), ("texto", "mujeres se llaman Josefa. Desde 2002 nunca ha estado entre los 100 nombres más puestos a las niñas")]),
        CIERRE("¿Tu abuela se llama así?"),
    ],
    "3-daenerys": [
        (3.0, 0.0, [("gancho", "En España hay 305 niñas que se llaman Daenerys")]),
        (5.5, 0.6, [("titulo", "Juego de Tronos en el registro"), ("fila", "Daenerys", "305"), ("fila", "Khaleesi", "49"), ("fila", "Arya", "2.022")]),
        (4.0, 0.6, [("texto", "Edad media de las Aryas:"), ("cifra", "5 años")]),
        CIERRE("¿Le pondrías el nombre de un personaje?"),
    ],
    "4-provincias": [
        (3.0, 0.0, [("gancho", "En estas provincias el nombre nº1 no es Antonio")]),
        (8.0, 0.75, [("fila", "Girona y Lleida", "Jordi"), ("fila", "Gipuzkoa", "Mikel"), ("fila", "Bizkaia", "Jon"),
                     ("fila", "Zaragoza y Toledo", "Jesús"), ("fila", "Asturias", "José Manuel"), ("fila", "Ceuta y Melilla", "Mohamed")]),
        (3.5, 0.5, [("texto", "En casi todas las demás gana"), ("titulo", "Antonio o Manuel")]),
        CIERRE("¿Cuál es el de tu provincia?"),
    ],
    "5-garcia-garcia": [
        (3.0, 0.0, [("gancho", "Hay 74.765 personas que se llaman García García")]),
        (6.5, 0.6, [("titulo", "Apellidos más comunes"), ("fila", "1. García", "1.446.937"), ("fila", "2. Rodríguez", "939.214"),
                    ("fila", "3. González", "930.137"), ("fila", "4. Fernández", "896.725"), ("fila", "5. López", "871.380")]),
        (3.0, 0.0, [("texto", "Personas con ese primer apellido en España")]),
        CIERRE("¿Tu apellido está en el top?"),
    ],
    "6-hugo-mujeres": [
        (3.0, 0.0, [("gancho", "En España hay 54 mujeres que se llaman Hugo")]),
        (5.0, 0.7, [("texto", "Y no son las únicas:"), ("fila", "Mujeres llamadas Hugo", "54"), ("fila", "Mujeres llamadas Leo", "96")]),
        (3.5, 0.5, [("texto", "Y Hugo es el 2.º nombre más puesto a los niños: en 2024 se lo pusieron a"), ("cifra", "2.734"), ("texto", "niños")]),
        CIERRE("¿Conoces algún nombre así?"),
    ],
    "11-famosos": [
        (3.0, 0.0, [("gancho", "¿Cuántos Pedro Sánchez hay en España?")]),
        (7.5, 0.7, [("texto", "Personas con el nombre y el primer apellido de…"), ("fila", "Jordi Évole", "solo él"), ("fila", "Iker Casillas", "≈ 4"),
                    ("fila", "David Bisbal", "≈ 11"), ("fila", "Rafael Nadal", "≈ 40"), ("fila", "Carlos Alcaraz", "≈ 100"),
                    ("fila", "Alejandro Sanz", "≈ 520"), ("fila", "Fernando Alonso", "≈ 780")]),
        (4.0, 0.8, [("texto", "Y Pedro Sánchez…"), ("gancho", "¡unos 3.500!")]),
        (3.0, 0.0, [("texto", "Estimación con los datos de nombres y apellidos del INE")]),
        CIERRE("¿Cuántos se llaman como tú?"),
    ],
    "12-famosos-corto": [
        (5.2, 0.9, [("gancho", "¿Cuántos Pedro Sánchez hay en España?"), ("fila", "Jordi Évole", "solo él"),
                    ("fila", "Rafael Nadal", "≈ 40"), ("fila", "Fernando Alonso", "≈ 780")]),
        (4.5, 0.6, [("texto", "Y Pedro Sánchez…"), ("cifra", "≈ 3.500"), ("web",), ("texto", "Estimación con datos del INE")]),
    ],
    "13-deportistas": [
        (5.2, 0.9, [("gancho", "¿Cuántos Sergio Ramos hay en España?"), ("fila", "Pau Gasol", "solo él"),
                    ("fila", "Andrés Iniesta", "≈ 17"), ("fila", "Carolina Marín", "≈ 160")]),
        (4.5, 0.6, [("texto", "Y Sergio Ramos…"), ("cifra", "≈ 680"), ("web",), ("texto", "Estimación con datos del INE")]),
    ],
    "14-famosos-ninos": [
        (5.6, 0.75, [("gancho", "¿Cuántos se llaman como un famoso?"), ("fila", "Anuel", "38"), ("fila", "Zendaya", "41"),
                     ("fila", "Neymar", "269"), ("fila", "Rihanna", "274"), ("fila", "Dua", "283")]),
        (4.8, 0.6, [("texto", "Y Kylian…"), ("cifra", "1.280"), ("texto", "Edad media de todos ellos: menos de 10 años"), ("web",)]),
    ],
    "15-juego-intro": [
        (2.8, 0.5, [("gancho", "¿Hay más Lucías o más Pilares?"), ("texto", "El juego diario de los nombres de España")]),
    ],
    "15-juego-cierre": [
        (3.4, 0.45, [("titulo", "¿Cuántas aciertas tú?"), ("texto", "Una partida nueva cada día, gratis:"), ("web",), ("texto", "Entra en «Juego»")]),
    ],
    "7-anos-80-vs-ahora": [
        (3.0, 0.0, [("gancho", "Nombres de los 80 vs nombres de ahora")]),
        (5.5, 0.55, [("titulo", "Nacidos en los 80"), ("texto", "Chicos y chicas más comunes"), ("fila", "David", "Laura"), ("fila", "Javier", "Cristina"), ("fila", "Daniel", "María")]),
        (5.5, 0.55, [("titulo", "Bebés de 2024"), ("texto", "Los más puestos"), ("fila", "Mateo", "Sofía"), ("fila", "Hugo", "Lucía"), ("fila", "Martín", "Martina")]),
        CIERRE("¿Cuántos se llamaban como tú en tu clase?"),
    ],
    "17-nombres-de-tu-tierra": [
        (3.0, 0.0, [("gancho", "Dime cómo te llamas y te diré de dónde eres")]),
        (8.0, 0.75, [("titulo", "Nombres que delatan tu provincia"), ("fila", "María Pino", "Las Palmas"), ("fila", "M.ª Candelaria", "Tenerife"),
                     ("fila", "María Begoña", "Bizkaia"), ("fila", "Montserrat", "Barcelona"), ("fila", "María Pilar", "Zaragoza"),
                     ("fila", "Catalina", "Baleares")]),
        (4.0, 0.6, [("texto", "Son el nombre de mujer nº1 o nº2 de su provincia. En el resto de España, casi siempre gana"), ("titulo", "María Carmen")]),
        (3.5, 0.5, [("cifra", "35"), ("texto", "de las 52 provincias tienen a María Carmen en el nº1")]),
        CIERRE("¿Cuál es el nombre típico de tu tierra?"),
    ],
    "18-halloween": [
        (5.6, 0.75, [("gancho", "¿Cuántos se llaman como un personaje de terror?"), ("fila", "Carrie", "25"), ("fila", "Merlina", "44"),
                     ("fila", "Annabelle", "132"), ("fila", "Jason", "754"), ("fila", "Freddy", "926")]),
        (4.8, 0.6, [("texto", "Y Hannibal…"), ("cifra", "77"), ("texto", "con una edad media de 14 años"), ("web",)]),
    ],
    "19-navidad": [
        (5.8, 0.7, [("gancho", "¿Cuántos se llaman como la Navidad?"), ("fila", "Belén", "34.039"), ("fila", "Natividad", "25.928"),
                    ("fila", "Nieves", "22.970"), ("fila", "Estrella", "18.091"), ("fila", "Noel", "6.928")]),
        (4.6, 0.6, [("titulo", "¿Y los Reyes Magos?"), ("fila", "Gaspar", "5.899"), ("fila", "Baltasar", "3.829"), ("fila", "Melchor", "3.016")]),
        (4.0, 0.6, [("texto", "Y hay mujeres que se llaman Navidad:"), ("cifra", "39"), ("texto", "con una edad media de 68 años")]),
        CIERRE("¿Conoces a alguna Belén o a algún Noel?"),
    ],
    "20-gta": [
        (3.2, 0.0, [("gancho", "Los protagonistas de GTA 6 se llaman Jason y Lucía")]),
        (4.6, 0.7, [("texto", "¿Cuántos hay en España?"), ("fila", "Lucía", "222.807"), ("fila", "Jason", "754"),
                    ("texto", "Por cada Jason hay casi 300 Lucías")]),
        (5.4, 0.6, [("titulo", "¿Y los de otros GTA?"), ("fila", "Michael", "5.877"), ("fila", "Niko", "894"),
                    ("fila", "Franklin", "646"), ("fila", "Tommy", "171"), ("fila", "Carl", "112")]),
        (4.0, 0.6, [("texto", "Y los Niko de España tienen de media…"), ("cifra", "9 años"), ("texto", "GTA IV salió en 2008. ¿Casualidad?")]),
        CIERRE("¿Cómo se llamaría tu personaje?"),
    ],
    "21-decadas": [
        (3.0, 0.0, [("gancho", "¿En qué década naciste? Este es tu nombre")]),
        (6.2, 0.5, [("titulo", "Chicos"), ("fila", "Años 40", "José", 50), ("fila", "Años 50", "Antonio", 50), ("fila", "Años 60", "Antonio", 50),
                    ("fila", "Años 70", "David", 50), ("fila", "Años 80", "David", 50), ("fila", "Años 90", "Alejandro", 50), ("fila", "Años 2010", "Hugo", 50)]),
        (6.2, 0.5, [("titulo", "Chicas"), ("fila", "Años 40", "M.ª Carmen", 50), ("fila", "Años 50", "M.ª Carmen", 50), ("fila", "Años 60", "M.ª Carmen", 50),
                    ("fila", "Años 70", "M.ª Carmen", 50), ("fila", "Años 80", "Laura", 50), ("fila", "Años 90", "María", 50), ("fila", "Años 2010", "Lucía", 50)]),
        (3.8, 0.6, [("texto", "María Carmen fue la número uno"), ("cifra", "4"), ("texto", "décadas seguidas, de los 40 a los 70")]),
        CIERRE("¿Te ha tocado el de tu década?"),
    ],
    "23-apellidos-navidad": [
        (3.0, 0.0, [("gancho", "Apellidos que parecen sacados de la Navidad")]),
        (5.6, 0.6, [("titulo", "Como primer apellido"), ("fila", "Reyes", "71.297"), ("fila", "Pascual", "55.673"), ("fila", "Pastor", "46.323"),
                    ("fila", "Cordero", "24.327"), ("fila", "Nieves", "6.759")]),
        (5.6, 0.6, [("titulo", "Y los más raros"), ("fila", "Navidad", "692"), ("fila", "Rosco", "691"), ("fila", "Belén", "667"),
                    ("fila", "Pavo", "567"), ("fila", "Noel", "319")]),
        (4.0, 0.6, [("texto", "Y hay gente que se apellida Chimenea:"), ("cifra", "20"), ("texto", "personas, por donde entra Papá Noel")]),
        CIERRE("¿Tu apellido es navideño?"),
    ],
    "24-santos-diciembre": [
        (3.0, 0.0, [("gancho", "¿A cuántos te toca felicitar en diciembre?")]),
        (6.0, 0.6, [("titulo", "Santos de diciembre"), ("fila", "4 · Bárbara", "21.224"), ("fila", "8 · Concepción", "123.055"),
                    ("fila", "8 · Inmaculada", "76.016"), ("fila", "13 · Lucía", "222.807"), ("fila", "18 · Esperanza", "39.959"), ("fila", "26 · Esteban", "28.434")]),
        (4.4, 0.6, [("texto", "Y el 27, San Juan Evangelista:"), ("cifra", "298.933"), ("texto", "Juanes en España")]),
        (4.0, 0.6, [("texto", "Las Concepción tienen de media 69 años."), ("texto", "Las Lucía…"), ("cifra", "26")]),
        CIERRE("¿A quién felicitas tú?"),
    ],
    "26-reyes-magos": [
        (3.0, 0.0, [("gancho", "¿Cuántos se llaman como los Reyes Magos?")]),
        (5.2, 0.6, [("titulo", "De nombre"), ("fila", "Gaspar", "5.899"), ("fila", "Baltasar", "3.829"), ("fila", "Melchor", "3.016")]),
        (4.2, 0.6, [("texto", "Y tienen de media unos"), ("cifra", "60 años"), ("texto", "Ya casi no se ponen")]),
        (5.6, 0.6, [("titulo", "De apellido"), ("fila", "Reyes", "71.297"), ("fila", "Rey", "38.603"), ("fila", "Gaspar", "5.395"),
                    ("fila", "Melchor", "2.634"), ("fila", "Baltasar", "1.213")]),
        (5.6, 0.6, [("titulo", "Y los que vienen con ellos"), ("fila", "Estrella", "2.866"), ("fila", "Oro", "1.131"), ("fila", "Carbón", "364"),
                    ("fila", "Camello", "237"), ("fila", "Paje", "158")]),
        (4.0, 0.6, [("texto", "Y se apellidan Regalo…"), ("cifra", "65"), ("texto", "personas. Esas sí que aciertan")]),
        CIERRE("¿Conoces a algún Melchor?"),
    ],
    "25-personajes-navidad": [
        (3.0, 0.0, [("gancho", "¿Cuántos se llaman como los personajes de Navidad?")]),
        (5.4, 0.6, [("fila", "Nicolás (Papá Noel)", "65.659"), ("fila", "Kevin (Solo en casa)", "17.120"), ("fila", "Elsa (Frozen)", "19.408"),
                    ("fila", "Rodolfo (el reno)", "4.511")]),
        (4.2, 0.6, [("texto", "Y hay hombres que se llaman Olaf:"), ("cifra", "276"), ("texto", "como el muñeco de nieve")]),
        (3.8, 0.6, [("texto", "Y se llaman Claus…"), ("cifra", "81"), ("texto", "¿Será alguno Santa?")]),
        CIERRE("¿Conoces a algún Kevin o a algún Olaf?"),
    ],
    "22-mas-comunes": [
        (3.0, 0.0, [("gancho", "Los nombres más comunes de España")]),
        (5.6, 0.55, [("titulo", "Hombres"), ("fila", "Antonio", "590.938"), ("fila", "Manuel", "525.628"), ("fila", "José", "487.678"),
                     ("fila", "Francisco", "426.675"), ("fila", "David", "372.975")]),
        (5.6, 0.55, [("titulo", "Mujeres"), ("fila", "María Carmen", "618.622"), ("fila", "María", "543.083"), ("fila", "Carmen", "333.187"),
                     ("fila", "Ana María", "264.987"), ("fila", "Laura", "259.183")]),
        CIERRE("¿Estás en el top? ¿Cuántos se llaman como tú?"),
    ],
    "10-nombres-que-suben": [
        (3.0, 0.0, [("gancho", "Los nombres de niña que están arrasando")]),
        (6.5, 0.55, [("texto", "Nuevos en el top 100 de bebés:"), ("fila", "Alaia", ""), ("fila", "Catalina", ""), ("fila", "Violeta", ""),
                     ("fila", "Aurora", ""), ("fila", "Cataleya", "")]),
        (4.5, 0.6, [("titulo", "Y el que más sube: Gala"), ("fila", "Puesto en 2019", "53.º"), ("fila", "Puesto en 2024", "16.º")]),
        CIERRE("¿Cuál le pondrías a tu hija?"),
    ],
}



# Voz en off: una frase por escena (None = sin voz). Escritas para que la voz las lea bien:
# cifras sin puntos de miles y algunos nombres escritos como suenan (Kalisi, Guipuzkoa).
WEB_DICHA = "cuántos se llaman punto es"
VOCES = {
    "1-lucia-destronada": [
        "Lucía ha perdido el trono.",
        "Fue el nombre más puesto a las niñas en España durante veintiún años seguidos.",
        "Pero en 2024, Sofía le ha quitado el número uno. Lucía queda segunda, y detrás vienen Martina, María y Vega.",
        f"¿Conoces a alguna Sofía de menos de cinco años? Busca tu nombre en {WEB_DICHA}.",
    ],
    "2-nombres-en-extincion": [
        "Estos nombres van a desaparecer.",
        "Los llevan miles de personas en España, pero casi todas mayores.",
        "Josefa, Dolores, Consuelo, Vicenta, Saturnino. La edad media de quienes se llaman así pasa de los setenta años.",
        "Hay 225853 mujeres que se llaman Josefa, y desde 2002 nunca ha estado entre los cien nombres más puestos a las niñas.",
        f"¿Tu abuela se llama así? Busca el tuyo en {WEB_DICHA}.",
    ],
    "3-daenerys": [
        "En España hay 305 niñas que se llaman Daeneris.",
        "Juego de Tronos ha llegado al registro civil: 305 Daeneris, 49 Kalisi, y más de dos mil Aryas.",
        "Y la edad media de las Aryas es de solo cinco años.",
        f"¿Le pondrías a tu hija el nombre de un personaje? Busca el tuyo en {WEB_DICHA}.",
    ],
    "4-provincias": [
        "En estas provincias, el nombre de hombre más común no es Antonio.",
        "En Girona y Lleida es Jordi. En Guipuzkoa, Mikel. En Bizkaia, Jon. En Zaragoza y Toledo, Jesús. "
        "En Asturias, José Manuel. Y en Ceuta y Melilla, Mohamed.",
        "En casi todas las demás gana Antonio o Manuel.",
        f"¿Cuál es el de tu provincia? Míralo en {WEB_DICHA}.",
    ],
    "5-garcia-garcia": [
        "Hay 74765 personas que se llaman García García.",
        "García es el apellido más común de España: casi un millón y medio de personas lo tienen como primer apellido. "
        "Le siguen Rodríguez, González, Fernández y López.",
        None,
        f"¿Tu apellido está en el top? Búscalo en {WEB_DICHA}.",
    ],
    "6-hugo-mujeres": [
        "En España hay 54 mujeres que se llaman Hugo.",
        "Y no son las únicas: también hay 96 mujeres que se llaman Leo.",
        "Y eso que Hugo es el segundo nombre más puesto a los niños: en 2024 se lo pusieron a 2734 bebés.",
        "¿Conoces algún nombre así? Cuéntamelo en los comentarios.",
    ],
    "11-famosos": [
        "¿Cuántos Pedro Sánchez hay en España?",
        "Con el mismo nombre y primer apellido que Jordi Évole, seguramente solo él. Iker Casillas, unos cuatro. Rafael Nadal, unos cuarenta. Fernando Alonso, unos setecientos ochenta.",
        "Y Pedro Sánchez... ¡unos tres mil quinientos!",
        "Es una estimación con los datos del INE.",
        f"¿Cuántos se llaman como tú? Búscalo en {WEB_DICHA}.",
    ],
    "12-famosos-corto": [
        "¿Cuántos Pedro Sánchez hay en España? Jordi Évole, solo él. Rafael Nadal, unos cuarenta. Fernando Alonso, unos setecientos ochenta.",
        f"Y Pedro Sánchez... ¡unos tres mil quinientos! Busca el tuyo en {WEB_DICHA}.",
    ],
    "13-deportistas": [
        "¿Cuántos Sergio Ramos hay en España? Pau Gasol, solo él. Andrés Iniesta, unos diecisiete. Carolina Marín, unas ciento sesenta.",
        f"Y Sergio Ramos... ¡unos seiscientos ochenta! Busca el tuyo en {WEB_DICHA}.",
    ],
    "14-famosos-ninos": [
        "¿Cuántos se llaman como un famoso? Anuel, treinta y ocho. Zendaya, cuarenta y uno. Neymar, doscientos sesenta y nueve.",
        f"Y Kylian... ¡mil doscientos ochenta! Busca el tuyo en {WEB_DICHA}.",
    ],
    "15-juego-intro": [None],
    "15-juego-cierre": [None],
    "7-anos-80-vs-ahora": [
        "Nombres de los ochenta contra nombres de ahora.",
        "Si naciste en los ochenta, en tu clase había Davides, Javieres y Danieles. Y Lauras, Cristinas y Marías.",
        "Hoy, a los bebés se les pone Mateo, Hugo y Martín. Y Sofía, Lucía y Martina.",
        f"¿Cuántos se llamaban como tú en tu clase? Búscalo en {WEB_DICHA}.",
    ],
    "17-nombres-de-tu-tierra": [
        "Dime cómo te llamas y te diré de dónde eres.",
        "María Pino, Las Palmas. María Candelaria, Tenerife. María Begoña, Bizkaia. Montserrat, Barcelona. María Pilar, Zaragoza. Y Catalina, Baleares.",
        "Son el primer o el segundo nombre de mujer más común de su provincia. En el resto de España, casi siempre gana María Carmen.",
        "De hecho, María Carmen es el número uno en 35 de las 52 provincias.",
        f"¿Cuál es el nombre típico de tu tierra? Busca el tuyo en {WEB_DICHA}.",
    ],
    "18-halloween": [
        "¿Cuántos se llaman como un personaje de terror? Carrie, veinticinco. Merlina, cuarenta y cuatro. Jason, setecientos cincuenta y cuatro. Freddy, novecientos veintiséis.",
        f"Y Hannibal... ¡setenta y siete, con catorce años de media! Busca el tuyo en {WEB_DICHA}.",
    ],
    "19-navidad": [
        "¿Cuántos se llaman como la Navidad? Belén, treinta y cuatro mil. Natividad, casi veintiséis mil. Nieves, veintitrés mil. Estrella, dieciocho mil. Y Noel, casi siete mil.",
        "¿Y los Reyes Magos? Gaspar, casi seis mil. Baltasar, tres mil ochocientos. Y Melchor, tres mil.",
        "Y hay treinta y nueve mujeres que se llaman Navidad, con sesenta y ocho años de media.",
        f"¿Conoces a alguna Belén o a algún Noel? Busca el tuyo en {WEB_DICHA}.",
    ],
    "20-gta": [
        "Los protagonistas de GTA seis se llaman Jason y Lucía.",
        "En España hay doscientas veintidós mil Lucías... y solo setecientos cincuenta y cuatro Jason. Casi trescientas Lucías por cada Jason.",
        "¿Y los de otros GTA? Michael, casi seis mil. Niko, ochocientos noventa y cuatro. Franklin, seiscientos cuarenta y seis. Tommy, ciento setenta y uno. Y Carl, ciento doce.",
        "Y los Niko de España tienen de media nueve años. GTA cuatro salió en 2008. ¿Casualidad?",
        f"¿Cómo se llamaría tu personaje? Busca tu nombre en {WEB_DICHA}.",
    ],
    "21-decadas": [
        "¿En qué década naciste? Este es tu nombre.",
        "Chicos: en los cuarenta, José. En los cincuenta y sesenta, Antonio. En los setenta y ochenta, David. En los noventa, Alejandro. Y en los dos mil diez, Hugo.",
        "Chicas: de los cuarenta a los setenta, María Carmen. En los ochenta, Laura. En los noventa, María. Y en los dos mil diez, Lucía.",
        "María Carmen fue la número uno cuatro décadas seguidas.",
        f"¿Te ha tocado el de tu década? Búscalo en {WEB_DICHA}.",
    ],
    "23-apellidos-navidad": [
        "Apellidos que parecen sacados de la Navidad.",
        "Como primer apellido: Reyes, setenta y un mil. Pascual, cincuenta y cinco mil. Pastor, cuarenta y seis mil. Cordero, veinticuatro mil. Y Nieves, casi siete mil.",
        "Y los más raros: Navidad, seiscientos noventa y dos. Rosco, seiscientos noventa y uno. Belén, seiscientos sesenta y siete. Pavo, quinientos sesenta y siete. Y Noel, trescientos diecinueve.",
        "Y hay veinte personas que se apellidan Chimenea. Por donde entra Papá Noel.",
        f"¿Tu apellido es navideño? Búscalo en {WEB_DICHA}.",
    ],
    "24-santos-diciembre": [
        "¿A cuántos te toca felicitar en diciembre?",
        "El cuatro, Bárbara: veintiún mil. El ocho, Concepción, ciento veintitrés mil, e Inmaculada, setenta y seis mil. El trece, Lucía: doscientas veintidós mil. El dieciocho, Esperanza, casi cuarenta mil. Y el veintiséis, Esteban, veintiocho mil.",
        "Y el veintisiete, San Juan Evangelista: casi trescientos mil Juanes.",
        "Las Concepción tienen de media sesenta y nueve años. Las Lucía, veintiséis.",
        f"¿A quién felicitas tú? Busca su nombre en {WEB_DICHA}.",
    ],
    "26-reyes-magos": [
        "¿Cuántos se llaman como los Reyes Magos?",
        "De nombre: Gaspar, casi seis mil. Baltasar, tres mil ochocientos. Y Melchor, tres mil.",
        "Y tienen de media unos sesenta años. Ya casi no se ponen.",
        "De apellido: Reyes, setenta y un mil. Rey, treinta y ocho mil. Gaspar, cinco mil. Melchor, dos mil seiscientos. Y Baltasar, mil doscientos.",
        "Y los que vienen con ellos: Estrella, casi tres mil. Oro, mil cien. Carbón, trescientos sesenta y cuatro. Camello, doscientos treinta y siete. Y Paje, ciento cincuenta y ocho.",
        "Y sesenta y cinco personas se apellidan Regalo. Esas sí que aciertan.",
        f"¿Conoces a algún Melchor? Búscalo en {WEB_DICHA}.",
    ],
    "25-personajes-navidad": [
        "¿Cuántos se llaman como los personajes de Navidad?",
        "Nicolás, como Papá Noel, sesenta y cinco mil. Kevin, como en Solo en casa, diecisiete mil. Elsa, como en Frozen, diecinueve mil. Y Rodolfo, como el reno, cuatro mil quinientos.",
        "Y hay doscientos setenta y seis hombres que se llaman Olaf, como el muñeco de nieve.",
        "Y ochenta y uno se llaman Claus. ¿Será alguno Santa?",
        f"¿Conoces a algún Kevin o a algún Olaf? Búscalo en {WEB_DICHA}.",
    ],
    "22-mas-comunes": [
        "Los nombres más comunes de España.",
        "Hombres: Antonio, casi seiscientos mil. Manuel, José, Francisco y David.",
        "Mujeres: María Carmen, más de seiscientas mil. María, Carmen, Ana María y Laura.",
        f"¿Estás en el top? Busca cuántos se llaman como tú en {WEB_DICHA}.",
    ],
    "10-nombres-que-suben": [
        "Estos son los nombres de niña que están arrasando.",
        "Hace cinco años no estaban entre los cien más puestos, y ahora sí: Alaia, Catalina, Violeta, Aurora y Cataleya.",
        "Y el que más sube es Gala: del puesto 53 al 16 en solo cinco años.",
        f"¿Cuál le pondrías a tu hija? Más ideas en {WEB_DICHA}.",
    ],
}


if __name__ == "__main__":
    args = sys.argv[1:]
    voz = None
    if "--voz" in args:
        i = args.index("--voz")
        voz = args[i + 1]
        del args[i:i + 2]
    carpeta = Path(args[0] if args else ".")
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre in args[1:] or list(VIDEOS):
        render(nombre, VIDEOS[nombre], carpeta, voz)
