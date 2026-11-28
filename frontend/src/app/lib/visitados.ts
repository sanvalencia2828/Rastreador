// "Clientes del día" en este navegador: la ruta generada y los ids visitados, una entrada por fecha.
// Sin dependencias (lo prueba tests/visitados.test.mjs con node --test). Todo acceso va con try/catch:
// modo privado o almacenamiento lleno solo hace que no se recuerde.

export const PREFIJO = "rastreador:clientes-dia:";

export interface Dia {
  ruta: unknown;
  visitados: string[];
  visitas: Record<string, string>; // cliente -> id de su visita en el servidor (para desmarcar)
}

const VACIO: Dia = { ruta: null, visitados: [], visitas: {} };
const oyentes = new Set<() => void>();
const memoria = new Map<string, string>(); // respaldo si localStorage falla: dura hasta recargar

/** Fecha local del dispositivo, YYYY-MM-DD. */
export function hoy(d: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function suscribir(cb: () => void): () => void {
  oyentes.add(cb);
  return () => {
    oyentes.delete(cb);
  };
}

/** Texto guardado para la fecha ("" si no hay): snapshot estable para useSyncExternalStore. */
export function leerCrudo(fecha: string): string {
  const enMemoria = memoria.get(fecha); // lo último escrito en esta carga, aunque setItem haya fallado
  if (enMemoria !== undefined) return enMemoria;
  try {
    return localStorage.getItem(PREFIJO + fecha) ?? "";
  } catch {
    return "";
  }
}

export function parsear(raw: string): Dia {
  try {
    const v = JSON.parse(raw);
    const visitados = Array.isArray(v?.visitados) ? v.visitados.filter((x: unknown) => typeof x === "string") : [];
    const visitas: Record<string, string> = {};
    for (const [k, x] of Object.entries(v?.visitas ?? {})) if (typeof x === "string") visitas[k] = x;
    return { ruta: v?.ruta ?? null, visitados, visitas };
  } catch {
    return VACIO;
  }
}

function escribir(fecha: string, dia: Dia) {
  const raw = JSON.stringify(dia);
  memoria.clear();
  memoria.set(fecha, raw);
  try {
    // los días anteriores se borran: no acumular datos de clientes en el dispositivo
    for (let i = localStorage.length - 1; i >= 0; i--) {
      const k = localStorage.key(i);
      if (k?.startsWith(PREFIJO) && k !== PREFIJO + fecha) localStorage.removeItem(k);
    }
    localStorage.setItem(PREFIJO + fecha, raw);
  } catch {
    /* sin almacenamiento: no se recuerda al recargar */
  }
  oyentes.forEach((cb) => cb());
}

/** Guarda la ruta del día; conserva los visitados (regenerar no desmarca a nadie). */
export function guardarRuta(fecha: string, ruta: unknown) {
  escribir(fecha, { ...parsear(leerCrudo(fecha)), ruta });
}

/** Marca o desmarca. Al marcar guarda visitaId; al desmarcar devuelve el id de la visita a borrar. */
export function alternarVisitado(fecha: string, id: string, visitaId?: string): string | undefined {
  const dia = parsear(leerCrudo(fecha));
  const { [id]: anterior, ...visitas } = dia.visitas;
  if (dia.visitados.includes(id)) {
    escribir(fecha, { ...dia, visitados: dia.visitados.filter((x) => x !== id), visitas });
    return anterior;
  }
  escribir(fecha, { ...dia, visitados: [...dia.visitados, id], visitas: visitaId ? { ...visitas, [id]: visitaId } : visitas });
}

/** Visita nueva (p. ej. con nota): queda marcado y desmarcar borra esta última. */
export function marcarVisitado(fecha: string, id: string, visitaId: string) {
  const dia = parsear(leerCrudo(fecha));
  const visitados = dia.visitados.includes(id) ? dia.visitados : [...dia.visitados, id];
  escribir(fecha, { ...dia, visitados, visitas: { ...dia.visitas, [id]: visitaId } });
}

/** Une lo que dice el servidor (visitas de hoy) con lo local: lo que falta en el servidor y no está en la
 *  cola se borró desde otro dispositivo; lo que está en el servidor y no aquí, se marcó desde otro. */
export function sincronizar(fecha: string, servidor: { id: string; cliente_id: string }[], enCola: Set<string>) {
  const dia = parsear(leerCrudo(fecha));
  const vivos = new Set(servidor.map((v) => v.id));
  const visitas: Record<string, string> = {};
  for (const [c, v] of Object.entries(dia.visitas)) if (vivos.has(v) || enCola.has(v)) visitas[c] = v;
  for (const v of servidor) if (!enCola.has(v.id)) visitas[v.cliente_id] ??= v.id; // borrado pendiente: sigue desmarcado
  // sin id de visita (marcado antes de existir el servidor): se queda como estaba
  const sinId = dia.visitados.filter((c) => !(c in dia.visitas));
  escribir(fecha, { ...dia, visitas, visitados: [...new Set([...sinId, ...Object.keys(visitas)])] });
}
