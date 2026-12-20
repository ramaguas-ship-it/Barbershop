"""Constantes de la aplicación: catálogo inicial de la barbería (lo carga instalar_bd.py --catalogo-inicial),
reglas de presentación y contenido por defecto de la página pública. No contiene personas ni citas:
toda la operación se lee y guarda en PostgreSQL."""
from datetime import datetime

PLAZO_HORAS = 2           # RF-06: plazo mínimo para reprogramar o cancelar
HORA_APERTURA, HORA_CIERRE = 8, 18   # horario validado por la base (08:00–18:00)
INTERVALO_MIN = 30

# Categorías del catálogo de estilos (clave, nombre visible, carpeta de imágenes).
CATEGORIAS = [("clasicos", "Cortes clásicos"), ("barba", "Cortes con barba"), ("infantil", "Cortes infantiles"), ("tintes", "Tintes")]

# (id, nombre, duración, precio, categoría del catálogo que se elige al reservar o None, imagen, descripción)
SERVICIOS = [
    (1, "Corte clásico", 30, 6.00, "clasicos", "catalogo/clasicos/mid_fade.png",
     "Corte tradicional de cabello que permite mantener un estilo limpio y ordenado."),
    (2, "Corte y barba", 60, 10.00, "barba", "catalogo/barba/mid_fade_barba.png",
     "Combina el corte de cabello con el arreglo y cuidado de la barba."),
    (3, "Perfilado", 30, 4.50, None, "servicios/perfilado.png",
     "Consiste en definir y limpiar los bordes de la barba, bigote o contorno facial para conseguir una apariencia más ordenada y prolija."),
    (4, "Corte infantil", 30, 5.00, "infantil", "catalogo/infantil/infantil_clasico.png",
     "Servicio de corte de cabello diseñado para niños."),
    (5, "Afeitado", 30, 7.00, None, "servicios/afeitado.png",
     "Elimina el vello facial de forma completa, dejando la piel suave, limpia y con un acabado fresco."),
    (6, "Tinte de cabello", 90, 15.00, "tintes", "catalogo/tintes/rubio_dorado.png",
     "Permite cambiar o renovar el color del cabello mediante diferentes tonalidades y estilos."),
]

# Imágenes «antes / después» de servicios sin catálogo (se muestran separadas, sin unir).
ANTES_DESPUES = {3: ("servicios/perfilado_antes.png", "servicios/perfilado_despues.png"),
                 5: ("servicios/perfilado.png", "servicios/afeitado.png")}  # antes: barba · después: afeitado completo

# Catálogo de estilos: (categoría, nombre, descripción, imagen, precio propio o None = precio del servicio)
_C = "catalogo/"
ESTILOS = [
    ("clasicos", "Low Fade", "Degradado bajo, discreto y limpio.", _C + "clasicos/low_fade.png", None),
    ("clasicos", "Mid Fade", "Degradado a media altura, equilibrado.", _C + "clasicos/mid_fade.png", None),
    ("clasicos", "High Fade", "Degradado alto con contraste marcado.", _C + "clasicos/high_fade.png", None),
    ("clasicos", "Pompadour", "Volumen arriba, peinado hacia atrás.", _C + "clasicos/pompadour.png", None),
    ("clasicos", "Undercut", "Laterales cortos y parte superior larga.", _C + "clasicos/undercut.png", None),
    ("clasicos", "Rizado", "Rizos definidos con laterales degradados.", _C + "clasicos/rizado.png", None),
    ("barba", "Low Fade con barba", "Degradado bajo y barba completa perfilada.", _C + "barba/low_fade_barba.png", None),
    ("barba", "Mid Fade con barba", "Degradado medio con barba recortada.", _C + "barba/mid_fade_barba.png", None),
    ("barba", "High Fade con barba", "Contraste alto con barba definida.", _C + "barba/high_fade_barba.png", None),
    ("barba", "Pompadour con barba", "Volumen arriba y barba poblada.", _C + "barba/pompadour_barba.png", None),
    ("barba", "Undercut con barba", "Laterales cortos y barba de candado.", _C + "barba/undercut_barba.png", None),
    ("barba", "Rizado con barba", "Rizos con barba completa.", _C + "barba/rizado_barba.png", None),
    ("infantil", "Clásico infantil", "Corte corto y fácil de peinar.", _C + "infantil/infantil_clasico.png", None),
    ("infantil", "Degradado infantil", "Laterales degradados, arriba más largo.", _C + "infantil/infantil_degradado.png", None),
    ("infantil", "Flequillo", "Flequillo recto sobre la frente.", _C + "infantil/infantil_flequillo.png", None),
    ("infantil", "Pompadour infantil", "Volumen hacia atrás para ocasiones especiales.", _C + "infantil/infantil_pompadour.png", None),
    ("infantil", "Rizado infantil", "Rizos naturales con orden.", _C + "infantil/infantil_rizado.png", None),
    ("infantil", "Texturizado infantil", "Puntas con movimiento.", _C + "infantil/infantil_texturizado.png", None),
    ("tintes", "Rubio platinado", "Rubio muy claro, casi blanco.", _C + "tintes/rubio_platinado.png", 25.00),
    ("tintes", "Rubio dorado", "Rubio cálido con brillo dorado.", _C + "tintes/rubio_dorado.png", None),
    ("tintes", "Castaño", "Castaño natural y uniforme.", _C + "tintes/castano.png", None),
    ("tintes", "Chocolate", "Castaño oscuro intenso.", _C + "tintes/chocolate.png", None),
    ("tintes", "Gris ceniza", "Gris frío de tendencia.", _C + "tintes/gris_ceniza.png", 20.00),
    ("tintes", "Rojo cobrizo", "Rojo con matices cobre.", _C + "tintes/rojo_cobrizo.png", None),
    ("tintes", "Cobrizo", "Naranja cobre luminoso.", _C + "tintes/cobrizo.png", None),
    ("tintes", "Borgoña", "Rojo vino profundo.", _C + "tintes/borgona.png", None),
    ("tintes", "Azul", "Azul intenso de fantasía.", _C + "tintes/azul.png", 20.00),
    ("tintes", "Negro azabache", "Negro profundo con brillo.", _C + "tintes/negro_azabache.png", None),
]

# Contenido editable de la página pública (el administrador lo cambia desde «Página pública»).
CONTENIDO_SITIO = {
    "aviso": {"activo": True, "texto": "Diciembre: reserva anticipada para Navidad y fin de año."},
    "contacto": {"telefono": "+593 99 274 9582", "horario": "Lun — Sáb · 08:00 a 18:00",
                 "direccion": "Av. República 418", "ciudad": "Quito, Ecuador", "instagram": "@barbershop.ec"},
    "portada": {"etiqueta": "Barbería contemporánea · Quito", "linea1": "Tu estilo.", "linea2": "Nuestra",
                "destacada": "firma.", "texto": "Cortes precisos, rituales clásicos y una atención pensada para que cada visita "
                "se sienta diferente. Reserva en línea y elige tu estilo antes de llegar.",
                "boton": "Reservar una cita", "imagen": "img/portada.jpg", "valoracion": "4.9", "clientes": "+280 clientes"},
    "beneficios": [
        {"visible": True, "titulo": "Reserva sin cruces", "texto": "Eliges barbero, servicio y hora libre; el sistema evita choques de horario."},
        {"visible": True, "titulo": "Tu estilo, claro", "texto": "Mira el catálogo de cortes y elige el tuyo antes de llegar."},
        {"visible": True, "titulo": "Puntualidad", "texto": "Atención a la hora acordada, con tolerancia de 10 minutos."},
        {"visible": True, "titulo": "Tus datos, protegidos", "texto": "Reservas con tu perfil, sin volver a escribir tus datos."},
    ],
    "servicios": {"titulo": "El cuidado,", "destacada": "elevado.", "texto": "Elige un servicio para ver su detalle, escoger tu estilo y reservar."},
    "estilos": {"titulo": "Encuentra tu", "destacada": "estilo.", "texto": "Cortes clásicos, con barba, infantiles y tintes. Toca uno para elegirlo; lo guardamos en tu reserva."},
    "nosotros": {"titulo": "Un oficio que se lleva en las", "destacada": "manos.", "imagen": "img/portada.jpg",
                 "texto": "Creemos en la pausa, en la conversación y en hacer las cosas bien. Barbershop es un espacio donde "
                 "tradición y estilo actual se encuentran: tres barberos, seis servicios y una agenda en línea para que no esperes."},
    "secciones": {"beneficios": True, "servicios": True, "estilos": True, "equipo": True, "nosotros": True},
    "equipo": {"titulo": "Manos que", "destacada": "conocen el oficio.", "texto": "Elige a tu barbero por su fotografía y especialidad al reservar."},
}
