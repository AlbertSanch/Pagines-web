"""Circunstancias locales de los eclipses de Sol visibles en España, para cada municipio.

Calcula con Skyfield y las efemérides DE421 del JPL (NASA) la posición aparente del Sol y de la Luna vista desde
cada municipio, y de ahí los contactos (C1 empieza, C2-C3 totalidad o anularidad, C4 termina), el momento de máximo,
la magnitud, la parte del Sol tapada y la altura del Sol. Radios de la Luna como la NASA: k = 0,2725076 para los
contactos exteriores y k = 0,272281 para los interiores. No tiene en cuenta el relieve del borde lunar, así que las
horas pueden variar unos segundos. Comprobado con el máximo de la NASA del 2/8/2027 (Luxor: 6 min 23 s).

Coordenadas: festivos/data/municipios_coord.json (punto interior de cada término municipal, a partir de los
contornos del INE que usa rentamedia). Las efemérides (17 MB) se descargan la primera vez en festivos/.cache/.

Uso: python festivos/scripts/eclipses.py   → escribe festivos/data/eclipses.json
"""
import json
import time
import urllib.request
from pathlib import Path

import numpy as np
from skyfield.api import load, wgs84

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache"
DE421 = "https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/de421.bsp"
R_TIERRA = 6378.137
K_EXT, K_INT = 0.2725076, 0.272281
R_SOL = 696000.0
PASO = 10  # segundos entre muestras; los contactos se interpolan

ECLIPSES = {
    "2027-08-02": {"tipo": "total", "desde": (2027, 8, 2, 6, 30), "hasta": (2027, 8, 2, 11, 30)},
    "2028-01-26": {"tipo": "anular", "desde": (2028, 1, 26, 13, 30), "hasta": (2028, 1, 26, 19, 0)},
}


def efemerides():
    CACHE.mkdir(exist_ok=True)
    ruta = CACHE / "de421.bsp"
    if not ruta.exists():
        urllib.request.urlretrieve(DE421, ruta)
    return load(str(ruta))


def tapado(d, rs, rm):
    """Fracción del disco solar cubierta por la Luna (áreas de dos círculos)."""
    d, rs, rm = np.asarray(d), np.asarray(rs), np.asarray(rm)
    out = np.zeros_like(d)
    dentro = d <= np.abs(rs - rm)
    out[dentro] = np.minimum(rm[dentro] ** 2, rs[dentro] ** 2) / rs[dentro] ** 2
    parcial = (~dentro) & (d < rs + rm)
    dd, a, b = d[parcial], rs[parcial], rm[parcial]
    a1 = a ** 2 * np.arccos(np.clip((dd ** 2 + a ** 2 - b ** 2) / (2 * dd * a), -1, 1))
    a2 = b ** 2 * np.arccos(np.clip((dd ** 2 + b ** 2 - a ** 2) / (2 * dd * b), -1, 1))
    a3 = 0.5 * np.sqrt(np.clip((-dd + a + b) * (dd + a - b) * (dd - a + b) * (dd + a + b), 0, None))
    out[parcial] = (a1 + a2 - a3) / (np.pi * a ** 2)
    return out


def cruces(tt, f):
    i = np.where(np.sign(f[:-1]) != np.sign(f[1:]))[0]
    return [float(tt[k] + (tt[k + 1] - tt[k]) * f[k] / (f[k] - f[k + 1])) for k in i]


def circunstancias(ts, eph, lat, lon, desde, hasta):
    t0, t1 = ts.utc(*desde).tt, ts.utc(*hasta).tt
    t = ts.tt_jd(np.linspace(t0, t1, int((t1 - t0) * 86400 / PASO) + 1))
    obs = eph["earth"] + wgs84.latlon(lat, lon)
    s = obs.at(t).observe(eph["sun"]).apparent()
    m = obs.at(t).observe(eph["moon"]).apparent()
    sep = s.separation_from(m).radians
    rs = np.arcsin(R_SOL / s.distance().km)
    dm = m.distance().km
    rm_ext, rm_int = np.arcsin(K_EXT * R_TIERRA / dm), np.arcsin(K_INT * R_TIERRA / dm)
    alt = s.altaz()[0].degrees
    ext = cruces(t.tt, (rs + rm_ext) - sep)
    if len(ext) < 2:
        return None  # no hay eclipse aquí
    inn = cruces(t.tt, np.abs(rm_int - rs) - sep)
    k = int(np.argmin(sep))
    if 0 < k < len(sep) - 1:  # mínimo de la separación con una parábola
        y0, y1, y2 = sep[k - 1], sep[k], sep[k + 1]
        dx = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
    else:
        dx = 0.0
    tmax = t.tt[k] + dx * (t.tt[1] - t.tt[0])
    iso = lambda x: ts.tt_jd(x).utc_strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    alt_en = lambda x: float(np.interp(x, t.tt, alt))  # noqa: E731
    r = {"c1": iso(ext[0]), "c4": iso(ext[1]), "max": iso(tmax),
         "mag": round(float((rs[k] + rm_ext[k] - sep[k]) / (2 * rs[k])), 4),
         "tapado": round(float(tapado(sep[k:k + 1], rs[k:k + 1], rm_ext[k:k + 1])[0]) * 100, 1),
         "alt_c1": round(alt_en(ext[0]), 1), "alt_max": round(alt_en(tmax), 1), "alt_c4": round(alt_en(ext[1]), 1)}
    if len(inn) == 2:
        r.update(c2=iso(inn[0]), c3=iso(inn[1]), dur=round((inn[1] - inn[0]) * 86400))
    return r


def main():
    coords = json.loads((RAIZ / "data" / "municipios_coord.json").read_text(encoding="utf-8"))
    ts, eph = load.timescale(), efemerides()
    salida = {"fuente": "Cálculo propio con Skyfield y las efemérides DE421 del JPL (NASA)", "eclipses": {}}
    for fecha, e in ECLIPSES.items():
        ini = time.time()
        datos = {}
        for cod, (lat, lon) in sorted(coords.items()):
            r = circunstancias(ts, eph, lat, lon, e["desde"], e["hasta"])
            if r:
                datos[cod] = r
        salida["eclipses"][fecha] = {"tipo": e["tipo"], "municipios": datos}
        n_c = sum(1 for r in datos.values() if "dur" in r)
        print(f"{fecha}: {len(datos)} municipios lo ven, {n_c} en la franja {e['tipo']} ({time.time() - ini:.0f} s)")
    (RAIZ / "data" / "eclipses.json").write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
