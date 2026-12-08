import { Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import { formatTimestamp } from "@/features/audit/format";
import { useComments, useDeleteComment, usePostComment } from "./api";

/** Fil de commentaires d'un objet, du plus ancien au plus récent. */
export function CommentsPanel({ target }: { target: string }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const { data: comments = [], isPending } = useComments(target);
  const post = usePostComment(target);
  const remove = useDeleteComment(target);
  const [body, setBody] = useState("");
  const [error, setError] = useState<string | null>(null);
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";

  function reportError(failure: unknown) {
    toast.error(isApiError(failure) ? failure.detail : t("common.unexpectedError"));
  }

  async function publish() {
    if (!body.trim()) {
      setError(t("validation.required"));
      return;
    }
    setError(null);
    try {
      await post.mutateAsync(body.trim());
      setBody("");
    } catch (failure) {
      reportError(failure);
    }
  }

  return (
    <div className="grid gap-4">
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : comments.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("comments.empty")}</p>
      ) : (
        <ol className="grid gap-3">
          {comments.map((comment) => (
            <li key={comment.id} className="rounded-md border p-3">
              <div className="flex items-start justify-between gap-2">
                <p className="text-xs text-muted-foreground">
                  {comment.author.full_name} ·{" "}
                  {formatTimestamp(comment.created_at, language, timeZone)}
                </p>
                {comment.can_delete && (
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label={t("comments.delete")}
                    onClick={() => void remove.mutateAsync(comment.id).catch(reportError)}
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                )}
              </div>
              <p className="whitespace-pre-wrap text-sm">{comment.body}</p>
            </li>
          ))}
        </ol>
      )}
      <Field id="comment-body" label={t("comments.yours")} error={error ?? undefined}>
        <Textarea
          id="comment-body"
          rows={3}
          value={body}
          onChange={(event) => setBody(event.target.value)}
        />
      </Field>
      <div>
        <Button disabled={post.isPending} onClick={() => void publish()}>
          {t("comments.publish")}
        </Button>
      </div>
    </div>
  );
}
