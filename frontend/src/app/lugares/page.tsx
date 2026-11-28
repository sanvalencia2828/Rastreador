"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import StatusMessage from "../components/StatusMessage";
import { apiFetch, friendlyError } from "../lib/auth";
import { CIUDADES } from "../lib/ciudades";
import { COLOR_LUGAR, marcas, type Lugar } from "../lib/lugares";
import { coordsDeEnlace, enParana, type Coords } from "../lib/mapsLink";

const campo = { padding: "10px 12px", minHeight: "44px", fontSize: "16px", background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: "8px", color: "var(--fg)", width: "100%" };
const boton = { padding: "10px 14px", minHeight: "44px", borderRadius: "8px", border: "1px solid var(--border)", background: "var(--bg-elevated)", color: "var(--fg-secondary)" };
const primario = { ...boton, background: "var(--accent)", color: "#0f0f0f", border: "none", fontWeight: 600 };
const tarjeta = { background: "var(--card)", border: "1px solid var(--border)", borderRadius: "var(--radius)", padding: "12px" };

type Tri = "" | "true" | "false"; // filtro: todos / sí / no
interface Filtros { ciudad: string; tf: Tri; tt: Tri; desde: string; hasta: string }
const SIN_FILTROS: Filtros = { ciudad: "", tf: "", tt: "", desde: "", hasta: "" };

const color = (l: Pick<Lugar, "tf" | "tt">) => (l.tf && l.tt ? COLOR_LUGAR.ambos : l.tf ? COLOR_LUGAR.tf : l.tt ? COLOR_LUGAR.tt : COLOR_LUGAR.ninguno);
const cuando = (iso: string) => new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
/** ISO -> valor de <input type="datetime-local"> en la hora local del dispositivo. */
const aLocal = (iso: string) => {
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};
const ahoraLocal = () => aLocal(new Date().toISOString());

async function mensajeDe(res: Response, porDefecto: string) {
  const amable = friendlyError(res.status);
  if (amable) return amable;
  const d = await res.json().catch(() => null);
  return typeof d?.detail === "string" ? d.detail : res.status === 422 ? "Datos no válidos." : porDefecto;
}

function Casillas({ tf, tt, onTf, onTt }: { tf: boolean; tt: boolean; onTf: (v: boolean) => void; onTt: (v: boolean) => void }) {
  const cls = "flex items-center text-sm font-medium";
  const st = { minHeight: "44px", color: "var(--fg)", gap: "8px" };
  const box = { width: "22px", height: "22px", accentColor: "var(--accent)" };
  return (
    <div className="flex" style={{ gap: "24px" }}>
      <label className={cls} style={st}><input type="checkbox" checked={tf} onChange={(e) => onTf(e.target.checked)} style={box} />TF</label>
      <label className={cls} style={st}><input type="checkbox" checked={tt} onChange={(e) => onTt(e.target.checked)} style={box} />TT</label>
    </div>
  );
}

export default function LugaresPage() {
  const [lugares, setLugares] = useState<Lugar[] | null>(null);
  const [error, setError] = useState<string | undefined>();
  const [filtros, setFiltros] = useState<Filtros>(SIN_FILTROS);

  const cargar = useCallback(async (f: Filtros) => {
    const q = new URLSearchParams({ limit: "500" });
    for (const [k, v] of Object.entries(f)) if (v) q.set(k, v);
    try {
      const res = await apiFetch(`/api/lugares?${q}`);
      if (!res.ok) throw new Error(await mensajeDe(res, "No se pudieron cargar los lugares."));
      setLugares(await res.json());
      setError(undefined);
    } catch (e) {
      setError(e instanceof TypeError ? "Sin conexión." : (e as Error).message);
    }
  }, []);

  useEffect(() => {
    const t = setTimeout(() => cargar(filtros), 0);
    return () => clearTimeout(t);
  }, [filtros, cargar]);

  const filtrar = (cambio: Partial<Filtros>) => setFiltros((f) => ({ ...f, ...cambio }));
  const hayFiltros = Object.values(filtros).some(Boolean);

  return (
    <main className="flex flex-col gap-4 px-3 py-4 lg:px-5 lg:py-6" style={{ maxWidth: "820px", margin: "0 auto", width: "100%" }}>
      <header>
        <h1 className="text-lg lg:text-xl font-semibold tracking-tight" style={{ color: "var(--fg)" }}>Lugares tarjeteados</h1>
        <p className="text-xs mt-1" style={{ color: "var(--muted)" }}>
          Tu historial privado de dónde ya dejaste tarjetas. <Link href="/tarjetas" style={{ color: "var(--accent)" }}>Tarjetas</Link> no vuelve a proponer negocios a menos de 30 m de estos lugares.
        </p>
      </header>

      <NuevoLugar onCreado={() => cargar(filtros)} />

      <section aria-labelledby="filtros-title" className="flex flex-col gap-2" style={tarjeta}>
        <h2 id="filtros-title" className="text-sm font-semibold" style={{ color: "var(--fg)" }}>Filtrar</h2>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs flex flex-col gap-1 col-span-2" style={{ color: "var(--muted)" }}>
            Ciudad
            <select value={filtros.ciudad} onChange={(e) => filtrar({ ciudad: e.target.value })} style={campo}>
              <option value="">Todas</option>
              {CIUDADES.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
            </select>
          </label>
          {(["tf", "tt"] as const).map((k) => (
            <label key={k} className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)" }}>
              {k.toUpperCase()}
              <select value={filtros[k]} onChange={(e) => filtrar({ [k]: e.target.value as Tri })} style={campo}>
                <option value="">Todos</option>
                <option value="true">Con {k.toUpperCase()}</option>
                <option value="false">Sin {k.toUpperCase()}</option>
              </select>
            </label>
          ))}
          <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)", minWidth: 0 }}>
            Desde
            <input type="date" value={filtros.desde} onChange={(e) => filtrar({ desde: e.target.value })} style={campo} />
          </label>
          <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)", minWidth: 0 }}>
            Hasta
            <input type="date" value={filtros.hasta} onChange={(e) => filtrar({ hasta: e.target.value })} style={campo} />
          </label>
        </div>
        {hayFiltros && (
          <button type="button" onClick={() => setFiltros(SIN_FILTROS)} className="text-sm self-start" style={boton}>Quitar filtros</button>
        )}
      </section>

      <p className="text-xs flex flex-wrap gap-x-3 gap-y-1" style={{ color: "var(--muted)" }} aria-label="Colores en el mapa">
        En el mapa:
        {([["TF", COLOR_LUGAR.tf], ["TT", COLOR_LUGAR.tt], ["TF + TT", COLOR_LUGAR.ambos], ["ninguno", COLOR_LUGAR.ninguno]] as const).map(([t, c]) => (
          <span key={t} className="inline-flex items-center gap-1"><span aria-hidden style={{ color: c }}>▲</span>{t}</span>
        ))}
      </p>

      {error && <StatusMessage type="error" message={error} />}
      {!error && lugares === null && <p className="text-xs" style={{ color: "var(--muted)" }}>Cargando lugares...</p>}
      {lugares !== null && lugares.length === 0 && (
        <p className="text-sm py-6 text-center" style={{ color: "var(--muted)" }}>
          {hayFiltros ? "Ningún lugar con esos filtros." : "Todavía no registraste lugares."}
        </p>
      )}
      {lugares && lugares.length > 0 && (
        <ul className="flex flex-col gap-3" aria-label={`${lugares.length} lugares`}>
          {lugares.map((l) => (
            <LugarItem
              key={l.id}
              l={l}
              onCambio={(nuevo) => setLugares((prev) => prev?.map((x) => (x.id === nuevo.id ? nuevo : x)) ?? prev)}
              onBorrado={() => setLugares((prev) => prev?.filter((x) => x.id !== l.id) ?? prev)}
            />
          ))}
        </ul>
      )}
    </main>
  );
}

function NuevoLugar({ onCreado }: { onCreado: () => void }) {
  const [enlace, setEnlace] = useState("");
  const [gps, setGps] = useState<Coords | null>(null);
  const [tf, setTf] = useState(false);
  const [tt, setTt] = useState(false);
  const [nota, setNota] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; t: string } | null>(null);
  const [ocupado, setOcupado] = useState(false);
  // mismo client_uuid hasta que se guarde: tocar "Guardar" otra vez tras un fallo de red no duplica
  const [clientUuid, setClientUuid] = useState(() => crypto.randomUUID());

  const coords = gps ?? (enlace.trim() ? coordsDeEnlace(enlace) : null);
  const valida = coords !== null && enParana(coords);

  function usarUbicacion() {
    setMsg(null);
    if (!navigator.geolocation) return setMsg({ ok: false, t: "Este navegador no da la ubicación." });
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setEnlace("");
        setGps({ lat: Number(p.coords.latitude.toFixed(6)), lon: Number(p.coords.longitude.toFixed(6)) });
      },
      () => setMsg({ ok: false, t: "No se pudo obtener tu ubicación (¿permiso denegado?)." }),
      { enableHighAccuracy: true, timeout: 15000 },
    );
  }

  async function guardar(e: React.FormEvent) {
    e.preventDefault();
    if (!coords || !valida) return;
    setOcupado(true);
    setMsg(null);
    try {
      const res = await apiFetch("/api/lugares", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lat: coords.lat, lon: coords.lon, tf, tt, nota: nota.trim() || undefined, client_uuid: clientUuid }),
      });
      if (!res.ok) return setMsg({ ok: false, t: await mensajeDe(res, "No se pudo guardar.") });
      const l: Lugar = await res.json();
      setMsg({ ok: true, t: `Guardado${l.ciudad ? ` en ${l.ciudad}` : ""}.` });
      setEnlace("");
      setGps(null);
      setNota("");
      setTf(false);
      setTt(false);
      setClientUuid(crypto.randomUUID());
      onCreado();
    } catch {
      setMsg({ ok: false, t: "Sin conexión: no se guardó. Probá de nuevo al tener red (no se duplicará)." });
    } finally {
      setOcupado(false);
    }
  }

  return (
    <form onSubmit={guardar} className="flex flex-col gap-2" style={tarjeta} aria-labelledby="nuevo-title">
      <h2 id="nuevo-title" className="text-sm font-semibold" style={{ color: "var(--fg)" }}>Nuevo lugar</h2>
      <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)" }}>
        Enlace de Google Maps
        <input
          value={enlace}
          onChange={(e) => { setGps(null); setEnlace(e.target.value); }}
          inputMode="url"
          placeholder="https://maps.google.com/?q=-23.42,-51.93"
          style={campo}
        />
      </label>
      <button type="button" onClick={usarUbicacion} className="text-sm font-medium" style={{ ...boton, color: "var(--accent)" }}>
        {gps ? "Ubicación tomada ✓" : "Usar mi ubicación"}
      </button>
      {enlace.trim() && !coords && (
        <p className="text-xs" style={{ color: "#f59e0b" }}>
          No encuentro coordenadas. Los enlaces cortos (maps.app.goo.gl) no las traen: abrilo y copiá el enlace largo.
        </p>
      )}
      {coords && (
        <p className="text-xs" style={{ color: valida ? "var(--fg-secondary)" : "var(--error)" }}>
          {coords.lat.toFixed(6)}, {coords.lon.toFixed(6)}{valida ? "" : " · fuera de Paraná: revisá el enlace"}
        </p>
      )}
      <Casillas tf={tf} tt={tt} onTf={setTf} onTt={setTt} />
      <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)" }}>
        Nota (opcional)
        <textarea value={nota} onChange={(e) => setNota(e.target.value)} maxLength={500} rows={2} style={campo} />
      </label>
      <button type="submit" disabled={!valida || ocupado} className="text-sm" style={{ ...primario, opacity: !valida || ocupado ? 0.5 : 1 }}>
        {ocupado ? "Guardando..." : "Guardar lugar"}
      </button>
      {msg && <p role={msg.ok ? "status" : "alert"} className="text-xs" style={{ color: msg.ok ? "#22c55e" : "var(--error)" }}>{msg.t}</p>}
    </form>
  );
}

function LugarItem({ l, onCambio, onBorrado }: { l: Lugar; onCambio: (l: Lugar) => void; onBorrado: () => void }) {
  const [editando, setEditando] = useState(false);
  const [tf, setTf] = useState(l.tf);
  const [tt, setTt] = useState(l.tt);
  const [nota, setNota] = useState(l.nota ?? "");
  const [fecha, setFecha] = useState(aLocal(l.fecha_hora));
  const [msg, setMsg] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  async function pedir(init: RequestInit, alTerminar: (res: Response) => Promise<void>) {
    setOcupado(true);
    setMsg(null);
    try {
      const res = await apiFetch(`/api/lugares/${l.id}`, init);
      if (!res.ok) return setMsg(await mensajeDe(res, "No se pudo guardar."));
      await alTerminar(res);
    } catch {
      setMsg("Sin conexión: no se guardó.");
    } finally {
      setOcupado(false);
    }
  }

  const guardar = (e: React.FormEvent) => {
    e.preventDefault();
    pedir(
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tf, tt, nota: nota.trim(), fecha_hora: new Date(fecha).toISOString() }),
      },
      async (res) => {
        onCambio(await res.json());
        setEditando(false);
      },
    );
  };

  const borrar = () => {
    if (!window.confirm("¿Borrar este lugar del historial?")) return;
    pedir({ method: "DELETE" }, async () => onBorrado());
  };

  return (
    <li style={{ ...tarjeta, borderLeft: `3px solid ${color(l)}` }}>
      <div className="flex items-start justify-between gap-2">
        <div style={{ minWidth: 0 }}>
          <p className="text-sm font-medium" style={{ color: "var(--fg)" }}>
            {l.ciudad ?? "Sin ciudad"} · {cuando(l.fecha_hora)}
          </p>
          <p className="text-xs mt-1 font-semibold" style={{ color: color(l) }}>{marcas(l) || "Sin TF ni TT"}</p>
          {l.nota && !editando && <p className="text-xs mt-1" style={{ color: "var(--fg-secondary)", overflowWrap: "anywhere" }}>{l.nota}</p>}
          <a href={`https://www.google.com/maps?q=${l.lat},${l.lon}`} target="_blank" rel="noopener noreferrer" className="text-xs inline-block mt-1" style={{ color: "var(--accent)", padding: "6px 0" }}>
            Ver en Maps
          </a>
        </div>
        <button type="button" onClick={() => setEditando((v) => !v)} aria-expanded={editando} className="text-xs flex-shrink-0" style={{ color: "var(--accent)", minHeight: "44px", padding: "0 6px" }}>
          {editando ? "Cerrar" : "Editar"}
        </button>
      </div>
      {editando && (
        <form onSubmit={guardar} className="flex flex-col gap-2 mt-2">
          <Casillas tf={tf} tt={tt} onTf={setTf} onTt={setTt} />
          <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)" }}>
            Nota
            <textarea value={nota} onChange={(e) => setNota(e.target.value)} maxLength={500} rows={2} style={campo} />
          </label>
          <label className="text-xs flex flex-col gap-1" style={{ color: "var(--muted)" }}>
            Fecha y hora
            <input type="datetime-local" value={fecha} max={ahoraLocal()} required onChange={(e) => setFecha(e.target.value)} style={campo} />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" disabled={ocupado} className="text-sm" style={primario}>Guardar</button>
            <button type="button" onClick={borrar} disabled={ocupado} className="text-sm" style={{ ...boton, color: "var(--error)" }}>Borrar</button>
          </div>
        </form>
      )}
      {msg && <p role="alert" className="text-xs mt-2" style={{ color: "var(--error)" }}>{msg}</p>}
    </li>
  );
}
