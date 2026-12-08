import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useUsers } from "@/features/users/api";
import { isApiError } from "@/lib/api/errors";
import { useLinkUser, type Employee } from "./api";

/** Rattache un compte utilisateur à la fiche (un compte = une fiche au plus). */
export function LinkUserDialog({
  employee,
  onOpenChange,
}: {
  employee: Employee;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const [account, setAccount] = useState("");
  const [error, setError] = useState<string | null>(null);
  const { data } = useUsers({ page: 1, search });
  const link = useLinkUser(employee.id);
  const accounts = data?.results ?? [];

  async function submit() {
    setError(null);
    try {
      await link.mutateAsync(account);
      toast.success(t("employees.userLinked"));
      onOpenChange(false);
    } catch (failure) {
      setError(
        isApiError(failure)
          ? String(Object.values(failure.errors ?? {}).flat()[0] ?? failure.detail)
          : t("common.unexpectedError"),
      );
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("employees.linkUserTitle", { name: employee.full_name })}</DialogTitle>
          <DialogDescription>{t("employees.linkUserDescription")}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <Field id="link-user-search" label={t("employees.searchAccount")}>
            <Input
              id="link-user-search"
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </Field>
          <Field id="link-user-account" label={t("employees.account")}>
            <NativeSelect
              id="link-user-account"
              className="w-full"
              value={account}
              onChange={(event) => setAccount(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {accounts.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.full_name ? `${row.full_name} — ${row.email}` : row.email}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button type="button" disabled={!account || link.isPending} onClick={() => void submit()}>
            {t("employees.link")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
