// Visitas a clientes pendientes de enviar: se guardan en localStorage y se mandan en orden. Sin red se quedan
// y se reintentan (al volver la conexión, al recargar o en la próxima acción). Cada visita lleva su id (UUID):
// reenviar no la duplica en el servidor. Sin dependencias (lo prueba tests/visitasCola.test.mjs).

export const COLA = "rastreador:visitas-cola";

export type Op =
  | { tipo: "crear"; id: string; cliente_id: string; fecha_hora: string; nota?: string; resultado?: string }
  | { tipo: "borrar"; id: string };

type Enviar = (url: string, init: RequestInit) => Promise<Response>;

let memoria: Op[] | null = null; // respaldo si localStorage falla: dura hasta recargar

export function leerCola(): Op[] {
  if (memoria) return memoria;
  try {
    const v = JSON.parse(localStorage.getItem(COLA) ?? "[]");
    return Array.isArray(v) ? v.filter((o) => typeof o?.id === "string" && (o.tipo === "crear" || o.tipo === "borrar")) : [];
  } catch {
    return [];
  }
}

function guardar(ops: Op[]) {
  try {
    if (ops.length) localStorage.setItem(COLA, JSON.stringify(ops));
    else localStorage.removeItem(COLA);
    memoria = null;
  } catch {
    memoria = ops;
  }
}

/** Borrar una visita que aún no salió anula las dos: el servidor nunca la ve. */
export function encolar(op: Op) {
  const cola = leerCola();
  if (op.tipo === "borrar" && cola.some((o) => o.tipo === "crear" && o.id === op.id)) guardar(cola.filter((o) => o.id !== op.id));
  else guardar([...cola, op]);
}

/** Ids en la cola (crear o borrar), para no pisar lo pendiente al sincronizar con el servidor. */
export const idsEnCola = () => new Set(leerCola().map((o) => o.id));

// Reintentar más tarde: sin red, servidor caído, sesión vencida o demasiadas peticiones.
const reintentar = (status: number) => status >= 500 || status === 401 || status === 408 || status === 429;

let enCurso: Promise<number> | null = null;

/** Envía en orden hasta el primer fallo de red/servidor. Un 4xx (cliente borrado, visita ya borrada) se descarta.
 *  Devuelve cuántas quedan pendientes. */
export function enviarCola(enviar: Enviar): Promise<number> {
  enCurso ??= (async () => {
    const hechas = new Set<string>();
    try {
      for (const op of leerCola()) {
        const res =
          op.tipo === "crear"
            ? await enviar(`/api/clientes/${op.cliente_id}/visitas`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id: op.id, fecha_hora: op.fecha_hora, nota: op.nota, resultado: op.resultado }),
              })
            : await enviar(`/api/clientes/visitas/${op.id}`, { method: "DELETE" });
        if (reintentar(res.status)) break;
        hechas.add(op.id + op.tipo);
      }
    } catch {
      /* sin red: lo que queda se reintenta luego */
    }
    // se relee: lo encolado mientras se enviaba no se pierde
    const resto = leerCola().filter((o) => !hechas.has(o.id + o.tipo));
    guardar(resto);
    return resto.length;
  })().finally(() => {
    enCurso = null;
  });
  return enCurso;
}

/** Id nuevo para una visita. shortcut: crypto.randomUUID solo existe en https/localhost; en http de red local falla. */
export const nuevoId = () => crypto.randomUUID();

/** Encola una visita nueva con la hora de ahora (no la del envío) y devuelve su id. */
export function registrarVisita(cliente_id: string, extra: { nota?: string; resultado?: string } = {}): string {
  const id = nuevoId();
  encolar({ tipo: "crear", id, cliente_id, fecha_hora: new Date().toISOString(), ...extra });
  return id;
}
