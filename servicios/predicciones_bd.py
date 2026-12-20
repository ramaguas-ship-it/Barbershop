"""Predicciones con datos REALES de la base (RF-31 a RF-35, RF-38, RF-40).

Sin aprendizaje automático: consultas SQL sobre el historial (citas, pagos, movimientos de inventario)
y promedios móviles por día de la semana, como indica la especificación. Misma interfaz que usaba la
pantalla de predicciones, para no cambiar su diseño.
"""
from datetime import timedelta

from . import conexion as bd

DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
_VIGENTE = "c.estado not in ('cancelada', 'reprogramada')"


class PrediccionesBD:
    def __init__(self, repo):
        self.repo = repo
        self.hoy = repo.ahora.date()
        self.barberos = {b["nombre"]: b["id"] for b in repo.barberos()}
        self.BARBEROS = ["Todos"] + list(self.barberos)
        r = bd.uno("select min((inicio at time zone 'America/Guayaquil')::date) as d from citas")
        self.desde = r["d"] if r and r["d"] else self.hoy

    def _filtro(self, b, alias="c"):
        return (f" and {alias}.id_barbero = %s", [self.barberos[b]]) if b in self.barberos else ("", [])

    # ---- RF-31: citas por día (28 días de historial) y pronóstico por promedio del mismo día de la semana
    def demanda(self, horizonte, barbero):
        f, p = self._filtro(barbero)
        filas = bd.consulta(f"""select (c.inicio at time zone 'America/Guayaquil')::date as d, count(*) as n from citas c
                                where {_VIGENTE} and c.inicio >= now() - interval '56 days' {f} group by 1""", p)
        por_dia = {r["d"]: r["n"] for r in filas}
        promedio = {}
        for w in range(7):
            vals = [por_dia.get(self.hoy - timedelta(days=k), 0) for k in range(1, 57) if (self.hoy - timedelta(days=k)).weekday() == w]
            promedio[w] = sum(vals) / len(vals) if vals else 0
        etiquetas, hist, prev = [], [], []
        for k in range(-27, horizonte + 1):
            d = self.hoy + timedelta(days=k)
            etiquetas.append(d.strftime("%d/%m"))
            if k <= 0:
                hist.append(por_dia.get(d, 0)); prev.append(None)
            else:
                hist.append(None); prev.append(round(promedio[d.weekday()], 1))
        prev[27] = hist[27]   # une las dos líneas en hoy
        return etiquetas, hist, prev

    def demanda_por_hora(self, horizonte, barbero):
        f, p = self._filtro(barbero)
        filas = bd.consulta(f"""select extract(hour from c.inicio at time zone 'America/Guayaquil')::int as h, count(*) as n from citas c
                                where {_VIGENTE} and c.inicio >= now() - interval '56 days' {f} group by 1""", p)
        n = {r["h"]: r["n"] for r in filas}
        horas = list(range(8, 19))
        return [f"{h:02d}:00" for h in horas], [round(n.get(h, 0) / 8 * horizonte / 7, 1) for h in horas]

    # ---- RF-32: ingresos por semana (reales y estimados) y por servicio
    def ventas(self, horizonte, barbero):
        f, p = self._filtro(barbero, "v")
        filas = bd.consulta(f"""select date_trunc('week', p.fecha at time zone 'America/Guayaquil')::date as s, sum(p.monto) as t
                                from pagos p left join ventas v on v.id_venta = p.id_venta
                                where p.estado in ('aprobado', 'devolucion_solicitada') and p.fecha >= now() - interval '35 days' {f}
                                group by 1""", p)
        tot = {r["s"]: float(r["t"]) for r in filas}
        lunes = self.hoy - timedelta(days=self.hoy.weekday())
        semanas = [lunes - timedelta(weeks=k) for k in range(4, -1, -1)]
        real = [round(tot.get(s, 0), 2) for s in semanas]
        media = sum(real[:-1]) / 4 if any(real[:-1]) else real[-1]
        futuras = [lunes + timedelta(weeks=k) for k in (1, 2)]
        etiquetas = [f"Sem {s.isocalendar()[1]}" for s in semanas + futuras]
        real_l = real + [None, None]
        prev = [None] * 4 + [real[-1], round(media, 2), round(media, 2)]
        cond, pb = (" and v.id_barbero = %s", [self.barberos[barbero]]) if barbero in self.barberos else ("", [])
        serv = bd.consulta(f"""select s.nombre, coalesce(sum(d.subtotal) filter (where v.id_venta is not null{cond}), 0) as t
                               from servicios s left join detalle_venta d on d.id_servicio = s.id_servicio
                               left join ventas v on v.id_venta = d.id_venta and v.estado = 'pagada' and v.fecha >= now() - interval '30 days'
                               where s.activo group by s.nombre order by s.nombre""", pb)
        return etiquetas, real_l, prev, [r["nombre"] for r in serv] or ["—"], [round(float(r["t"]) * horizonte / 30, 2) for r in serv] or [0]

    # ---- RF-33: riesgo de inasistencia con el historial de cada cliente (suavizado de Laplace)
    def inasistencia(self, barbero):
        f, p = self._filtro(barbero)
        filas = bd.consulta(f"""select uc.nombre, c.inicio, s.nombre as servicio, c.estado,
                                       (select count(*) from citas x where x.id_cliente = c.id_cliente and x.estado = 'ausente') as aus,
                                       (select count(*) from citas x where x.id_cliente = c.id_cliente and x.estado in ('atendida', 'ausente')) as tot
                                from citas c join clientes cl on cl.id_cliente = c.id_cliente join usuarios uc on uc.id_usuario = cl.id_usuario
                                join servicios s on s.id_servicio = c.id_servicio
                                where c.estado in ('pendiente', 'confirmada') and c.inicio >= now() {f} order by c.inicio limit 12""", p)
        res = []
        for r in filas:
            prob = (r["aus"] + 1) / (r["tot"] + 4) + (0.08 if r["estado"] == "pendiente" else 0)
            motivo = f"{r['aus']} ausencia(s) en {r['tot']} citas" if r["tot"] else "Cliente nuevo"
            res.append((r["nombre"], r["inicio"].strftime("%d/%m %H:%M"), r["servicio"], min(prob, .95), motivo))
        return sorted(res, key=lambda x: -x[3])

    # ---- RF-34: reposición según salidas de los últimos 30 días
    def reposicion(self, horizonte):
        filas = bd.consulta("""select p.nombre, p.stock, p.stock_minimo,
                                      coalesce((select sum(m.cantidad) from movimientos_inventario m where m.id_producto = p.id_producto
                                                and m.tipo_movimiento = 'salida' and m.fecha >= now() - interval '30 days'), 0) / 30.0 as consumo
                               from productos p where p.activo order by p.nombre""")
        res = []
        for r in filas:
            consumo = float(r["consumo"])
            dias = r["stock"] / consumo if consumo else 999
            cant = max(0, round(consumo * horizonte + r["stock_minimo"] - r["stock"]))
            nivel = "Urgente" if dias <= 4 or r["stock"] <= r["stock_minimo"] else ("Pronto" if dias <= 10 else "Cubierto")
            fecha = (self.hoy + timedelta(days=max(0, int(dias - 2)))).strftime("%d/%m/%Y") if consumo else "—"
            res.append((r["nombre"], r["stock"], f"{consumo:.1f}".replace(".", ","), f"{dias:.0f} días" if consumo else "sin consumo", fecha, cant, nivel))
        return res

    # ---- RF-38: estilos más elegidos (90 días)
    def estilos(self, barbero):
        f, p = self._filtro(barbero)
        filas = bd.consulta(f"""select e.nombre, count(*) as n from app.cita_estilo ce join app.estilos e on e.id_estilo = ce.id_estilo
                                join citas c on c.id_cita = ce.id_cita where {_VIGENTE} and c.inicio >= now() - interval '90 days' {f}
                                group by e.nombre order by n desc limit 6""", p)
        return [r["nombre"] for r in filas] or ["Sin datos"], [r["n"] for r in filas] or [0]

    # ---- RF-40: retorno sugerido (intervalo medio entre visitas o 21 días)
    def retorno(self):
        filas = bd.consulta("""with v as (select c.id_cliente, c.inicio, s.nombre as servicio,
                                                 lag(c.inicio) over (partition by c.id_cliente order by c.inicio) as prev
                                          from citas c join servicios s on s.id_servicio = c.id_servicio where c.estado = 'atendida')
                               select u.nombre, max(v.inicio) as ultima, (array_agg(v.servicio order by v.inicio desc))[1] as servicio,
                                      avg(extract(epoch from (v.inicio - v.prev)) / 86400) as intervalo
                               from v join clientes cl on cl.id_cliente = v.id_cliente join usuarios u on u.id_usuario = cl.id_usuario
                               group by u.nombre order by ultima desc limit 8""")
        res = []
        for r in filas:
            ultima = r["ultima"].date() if hasattr(r["ultima"], "date") else r["ultima"]
            intervalo = int(r["intervalo"]) if r["intervalo"] else 21
            res.append((r["nombre"], r["servicio"], (self.hoy - ultima).days, (ultima + timedelta(days=intervalo)).strftime("%d/%m/%Y"),
                        f"cada {intervalo} días"))
        return res
