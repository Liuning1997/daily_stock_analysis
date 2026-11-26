# 云端简报取数 / Cloud briefing input

安装 `requirements.txt` 中的项目依赖，从仓库根目录运行。时段使用北京时间。

Install the dependencies in `requirements.txt` and run from the repository root. Slots use Beijing time.

```bash
python -m scripts.investment_briefing --slot 08:00 --stocks 600519,sh000300
python -m scripts.investment_briefing --slot 12:00 --stocks 600519
python -m scripts.investment_briefing --slot 20:00 --stocks AAPL,IXIC
```

脚本复用项目的数据源、交易日历和趋势分析器，输出 JSON。午间与晚间另行尝试获取报价，保留可用的来源与报价时间。日线指标只使用已完成的交易日。下游在使用盘中信号前应核对交易日、数据时点与报价时段。该入口无需模型密钥，由调用方完成后续分析与推送。

The JSON output uses the project's providers, trading calendar, and trend analyzer. Midday and evening runs also request a quote and retain its source and any available timestamp. Daily indicators use completed sessions only. Verify market hours and quote timing before interpreting an intraday signal. This entry point requires no model key and leaves downstream research and delivery to the caller.
