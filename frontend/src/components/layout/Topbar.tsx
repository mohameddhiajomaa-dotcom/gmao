import { useQueryClient } from "@tanstack/react-query";
import { Link, useRouter } from "@tanstack/react-router";
import { useState } from "react";
import { Search, Wrench } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ChangePasswordDialog } from "@/features/auth/ChangePasswordDialog";
import { useMyEmployee } from "@/features/employees/api";
import { NotificationsMenu } from "@/features/notifications/NotificationsMenu";
import { setPaletteOpen } from "@/features/search/palette-store";
import { hasPerm } from "@/lib/auth/permissions";
import { logout, useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useTheme, type Theme } from "@/lib/theme";

const ALL = "__all__";
const EMPLOYEE_READ = [
  "people.view_employee",
  "people.view_team_employee",
  "people.view_own_employee",
];

export function Topbar() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const router = useRouter();
  const [siteId, setSiteId] = useCurrentSite();
  const [theme, setTheme] = useTheme();
  const [changingPassword, setChangingPassword] = useState(false);
  const readsEmployees = EMPLOYEE_READ.some((perm) => hasPerm(me, perm));
  const { data: myEmployee } = useMyEmployee(Boolean(me) && readsEmployees);
  if (!me) return null;

  const knownSite = me.sites.some((site) => site.id === siteId) ? siteId : null;

  async function handleLogout() {
    await logout(queryClient);
    await router.navigate({ to: "/login", search: {} });
  }

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-4 border-b bg-card px-4 shadow-xs">
      <Link to="/" className="flex w-56 shrink-0 items-center gap-2 font-semibold tracking-tight">
        <span className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
          <Wrench className="size-4" aria-hidden />
        </span>
        {t("app.name")}
      </Link>
      <Select
        value={knownSite ?? ALL}
        onValueChange={(value) => setSiteId(value === ALL ? null : value)}
      >
        <SelectTrigger className="w-56" aria-label={t("shell.site")}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL}>{t("shell.allSites")}</SelectItem>
          {me.sites.map((site) => (
            <SelectItem key={site.id} value={site.id}>
              {site.code} — {site.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Button
        variant="outline"
        className="hidden w-64 justify-start gap-2 text-muted-foreground md:flex"
        onClick={() => setPaletteOpen(true)}
      >
        <Search className="size-4" aria-hidden />
        <span className="flex-1 text-left">{t("search.placeholder")}…</span>
        <kbd className="rounded border px-1 text-xs">Ctrl+K</kbd>
      </Button>
      <div className="ml-auto flex items-center gap-1">
        <NotificationsMenu />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost">{me.full_name}</Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel className="font-normal text-muted-foreground">
              {me.email}
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuLabel>{t("shell.theme")}</DropdownMenuLabel>
            <DropdownMenuRadioGroup
              value={theme}
              onValueChange={(value) => setTheme(value as Theme)}
            >
              <DropdownMenuRadioItem value="light">{t("shell.themeLight")}</DropdownMenuRadioItem>
              <DropdownMenuRadioItem value="dark">{t("shell.themeDark")}</DropdownMenuRadioItem>
              <DropdownMenuRadioItem value="system">{t("shell.themeSystem")}</DropdownMenuRadioItem>
            </DropdownMenuRadioGroup>
            <DropdownMenuSeparator />
            {myEmployee && (
              <DropdownMenuItem
                onSelect={() =>
                  void router.navigate({
                    to: "/employees/$employeeId",
                    params: { employeeId: myEmployee.id },
                  })
                }
              >
                {t("employees.myRecord")}
              </DropdownMenuItem>
            )}
            <DropdownMenuItem
              onSelect={() => void router.navigate({ to: "/account/notifications" })}
            >
              {t("notifications.menu")}
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => setChangingPassword(true)}>
              {t("password.changeMenu")}
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => void handleLogout()}>
              {t("auth.logout")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <ChangePasswordDialog open={changingPassword} onOpenChange={setChangingPassword} />
      </div>
    </header>
  );
}
