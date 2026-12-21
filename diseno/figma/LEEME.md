BARBERSHOP V3 · PROTOTIPO ACTUALIZADO — 18/12/2026
=======================================================
Prototipo de interfaces Python/Flet, no reemplaza la aplicación.

Cambios frente a V2:
- 48 pantallas editables (las 47 originales y una pantalla de registro).
- Menú del administrador: Sitio y Predicciones separados en todas sus pantallas, incluidos modales y mapa del negocio.
- Menú y título del barbero: Cita rápida, conservando las conexiones del prototipo.
- Predicciones: botón Generar con SQL de Vera, nota del modelo y Actualizar gráficas existentes. Las gráficas y valores de V2 son ejemplos de diseño; el plugin NO ejecuta SQL.
- Sistema de diseño, colores, fuentes, imágenes y componentes de V2 conservados.
- Página de referencia visual de pantalla angosta (captura real, raster no editable). Otras dos capturas actuales en Referencias_Actuales. No se copiaron las 47 capturas antiguas porque varias no reflejan la navegación nueva. El ZIP V2 original las conserva.

IMPORTAR EN FIGMA DE ESCRITORIO
1. Extraer el ZIP.
2. Crear un archivo de diseño vacío en Figma Desktop.
3. Plugins > Development > Import plugin from manifest...
4. Seleccionar Barbershop_V3/manifest.json.
5. Ejecutar Plugins > Development > Barbershop V3 · Avance integrado.
6. Esperar el aviso de finalización y seleccionar Present para los flujos.
7. Share > Copy link para entregar el acceso con los permisos apropiados.

Pruebas locales del paquete: sintaxis JavaScript correcta; 48 IDs de pantalla válidos; ejecución con una API Figma simulada crea tres páginas y 370 enlaces. Se revisaron las disposiciones de cabeceras, registro y predicciones. La curva de ventas bajo cero observada en la aplicación es un pendiente del módulo de Verá, no corregido por este prototipo. La ejecución dentro del editor Figma debe comprobarse en el equipo del usuario. No requiere conexión a PostgreSQL ni a la red.
