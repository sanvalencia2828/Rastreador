"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "../lib/auth";
import { enviarCola } from "../lib/visitasCola";

export const RESULTADOS = [
  { id: "visitado", label: "Visitado" },
  { id: "pedido", label: "Hizo pedido" },
  { id: "cobrado", label: "Cobrado" },
  { id: "ausente", label: "No estaba" },
] as const;

/** Envía la cola al montar y al volver la red; `enviar` para después de cada acción. pendientes = sin enviar. */
export function useColaVisitas(onEnviado?: () => void) {
  const [pendientes, setPendientes] = useState(0);
  const enviar = useCallback(async () => {
    const quedan = await enviarCola(apiFetch);
    setPendientes(quedan);
    if (quedan === 0) onEnviado?.();
  }, [onEnviado]);
  useEffect(() => {
    const t = setTimeout(enviar, 0); // al cargar: lo que quedó sin enviar de la última vez
    window.addEventListener("online", enviar);
    return () => {
      clearTimeout(t);
      window.removeEventListener("online", enviar);
    };
  }, [enviar]);
  return { pendientes, enviar };
}

export function AvisoPendientes({ n }: { n: number }) {
  if (n === 0) return null;
  return (
    <p role="status" className="text-xs" style={{ color: "#f59e0b" }}>
      Sin conexión: {n} {n === 1 ? "visita se enviará" : "visitas se enviarán"} al volver la red.
    </p>
  );
}

const campo = { padding: "10px 12px", minHeight: "44px", fontSize: "16px", background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: "8px", color: "var(--fg)" };
const boton = { padding: "10px 14px", minHeight: "44px", borderRadius: "8px", border: "1px solid var(--border)", background: "var(--bg-elevated)" };

/** Botón "Registrar visita" que abre nota opcional + resultado. El padre decide qué hacer al guardar. */
export default function RegistrarVisita({ onGuardar }: { onGuardar: (v: { nota?: string; resultado: string }) => void }) {
  const [abierto, setAbierto] = useState(false);
  const [nota, setNota] = useState("");
  const [resultado, setResultado] = useState("visitado");

  if (!abierto) {
    return (
      <button type="button" onClick={() => setAbierto(true)} className="text-sm font-medium self-start" style={{ ...boton, color: "var(--accent)" }}>
        Registrar visita
      </button>
    );
  }
  return (
    <form
      className="flex flex-col gap-2 mt-1"
      onSubmit={(e) => {
        e.preventDefault();
        onGuardar({ nota: nota.trim() || undefined, resultado });
        setNota("");
        setResultado("visitado");
        setAbierto(false);
      }}
    >
      <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)" }}>
        Resultado
        <select value={resultado} onChange={(e) => setResultado(e.target.value)} style={campo}>
          {RESULTADOS.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}
        </select>
      </label>
      <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)" }}>
        Nota (opcional)
        <textarea value={nota} onChange={(e) => setNota(e.target.value)} maxLength={500} rows={2} style={campo} />
      </label>
      <div className="flex gap-2">
        <button type="submit" className="text-sm font-semibold" style={{ ...boton, background: "var(--accent)", color: "#0f0f0f", border: "none" }}>
          Guardar visita
        </button>
        <button type="button" onClick={() => setAbierto(false)} className="text-sm" style={{ ...boton, color: "var(--fg-secondary)" }}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
