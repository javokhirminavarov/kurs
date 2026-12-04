import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { BankLogo, bankInitials } from './BankLogo';

describe('bank logo presentation', () => {
  it('reserves dimensions, hides decorative content and supports unknown IDs', () => {
    const known = renderToStaticMarkup(<BankLogo bankId="cbu-22" name="O‘zbekiston Milliy banki"/>);
    expect(known).toContain('aria-hidden="true"');
    expect(known).toContain('width="32" height="32" alt=""');
    expect(renderToStaticMarkup(<BankLogo bankId="cbu-69" name="Kapitalbank"/>)).toContain('>KB</span>');
    expect(renderToStaticMarkup(<BankLogo bankId="unknown" name="New Bank"/>)).toContain('>NB</span>');
    expect(bankInitials('')).toBe('?');
    expect(bankInitials('  Anorbank  ')).toBe('AN');
  });
});
