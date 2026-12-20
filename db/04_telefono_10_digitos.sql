-- OPCIONAL · Requiere acuerdo con Vera y el docente. Hacer primero en una COPIA de la base y con respaldo.
-- Ajusta la regla del teléfono de clientes/barberos/administradores y de domicilios a EXACTAMENTE 10 dígitos
-- (celular ecuatoriano, p. ej. 0991234567). No modifica proveedores (pueden tener teléfonos fijos).
-- La aplicación Django ya exige 10 dígitos; este script hace que la base lo exija también.

BEGIN;

-- 1) Revisar antes: si alguna de estas consultas devuelve filas, corregir esos datos antes de continuar.
DO $$
DECLARE n_usuarios integer; n_dom integer;
BEGIN
  SELECT count(*) INTO n_usuarios FROM usuarios WHERE telefono !~ '^[0-9]{10}$';
  SELECT count(*) INTO n_dom FROM app.domicilios WHERE telefono IS NOT NULL AND telefono <> '' AND telefono !~ '^[0-9]{10}$';
  IF n_usuarios > 0 OR n_dom > 0 THEN
    RAISE EXCEPTION 'Hay % usuarios y % domicilios con teléfono que no tiene 10 dígitos. Corríjalos y repita.', n_usuarios, n_dom;
  END IF;
END $$;

-- 2) Reemplazar las reglas.
ALTER TABLE usuarios DROP CONSTRAINT ck_usuarios_telefono;
ALTER TABLE usuarios ADD CONSTRAINT ck_usuarios_telefono CHECK (telefono ~ '^[0-9]{10}$');

ALTER TABLE app.domicilios DROP CONSTRAINT ck_domicilios_telefono;
ALTER TABLE app.domicilios ADD CONSTRAINT ck_domicilios_telefono
  CHECK (telefono IS NULL OR telefono = '' OR telefono ~ '^[0-9]{10}$');

COMMIT;

-- Para deshacer:
--   ALTER TABLE usuarios DROP CONSTRAINT ck_usuarios_telefono;
--   ALTER TABLE usuarios ADD CONSTRAINT ck_usuarios_telefono CHECK (telefono ~ '^[0-9+]{7,15}$');
--   ALTER TABLE app.domicilios DROP CONSTRAINT ck_domicilios_telefono;
--   ALTER TABLE app.domicilios ADD CONSTRAINT ck_domicilios_telefono CHECK (telefono IS NULL OR telefono = '' OR telefono ~ '^[0-9+]{7,15}$');
