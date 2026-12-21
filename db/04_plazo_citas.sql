-- Actualiza una base ya instalada sin recrear tablas ni tocar citas.
BEGIN;
UPDATE public.parametros
SET valor = '0'
WHERE clave = 'anticipacion_cancelacion_h';
COMMIT;
