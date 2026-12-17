---
name: stock-price-on-date
description: Get a stock's open or close price, or an indicator such as RSI, on a given date. Use when someone asks how a company's shares did on a day or around an event.
allowed-tools:
  - twelvedata/GetSymbolSearch
  - twelvedata/GetTimeSeries
  - twelvedata/GetTimeSeriesRsi
---
# Stock price on a date

## Steps
1. Find the ticker with a symbol search (company name, exchange, country).
2. Get the daily time series around the date and read open or close.
3. For indicators, request the matching indicator series for the same dates.

## Watch out for
- Markets close on weekends and holidays; use the last trading day before.

## Answer with
Ticker, exchange, date and value.
