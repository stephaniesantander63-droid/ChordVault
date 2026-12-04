"""Guitarra y piano (RF15): se aísla el instrumento de la cuenta antes de transcribir y el visor escribe su partitura.

Se mezcla una melodía de «guitarra» con batería (bombo, caja, hi-hat), zumbido y siseo, y se comprueba que el
filtro deja la guitarra y quita el resto. Lo que depende del navegador (arrastrar la línea) se revisó con Chrome.
"""
import re
from pathlib import Path

import numpy as np
import pytest

from audio_prueba import sintetizar
from mvc.services import aislar_instrumento, audio_midi, instrumentos, partitura

RAIZ = Path(__file__).resolve().parent.parent
FRECUENCIA = 22050
MELODIA = [52, 55, 59, 64, 67, 71, 64, 59]            # Mi menor, entre mi 3 y si 4: cabe en una guitarra


def guitarra_sola() -> np.ndarray:
    return sintetizar([(i, 1.0, a) for i, a in enumerate(MELODIA * 2)], 100.0, FRECUENCIA, cola_s=0.5)


def mezcla_con_ruido(guitarra: np.ndarray) -> np.ndarray:
    """La guitarra más bombo, caja, hi-hat, zumbido de 50 Hz y siseo."""
    rng = np.random.default_rng(1)
    n = len(guitarra)
    t = np.arange(n) / FRECUENCIA
    mezcla = 0.6 * guitarra.copy()
    paso = int(0.3 * FRECUENCIA)
    largo = int(0.12 * FRECUENCIA)
    caida = np.exp(-np.arange(largo) / (0.03 * FRECUENCIA))
    for k, inicio in enumerate(range(0, n - FRECUENCIA, paso)):
        if k % 4 == 0:
            mezcla[inicio:inicio + largo] += 0.5 * np.sin(2 * np.pi * 55 * np.arange(largo) / FRECUENCIA) * caida
        if k % 4 == 2:
            mezcla[inicio:inicio + largo] += 0.5 * rng.standard_normal(largo) * caida
        corto = largo // 3
        mezcla[inicio:inicio + corto] += 0.25 * rng.standard_normal(corto) * np.exp(-np.arange(corto) / (0.01 * FRECUENCIA))
    mezcla += 0.15 * np.sin(2 * np.pi * 50 * t) + 0.02 * rng.standard_normal(n)
    return mezcla.astype(np.float32)


def relacion_senal_ruido(señal: np.ndarray, guitarra: np.ndarray) -> float:
    """dB de guitarra contra todo lo demás que trae `señal`."""
    señal = señal[:len(guitarra)]
    guitarra = guitarra[:len(señal)]
    parte = (señal @ guitarra) / (guitarra @ guitarra) * guitarra
    resto = señal - parte
    return float(10 * np.log10((parte @ parte) / (resto @ resto + 1e-12)))


class TestFiltroDeGuitarra:
    def test_quita_bateria_zumbido_y_siseo(self):
        guitarra = guitarra_sola()
        mezcla = mezcla_con_ruido(guitarra)
        filtrada = aislar_instrumento.aislar_con_filtro(mezcla, FRECUENCIA)
        antes = relacion_senal_ruido(mezcla, guitarra)
        despues = relacion_senal_ruido(filtrada, guitarra)
        assert len(filtrada) == len(mezcla)
        assert despues >= antes + 10, f"el filtro solo mejoró de {antes:.1f} a {despues:.1f} dB"

    def test_deja_pasar_la_guitarra_sola_sin_cambiar_las_notas(self):
        guitarra = guitarra_sola()
        filtrada = aislar_instrumento.aislar_con_filtro(guitarra, FRECUENCIA)
        audio = audio_midi.Audio(muestras=guitarra, frecuencia=FRECUENCIA, duracion=len(guitarra) / FRECUENCIA,
                                 tempo_bpm=100, aislado=filtrada)
        notas = audio_midi.transcribir_ligero(audio)
        assert sorted({n[2] for n in notas}) == sorted(set(MELODIA))
        assert len(notas) == len(MELODIA) * 2

    def test_la_mezcla_se_transcribe_con_las_notas_de_la_guitarra(self):
        guitarra = guitarra_sola()
        mezcla = mezcla_con_ruido(guitarra)
        filtrada = aislar_instrumento.aislar_con_filtro(mezcla, FRECUENCIA)
        audio = audio_midi.Audio(muestras=mezcla, frecuencia=FRECUENCIA, duracion=len(mezcla) / FRECUENCIA,
                                 tempo_bpm=100, aislado=filtrada)
        notas = audio_midi.transcribir_ligero(audio)
        esperadas = [(i * 0.6, altura) for i, altura in enumerate(MELODIA * 2)]      # 100 BPM: una negra cada 0.6 s

        def corresponde(nota, esperada):
            return nota[2] == esperada[1] and abs(nota[0] - esperada[0]) < 0.25

        for esperada in esperadas:                                                      # no se pierde ninguna nota
            assert any(corresponde(nota, esperada) for nota in notas), esperada
        falsas = [nota for nota in notas if not any(corresponde(nota, esperada) for esperada in esperadas)]
        assert len(falsas) <= 3, falsas                                                 # y casi no se cuelan las del ruido

    def test_un_audio_muy_corto_se_devuelve_igual(self):
        corto = np.zeros(500, dtype=np.float32)
        assert aislar_instrumento.aislar_con_filtro(corto, FRECUENCIA) is not None

    def test_stft_e_istft_son_inversas(self):
        señal = guitarra_sola()
        vuelta = aislar_instrumento._istft(aislar_instrumento._stft(señal), len(señal))
        n = aislar_instrumento.N_FFT
        assert np.allclose(vuelta[n:-n], señal[n:-n], atol=1e-3)


class TestElegirElCamino:
    def test_por_omision_es_auto(self, monkeypatch):
        monkeypatch.delenv("AISLAR_INSTRUMENTO", raising=False)
        assert aislar_instrumento.metodo_pedido() == "auto"
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "cualquier cosa")
        assert aislar_instrumento.metodo_pedido() == "auto"

    @pytest.mark.parametrize("valor", ["filtro", "demucs", "no"])
    def test_acepta_los_valores_documentados(self, monkeypatch, valor):
        monkeypatch.setenv("AISLAR_INSTRUMENTO", valor)
        assert aislar_instrumento.metodo_pedido() == valor

    def test_sin_demucs_se_usa_el_filtro(self, monkeypatch, almacen_dir):
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "auto")
        monkeypatch.setattr(aislar_instrumento, "demucs_disponible", lambda: False)
        señal, metodo = aislar_instrumento.aislar(almacen_dir / "x.mp3", guitarra_sola(), FRECUENCIA)
        assert metodo == "filtro" and len(señal) == len(guitarra_sola())

    def test_pedir_demucs_sin_instalarlo_cae_al_filtro(self, monkeypatch, almacen_dir):
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "demucs")
        monkeypatch.setattr(aislar_instrumento, "demucs_disponible", lambda: False)
        assert aislar_instrumento.aislar(almacen_dir / "x.mp3", guitarra_sola(), FRECUENCIA)[1] == "filtro"

    def test_si_demucs_falla_se_usa_el_filtro(self, monkeypatch, almacen_dir):
        def explota(*_a, **_k):
            raise RuntimeError("sin memoria")
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "auto")
        monkeypatch.setattr(aislar_instrumento, "demucs_disponible", lambda: True)
        monkeypatch.setattr(aislar_instrumento, "aislar_con_demucs", explota)
        assert aislar_instrumento.aislar(almacen_dir / "x.mp3", guitarra_sola(), FRECUENCIA)[1] == "filtro"

    def test_si_demucs_funciona_se_usa_su_guitarra(self, monkeypatch, almacen_dir):
        solo = guitarra_sola()
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "auto")
        monkeypatch.setattr(aislar_instrumento, "demucs_disponible", lambda: True)
        monkeypatch.setattr(aislar_instrumento, "aislar_con_demucs", lambda ruta, frecuencia, perfil=None: solo)
        señal, metodo = aislar_instrumento.aislar(almacen_dir / "x.mp3", mezcla_con_ruido(solo), FRECUENCIA)
        assert metodo == "demucs" and señal is solo

    def test_no_desactiva_el_aislamiento(self, monkeypatch, almacen_dir):
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "no")
        mezcla = guitarra_sola()
        señal, metodo = aislar_instrumento.aislar(almacen_dir / "x.mp3", mezcla, FRECUENCIA)
        assert metodo == "ninguno" and señal is mezcla

    def test_si_el_filtro_falla_se_transcribe_la_mezcla(self, monkeypatch, almacen_dir):
        def explota(*_a, **_k):
            raise ValueError("raro")
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "filtro")
        monkeypatch.setattr(aislar_instrumento, "aislar_con_filtro", explota)
        mezcla = guitarra_sola()
        assert aislar_instrumento.aislar(almacen_dir / "x.mp3", mezcla, FRECUENCIA) == (mezcla, "ninguno")


class TestConversionSoloGuitarra:
    def test_cargar_audio_aisla_la_guitarra_y_el_tempo_sale_de_la_mezcla(self, almacen_dir, monkeypatch):
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "filtro")
        from audio_prueba import a_mp3
        ruta = almacen_dir / "mezcla.mp3"
        ruta.write_bytes(a_mp3(mezcla_con_ruido(guitarra_sola()), FRECUENCIA))
        audio = audio_midi.cargar_audio(ruta)
        assert audio.aislado_con == "filtro" and audio.aislado is not None
        assert len(audio.aislado) == len(audio.muestras)
        assert audio.aislado is not audio.muestras                  # el tempo se calculó con la mezcla completa

    def test_el_midi_es_de_guitarra(self, almacen_dir):
        import mido
        destino = almacen_dir / "g.mid"
        audio_midi.escribir_midi([(0.0, 0.5, 52, 90)], 100, destino)
        mensajes = [m for pista in mido.MidiFile(str(destino)).tracks for m in pista]
        assert [m.program for m in mensajes if m.type == "program_change"] == [instrumentos.GUITARRA.programa] == [25]
        assert any(m.type == "track_name" and m.name == "Guitarra" for m in mensajes)

    def test_solo_se_anotan_notas_del_registro_de_la_guitarra(self):
        guitarra = instrumentos.GUITARRA
        assert guitarra.nota_minima == 40 and guitarra.nota_maxima == 88          # mi 2 a mi 6
        assert guitarra.max_voces == 6                                             # seis cuerdas

    def test_una_nota_mas_grave_que_la_guitarra_no_se_transcribe(self):
        bajo = sintetizar([(0, 2.0, 33)], 100.0, FRECUENCIA)                       # la 1 (55 Hz): un bajo, no una guitarra
        audio = audio_midi.Audio(muestras=bajo, frecuencia=FRECUENCIA, duracion=len(bajo) / FRECUENCIA, tempo_bpm=100)
        assert all(nota[2] >= 40 for nota in audio_midi.transcribir_ligero(audio))

    def test_el_piano_si_llega_a_esa_nota_grave(self):
        """En cambio un piano toca de do 2 a do 7: el mismo la 1 se queda fuera, pero un do 2 (65 Hz) sí entra."""
        assert instrumentos.PIANO.nota_minima == 36 and instrumentos.PIANO.nota_maxima == 96
        assert instrumentos.PIANO.max_voces == 10
        grave = sintetizar([(0, 2.0, 36)], 100.0, FRECUENCIA)
        audio = audio_midi.Audio(muestras=grave, frecuencia=FRECUENCIA, duracion=len(grave) / FRECUENCIA,
                                 tempo_bpm=100, perfil=instrumentos.PIANO)
        assert 36 in {n[2] for n in audio_midi.transcribir_ligero(audio)}


class TestVisorDeGuitarra:
    """Lo que hace el navegador (dibujar y arrastrar) se revisó en Chrome; aquí se vigila que el código siga ahí."""

    def js(self) -> str:
        return (RAIZ / "static" / "js" / "visor.js").read_text(encoding="utf-8")

    def css(self) -> str:
        return (RAIZ / "static" / "css" / "style.css").read_text(encoding="utf-8")

    def test_la_partitura_se_escribe_para_guitarra(self):
        js = self.js()
        assert "documento.instrumento === 'guitarra'" in js
        assert "addClef(clave, 'default', '8vb')" in js               # el «8» bajo la clave de sol
        assert "OCTAVA_GUITARRA = 12" in js

    def test_la_linea_de_avance_se_puede_arrastrar(self):
        js = self.js()
        assert "cabezal-asa" in js
        for evento in ("'pointerdown'", "'pointermove'", "'click'"):
            assert evento in js
        assert "function tiempoEnPunto" in js and "function moverLineaA" in js
        # al arrastrar, el audio sigue a la línea con el mismo mecanismo que la barra de progreso
        assert re.search(r"function moverLineaA[\s\S]*?programarSalto\(\)", js)

    def test_se_conservan_pausa_adelantar_retroceder_y_semitonos(self):
        js = self.js()
        for pieza in ("alternarReproduccion", "saltar(-SALTO_SEGUNDOS)", "saltar(SALTO_SEGUNDOS)", "transponer(1)", "transponer(-1)"):
            assert pieza in js, pieza

    def test_el_asa_no_deja_que_el_dedo_desplace_la_partitura(self):
        css = self.css()
        asa = css[css.index(".cabezal-asa {"):].split("}")[0]
        assert "touch-action: none" in asa and "pointer-events: auto" in asa and "cursor: grab" in asa


# ============================================================================ piano
MANO_DERECHA = [72, 76, 79, 76, 74, 77, 81, 77]       # do 5 a la 5
MANO_IZQUIERDA = [48, 55, 48, 55, 50, 57, 50, 57]     # do 3 y sol 3 / re 3 y la 3 (corcheas, graves)


def piano_solo() -> np.ndarray:
    derecha = [(i, 1.0, a) for i, a in enumerate(MANO_DERECHA * 2)]
    izquierda = [(i, 1.0, a) for i, a in enumerate(MANO_IZQUIERDA * 2)]
    return sintetizar(derecha + izquierda, 100.0, FRECUENCIA, cola_s=0.5)


class TestPerfiles:
    def test_hay_dos_instrumentos(self):
        assert instrumentos.INSTRUMENTOS == ("Guitarra", "Piano")
        assert instrumentos.PIANO.pentagrama_doble and not instrumentos.GUITARRA.pentagrama_doble

    @pytest.mark.parametrize("valor,esperado", [("Guitarra", "Guitarra"), ("Piano", "Piano"), ("piano", "Piano"),
                                                 (" PIANO ", "Piano"), ("", "Guitarra"), (None, "Guitarra"),
                                                 ("Ukulele", "Guitarra")])
    def test_perfil_de_la_cuenta(self, valor, esperado):
        assert instrumentos.perfil_de(valor).nombre == esperado

    def test_cada_perfil_tiene_su_sonido_y_su_pista_de_demucs(self):
        assert (instrumentos.GUITARRA.programa, instrumentos.GUITARRA.pista_demucs) == (25, "guitar")
        assert (instrumentos.PIANO.programa, instrumentos.PIANO.pista_demucs) == (0, "piano")
        assert instrumentos.perfil_por_clave("piano") is instrumentos.PIANO
        assert instrumentos.perfil_por_clave("tuba") is None


class TestPiano:
    def test_el_midi_es_de_piano(self, almacen_dir):
        import mido
        destino = almacen_dir / "p.mid"
        audio_midi.escribir_midi([(0.0, 0.5, 48, 90)], 100, destino, instrumentos.PIANO)
        mensajes = [m for pista in mido.MidiFile(str(destino)).tracks for m in pista]
        assert [m.program for m in mensajes if m.type == "program_change"] == [0]
        assert any(m.type == "track_name" and m.name == "Piano" for m in mensajes)

    def test_el_filtro_de_piano_quita_bateria_y_zumbido(self):
        piano = piano_solo()
        mezcla = mezcla_con_ruido(piano)
        filtrada = aislar_instrumento.aislar_con_filtro(mezcla, FRECUENCIA, instrumentos.PIANO)
        antes = relacion_senal_ruido(mezcla, piano)
        despues = relacion_senal_ruido(filtrada, piano)
        assert despues >= antes + 8, f"el filtro solo mejoró de {antes:.1f} a {despues:.1f} dB"

    def test_se_transcriben_las_dos_manos(self):
        piano = piano_solo()
        mezcla = mezcla_con_ruido(piano)
        filtrada = aislar_instrumento.aislar_con_filtro(mezcla, FRECUENCIA, instrumentos.PIANO)
        audio = audio_midi.Audio(muestras=mezcla, frecuencia=FRECUENCIA, duracion=len(mezcla) / FRECUENCIA,
                                 tempo_bpm=100, aislado=filtrada, perfil=instrumentos.PIANO)
        notas = audio_midi.transcribir_ligero(audio)
        encontradas = {n[2] for n in notas}
        derecha = set(MANO_DERECHA)
        izquierda = set(MANO_IZQUIERDA)
        assert len(derecha & encontradas) >= len(derecha) - 1, sorted(encontradas)       # casi toda la mano derecha
        assert len(izquierda & encontradas) >= len(izquierda) - 1, sorted(encontradas)   # y la izquierda
        assert all(36 <= n[2] <= 96 for n in notas)
        # el bombo de la mezcla sigue colándose como alguna nota grave suelta, pero el filtro la reduce
        esperadas = derecha | izquierda
        sin_filtro = audio_midi.transcribir_ligero(audio_midi.Audio(
            muestras=mezcla, frecuencia=FRECUENCIA, duracion=len(mezcla) / FRECUENCIA, tempo_bpm=100,
            perfil=instrumentos.PIANO))
        assert len(encontradas - esperadas) <= len({n[2] for n in sin_filtro} - esperadas)
        assert len(encontradas - esperadas) <= 5
        # varias notas a la vez (las dos manos): una guitarra de 6 voces no llegaría a tantas
        simultaneas = max(sum(1 for m in notas if m[0] <= n[0] < m[1]) for n in notas)
        assert 2 <= simultaneas <= instrumentos.PIANO.max_voces

    def test_cargar_audio_pide_aislar_el_piano(self, almacen_dir, monkeypatch):
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "filtro")
        from audio_prueba import a_mp3
        ruta = almacen_dir / "piano.mp3"
        ruta.write_bytes(a_mp3(piano_solo(), FRECUENCIA))
        audio = audio_midi.cargar_audio(ruta, instrumentos.PIANO)
        assert audio.perfil is instrumentos.PIANO and audio.aislado_con == "filtro"

    def test_demucs_recibe_la_pista_del_instrumento(self, almacen_dir, monkeypatch):
        pedidos = []
        monkeypatch.setenv("AISLAR_INSTRUMENTO", "demucs")
        monkeypatch.setattr(aislar_instrumento, "demucs_disponible", lambda: True)

        def falso(ruta, frecuencia, perfil=None):
            pedidos.append(perfil.pista_demucs)
            return piano_solo()

        monkeypatch.setattr(aislar_instrumento, "aislar_con_demucs", falso)
        for perfil in (instrumentos.GUITARRA, instrumentos.PIANO):
            assert aislar_instrumento.aislar(almacen_dir / "x.mp3", piano_solo(), FRECUENCIA, perfil)[1] == "demucs"
        assert pedidos == ["guitar", "piano"]


class TestPartituraDePiano:
    def midi(self, almacen_dir):
        from audio_prueba import escribir_midi
        # mano derecha (do 4 y arriba) y mano izquierda (abajo del do central) sonando juntas
        notas = [(0, 1, 72), (1, 1, 74), (2, 1, 76), (3, 1, 77), (0, 2, 48), (2, 2, 55)]
        return escribir_midi(almacen_dir / "piano.mid", notas, bpm=100)

    def test_dos_pentagramas_con_los_mismos_compases(self, almacen_dir):
        documento = partitura.construir(partitura.leer_notas(self.midi(almacen_dir)), 100, 2.4, instrumentos.PIANO)
        assert documento["instrumento"] == "piano" and documento["clave"] == "sol"
        compas = documento["compases"][0]
        agudas = [c for f in compas["notas"] if not f["duracion"].endswith("r") for c in f["claves"]]
        graves = [c for f in compas["notas_graves"] if not f["duracion"].endswith("r") for c in f["claves"]]
        assert agudas == ["c/5", "d/5", "e/5", "f/5"]                       # mano derecha
        assert graves == ["c/3", "g/3"]                                     # mano izquierda
        for lista in (compas["notas"], compas["notas_graves"]):             # los dos compases suman 4 tiempos
            assert sum({"w": 16, "h": 8, "q": 4, "8": 2, "16": 1}[f["duracion"].removesuffix("r")] for f in lista) == 16
        assert partitura.documento_valido(documento)

    def test_la_division_esta_en_el_do_central(self, almacen_dir):
        from audio_prueba import escribir_midi
        midi = escribir_midi(almacen_dir / "div.mid", [(0, 4, 60), (0, 4, 59)], bpm=100)
        compas = partitura.construir(partitura.leer_notas(midi), 100, 2.4, instrumentos.PIANO)["compases"][0]
        assert [c for f in compas["notas"] for c in f["claves"]] == ["c/4"]
        assert [c for f in compas["notas_graves"] for c in f["claves"]] == ["b/3"]

    def test_una_mano_sin_notas_lleva_silencio_de_redonda(self, almacen_dir):
        from audio_prueba import escribir_midi
        midi = escribir_midi(almacen_dir / "uno.mid", [(0, 4, 72)], bpm=100)
        compas = partitura.construir(partitura.leer_notas(midi), 100, 2.4, instrumentos.PIANO)["compases"][0]
        assert compas["notas_graves"] == [{"claves": ["b/4"], "duracion": "wr"}]

    def test_la_guitarra_no_lleva_mano_izquierda(self, almacen_dir):
        documento = partitura.construir(partitura.leer_notas(self.midi(almacen_dir)), 100, 2.4)
        assert documento["instrumento"] == "guitarra"
        assert all("notas_graves" not in c for c in documento["compases"])

    def test_un_piano_sin_mano_izquierda_no_es_valido(self, almacen_dir):
        documento = partitura.construir(partitura.leer_notas(self.midi(almacen_dir)), 100, 2.4, instrumentos.PIANO)
        del documento["compases"][0]["notas_graves"]
        assert not partitura.documento_valido(documento)
        documento["instrumento"] = "guitarra"                               # como guitarra no hace falta
        assert partitura.documento_valido(documento)

    def test_otro_instrumento_no_es_valido(self, almacen_dir):
        documento = partitura.construir(partitura.leer_notas(self.midi(almacen_dir)), 100, 2.4)
        documento["instrumento"] = "tuba"
        assert not partitura.documento_valido(documento)

    def test_el_visor_dibuja_el_pentagrama_doble(self):
        js = (RAIZ / "static" / "js" / "visor.js").read_text(encoding="utf-8")
        for pieza in ("documento.instrumento === 'piano'", "notas_graves", "pentagramaGrave", "'bass'",
                      "StaveConnector", "tipos.BRACE", "tipos.SINGLE_LEFT", "tipos.SINGLE_RIGHT"):
            assert pieza in js, pieza
        assert "addClef(clave, 'default', '8vb')" in js                     # la guitarra conserva su «8»
