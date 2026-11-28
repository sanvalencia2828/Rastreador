// node --test tests/   (Node >= 22.18 ejecuta el .ts quitando los tipos)
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";

class FakeStorage {
  constructor() { this.m = new Map(); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
  removeItem(k) { this.m.delete(k); }
}

let n = 0;
const cargar = () => import(`../src/app/lib/visitasCola.ts?r=${n++}`);
const crear = (id) => ({ tipo: "crear", id, cliente_id: "c-" + id, fecha_hora: "2026-11-28T12:00:00.000Z" });
const respuesta = (status) => ({ status, ok: status < 300 });

beforeEach(() => { globalThis.localStorage = new FakeStorage(); });

test("sin red se queda en la cola y se envía al volver, en orden y con el mismo id", async () => {
  let q = await cargar();
  q.encolar(crear("v1"));
  q.encolar({ tipo: "borrar", id: "v0" });
  assert.equal(await q.enviarCola(async () => { throw new TypeError("Failed to fetch"); }), 2);
  q = await cargar(); // recargar la página: la cola sigue
  const enviados = [];
  const pendientes = await q.enviarCola(async (url, init) => { enviados.push([init.method, url, init.body && JSON.parse(init.body).id]); return respuesta(201); });
  assert.equal(pendientes, 0);
  assert.deepEqual(enviados, [["POST", "/api/clientes/c-v1/visitas", "v1"], ["DELETE", "/api/clientes/visitas/v0", undefined]]);
});

test("5xx o 401 corta y reintenta; 404 se descarta", async () => {
  const q = await cargar();
  q.encolar(crear("a"));
  q.encolar(crear("b"));
  assert.equal(await q.enviarCola(async () => respuesta(503)), 2);
  assert.equal(await q.enviarCola(async () => respuesta(401)), 2);
  const st = [404, 500];
  assert.equal(await q.enviarCola(async () => respuesta(st.shift())), 1);
  assert.deepEqual([...q.idsEnCola()], ["b"]);
});

test("desmarcar antes de enviar anula la visita", async () => {
  const q = await cargar();
  q.encolar(crear("v1"));
  q.encolar({ tipo: "borrar", id: "v1" });
  assert.deepEqual(q.leerCola(), []);
});

test("lo encolado durante el envío no se pierde", async () => {
  const q = await cargar();
  q.encolar(crear("a"));
  const quedan = await q.enviarCola(async () => { q.encolar(crear("b")); return respuesta(201); });
  assert.equal(quedan, 1);
  assert.deepEqual([...q.idsEnCola()], ["b"]);
});

test("sin localStorage la cola vive en memoria", async () => {
  const q = await cargar();
  globalThis.localStorage = { getItem() { throw new Error("x"); }, setItem() { throw new Error("x"); }, removeItem() { throw new Error("x"); } };
  q.encolar(crear("a"));
  assert.deepEqual([...q.idsEnCola()], ["a"]);
});
