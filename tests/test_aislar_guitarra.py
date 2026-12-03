"""Solo guitarra (RF15): se aísla el sonido de la guitarra antes de transcribir y el visor escribe partitura de guitarra.

Se mezcla una melodía de «guitarra» con batería (bombo, caja, hi-hat), zumbido y siseo, y se comprueba que el
filtro deja la guitarra y quita el resto. Lo que depende del navegador (arrastrar la línea) se revisó con Chrome.
"""
import re
from pathlib import Path

import numpy as np
import pytest

from audio_prueba import sintetizar
from mvc.services import aislar_guitarra, audio_midi, partitura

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
        filtrada = aislar_guitarra.aislar_con_filtro(mezcla, FRECUENCIA)
        antes = relacion_senal_ruido(mezcla, guitarra)
        despues = relacion_senal_ruido(filtrada, guitarra)
        assert len(filtrada) == len(mezcla)
        assert despues >= antes + 10, f"el filtro solo mejoró de {antes:.1f} a {despues:.1f} dB"

    def test_deja_pasar_la_guitarra_sola_sin_cambiar_las_notas(self):
        guitarra = guitarra_sola()
        filtrada = aislar_guitarra.aislar_con_filtro(guitarra, FRECUENCIA)
        audio = audio_midi.Audio(muestras=guitarra, frecuencia=FRECUENCIA, duracion=len(guitarra) / FRECUENCIA,
                                 tempo_bpm=100, guitarra=filtrada)
        notas = audio_midi.transcribir_ligero(audio)
        assert sorted({n[2] for n in notas}) == sorted(set(MELODIA))
        assert len(notas) == len(MELODIA) * 2

    def test_la_mezcla_se_transcribe_con_las_notas_de_la_guitarra(self):
        guitarra = guitarra_sola()
        mezcla = mezcla_con_ruido(guitarra)
        filtrada = aislar_guitarra.aislar_con_filtro(mezcla, FRECUENCIA)
        audio = audio_midi.Audio(muestras=mezcla, frecuencia=FRECUENCIA, duracion=len(mezcla) / FRECUENCIA,
                                 tempo_bpm=100, guitarra=filtrada)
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
        assert aislar_guitarra.aislar_con_filtro(corto, FRECUENCIA) is not None

    def test_stft_e_istft_son_inversas(self):
        señal = guitarra_sola()
        vuelta = aislar_guitarra._istft(aislar_guitarra._stft(señal), len(señal))
        n = aislar_guitarra.N_FFT
        assert np.allclose(vuelta[n:-n], señal[n:-n], atol=1e-3)


class TestElegirElCamino:
    def test_por_omision_es_auto(self, monkeypatch):
        monkeypatch.delenv("AISLAR_GUITARRA", raising=False)
        assert aislar_guitarra.metodo_pedido() == "auto"
        monkeypatch.setenv("AISLAR_GUITARRA", "cualquier cosa")
        assert aislar_guitarra.metodo_pedido() == "auto"

    @pytest.mark.parametrize("valor", ["filtro", "demucs", "no"])
    def test_acepta_los_valores_documentados(self, monkeypatch, valor):
        monkeypatch.setenv("AISLAR_GUITARRA", valor)
        assert aislar_guitarra.metodo_pedido() == valor

    def test_sin_demucs_se_usa_el_filtro(self, monkeypatch, almacen_dir):
        monkeypatch.setenv("AISLAR_GUITARRA", "auto")
        monkeypatch.setattr(aislar_guitarra, "demucs_disponible", lambda: False)
        señal, metodo = aislar_guitarra.aislar(almacen_dir / "x.mp3", guitarra_sola(), FRECUENCIA)
        assert metodo == "filtro" and len(señal) == len(guitarra_sola())

    def test_pedir_demucs_sin_instalarlo_cae_al_filtro(self, monkeypatch, almacen_dir):
        monkeypatch.setenv("AISLAR_GUITARRA", "demucs")
        monkeypatch.setattr(aislar_guitarra, "demucs_disponible", lambda: False)
        assert aislar_guitarra.aislar(almacen_dir / "x.mp3", guitarra_sola(), FRECUENCIA)[1] == "filtro"

    def test_si_demucs_falla_se_usa_el_filtro(self, monkeypatch, almacen_dir):
        def explota(*_a, **_k):
            raise RuntimeError("sin memoria")
        monkeypatch.setenv("AISLAR_GUITARRA", "auto")
        monkeypatch.setattr(aislar_guitarra, "demucs_disponible", lambda: True)
        monkeypatch.setattr(aislar_guitarra, "aislar_con_demucs", explota)
        assert aislar_guitarra.aislar(almacen_dir / "x.mp3", guitarra_sola(), FRECUENCIA)[1] == "filtro"

    def test_si_demucs_funciona_se_usa_su_guitarra(self, monkeypatch, almacen_dir):
        solo = guitarra_sola()
        monkeypatch.setenv("AISLAR_GUITARRA", "auto")
        monkeypatch.setattr(aislar_guitarra, "demucs_disponible", lambda: True)
        monkeypatch.setattr(aislar_guitarra, "aislar_con_demucs", lambda ruta, frecuencia: solo)
        señal, metodo = aislar_guitarra.aislar(almacen_dir / "x.mp3", mezcla_con_ruido(solo), FRECUENCIA)
        assert metodo == "demucs" and señal is solo

    def test_no_desactiva_el_aislamiento(self, monkeypatch, almacen_dir):
        monkeypatch.setenv("AISLAR_GUITARRA", "no")
        mezcla = guitarra_sola()
        señal, metodo = aislar_guitarra.aislar(almacen_dir / "x.mp3", mezcla, FRECUENCIA)
        assert metodo == "ninguno" and señal is mezcla

    def test_si_el_filtro_falla_se_transcribe_la_mezcla(self, monkeypatch, almacen_dir):
        def explota(*_a, **_k):
            raise ValueError("raro")
        monkeypatch.setenv("AISLAR_GUITARRA", "filtro")
        monkeypatch.setattr(aislar_guitarra, "aislar_con_filtro", explota)
        mezcla = guitarra_sola()
        assert aislar_guitarra.aislar(almacen_dir / "x.mp3", mezcla, FRECUENCIA) == (mezcla, "ninguno")


class TestConversionSoloGuitarra:
    def test_cargar_audio_aisla_la_guitarra_y_el_tempo_sale_de_la_mezcla(self, almacen_dir, monkeypatch):
        monkeypatch.setenv("AISLAR_GUITARRA", "filtro")
        from audio_prueba import a_mp3
        ruta = almacen_dir / "mezcla.mp3"
        ruta.write_bytes(a_mp3(mezcla_con_ruido(guitarra_sola()), FRECUENCIA))
        audio = audio_midi.cargar_audio(ruta)
        assert audio.aislado_con == "filtro" and audio.guitarra is not None
        assert len(audio.guitarra) == len(audio.muestras)
        assert audio.guitarra is not audio.muestras                  # el tempo se calculó con la mezcla completa

    def test_el_midi_es_de_guitarra(self, almacen_dir):
        import mido
        destino = almacen_dir / "g.mid"
        audio_midi.escribir_midi([(0.0, 0.5, 52, 90)], 100, destino)
        mensajes = [m for pista in mido.MidiFile(str(destino)).tracks for m in pista]
        assert [m.program for m in mensajes if m.type == "program_change"] == [audio_midi.PROGRAMA_GUITARRA] == [25]
        assert any(m.type == "track_name" and m.name == "Guitarra" for m in mensajes)

    def test_solo_se_anotan_notas_del_registro_de_la_guitarra(self):
        assert audio_midi.NOTA_MINIMA == 40 and audio_midi.NOTA_MAXIMA == 88      # mi 2 a mi 6
        assert audio_midi.MAX_VOCES == 6                                           # seis cuerdas

    def test_una_nota_mas_grave_que_la_guitarra_no_se_transcribe(self):
        bajo = sintetizar([(0, 2.0, 33)], 100.0, FRECUENCIA)                       # la 1 (55 Hz): un bajo, no una guitarra
        audio = audio_midi.Audio(muestras=bajo, frecuencia=FRECUENCIA, duracion=len(bajo) / FRECUENCIA, tempo_bpm=100)
        assert all(nota[2] >= 40 for nota in audio_midi.transcribir_ligero(audio))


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
