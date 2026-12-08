import { Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { useCompanyOptions, useContacts } from "@/features/companies/api";
import { isApiError } from "@/lib/api/errors";
import { assetSupplierRoleEnumValues } from "@/lib/api/schema";
import {
  useAssetSuppliers,
  useDeleteAssetSupplier,
  useSaveAssetSupplier,
  type Asset,
  type AssetSupplier,
  type AssetSupplierRole,
} from "./api";

/** Constructeur, intégrateur, SAV et prestataires de la machine (SPEC 11.3). */
export function SuppliersTab({ asset, canEdit }: { asset: Asset; canEdit: boolean }) {
  const { t } = useTranslation();
  const { data: links = [], isPending } = useAssetSuppliers(asset.id);
  const remove = useDeleteAssetSupplier(asset.id);
  const [editing, setEditing] = useState<AssetSupplier | "new" | null>(null);
  const [deleting, setDeleting] = useState<AssetSupplier | null>(null);

  async function handleDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("assets.supplierDeleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-4">
      <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
        <dt className="text-muted-foreground">{t("assets.manufacturer")}</dt>
        <dd>{asset.manufacturer_name ?? "—"}</dd>
        <dt className="text-muted-foreground">{t("assets.fields.integrator")}</dt>
        <dd>{asset.integrator_name ?? "—"}</dd>
      </dl>
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">{t("assets.supportCompanies")}</h3>
        {canEdit && (
          <Button size="sm" onClick={() => setEditing("new")}>
            {t("assets.addSupplier")}
          </Button>
        )}
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : links.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("assets.noSuppliers")}</p>
      ) : (
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("assets.company")}</TableHead>
                <TableHead>{t("assets.role")}</TableHead>
                <TableHead>{t("assets.contact")}</TableHead>
                <TableHead>{t("assets.notes")}</TableHead>
                {canEdit && <TableHead className="w-24" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {links.map((link) => (
                <TableRow key={link.id}>
                  <TableCell className="font-medium">{link.company_name}</TableCell>
                  <TableCell>{t(`assets.supplierRoles.${link.role}`)}</TableCell>
                  <TableCell>
                    {link.contact_name ? (
                      <div className="grid text-sm">
                        <span>{link.contact_name}</span>
                        {link.contact_phone && (
                          <a href={`tel:${link.contact_phone}`} className="hover:underline">
                            {link.contact_phone}
                          </a>
                        )}
                        {link.contact_email && (
                          <a href={`mailto:${link.contact_email}`} className="hover:underline">
                            {link.contact_email}
                          </a>
                        )}
                      </div>
                    ) : (
                      "—"
                    )}
                  </TableCell>
                  <TableCell className="whitespace-pre-line">{link.notes}</TableCell>
                  {canEdit && (
                    <TableCell className="flex gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("assets.editSupplier", { name: link.company_name })}
                        onClick={() => setEditing(link)}
                      >
                        <Pencil className="size-4" aria-hidden />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("assets.deleteSupplier", { name: link.company_name })}
                        onClick={() => setDeleting(link)}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {editing && (
        <SupplierDialog
          assetId={asset.id}
          link={editing === "new" ? undefined : editing}
          onOpenChange={(open) => !open && setEditing(null)}
        />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t("assets.deleteSupplierTitle", { name: deleting?.company_name ?? "" })}
        confirmLabel={t("common.delete")}
        destructive
        onConfirm={handleDelete}
      />
    </div>
  );
}

function SupplierDialog({
  assetId,
  link,
  onOpenChange,
}: {
  assetId: string;
  link?: AssetSupplier;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const { data: companies = [] } = useCompanyOptions();
  const [company, setCompany] = useState(link?.company ?? "");
  const [role, setRole] = useState<AssetSupplierRole>(link?.role ?? "AFTER_SALES");
  const [contact, setContact] = useState(link?.contact ?? "");
  const [notes, setNotes] = useState(link?.notes ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { data: contacts = [] } = useContacts(company);
  const save = useSaveAssetSupplier(assetId);

  async function submit() {
    if (!company) {
      setErrors({ company: t("validation.required") });
      return;
    }
    setErrors({});
    try {
      await save.mutateAsync({
        id: link?.id,
        body: { company, role, contact: contact || null, notes: notes.trim() },
      });
      toast.success(t("assets.supplierSaved"));
      onOpenChange(false);
    } catch (error) {
      if (isApiError(error)) {
        const fields = Object.fromEntries(
          Object.entries(error.errors ?? {}).map(([key, value]) => [
            key,
            String(Array.isArray(value) ? value[0] : value),
          ]),
        );
        setErrors(Object.keys(fields).length > 0 ? fields : { form: error.detail });
      } else {
        setErrors({ form: t("common.unexpectedError") });
      }
    }
  }

  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {link ? t("assets.editSupplierTitle") : t("assets.addSupplier")}
          </DialogTitle>
        </DialogHeader>
        <div className="grid gap-4">
          <Field id="supplier-company" label={t("assets.company")} error={errors.company}>
            <NativeSelect
              id="supplier-company"
              className="w-full"
              value={company}
              onChange={(event) => {
                setCompany(event.target.value);
                setContact("");
              }}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {companies.map((option) => (
                <NativeSelectOption key={option.id} value={option.id}>
                  {option.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="supplier-role" label={t("assets.role")} error={errors.role}>
            <NativeSelect
              id="supplier-role"
              className="w-full"
              value={role}
              onChange={(event) => setRole(event.target.value as AssetSupplierRole)}
            >
              {assetSupplierRoleEnumValues.map((value) => (
                <NativeSelectOption key={value} value={value}>
                  {t(`assets.supplierRoles.${value}`)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="supplier-contact" label={t("assets.contact")} error={errors.contact}>
            <NativeSelect
              id="supplier-contact"
              className="w-full"
              value={contact}
              disabled={!company}
              onChange={(event) => setContact(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {contacts.map((option) => (
                <NativeSelectOption key={option.id} value={option.id}>
                  {option.full_name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="supplier-notes" label={t("assets.notes")} error={errors.notes}>
            <Textarea
              id="supplier-notes"
              rows={2}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
            />
          </Field>
          {errors.form && (
            <p role="alert" className="text-sm text-destructive">
              {errors.form}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button type="button" disabled={save.isPending} onClick={() => void submit()}>
            {t("common.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
