import { banks, branches, compare, currencies, reference, scenarioBanks, type Currency, type Scenario } from '../demo';
import type { RatesSource } from './types';
type Result = ReturnType<typeof compare>;
/** This module is imported only by the standalone prototype entry. */
export const demoSource = {
  mode: 'demo', banks, compareScenario: compare, scenarioBanks,
  compare: input => compare(input.amount, input.currency as Currency, input.direction),
  currencies: () => currencies,
  branches: (city?: string, bank?: string) => branches.filter(b => (!city || b.city === city) && (!bank || b.bankId === bank)),
  references: () => reference,
} satisfies RatesSource<Result, typeof currencies, typeof branches, typeof reference> & {
  compareScenario: typeof compare; banks: typeof banks; scenarioBanks: typeof scenarioBanks;
};
export const compareDemo = (amount: string, currency: Currency, direction: 'sell' | 'buy', scenario: Scenario = 'normal') => demoSource.compareScenario(amount, currency, direction, scenario);
