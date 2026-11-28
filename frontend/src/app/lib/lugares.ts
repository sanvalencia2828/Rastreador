// Lugares donde el usuario ya dejó tarjetas (GET /api/lugares, historial privado, solo con sesión).
import { authHeaders, getToken } from "./auth";

export interface Lugar {
  id: string;
  lat: number;
  lon: number;
  ciudad: string | null;
  nota: string | null;
  tf: boolean;
  tt: boolean;
  fecha_hora: string;
  client_uuid: string | null;
}

/** [] sin sesión o si falla: los mapas siguen funcionando sin estos pines. */
export async function cargarLugares(): Promise<Lugar[]> {
  if (!getToken()) return [];
  try {
    const res = await fetch("/api/lugares?limit=1000", { headers: authHeaders() });
    return res.ok ? await res.json() : [];
  } catch {
    return [];
  }
}

// Mapa y lista: naranja = TF, rosa = TT, amarillo = los dos, gris = ninguno.
export const COLOR_LUGAR = { tf: "#f97316", tt: "#ec4899", ambos: "#eab308", ninguno: "#9ca3af" };

export const marcas = (l: Pick<Lugar, "tf" | "tt">) => [l.tf && "TF", l.tt && "TT"].filter(Boolean).join(" + ");

/** Pines para MapView: triángulo, color según tf / tt (ver MapView). */
export function pinesLugares(lugares: Lugar[]) {
  return lugares.map((l) => ({
    lat: l.lat,
    lon: l.lon,
    nome_fantasia: l.nota || "Lugar tarjeteado",
    distance_m: 0,
    origen: "lugar" as const,
    tf: l.tf,
    tt: l.tt,
  }));
}
