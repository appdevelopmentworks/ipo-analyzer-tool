"""Configuration loader for IPO Analyzer."""

from __future__ import annotations

from dataclasses import dataclass, field
import pathlib
from typing import List, Optional

import yaml

DEFAULT_CONFIG_PATH = pathlib.Path("config.yaml")


@dataclass
class SourceConfig:
    base_url: str


@dataclass
class SourcesConfig:
    jp: SourceConfig
    us: SourceConfig
    jp_alt: SourceConfig | None = None


@dataclass
class DataConfig:
    db_path: pathlib.Path
    start_year: int
    horizons_trading_days: List[int]
    default_horizon: int
    base_price: str
    delayed_aggregation_days: int = 5
    price_cache_dir: pathlib.Path | None = None
    market_cache_dir: pathlib.Path | None = None


@dataclass
class MarketConfig:
    jp_index: str
    us_index: str
    vix: str


@dataclass
class ScrapeConfig:
    sleep_seconds: float
    user_agent: str
    timeout: int
    html_cache_dir: pathlib.Path | None = None
    require_online: bool = False


@dataclass
class ExportConfig:
    out_dir: pathlib.Path
    csv_encoding: str


@dataclass
class AppConfig:
    data: DataConfig
    sources: SourcesConfig
    market: MarketConfig
    scrape: ScrapeConfig
    export: ExportConfig
    config_path: pathlib.Path = field(default=DEFAULT_CONFIG_PATH, repr=False)


def _load_yaml(path: pathlib.Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _parse_sources(raw: dict) -> SourcesConfig:
    def build(entry: str) -> SourceConfig:
        data = raw.get(entry, {})
        return SourceConfig(base_url=data.get("base_url", ""))

    def build_optional(entry: str) -> SourceConfig | None:
        data = raw.get(entry)
        if not isinstance(data, dict):
            return None
        base_url = data.get("base_url", "")
        if not base_url:
            return None
        return SourceConfig(base_url=base_url)

    return SourcesConfig(jp=build("jp"), us=build("us"), jp_alt=build_optional("jp_alt"))


def _parse_data(raw: dict) -> DataConfig:
    db_path = pathlib.Path(raw.get("db_path", "db/ipo.db"))
    horizons = raw.get("horizons_trading_days", [20, 30, 60, 90])
    price_cache_dir_raw = raw.get("price_cache_dir")
    market_cache_dir_raw = raw.get("market_cache_dir")
    price_cache_dir = pathlib.Path(price_cache_dir_raw).expanduser() if price_cache_dir_raw else None
    market_cache_dir = pathlib.Path(market_cache_dir_raw).expanduser() if market_cache_dir_raw else None
    return DataConfig(
        db_path=db_path,
        start_year=int(raw.get("start_year", 2010)),
        horizons_trading_days=[int(h) for h in horizons],
        default_horizon=int(raw.get("default_horizon", 20)),
        base_price=raw.get("base_price", "first_trade_open"),
        delayed_aggregation_days=int(raw.get("delayed_aggregation_days", 5)),
        price_cache_dir=price_cache_dir,
        market_cache_dir=market_cache_dir,
    )


def _parse_market(raw: dict) -> MarketConfig:
    return MarketConfig(
        jp_index=raw.get("jp_index", "^N225"),
        us_index=raw.get("us_index", "^IXIC"),
        vix=raw.get("vix", "^VIX"),
    )


def _parse_scrape(raw: dict) -> ScrapeConfig:
    html_cache_raw = raw.get("html_cache_dir")
    html_cache_dir = (
        pathlib.Path(html_cache_raw).expanduser() if html_cache_raw else None
    )
    return ScrapeConfig(
        sleep_seconds=float(raw.get("sleep_seconds", 1.2)),
        user_agent=raw.get("user_agent", "Mozilla/5.0 (IPO-Analyzer/0.1)"),
        timeout=int(raw.get("timeout", 20)),
        html_cache_dir=html_cache_dir,
        require_online=bool(raw.get("require_online", False)),
    )


def _parse_export(raw: dict) -> ExportConfig:
    return ExportConfig(
        out_dir=pathlib.Path(raw.get("out_dir", "export")),
        csv_encoding=raw.get("csv_encoding", "utf-8-sig"),
    )


def load_config(path: Optional[pathlib.Path] = None) -> AppConfig:
    """Load configuration from YAML into structured dataclasses."""
    config_path = path or DEFAULT_CONFIG_PATH
    raw = _load_yaml(config_path)

    data = _parse_data(raw.get("data", {}))
    sources = _parse_sources(raw.get("sources", {}))
    market = _parse_market(raw.get("market", {}))
    scrape = _parse_scrape(raw.get("scrape", {}))
    export = _parse_export(raw.get("export", {}))

    return AppConfig(
        data=data,
        sources=sources,
        market=market,
        scrape=scrape,
        export=export,
        config_path=config_path,
    )
