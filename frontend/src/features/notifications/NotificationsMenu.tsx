import { useNavigate } from "@tanstack/react-router";
import { Bell } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useMe } from "@/lib/auth/session";
import { formatTimestamp } from "@/features/audit/format";
import {
  useMarkAllRead,
  useMarkRead,
  useRecentNotifications,
  useUnreadCount,
  type AppNotification,
} from "./api";

/** Cloche de la barre du haut : nombre de non lues, dernières notifications. */
export function NotificationsMenu() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const [open, setOpen] = useState(false);
  const { data: count = 0 } = useUnreadCount();
  const { data: notifications = [] } = useRecentNotifications(open);
  const markRead = useMarkRead();
  const markAll = useMarkAllRead();
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const language = i18n.resolvedLanguage ?? "fr";

  async function openNotification(notification: AppNotification) {
    if (!notification.read_at) await markRead.mutateAsync(notification.id);
    if (notification.link) await navigate({ to: notification.link });
  }

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative"
          aria-label={
            count > 0 ? t("notifications.buttonUnread", { count }) : t("notifications.button")
          }
        >
          <Bell className="size-5" aria-hidden />
          {count > 0 && (
            <span className="absolute -top-0.5 -right-0.5 rounded-full bg-destructive px-1 text-[10px] font-semibold text-white">
              {count > 99 ? "99+" : count}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel>{t("notifications.title")}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {notifications.length === 0 ? (
          <p className="px-2 py-3 text-sm text-muted-foreground">{t("notifications.empty")}</p>
        ) : (
          notifications.map((notification) => (
            <DropdownMenuItem
              key={notification.id}
              className="flex flex-col items-start gap-0.5"
              onSelect={() => void openNotification(notification)}
            >
              <span className={notification.read_at ? "" : "font-semibold"}>
                {notification.title}
              </span>
              <span className="text-xs text-muted-foreground">
                {formatTimestamp(notification.created_at, language, timeZone)}
              </span>
            </DropdownMenuItem>
          ))
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem disabled={count === 0} onSelect={() => void markAll.mutateAsync()}>
          {t("notifications.markAll")}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => void navigate({ to: "/account/notifications" })}>
          {t("notifications.settings")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
