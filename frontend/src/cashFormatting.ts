const moneyFormatter = new Intl.NumberFormat('es-BO', { style: 'currency', currency: 'BOB' });

export function cashMoney(amount: string) {
  return moneyFormatter.format(Number(amount));
}

export function cashDateTime(value: string) {
  return new Intl.DateTimeFormat('es-BO', {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: 'America/La_Paz',
  }).format(new Date(value));
}
