"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { clearToken, getToken, onAuthChange } from "../lib/auth";

const NAV_LINKS = [
  { href: "/", label: "Mapa" },
  { href: "/cities", label: "Cidades" },
  { href: "/generate", label: "Gerar Rota" },
  { href: "/week", label: "Semana" },
  { href: "/clientes", label: "Clientes" },
  { href: "/clientes/nuevo", label: "+ Cliente" },
  { href: "/routes", label: "🗺️ Rutas" },
  { href: "/tarjetas", label: "Tarjetas" },
  { href: "/lugares", label: "Lugares" },
  { href: "/visits", label: "Visitas" },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/reports", label: "Relatórios" },
  { href: "/search", label: "Buscar" },
];

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    const sync = () => setLoggedIn(getToken() !== null);
    sync();
    return onAuthChange(sync);
  }, [pathname]);

  const handleLogout = () => {
    clearToken();
    router.push("/");
  };

  const isActive = (href: string) => {
    if (href === "/") return pathname === "/";
    if (href === "/clientes") return pathname === "/clientes"; // /clientes/nuevo tiene su propio enlace
    return pathname === href || pathname.startsWith(href + "/");
  };

  return (
    <nav
      className="flex items-center gap-1"
      style={{
        position: "fixed",
        top: 0,
        left: 0,
        right: 0,
        height: "48px",
        background: "var(--bg)",
        borderBottom: "1px solid var(--border)",
        padding: "0 12px",
        zIndex: 1000,
        display: "flex",
        alignItems: "center",
        gap: "12px",
      }}
    >
      <Link
        href="/"
        className="text-sm font-semibold flex-shrink-0"
        style={{ color: "var(--fg)", textDecoration: "none" }}
      >
        Rastreador
      </Link>
      {/* Only the link list scrolls sideways, so the brand and Entrar/Sair stay visible at 375px. */}
      <div className="flex items-center overflow-x-auto" style={{ gap: "4px", flex: 1, minWidth: 0, scrollbarWidth: "none" }}>
        {NAV_LINKS.map((link) => {
          const active = isActive(link.href);
          return (
            <Link
              key={link.href}
              href={link.href}
              className="text-xs font-medium flex-shrink-0 transition-colors"
              style={{
                color: active ? "var(--accent)" : "var(--muted)",
                textDecoration: "none",
                padding: "6px 10px",
                borderRadius: "6px",
                whiteSpace: "nowrap",
              }}
              onMouseEnter={(e) => {
                if (!active) e.currentTarget.style.color = "var(--accent)";
              }}
              onMouseLeave={(e) => {
                if (!active) e.currentTarget.style.color = "var(--muted)";
              }}
            >
              {link.label}
            </Link>
          );
        })}
      </div>
      {loggedIn ? (
        <button
          onClick={handleLogout}
          className="text-xs font-medium flex-shrink-0"
          style={{ color: "var(--muted)", padding: "6px 10px" }}
        >
          Sair
        </button>
      ) : (
        <Link
          href="/login"
          className="text-xs font-medium flex-shrink-0"
          style={{ color: isActive("/login") ? "var(--accent)" : "var(--muted)", textDecoration: "none", padding: "6px 10px" }}
        >
          Entrar
        </Link>
      )}
    </nav>
  );
}
