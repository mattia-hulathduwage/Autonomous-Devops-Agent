import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

interface ModalProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
}

/** Centered dialog. Escape or a click on the backdrop closes it. */
export function Modal({ title, onClose, children }: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  // Parents re-render every poll and pass a fresh onClose each time; read it
  // through a ref so the effect below runs once and doesn't steal focus mid-typing.
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
    };
    window.addEventListener("keydown", onKey);
    dialogRef.current?.querySelector<HTMLElement>("input, textarea, select")?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title} ref={dialogRef}>
        <div className="modal-header">
          <h2>{title}</h2>
          <button className="modal-close" onClick={onClose} aria-label="Close">
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

interface NameDescriptionModalProps {
  title: string;
  submitLabel: string;
  namePlaceholder: string;
  descriptionPlaceholder: string;
  initial?: { name: string; description: string };
  /** Resolve to an error message to keep the dialog open, or null when done. */
  onSubmit: (value: { name: string; description: string }) => Promise<string | null>;
  onClose: () => void;
}

/** Shared create/edit dialog for organisations and apps. */
export function NameDescriptionModal({
  title,
  submitLabel,
  namePlaceholder,
  descriptionPlaceholder,
  initial,
  onSubmit,
  onClose,
}: NameDescriptionModalProps) {
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const err = await onSubmit({ name: name.trim(), description: description.trim() });
    setBusy(false);
    if (err) setError(err);
    else onClose();
  };

  return (
    <Modal title={title} onClose={onClose}>
      <form className="modal-form" onSubmit={submit}>
        <label>
          Name
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder={namePlaceholder} maxLength={80} />
        </label>
        <label>
          Description <span className="hint">(optional)</span>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={descriptionPlaceholder}
            rows={3}
            maxLength={500}
          />
        </label>
        {error && <div className="form-error">{error}</div>}
        <div className="modal-actions">
          <button type="button" className="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="action" disabled={busy || !name.trim()}>
            {busy ? "Saving…" : submitLabel}
          </button>
        </div>
      </form>
    </Modal>
  );
}
