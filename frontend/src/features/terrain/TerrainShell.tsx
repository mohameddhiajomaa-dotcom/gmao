import { Link, Outlet, useNavigate, useRouteContext } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ClipboardList, LogOut, Monitor, Plus, QrCode, RefreshCw, WifiOff } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useTerrain } from "./offline/context";
import { signOutTerrain } from "./offline/session";
import { TerrainProvider } from "./offline/TerrainProvider";

/** Application terrain (lot 26.3) : base locale de l'utilisateur, puis la mise en page tactile. */
export function TerrainShell() {
  const { terrainUser } = useRouteContext({ from: "/terrain" });
  return (
    <TerrainProvider user={terrainUser}>
      <TerrainLayout />
    </TerrainProvider>
  );
}

const TABS = [
  { to: "/terrain", key: "myWork", icon: ClipboardList, exact: true },
  { to: "/terrain/scan", key: "scan", icon: QrCode, exact: false },
  { to: "/terrain/request", key: "request", icon: Plus, exact: false },
  { to: "/terrain/sync", key: "sync", icon: RefreshCw, exact: false },
] as const;

function TerrainLayout() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const terrain = useTerrain();

  async function signOut() {
    const done = await signOutTerrain(queryClient, async (count) =>
      window.confirm(t("terrain.signOutConfirm", { count })),
    );
    if (done) void navigate({ to: "/login" });
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-xl flex-col bg-background">
      <header className="sticky top-0 z-10 flex items-center gap-2 border-b bg-background/95 px-3 py-2">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold">{t("terrain.appName")}</p>
          <p className="truncate text-xs text-muted-foreground">{terrain.user.full_name}</p>
        </div>
        <Button asChild size="icon" variant="ghost" aria-label={t("terrain.desktop")}>
          <Link to="/">
            <Monitor className="size-5" aria-hidden />
          </Link>
        </Button>
        <Button
          size="icon"
          variant="ghost"
          aria-label={t("terrain.signOut")}
          onClick={() => void signOut()}
        >
          <LogOut className="size-5" aria-hidden />
        </Button>
      </header>
      {!terrain.online && (
        <p
          role="status"
          className="flex items-center gap-2 bg-amber-100 px-3 py-2 text-sm text-amber-950"
        >
          <WifiOff className="size-4 shrink-0" aria-hidden />
          {t("terrain.offlineBanner")}
        </p>
      )}
      {terrain.authExpired && (
        <p
          role="alert"
          className="flex flex-wrap items-center gap-2 bg-red-100 px-3 py-2 text-sm text-red-950"
        >
          {t("terrain.expiredBanner")}
          <Link to="/login" search={{ redirect: "/terrain" }} className="font-medium underline">
            {t("terrain.reconnect")}
          </Link>
        </p>
      )}
      <main className="flex-1 px-3 py-4 pb-24">
        {!terrain.loaded ? (
          <p className="text-sm text-muted-foreground">{t("terrain.loading")}</p>
        ) : !terrain.view ? (
          <p className="text-sm text-muted-foreground">
            {terrain.online || terrain.syncing ? t("terrain.loading") : t("terrain.noData")}
          </p>
        ) : (
          <Outlet />
        )}
      </main>
      <nav
        aria-label={t("terrain.nav.label")}
        className="fixed inset-x-0 bottom-0 z-10 mx-auto grid max-w-xl grid-cols-4 border-t bg-background"
      >
        {TABS.map(({ to, key, icon: Icon, exact }) => (
          <Link
            key={key}
            to={to}
            activeOptions={{ exact }}
            className="relative flex min-h-14 flex-col items-center justify-center gap-0.5 text-xs text-muted-foreground"
            activeProps={{ className: "text-foreground font-semibold" }}
          >
            <Icon className="size-5" aria-hidden />
            {t(`terrain.nav.${key}`)}
            {key === "sync" && terrain.pendingCount + terrain.issueCount > 0 && (
              <span
                className={cn(
                  "absolute top-1 right-[25%] rounded-full px-1.5 text-[10px] font-semibold text-white",
                  terrain.issueCount ? "bg-amber-600" : "bg-sky-600",
                )}
              >
                {terrain.pendingCount + terrain.issueCount}
              </span>
            )}
          </Link>
        ))}
      </nav>
    </div>
  );
}
