-- =============================================================================
-- ChordVault · BORRA todas las tablas y sus datos (cuentas, canciones, rutinas, sesiones)
--
-- Úsalo solo si quieres empezar de cero:
--   1. Supabase -> SQL Editor -> pegar este archivo -> Run.
--   2. Después ejecuta sql/chordvault.sql para volver a crear las tablas vacías.
--   3. Borra a mano el contenido de la carpeta almacen/ (los MP3, MIDI y partituras que ya no tienen cuenta).
--
-- Esta acción no se puede deshacer.
-- =============================================================================
drop table if exists public.sesiones_practica cascade;
drop table if exists public.bloques_rutina    cascade;
drop table if exists public.rutina_dias       cascade;
drop table if exists public.rutinas           cascade;
drop table if exists public.secciones         cascade;
drop table if exists public.lista_canciones   cascade;
drop table if exists public.usuarios          cascade;
