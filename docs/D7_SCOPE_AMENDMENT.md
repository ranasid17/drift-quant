# D7 scope amendment

## Daily-first scope amendment — 10 December 2026

The owner selected daily history to complete the first dataset sooner and explicitly
removed official listing-exchange closes as a prerequisite. D7 uses unadjusted
provider daily OHLCV and supported D6 actions under the versioned
`vendor-daily-unadjusted-close-v1` method. It publishes separate `daily_prices`,
`returns` and `aligned_pair` tables. Existing minute-based `session_prices` retain
their original meaning; no further minute acquisition is required for this packet.
Daily values are provider qualifying-trade aggregates, not certified auction closes
or executable fills. A bar's timestamp alone does not establish which trading
sessions set its OHLC. Historical delivery/finality remain unknown.

This amendment supersedes requirements below that make regular-session minute
coverage a prerequisite for the first daily return series. D8 and later readiness
reports must distinguish daily-method capability from minute-session capability;
missing minute bars must not invalidate otherwise valid daily measurements or be
silently described as complete regular-session coverage. Gross return validity is
not dataset readiness: identity continuity, vendor event assurance and point-in-time
limitations remain explicit until the relevant audit gates run. No model, signal,
portfolio or backtest implementation is authorized. See DAILY_RETURNS.md.

