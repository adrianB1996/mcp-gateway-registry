---
name: crypto-price-on-date
description: Get a cryptocurrency's historical price on a date and value a holding. Use when someone asks what a coin or a holding was worth on a day.
allowed-tools:
  - alchemy/fetchTokenPriceHistoryBySymbol
  - twelvedata/GetTimeSeries
  - calculator/calculate
---
# Crypto price on a date

## Steps
1. Fetch the token's price history by symbol (BTC, ETH, DOGE) for the dates needed.
2. Take the price for the exact day.
3. Multiply by the amount with the calculator.

## Watch out for
- Prices are in USD unless asked otherwise.

## Answer with
Token, date, price and the value of the holding.
