import { marketCurrency } from "./format";
import type { Currency, Market } from "./types";

/**
 * Currency the add-position form should hold after the market changes.
 *
 * The currency is only ever a *default* derived from the market (TW -> TWD,
 * otherwise USD). It follows the market while the user has not touched the
 * currency select, so picking the wrong market first and correcting it does
 * not leave a stale currency behind. Once the user picks a currency by hand
 * that choice is kept, whatever the market does afterwards.
 *
 * Quantity and price are never defaulted by this module.
 */
export function currencyAfterMarketChange(params: {
  nextMarket: Market;
  currentCurrency: Currency | "";
  currencyChosenByUser: boolean;
}): Currency | "" {
  if (params.currencyChosenByUser) return params.currentCurrency;
  return marketCurrency(params.nextMarket);
}
