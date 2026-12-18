const USD_TO_EUR = 0.92;

export function formatCostEur(eur: number): string {
  return `€${eur.toFixed(2)}`;
}

export function formatCostDual(eur: number): string {
  if (eur <= 0) return "€0.00";
  const usd = eur / USD_TO_EUR;
  return `${formatCostEur(eur)} (≈ $${usd.toFixed(2)})`;
}