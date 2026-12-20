BARBERSHOP V3 · PROTOTIPO NAVEGABLE ALINEADO A DJANGO
Fecha: 20/12/2026
Base: ramaguas-ship-it/Barbershop, main, diseno/figma/Barbershop_V3/code.js
Blob original verificado: 2c746933a8c0b184b727eaf028923eaf5c18fad2

Se conservaron las 48 pantallas originales, la paleta, los componentes, las imágenes y los cuatro flujos por rol. Se añadieron 86 estados de navegación (134 pantallas en total).
- Acceso de demostración por Cliente, Barbero y Administrador; Django real determina el rol por credenciales.
- Recuperación de contraseña: correo, código de seis dígitos, contraseña nueva, confirmación.
- Consulta de existencias del primer producto de ejemplo, conectada al modal original.
- Reprogramación con el mismo barbero y servicio: fecha/hora, confirmación y estado de ejemplo.
- Reserva: selección de los siete servicios, las tres tarjetas de barbero de la V3, un horario ilustrativo y resumen actualizado; cuatro estilos representativos (selección opcional).
- El botón de confirmación se habilita solamente tras seleccionar un horario de muestra.
- Servicios de Explorar conectados al servicio correspondiente; cuatro estilos de ejemplo enlazados a su estado.

IMPORTAR EN FIGMA DESKTOP
1. Extraer el ZIP.
2. Crear un archivo de diseño vacío en Figma Desktop.
3. Plugins > Development > Import plugin from manifest...
4. Seleccionar Barbershop_V3/manifest.json.
5. Ejecutar Barbershop V3 · Avance integrado.
6. Esperar la finalización, elegir Present y uno de los cuatro flujos.
7. Share > Copy link para entregar un vínculo con acceso adecuado.

Puede reemplazarse exclusivamente la carpeta diseno/figma/Barbershop_V3 del repositorio. No se han modificado Django, Render, Supabase, la base de datos, ni el historial de compañeros.
Validación estática: 134 identificadores únicos, 1290 enlaces declarados, todos con destino válido; todas las pantallas alcanzables desde los cuatro flujos. JavaScript validado con Node.
Limitaciones: los valores, imágenes y horarios ilustran la versión V3; no se consultan datos reales ni se autentica o escribe en el servidor. No se simulan todas las combinaciones de los 28 estilos ni todos los controles administrativos. Pendiente ejecutar dentro de Figma Desktop y verificar visualmente el resultado. Los 1290 enlaces son declarados, no comprobados dentro de Figma.
