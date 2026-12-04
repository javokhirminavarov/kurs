import { useEffect, useId, useRef, type ReactNode, type RefObject } from 'react';
import { X } from 'lucide-react';
import { t } from './copy';
import type { Direction } from './data/types';

export function Mark({ bank }: { bank: { id: string; mark: string } }) { return <span className={`bank-mark mark-${bank.id}`} aria-hidden="true">{bank.mark}</span>; }
export function Dialog({ title, children, onClose, returnFocus, wide = false, sheet = false }: { returnFocus: RefObject<HTMLElement | null>; title: string; children: ReactNode; onClose: () => void; wide?: boolean; sheet?: boolean }) {
  const titleId = useId();
  const ref = useRef<HTMLDialogElement>(null);
  const closeRef = useRef(onClose); closeRef.current = onClose;
  useEffect(() => {
    const previous = returnFocus.current ?? document.activeElement as HTMLElement | null;
    const dialog = ref.current;
    dialog?.showModal();
    return () => { dialog?.close(); if (previous?.isConnected) previous.focus(); };
  }, []);
  return <dialog ref={ref} className={`dialog${wide ? ' wide' : ''}${sheet ? ' calculator-sheet connected' : ''}`} aria-labelledby={titleId} onCancel={e => { e.preventDefault(); closeRef.current(); }} onClick={e => { if (e.target === e.currentTarget) closeRef.current(); }}>
    <div className="dialog-inner"><header className="dialog-header"><h2 id={titleId}>{title}</h2><button autoFocus={sheet} className="icon-button" aria-label={t.close} onClick={onClose}><X size={22}/></button></header>{children}</div>
  </dialog>;
}
export function DirectionControl({ value, onChange }: { value: Direction; onChange: (v: Direction) => void }) {
  return <div className="segmented" role="group" aria-label={t.direction}>{(['sell', 'buy'] as const).map(v => <button type="button" key={v} aria-pressed={value === v} className={value === v ? 'active' : ''} onClick={() => onChange(v)}>{t[v]}</button>)}</div>;
}
export function Toggle({ checked, onChange, label, disabled = false }: { checked: boolean; onChange: () => void; label: string; disabled?: boolean }) {
  return <button type="button" role="switch" disabled={disabled} aria-checked={checked} aria-label={label} className={`switch ${checked ? 'on' : ''}`} onClick={onChange}><span/></button>;
}
