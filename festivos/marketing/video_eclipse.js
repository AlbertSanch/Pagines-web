// Vídeo vertical (1080x1920) para TikTok, Reels y Shorts: el eclipse total del 2 de agosto de 2027 en España.
// Usa el mapa de /eclipse-2027/ (un punto por municipio) y las cifras de data/eclipses.json.
// Uso: node festivos/marketing/video_eclipse.js MAPA.svg CARPETA_DE_SALIDA
const fs = require('fs'); const os = require('os'); const path = require('path');
const { execFileSync } = require('child_process'); const { chromium } = require('playwright');
const [mapaSvg, salida] = [process.argv[2], path.resolve(process.argv[3] || '.')];
const FPS = 30, DUR = 21;
const CIUDADES = [['Ceuta', 'TOTAL · 4 min 48 s'], ['Cádiz', 'TOTAL · 3 min 6 s'], ['Málaga', 'TOTAL · 1 min 18 s'], ['Granada', '99 %'],
  ['Sevilla', '98 %'], ['València', '90 %'], ['Madrid', '86 %'], ['Barcelona', '82 %'], ['Bilbao', '74 %']];
const html = `<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0}body{width:1080px;height:1920px;overflow:hidden;background:#0b1026;color:#fff;font-family:Inter,'Helvetica Neue',Arial,sans-serif}
.esc{position:absolute;inset:0;padding:150px 90px;opacity:0}
h1{font-size:92px;line-height:1.05;font-weight:900;letter-spacing:-1px}h2{font-size:64px;font-weight:800;margin-bottom:40px}
.sub{font-size:52px;color:#ffcf33;margin-top:36px;font-weight:700}.mapa{background:#f7f3ea;border-radius:30px;padding:20px;margin-top:40px}
.mapa svg{width:100%;height:auto}.fila{display:flex;justify-content:space-between;font-size:56px;padding:22px 30px;margin:14px 0;border-radius:18px;background:#1b2348}
.fila b{color:#ffcf33}.total{background:#000;border:3px solid #ffcf33}.cta{font-size:60px;margin-top:60px;line-height:1.3}
.web{display:inline-block;margin-top:40px;background:#ffcf33;color:#0b1026;font-weight:900;font-size:50px;padding:18px 30px;border-radius:20px}
.sol{width:420px;height:420px;border-radius:50%;background:#ffcf33;margin:80px auto 0;position:relative;overflow:hidden;box-shadow:0 0 120px #ffcf33aa}
.luna{position:absolute;width:432px;height:432px;border-radius:50%;background:#0b1026;top:-6px}
</style>
<div class="esc" id="e1"><h1>El 2 de agosto de 2027 hay un eclipse <span style="color:#ffcf33">TOTAL</span> de Sol en España 🌑</h1><div class="sol"><div class="luna" id="luna"></div></div></div>
<div class="esc" id="e2"><h2>¿Cuánto se verá en tu pueblo?</h2><div class="mapa">${fs.readFileSync(mapaSvg, 'utf8')}</div><p class="sub">En negro: donde será total</p></div>
<div class="esc" id="e3"><h2>En las ciudades</h2>${CIUDADES.map(([c, v]) => `<div class="fila${v.startsWith('TOTAL') ? ' total' : ''}"><span>${c}</span><b>${v}</b></div>`).join('')}</div>
<div class="esc" id="e4"><h1>Mira la hora exacta y cuánto se verá en tu municipio</h1><p class="cta">Y no lo mires sin gafas homologadas 😎</p><span class="web">festivosde.es/eclipse-2027</span></div>
<script>
const T=[[0,4.2],[4.2,10.5],[10.5,16.5],[16.5,${DUR}]];
const s=x=>{x=Math.max(0,Math.min(1,x));return x*x*(3-2*x)};
window.pintar=t=>{T.forEach(([a,b],i)=>{const e=document.getElementById('e'+(i+1));const o=Math.min(s((t-a)/.4),s((b-t)/.4));e.style.opacity=o;e.style.transform='translateY('+((1-s((t-a)/.4))*50)+'px)'});
 document.getElementById('luna').style.left=(-460+ s(t/3.6)*454)+'px';};
</script>`;
(async () => {
  fs.mkdirSync(salida, { recursive: true }); const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ecl-'));
  fs.writeFileSync(path.join(tmp, 'v.html'), html);
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
  await p.goto('file://' + path.join(tmp, 'v.html'));
  for (let i = 0; i < DUR * FPS; i++) { await p.evaluate(t => window.pintar(t), i / FPS); await p.screenshot({ path: path.join(tmp, String(i).padStart(5, '0') + '.jpg'), type: 'jpeg', quality: 90 }); }
  await b.close();
  const mp4 = path.join(salida, 'festivosde-eclipse-2027.mp4');
  execFileSync('ffmpeg', ['-loglevel', 'error', '-y', '-framerate', String(FPS), '-i', path.join(tmp, '%05d.jpg'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart', mp4]);
  fs.rmSync(tmp, { recursive: true, force: true }); console.log(mp4);
})();
