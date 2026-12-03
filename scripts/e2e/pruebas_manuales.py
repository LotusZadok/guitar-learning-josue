"""Pruebas de las reuniones con el profesor que antes se hacían a mano.

Corre contra el servidor de desarrollo (`npm run dev`) y verifica qué suena y qué
se ve. Para saber qué suena intercepta `instrument.playNote` (src/audio): Vite
sirve ese módulo por su ruta, así que el script y la app comparten la misma
instancia. Lo que solo se juzga de oído (timbre, si algo se percibe sostenido)
se escucha con `--oir`: abre Edge visible, deja sonar el instrumento real y
muestra arriba de la página qué prueba corre y su resultado.

Requisitos, fuera del repo (decisión de la 45ª ola: el tooling de QA no viaja
en package.json): Python 3 y `pip install playwright`. Usa Microsoft Edge.

Uso (con `npm run dev` corriendo):
    npm run e2e
    python scripts/e2e/pruebas_manuales.py            # todas
    python scripts/e2e/pruebas_manuales.py lab tempo  # solo esas
    python scripts/e2e/pruebas_manuales.py --oir conduccion   # para escuchar
    E2E_URL=http://localhost:5199 python scripts/e2e/pruebas_manuales.py
"""
import math
import os
import re
import sys

from playwright.sync_api import sync_playwright

# La consola de Windows usa cp1252 y no tiene ♭ ni →.
sys.stdout.reconfigure(encoding="utf-8")

URL = os.environ.get('E2E_URL', 'http://localhost:5173')
OIR = '--oir' in sys.argv
PAUSA_OIR_MS = 2000
NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

# Corre dentro de la página: anota cada nota que la app manda al instrumento y
# fija tónica y octava en el store. Sin `--oir` el instrumento no suena.
PREPARAR = """async ({tonic, octave, oir}) => {
  const audio = await import('/src/audio/index.ts');
  if (!window.__notas) {
    window.__notas = [];
    const sonar = audio.instrument.playNote;
    audio.instrument.playNote = (ctx, f, d, out) => {
      window.__notas.push({t: performance.now(), f, d, g: out.gain.value});
      if (oir) sonar(ctx, f, d, out);
    };
  }
  const store = (await import('/src/stores/useUIStore.ts')).useUIStore.getState();
  store.setAudioMuted(false);
  if (tonic) store.setTonic(tonic);
  if (octave) store.setOctave(octave);
}"""


def midi(freq):
    return round(69 + 12 * math.log2(freq / 440))


def nombre(m):
    return f'{NAMES[m % 12]}{m // 12 - 1}'


def clases(midis):
    return sorted({NAMES[m % 12] for m in midis})


RESULTADOS = []
PAGINA_ACTUAL = None
PRUEBA_ACTUAL = ''

# Franja fija arriba de la página con lo que se está probando (solo con --oir).
ANUNCIAR = """texto => {
  let f = document.getElementById('e2e-franja');
  if (!f) {
    f = document.createElement('div');
    f.id = 'e2e-franja';
    f.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:99999;padding:10px 16px;font:14px monospace;background:#222;color:#eee;border-bottom:2px solid #d4a017';
    document.body.appendChild(f);
  }
  f.textContent = texto;
}"""


def check(prueba, ok, detalle=''):
    RESULTADOS.append(ok)
    print('PASA ' if ok else 'FALLA', prueba, '|', detalle)
    if OIR and PAGINA_ACTUAL:
        PAGINA_ACTUAL.anunciar(f'{"PASA" if ok else "FALLA"} · {prueba}')
        PAGINA_ACTUAL.esperar(PAUSA_OIR_MS)


class Pagina:
    def __init__(self, browser, ruta, tonic=None, octave=None, idioma='es'):
        self.pg = browser.new_page(viewport={'width': 1400, 'height': 900})
        self.errores = []
        self.pg.on('pageerror', lambda e: self.errores.append(str(e)))
        self.pg.add_init_script("localStorage.setItem('site-unlocked','true')")
        self.pg.add_init_script(f"localStorage.setItem('i18nextLng','{idioma}')")
        self.pg.goto(f'{URL}/#/{ruta}')
        self.pg.wait_for_timeout(2000)
        self.pg.evaluate(PREPARAR, {'tonic': tonic, 'octave': octave, 'oir': OIR})
        self.pg.wait_for_timeout(300)
        global PAGINA_ACTUAL
        PAGINA_ACTUAL = self
        self.anunciar(PRUEBA_ACTUAL)

    def anunciar(self, texto):
        if OIR:
            self.pg.evaluate(ANUNCIAR, texto)

    def seccion(self, id_):
        return self.pg.locator(f'#{id_}')

    def esperar(self, ms):
        self.pg.wait_for_timeout(ms)

    def limpiar(self):
        self.pg.evaluate('window.__notas = []')

    def notas(self):
        """MIDI de lo que sonó, en orden de ataque."""
        return [midi(n['f']) for n in sorted(self.pg.evaluate('window.__notas'), key=lambda n: n['t'])]

    def acordes(self, separacion_ms=60):
        """Lo que sonó agrupado por ataque: una lista de MIDI por acorde."""
        grupos, ultimo = [], None
        for n in sorted(self.pg.evaluate('window.__notas'), key=lambda n: n['t']):
            if ultimo is not None and n['t'] - ultimo < separacion_ms:
                grupos[-1].append(midi(n['f']))
            else:
                grupos.append([midi(n['f'])])
            ultimo = n['t']
        return [sorted(g) for g in grupos]

    def tocar(self, loc, ms=150):
        # Clic y foco: unos controles suenan con clic, otros (nodos SVG) con foco.
        loc.evaluate('e => { e.blur && e.blur(); e.focus(); e.click ? e.click() : e.dispatchEvent(new MouseEvent("click", {bubbles: true})); }')
        self.esperar(ms)

    def sonido_de(self, loc, ms=700):
        self.limpiar()
        self.esperar(450)
        self.tocar(loc, ms)
        return self.notas()

    def cerrar(self):
        if self.errores:
            check('sin errores de página', False, '; '.join(self.errores))
        self.pg.close()


# --- Laboratorio (§5.4) -------------------------------------------------------

def armar_lab(p, grados, tonalidad=None):
    s = p.seccion('s-t4-constructor')
    if tonalidad:
        p.tocar(s.get_by_role('button', name=tonalidad, exact=True))
    for compas, grado in enumerate(grados, 1):
        p.tocar(s.get_by_role('button', name=re.compile(rf'^Grado {re.escape(grado)}, acorde')))
        p.tocar(casilla(s, compas))
    bpm = s.get_by_role('spinbutton', name='Escribir la velocidad en pulsos por minuto')
    bpm.fill('200')
    bpm.press('Enter')
    return s


def casilla(s, compas, pulso=1):
    return s.get_by_role('button', name=re.compile(rf'^Compás {compas}, pulso {pulso},'))


def tocar_lab(p, s, acordes_esperados):
    p.limpiar()
    p.tocar(s.get_by_role('button', name=re.compile('^(Tocar|Seguir desde la pausa)$')))
    p.esperar(acordes_esperados * 1200 + 600)  # un compás de 4/4 a 200 bpm = 1,2 s
    return [clases(a) for a in p.acordes()]


I, IV, V = ['C', 'E', 'G'], ['A', 'C', 'F'], ['B', 'D', 'G']


def prueba_lab(b):
    """Reunión 19/10, pruebas 4 y 5: ficha 7, botón Séptimas y repetición."""
    p = Pagina(b, 't5')
    s = armar_lab(p, ['I', 'IV', 'V', 'I'])
    check('§5.4 I-IV-V-I sin séptimas', tocar_lab(p, s, 4)[:4] == [I, IV, V, I])

    p.tocar(s.get_by_role('button', name='7: pone o quita la séptima de un solo acorde'))
    p.tocar(casilla(s, 3))
    sono = tocar_lab(p, s, 4)[:4]
    check('§5.4 la ficha 7 sobre el V da G7 y el resto queda igual',
          'G7' in casilla(s, 3).get_attribute('aria-label') and sono == [I, IV, ['B', 'D', 'F', 'G'], I], str(sono))

    p.tocar(s.get_by_role('button', name='Séptimas', exact=True))
    sono = tocar_lab(p, s, 4)[:4]
    check('§5.4 el botón Séptimas las pone a todas', [len(a) for a in sono] == [4, 4, 4, 4], str(sono))
    p.cerrar()

    p = Pagina(b, 't5')
    s = armar_lab(p, ['I', 'IV', 'V', 'I'])
    # Al poner ‖: la app arma sola el :‖; no hay que volver a tocar la ficha.
    p.tocar(s.get_by_role('button', name='‖: inicio del tramo que se repite'))
    p.tocar(s.get_by_role('button', name='Compás 1: poner aquí el inicio de la repetición').first)
    p.tocar(s.get_by_role('button', name='Compás 2: poner aquí el final de la repetición').first)
    sono = tocar_lab(p, s, 6)
    check('§5.4 ‖: en 1 y :‖ en 2 suena I-IV-I-IV-V-I', sono[:6] == [I, IV, I, IV, V, I], str(sono))

    p.limpiar()
    p.tocar(s.get_by_role('button', name='Tocar', exact=True))
    p.esperar(2 * 1200 + 500)
    sonando = s.locator('[data-sonando=true]').evaluate_all('e => e.map(x => x.getAttribute("aria-label"))')
    p.tocar(s.get_by_role('button', name='Pausar', exact=True))
    antes = [clases(a) for a in p.acordes()]
    despues = tocar_lab(p, s, 4)
    check('§5.4 en la 2.ª vuelta el cabezal está en el compás 1; pausar y reanudar sigue desde ahí',
          antes[:3] == [I, IV, I] and all(x.startswith('Compás 1,') for x in sonando) and despues[:3] in ([I, IV, V], [IV, V, I]),
          f'sonando={sonando} antes={antes} después={despues}')

    barra = s.get_by_role('button', name=re.compile('^Repetición del compás'))
    p.tocar(barra.first)
    sono = tocar_lab(p, s, 4)
    check('§5.4 tocar la barra quita el tramo', barra.count() == 0 and sono[:4] == [I, IV, V, I], str(sono))
    p.cerrar()


def prueba_sus(b):
    """D11 (19/10): sin 3ª no hay calidad; Dm7 + sus4 se cifra D7sus4 y G7 + sus4, G7sus4."""
    p = Pagina(b, 't5')
    s = armar_lab(p, ['ii', 'V'])
    p.tocar(s.get_by_role('button', name='Séptimas', exact=True))
    p.tocar(s.get_by_role('button', name='sus4: cambia la tercera por la cuarta justa'))
    p.tocar(casilla(s, 1))
    p.tocar(s.get_by_role('button', name='sus4: cambia la tercera por la cuarta justa'))
    p.tocar(casilla(s, 2))
    cifrados = [casilla(s, c).get_attribute('aria-label') for c in (1, 2)]
    check('§5.4 Dm7 + sus4 = D7sus4 y G7 + sus4 = G7sus4',
          ', D7sus4.' in cifrados[0] and ', G7sus4.' in cifrados[1], str(cifrados))
    sono = tocar_lab(p, s, 2)[:2]
    check('§5.4 D7sus4 suena D G A C y G7sus4 suena G C D F',
          sono == [['A', 'C', 'D', 'G'], ['C', 'D', 'F', 'G']], str(sono))
    p.cerrar()


def prueba_compas(b):
    """D16 (19/10): cambiar el compás con acordes puestos pregunta antes de borrar."""
    p = Pagina(b, 't5')
    s = armar_lab(p, ['I', 'V'])
    p.tocar(s.get_by_role('button', name=re.compile(r'^3\/4')))
    dialogo = s.locator('dialog[open]')
    pregunta = dialogo.count() == 1 and casilla(s, 1).get_attribute('aria-label').endswith('C. Vaciar')
    p.tocar(dialogo.get_by_role('button', name='Dejarlo así'))
    sigue = s.get_by_role('button', name=re.compile(r'^4\/4')).get_attribute('aria-pressed') == 'true'
    check('§5.4 cambiar el compás con acordes pregunta, y "Dejarlo así" no borra', pregunta and sigue)
    p.tocar(s.get_by_role('button', name=re.compile(r'^3\/4')))
    p.tocar(s.locator('dialog[open]').get_by_role('button', name='Cambiar el compás'))
    check('§5.4 confirmar cambia a 3/4 y vacía la grilla',
          s.get_by_role('button', name=re.compile(r'^3\/4')).get_attribute('aria-pressed') == 'true'
          and casilla(s, 1).get_attribute('aria-label').endswith('vacío'))
    p.cerrar()

    p = Pagina(b, 't5')
    s = p.seccion('s-t4-constructor')
    p.tocar(s.get_by_role('button', name=re.compile(r'^3\/4')))
    check('§5.4 con la grilla vacía el compás cambia sin preguntar',
          s.locator('dialog[open]').count() == 0
          and s.get_by_role('button', name=re.compile(r'^3\/4')).get_attribute('aria-pressed') == 'true')
    p.cerrar()


def prueba_tempo(b):
    """Reunión 22/11, prueba 10: escribir el tempo y ver el término italiano."""
    p = Pagina(b, 't5')
    s = p.seccion('s-t4-constructor')
    caja = s.get_by_role('spinbutton', name='Escribir la velocidad en pulsos por minuto')
    for bpm, termino in [(50, 'Largo'), (66, 'Adagio'), (90, 'Andante'), (110, 'Moderato'),
                         (130, 'Allegro'), (180, 'Vivace'), (300, 'Vivace')]:
        caja.fill(str(bpm))
        caja.press('Enter')
        p.esperar(200)
        check(f'§5.4 tempo {bpm} → {termino}', termino in s.inner_text() and caja.input_value() == str(min(bpm, 200)),
              f'caja={caja.input_value()}')
    p.cerrar()


# --- Constructor completo (§5.1) ----------------------------------------------

def prueba_constructor(b):
    """Reunión 19/10, prueba 6: 3m → 5 → 7M arma CmMaj7."""
    p = Pagina(b, 't5')
    s = p.seccion('s-t3-constructor-completo')
    for prefijo in ('3m · ', '5 · ', '7M · '):
        nodo = next(n for n in s.locator('g[role=button]').all() if n.get_attribute('aria-label').startswith(prefijo))
        p.tocar(nodo, 300)
    check('§5.1 3m → 5 → 7M arma CmMaj7', 'CmMaj7' in s.inner_text())
    p.cerrar()


# --- T1 ------------------------------------------------------------------------

def prueba_t1(b):
    """Reunión 22/11, prueba 7: registros de §1.3, §1.4, §1.6 y §1.8, con octava 3 y 5."""
    for octava in (3, 5):
        p = Pagina(b, 't1', tonic='B', octave=octava)
        fichas = p.seccion('s-intervalos').locator('table [role=button]')
        n = fichas.count()
        tonica, septima, octava8 = (p.sonido_de(fichas.nth(i))[0] for i in (0, n - 2, n - 1))
        check(f'§1.3 Si, octava {octava}: 7M y 8J arriba de la tónica', (septima - tonica, octava8 - tonica) == (11, 12),
              f'{nombre(tonica)} {nombre(septima)} {nombre(octava8)}')

        nodos = p.seccion('s-escala').locator('g[role=button]').all()
        tonica, septima, octava8 = (p.sonido_de(nodos[i])[0] for i in (0, 6, 7))
        check(f'§1.4 Si, octava {octava}: 7M y 8J arriba de la tónica', (septima - tonica, octava8 - tonica) == (11, 12),
              f'{nombre(tonica)} {nombre(septima)} {nombre(octava8)}')
        p.cerrar()

        p = Pagina(b, 't1', tonic='G', octave=octava)
        fichas = p.seccion('s-triadas').locator('table [role=button]').all()
        letras = [f.get_attribute('aria-label').replace('Escuchar ', '') for f in fichas]
        i = next(i for i in range(len(letras) - 2) if letras[i:i + 3] == ['E', 'G', 'B'])
        celda = [p.sonido_de(fichas[i + j])[0] for j in range(3)]
        check(f'§1.6 Sol, octava {octava}: celda Mi-Sol-Si ascendente', celda == sorted(celda), ' '.join(map(nombre, celda)))
        p.cerrar()

        p = Pagina(b, 't1', tonic='E', octave=octava)
        fichas = p.seccion('s-quinta').locator('[role=button]').all()
        re_, la = p.sonido_de(fichas[0])[0], p.sonido_de(fichas[1])[0]
        check(f'§1.8 Mi, octava {octava}: Re → La ascendente', la - re_ == 7, f'{nombre(re_)} {nombre(la)}')
        p.cerrar()


def prueba_resumen_acordes(b):
    """Reunión 22/11, prueba 9: los tres play del Resumen de §1.7 suenan ascendentes."""
    for tonica in ('E', 'Bb'):
        p = Pagina(b, 't1', tonic=tonica)
        for boton in p.seccion('s-acordes').get_by_role('button', name=re.compile(r'^Escuchar .* (mayor|menor|dim\.)$')).all():
            sono = p.sonido_de(boton, 2200)
            check(f'§1.7 Resumen {tonica}: "{boton.get_attribute("aria-label")}" ascendente',
                  len(sono) >= 3 and sono == sorted(set(sono)), ' '.join(map(nombre, sono)))
        p.cerrar()


# --- T3 ------------------------------------------------------------------------

ESCALAS = {'C': ['C', 'D', 'E', 'F', 'G', 'A', 'B'], 'F': ['F', 'G', 'A', 'A#', 'C', 'D', 'E'],
           'G': ['G', 'A', 'B', 'C', 'D', 'E', 'F#'], 'Db': ['C#', 'D#', 'F', 'F#', 'G#', 'A#', 'C']}
AMBAR = """() => [...document.querySelectorAll('#s-t3-tritono circle')]
  .filter(c => (c.getAttribute('stroke') || '').includes('amber')).length"""


def prueba_tritono(b):
    """Reunión 22/11, prueba 8: 4ª+7ª, luego 3ª+8va con la 8va arriba; el ámbar acompaña."""
    for tonica, e in ESCALAS.items():
        p = Pagina(b, 't3', tonic=tonica)
        p.limpiar()
        p.tocar(p.seccion('s-t3-tritono').get_by_role('button', name='Escuchar el tritono y su resolución'))
        p.esperar(500)
        ambar = [p.pg.evaluate(AMBAR)]
        p.esperar(1700)
        ambar.append(p.pg.evaluate(AMBAR))
        p.esperar(2000)
        ambar.append(p.pg.evaluate(AMBAR))
        tritono, resolucion = (p.acordes(200) + [[], []])[:2]
        ok = (clases(tritono) == sorted({e[3], e[6]}) and clases(resolucion) == sorted({e[2], e[0]})
              and max(resolucion) > max(tritono) and ambar[0] > 0 and ambar[1] > 0 and ambar[2] == 0)
        check(f'§3.5 tritono en {tonica}', ok, f'{list(map(nombre, tritono))} → {list(map(nombre, resolucion))} ámbar={ambar}')
        p.cerrar()


# --- Conducción de voces -------------------------------------------------------

def separar_arpegios(notas):
    """Cada arpegio sube desde el bajo: un acorde nuevo empieza cuando la nota baja."""
    acordes = [[notas[0]]]
    for anterior, nota in zip(notas, notas[1:]):
        (acordes[-1].append(nota) if nota > anterior else acordes.append([nota]))
    return acordes


def revisar_conduccion(prueba, acordes, raices):
    """Ola 17 (22/11): el bajo toca la fundamental y las voces de arriba se mueven
    lo mínimo; una nota común queda a la misma altura."""
    problemas = []
    for i, acorde in enumerate(acordes):
        if NAMES[min(acorde) % 12] != raices[i]:
            problemas.append(f'acorde {i + 1}: el bajo {nombre(min(acorde))} no es {raices[i]}')
    for i in range(1, len(acordes)):
        antes, ahora = sorted(acordes[i - 1])[1:], sorted(acordes[i])[1:]
        for comun in {m % 12 for m in antes} & {m % 12 for m in ahora}:
            if not {m for m in antes if m % 12 == comun} & {m for m in ahora if m % 12 == comun}:
                problemas.append(f'{i}→{i + 1}: la nota común {NAMES[comun]} cambia de altura')
        salto = max(min(abs(x - y) for y in ahora) for x in antes)
        if salto > 5:
            problemas.append(f'{i}→{i + 1}: una voz salta {salto} semitonos')
    check(prueba, len(acordes) == len(raices) and not problemas,
          '; '.join(problemas) or ' | '.join(' '.join(map(nombre, sorted(a))) for a in acordes))


def prueba_conduccion(b):
    """Reunión 22/11, prueba 11. Si la nota común se oye sostenida sigue siendo de oído."""
    for tonalidad, raices in [('C mayor', ['C', 'A', 'F', 'G']), ('F♯ mayor', ['F#', 'D#', 'B', 'C#'])]:
        for octava in (3, 5):
            p = Pagina(b, 't5', octave=octava)
            s = armar_lab(p, ['I', 'vi', 'IV', 'V'], tonalidad)
            p.limpiar()
            p.tocar(s.get_by_role('button', name='Tocar', exact=True))
            p.esperar(4 * 1200 + 600)
            revisar_conduccion(f'§5.4 {tonalidad} I-vi-IV-V, octava {octava}', p.acordes()[:4], raices)
            p.cerrar()
    for ruta, seccion, boton_modo, boton_play, raices in [
        ('t2', 's-t2-progresiones', True, 'Reproducir progresión 4: I V vi IV', ['C', 'G', 'A', 'F']),
        ('t3', 's-t3-ii-v-i', False, None, ['D', 'G', 'C']),
    ]:
        for modo in ('Bloque', 'Arpegio'):
            p = Pagina(b, ruta)
            s = p.seccion(seccion)
            p.limpiar()
            p.tocar(s.get_by_role('button', name=modo, exact=True))  # en §3.7 el modo también es el play
            if boton_play:
                p.limpiar()
                p.tocar(s.get_by_role('button', name=boton_play))
            p.esperar(9000)
            acordes = separar_arpegios(p.notas()) if modo == 'Arpegio' else p.acordes()
            revisar_conduccion(f'{seccion} en {modo.lower()}', acordes, raices)
            p.cerrar()


# --- Navegación -----------------------------------------------------------------

def prueba_navegacion(b):
    """Reunión 2/12, #37 y #59: cambiar de módulo desde el menú empieza arriba, en la sección x.1."""
    p = Pagina(b, 't3')
    p.pg.evaluate('window.scrollTo(0, document.body.scrollHeight)')
    p.esperar(300)
    abajo = p.pg.evaluate('window.scrollY')
    p.tocar(p.pg.locator('nav').get_by_role('button', name=re.compile(r'^T4 ')), 800)
    y = p.pg.evaluate('window.scrollY')
    check('T3 abajo, luego T4: la página empieza arriba', abajo > 0 and y == 0, f'scrollY antes {abajo}, después {y}')
    arriba = p.pg.evaluate("document.getElementById('s-t2-relativas').getBoundingClientRect().top")
    check('T4: la sección 4.1 queda a la vista', 0 <= arriba < 900, f'top {arriba}')
    p.cerrar()


# --- Grafías poco comunes ----------------------------------------------------------

def prueba_grafias(b):
    """Reunión 2/12, #22: en Sol♭ mayor el Do♭ tiene color y suena, una 4J arriba de la tónica."""
    p = Pagina(b, 't2', tonic='Gb')
    s = p.seccion('s-t2-grados')
    dob = s.locator('[role=button][aria-label="Escuchar C♭"]').first
    check('§2.6 Sol♭: el Do♭ es una ficha con color', dob.count() == 1 and dob.get_attribute('data-note') == 'b',
          f'data-note {dob.get_attribute("data-note") if dob.count() else None}')
    tonica = p.sonido_de(s.locator('[role=button][aria-label="Escuchar G♭"]').first)
    do_b = p.sonido_de(dob)
    check('§2.6 Sol♭: el Do♭ suena una 4J arriba del Sol♭', bool(tonica and do_b) and do_b[0] - tonica[0] == 5,
          f'{nombre(tonica[0]) if tonica else "-"} {nombre(do_b[0]) if do_b else "mudo"}')
    p.cerrar()



# --- Textos ---------------------------------------------------------------------------

def prueba_textos_53(b):
    """Reunión 2/12, #9, #11, #12 y #13: textos de 5.3 Modulación en es y de."""
    for idioma, pivote, tono, prohibidas in [('es', 'acorde pivote', 'un tono arriba', ['grilla', 'uno o dos acordes']),
                                              ('de', 'Pivotakkord', 'Ganzton höher', ['Raster', 'ein oder zwei Akkorde'])]:
        p = Pagina(b, 't5', idioma=idioma)
        texto = p.seccion('s-t5-modulacion').inner_text()
        check(f'5.3 ({idioma}): explica el acorde pivote y modula un tono arriba', pivote in texto and tono in texto)
        check(f'5.3 ({idioma}): sin {prohibidas}', not any(x in texto for x in prohibidas))
        p.cerrar()



def prueba_aleman_h(b):
    """Reunión 2/12, #31: en alemán el Si se escribe H en §1.6 y §1.7 (tónica Sol)."""
    p = Pagina(b, 't1', tonic='G', idioma='de')
    # §1.6 solo usa notas naturales: una B ahí es el Si sin traducir. En §1.7 la B
    # alemana es Si bemol (G B D = Sol menor) y es correcta.
    triadas = p.seccion('s-triadas').inner_text()
    sueltas = re.findall(r'(?<![A-Za-z])B(?![A-Za-z°])', triadas)
    check('§1.6 (de): el Si aparece como H, sin ninguna B', 'H' in triadas and not sueltas, f'{len(sueltas)} B')
    check('§1.7 (de): Sol mayor se lee G H D', 'G H D' in p.seccion('s-acordes').inner_text())
    p.cerrar()



MEDIR_TABLA = """id => {
  const t = document.querySelector('#' + id + ' [class*=tableWrap] table');
  const desbordadas = [...t.querySelectorAll('td, th')].filter(c => c.scrollWidth > c.clientWidth + 1).length;
  return [Math.round(t.getBoundingClientRect().width), desbordadas];
}"""


def prueba_tabla_grados(b):
    """Reunión 2/12, #40 y #41: el ii° de la menor tiene color y la tabla de grados mide lo mismo en toda tonalidad."""
    p = Pagina(b, 't4', tonic='A')
    ii = p.seccion('s-t3-escala-menor').locator('[class*=romanDim]', has_text=re.compile(r'^ii°$')).first
    gris = ii.evaluate("e => { const x = document.createElement('span'); x.style.color = 'var(--text-body)'; e.after(x); const c = getComputedStyle(x).color; x.remove(); return c; }")
    color = ii.evaluate('e => getComputedStyle(e).color')
    check('§4.2 La: el ii° tiene color de rol, no gris', color != gris, f'{color} (gris {gris})')
    p.cerrar()
    for ancho in (1400, 390):
        for seccion in ('s-t3-escala-menor', 's-t4-armonica'):
            medidas = {}
            for tonica in ('G', 'A', 'F#', 'C#', 'Db', 'Gb'):
                p = Pagina(b, 't4', tonic=tonica)
                p.pg.set_viewport_size({'width': ancho, 'height': 900})
                p.esperar(300)
                medidas[tonica] = p.pg.evaluate(MEDIR_TABLA, seccion)
                p.cerrar()
            anchos = {m[0] for m in medidas.values()}
            check(f'{seccion} a {ancho}px: mismo ancho en Sol, La, Fa♯, Do♯, Re♭ y Sol♭, sin celdas desbordadas',
                  len(anchos) == 1 and all(m[1] == 0 for m in medidas.values()), str(medidas))



def prueba_i7_menor(b):
    """Reunión 2/12, #7: en 4.5 la cadencia menor termina en i7 (Am7 en Do)."""
    p = Pagina(b, 't4', tonic='C')
    s = p.seccion('s-t3-progresion-menor')
    tarjeta = s.get_by_role('button', name=re.compile(r'^Am7,'))
    check('4.5 Do: la última tarjeta es Am7 con el romano i7', tarjeta.count() == 1 and 'i7' in tarjeta.inner_text(),
          tarjeta.inner_text().replace(chr(10), ' ') if tarjeta.count() else 'sin tarjeta Am7')
    sono = sorted(p.sonido_de(tarjeta, 1500)) if tarjeta.count() else []
    check('4.5 Do: Am7 suena La-Do-Mi-Sol desde el La', clases(sono) == ['A', 'C', 'E', 'G'] and sono and sono[0] % 12 == 9,
          ' '.join(map(nombre, sono)))
    p.cerrar()



def prueba_mayor_sin_m(b):
    """Reunión 2/12, #3: el acorde mayor se cifra solo con la letra (C, no CM)."""
    p = Pagina(b, 't5', tonic='C')
    s = p.seccion('s-t3-constructor-completo')
    for prefijo in ('3M · ', '5 · '):
        nodo = next(n for n in s.locator('g[role=button]').all() if n.get_attribute('aria-label').startswith(prefijo))
        p.tocar(nodo, 300)
    lectura = s.locator('[role=status]').inner_text()
    check('§5.1 3M → 5: el cifrado es C, sin M', lectura.split(chr(10))[0].startswith('C') and 'CM' not in lectura, lectura.split(chr(10))[0])
    marcada = s.locator('li[aria-current=true]')
    check('§5.1: la fila del mayor queda marcada y dice C', marcada.count() == 1 and marcada.inner_text().split(chr(10))[0].strip() == 'C',
          marcada.inner_text().replace(chr(10), ' ') if marcada.count() else 'ninguna')
    p.cerrar()



def prueba_simbolos_dim(b):
    """Reunión 2/12, #49: la tabla de 3.3 tiene la columna Símbolo con ø y °."""
    for idioma, cabecera in (('es', 'Símbolo'), ('de', 'Symbol')):
        p = Pagina(b, 't3', idioma=idioma)
        tabla = p.seccion('s-t3-disminuidos').locator('table').first
        filas = [[c.inner_text().strip() for c in f.locator('th, td').all()] for f in tabla.locator('tr').all()]
        check(f'3.3 ({idioma}): columna {cabecera} con ø en el semidisminuido y ° en el completo',
              filas[0][-1] == cabecera and filas[1][-1] == 'ø' and filas[2][-1] == '°', str(filas))
        p.cerrar()



def prueba_dim7(b):
    """Reunión 2/12, #16: §3.3 dim7 con familias 1, 2 y 3; el acorde suena desde la nota elegida."""
    p = Pagina(b, 't3', tonic='C')
    s = p.seccion('s-t3-disminuidos')
    familias = s.get_by_role('group', name='Familia disminuida').get_by_role('button')
    check('§3.3: los chips de familia dicen 1, 2 y 3', [f.inner_text().strip() for f in familias.all()] == ['1', '2', '3'])
    caras = s.get_by_role('group', name='Acorde desde esta nota').get_by_role('button')
    p.tocar(familias.nth(1))
    check('§3.3: el 2 muestra la familia de Do♯', caras.first.inner_text().startswith('C♯°'), caras.first.inner_text())
    p.tocar(familias.nth(0))
    bloqueada = s.locator('g[role=img]').first
    p.limpiar(); p.esperar(450)
    bloqueada.hover(); p.esperar(500)
    check('§3.3: una nota de fuera de la familia no suena al pasar', p.notas() == [], bloqueada.get_attribute('aria-label'))
    p.tocar(caras.nth(1))
    p.limpiar(); p.esperar(450)
    p.tocar(s.get_by_role('button', name='Arpegio', exact=True).last, 1800)
    sono = p.notas()
    check('§3.3 familia 1 desde Mi♭: el arpegio sube Mi♭ Sol♭ La Do', clases(sono[:1]) == ['D#'] and sono == sorted(sono) and len(sono) == 4,
          ' '.join(map(nombre, sono)))
    p.cerrar()


def prueba_aleman_simbolos(b):
    """Reunión 2/12, #15 y #60: en alemán las notas se ven con símbolo (C♯, E♭), no Cis ni Es."""
    nombre_is = re.compile(r'\b[A-H](?:is|isis)\b')
    p = Pagina(b, 't2', tonic='C#', idioma='de')
    opcion = p.pg.locator('#tonic-select option:checked').inner_text()
    check('selector de tónica (de): Do♯ se lee C♯', opcion == 'C♯', opcion)
    s = p.seccion('s-t2-sostenidos')
    siguiente = s.get_by_role('button', name='Nächster Schritt').first
    for _ in range(6):
        p.tocar(siguiente, 250)
    sostenidos = s.inner_text()
    check('§2.3 (de): el proceso escribe la armadura con ♯ y ninguna nota con -is',
          '♯' in sostenidos and not nombre_is.findall(sostenidos), str(nombre_is.findall(sostenidos)[:5]))
    p.cerrar()
    p = Pagina(b, 't1', tonic='Eb', idioma='de')
    acordes = p.seccion('s-acordes').inner_text()
    check('§1.7 (de): Mi♭ mayor se lee E♭ G B', 'E♭ G B' in acordes and not re.search(r'\bEs G', acordes))
    p.cerrar()


def prueba_aleman_textos(b):
    """Reunión 2/12, #1, #28, #33, #34: §1.1 sin solfeo, ordinales con punto e intervalos con número en alemán."""
    p = Pagina(b, 't1', tonic='C', idioma='de')
    notas = p.seccion('s-notas').inner_text()
    check('§1.1 (de): sin Do Re Mi', not re.search(r'\b(Do|Re|Mi|Fa|Sol|La|Si)\b', notas), notas[:120].replace(chr(10), ' '))
    roles = [r.inner_text().strip() for r in p.seccion('s-triadas').locator('[class*=chainRole]').all()]
    check('§1.6 (de): la tríada maestra rotula T 3. 5. 7.', roles[:4] == ['T', '3.', '5.', '7.'], str(roles[:7]))
    acordes = p.seccion('s-acordes').inner_text()
    check('§1.7 (de): el acorde mayor es T + 3G + 5R', 'T + 3G + 5R' in acordes and 'gr. Terz' not in acordes)
    p.cerrar()
    p = Pagina(b, 't2', idioma='de')
    check('§2.6 (de): el vi es Submediante', 'Submediante' in p.seccion('s-t2-grados').inner_text())
    p.cerrar()


def elegir_camino(p, s, roles):
    for rol in roles:
        # El último: en 3.2 las pilas de acordes de arriba también tienen nodos '5 · Sol'.
        nodo = [n for n in s.locator('g[role=button]').all() if n.get_attribute('aria-label').startswith(f'{rol} · ')][-1]
        p.tocar(nodo, 300)


def prueba_arboles_semitonos(b):
    """Reunión 2/12, #18: los árboles muestran las notas en una línea con los semitonos desde la tónica debajo."""
    for ruta, seccion, camino, notas, semis in (('t3', 's-t3-acordes-septima', ['3m', '5', '7m'], ['C', 'E♭', 'G', 'B♭'], ['+3', '+7', '+10']),
                                               ('t4', 's-t4-aumentados', ['3M', '5a'], ['C', 'E', 'G♯'], ['+4', '+8'])):
        p = Pagina(b, ruta, tonic='C')
        s = p.seccion(seccion)
        elegir_camino(p, s, camino)
        celdas = [c.inner_text().split(chr(10)) for c in s.locator('[role=status] li').all()]
        leidas = [c[0].strip() for c in celdas], [c[-1].strip() for c in celdas if len(c) > 1]
        check(f'{seccion} Do {"-".join(camino)}: {" ".join(notas)} con {" ".join(semis)} debajo', leidas == (notas, semis), str(leidas))
        p.cerrar()


def sin_traslape(p, separacion_ms=60):
    """Reunión 2/12, #51: un acorde termina antes de que empiece el siguiente. Devuelve los traslapes en ms."""
    grupos, ultimo = [], None
    for n in sorted(p.pg.evaluate('window.__notas'), key=lambda n: n['t']):
        nuevo = ultimo is None or (n['t'] - ultimo >= separacion_ms and midi(n['f']) < midi(grupos[-1][-1]['f']))
        grupos.append([n]) if nuevo else grupos[-1].append(n)
        ultimo = n['t']
    return [round(max(x['t'] + x['d'] * 1000 for x in a) - b[0]['t']) for a, b in zip(grupos, grupos[1:])
            if max(x['t'] + x['d'] * 1000 for x in a) - b[0]['t'] > 40]


def prueba_conduccion_tonizacion(b):
    """Reunión 2/12, #26 y #27: en 5.2 las dominantes secundarias y los escenarios suenan con conducción y el bajo abajo."""
    p = Pagina(b, 't5', tonic='C')
    s = p.seccion('s-t3-tonizacion')
    p.limpiar()
    p.tocar(s.get_by_role('button', name=re.compile(r'\(V\/ii\)$')), 4500)
    revisar_conduccion('5.2 Do: A7 → Dm7 con conducción', separar_arpegios(p.notas()), ['A', 'D'])
    check('5.2 Do: A7 termina antes de Dm7', not sin_traslape(p), str(sin_traslape(p)))
    p.cerrar()
    for indice, raices in ((0, ['D', 'G', 'C']), (1, ['B', 'E', 'A'])):
        for modo in ('Bloque', 'Arpegio'):
            p = Pagina(b, 't5', tonic='C')
            s = p.seccion('s-t3-tonizacion')
            p.tocar(s.locator('[role=group] button').nth(indice))
            p.limpiar()
            p.tocar(s.get_by_role('button', name=modo, exact=True), 7500)
            acordes = separar_arpegios(p.notas()) if modo == 'Arpegio' else p.acordes()
            revisar_conduccion(f'5.2 Do escenario {indice + 1} en {modo.lower()}', acordes, raices)
            check(f'5.2 Do escenario {indice + 1} en {modo.lower()}: sin traslape entre acordes', not sin_traslape(p), str(sin_traslape(p)))
            p.cerrar()


PRUEBAS = {'lab': prueba_lab, 'sus': prueba_sus, 'compas': prueba_compas, 'tempo': prueba_tempo, 'constructor': prueba_constructor, 't1': prueba_t1,
           'resumen': prueba_resumen_acordes, 'tritono': prueba_tritono, 'conduccion': prueba_conduccion,
           'navegacion': prueba_navegacion, 'grafias': prueba_grafias,
           'textos53': prueba_textos_53, 'aleman_h': prueba_aleman_h,
           'tabla_grados': prueba_tabla_grados, 'i7_menor': prueba_i7_menor, 'mayor_sin_m': prueba_mayor_sin_m,
           'simbolos_dim': prueba_simbolos_dim, 'dim7': prueba_dim7,
           'aleman_simbolos': prueba_aleman_simbolos, 'aleman_textos': prueba_aleman_textos, 'arboles_semitonos': prueba_arboles_semitonos, 'conduccion_tonizacion': prueba_conduccion_tonizacion}

if __name__ == '__main__':
    elegidas = [a for a in sys.argv[1:] if a != '--oir'] or list(PRUEBAS)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=not OIR, slow_mo=150 if OIR else 0,
                                     args=['--autoplay-policy=no-user-gesture-required'])
        for nombre_prueba in elegidas:
            PRUEBA_ACTUAL = f'{nombre_prueba}: {PRUEBAS[nombre_prueba].__doc__.splitlines()[0]}'
            print(f'== {PRUEBA_ACTUAL}')
            PRUEBAS[nombre_prueba](browser)
        browser.close()
    fallas = RESULTADOS.count(False)
    print(f'\n{len(RESULTADOS) - fallas} pasan, {fallas} fallan')
    sys.exit(1 if fallas else 0)
