import { useState } from 'react';
import logos from './data/bankLogos.json';

type LogoEntry = { name: string; asset: string | null; initials: string };
const bankLogos: Record<string, LogoEntry> = logos;

export function bankNameForId(bankId: string): string | undefined {
  return bankLogos[bankId]?.name;
}

export function bankInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  return (words.length > 1 ? words.slice(0, 2).map(word => [...word][0]).join('') : [...(words[0] || '?')].slice(0, 2).join('')).toLocaleUpperCase('uz');
}

/** Decorative: every caller keeps the bank's readable name alongside this mark. */
export function BankLogo({ bankId, name, size = 'compact' }: { bankId: string; name: string; size?: 'compact' | 'detail' }) {
  const entry = bankLogos[bankId];
  const src = entry?.asset || undefined;
  const [failedSrc, setFailedSrc] = useState<string>();
  return <span className={`bank-logo bank-logo--${size}`} aria-hidden="true">
    {src && failedSrc !== src
      ? <img key={src} src={src} width={size === 'detail' ? 40 : 32} height={size === 'detail' ? 40 : 32} alt="" decoding="async" onError={() => setFailedSrc(src)}/>
      : <span className="bank-logo-initials">{entry?.initials || bankInitials(name)}</span>}
  </span>;
}
