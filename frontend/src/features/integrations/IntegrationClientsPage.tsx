import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/features/purchasing/messages";
import { api } from "@/lib/api/client";
import { useOrgPermission } from "@/lib/auth/permissions";

const SCOPES = ["erp.labor_rates", "iot.measurements"] as const;

/** Administration › Clés d'API (lot 24.3, E79) : une clé n'est montrée qu'une fois. */
export function IntegrationClientsPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const canCreate = useOrgPermission("core.add_integrationclient");
  const canRevoke = useOrgPermission("core.change_integrationclient");
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>(["erp.labor_rates"]);
  const [shown, setShown] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { data: rows = [], isPending } = useQuery({
    queryKey: ["integration-clients"],
    queryFn: async () => {
      const { data, error: failure } = await api.GET("/api/v1/integration-clients/", {
        params: { query: { page_size: 100 } },
      });
      if (failure || !data) throw failure ?? new Error("Clés indisponibles");
      return data.results;
    },
  });
  const create = useMutation({
    mutationFn: async () => {
      const { data, error: failure } = await api.POST("/api/v1/integration-clients/", {
        body: { name, scopes: scopes as (typeof SCOPES)[number][] },
      });
      if (failure || !data) throw failure ?? new Error("Création refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["integration-clients"] }),
  });
  const revoke = useMutation({
    mutationFn: async (id: string) => {
      const { data, error: failure } = await api.POST("/api/v1/integration-clients/{id}/revoke/", {
        params: { path: { id } },
      });
      if (failure || !data) throw failure ?? new Error("Révocation refusée");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["integration-clients"] }),
  });
  const when = (value?: string | null) =>
    value
      ? new Date(value).toLocaleString(i18n.language, { dateStyle: "short", timeStyle: "short" })
      : "—";

  return (
    <div className="grid max-w-4xl gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("integrations.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("integrations.help")}</p>
      </div>
      {shown && (
        <div
          role="status"
          className="grid gap-2 rounded-md border border-amber-300 bg-amber-50 p-3"
        >
          <p className="text-sm font-medium text-amber-900">{t("integrations.copyNow")}</p>
          <code
            className="break-all rounded bg-background p-2 text-sm"
            aria-label={t("integrations.key")}
          >
            {shown}
          </code>
          <div>
            <Button size="sm" variant="outline" onClick={() => setShown(null)}>
              {t("integrations.copied")}
            </Button>
          </div>
        </div>
      )}
      {canCreate && (
        <fieldset className="grid gap-2 rounded-md border p-3">
          <legend className="px-1 text-sm font-medium">{t("integrations.new")}</legend>
          <Field id="integration-name" label={t("integrations.name")}>
            <Input
              id="integration-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          {SCOPES.map((scope) => (
            <label key={scope} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={scopes.includes(scope)}
                onChange={(event) =>
                  setScopes((current) =>
                    event.target.checked ? [...current, scope] : current.filter((s) => s !== scope),
                  )
                }
              />
              {t(`integrations.scopes.${scope.replace(".", "_")}`)}
            </label>
          ))}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <div>
            <Button
              disabled={!name.trim()}
              onClick={() => {
                setError(null);
                create
                  .mutateAsync()
                  .then((created) => {
                    setShown(created.key);
                    setName("");
                  })
                  .catch((failure: unknown) =>
                    setError(errorMessage(failure, t("common.unexpectedError"))),
                  );
              }}
            >
              {t("integrations.create")}
            </Button>
          </div>
        </fieldset>
      )}
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("integrations.none")}</p>
      ) : (
        <table className="w-full text-sm" aria-label={t("integrations.title")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-2 pr-3 font-medium">{t("integrations.name")}</th>
              <th className="py-2 pr-3 font-medium">{t("integrations.prefix")}</th>
              <th className="py-2 pr-3 font-medium">{t("integrations.scopesLabel")}</th>
              <th className="py-2 pr-3 font-medium">{t("integrations.lastUsed")}</th>
              <th className="py-2 font-medium" />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-b" aria-label={row.name}>
                <td className="py-2 pr-3">{row.name}</td>
                <td className="py-2 pr-3 font-mono">gmao_{row.key_prefix}_…</td>
                <td className="py-2 pr-3">
                  {row.scopes
                    .map((scope) => t(`integrations.scopes.${scope.replace(".", "_")}`))
                    .join(", ") || "—"}
                </td>
                <td className="py-2 pr-3">{when(row.last_used_at)}</td>
                <td className="py-2 text-right">
                  {row.is_active ? (
                    canRevoke && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          void revoke
                            .mutateAsync(row.id)
                            .then(() => toast.success(t("integrations.revoked")))
                            .catch(() => toast.error(t("common.unexpectedError")))
                        }
                      >
                        {t("integrations.revoke")}
                      </Button>
                    )
                  ) : (
                    <Badge variant="outline">
                      {t("integrations.revokedOn", { day: when(row.revoked_at) })}
                    </Badge>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
