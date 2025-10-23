"""End-to-end ETL orchestration (stub)."""

from __future__ import annotations

import logging
import pathlib
from typing import Iterable

from ..config import AppConfig, load_config
from ..database import ensure_database
from .common import IPOIssueRecord, UpdateSummary
from .calendar import CalendarAggregator
from .features import FeatureEngine
from .http import build_http_client
from .market import MarketFactorsUpdater
from .prices import PriceUpdater
from .scoring import RuleScorer
from .scrapers import JPIssueScraper, JPIssueScraper96ut, USIssueScraper
from .writer import IssueWriter


logger = logging.getLogger(__name__)


def _collect_issues(scraper) -> Iterable[IPOIssueRecord]:
    return list(scraper.fetch())


def run_update(config: AppConfig) -> UpdateSummary:
    """Run the ETL update using the provided configuration."""
    ensure_database(config.data.db_path)

    summary = UpdateSummary()
    issue_writer = IssueWriter(config.data.db_path)

    http_client = build_http_client(
        user_agent=config.scrape.user_agent,
        timeout=config.scrape.timeout,
        sleep_seconds=config.scrape.sleep_seconds,
        html_cache_dir=config.scrape.html_cache_dir,
        require_online=config.scrape.require_online,
    )
    offline_hits_snapshot = 0
    jp_base_url = config.sources.jp.base_url
    us_base_url = config.sources.us.base_url

    try:
        if not jp_base_url or "<" in jp_base_url:
            summary.add_note("JP source URL is not configured; skipping JP scrape.")
        else:
            jp_scraper = JPIssueScraper(
                start_year=config.data.start_year,
                base_url=jp_base_url,
                http_client=http_client,
            )
            logger.info("Fetching JP IPO issues from %s", jp_base_url)
            try:
                jp_records = _collect_issues(jp_scraper)
            except Exception as exc:  # pragma: no cover - network dependent
                summary.add_note(f"JP scrape failed: {exc}")
                logger.exception("JP scrape failed")
            else:
                written = issue_writer.persist(jp_records)
                summary.jp_issues += written
                logger.info("Persisted %s JP issues", written)

        jp_alt_base_url = getattr(config.sources, "jp_alt", None)
        if jp_alt_base_url and jp_alt_base_url.base_url:
            alt_scraper = JPIssueScraper96ut(
                base_url=jp_alt_base_url.base_url,
                http_client=http_client,
            )
            logger.info("Fetching JP IPO issues from %s", jp_alt_base_url.base_url)
            try:
                jp_alt_records = _collect_issues(alt_scraper)
            except Exception as exc:  # pragma: no cover - network dependent
                summary.add_note(f"JP (96ut) scrape failed: {exc}")
                logger.exception("JP (96ut) scrape failed")
            else:
                written = issue_writer.persist(jp_alt_records)
                summary.jp_issues += written
                logger.info("Persisted %s JP issues from 96ut", written)

        if not us_base_url:
            summary.add_note("US source URL is not configured; skipping US scrape.")
        else:
            us_scraper = USIssueScraper(
                start_year=config.data.start_year,
                base_url=us_base_url,
                http_client=http_client,
            )
            logger.info("Fetching US IPO issues from %s", us_base_url)
            try:
                us_records = _collect_issues(us_scraper)
            except Exception as exc:  # pragma: no cover - network dependent
                summary.add_note(f"US scrape failed: {exc}")
                logger.exception("US scrape failed")
            else:
                written = issue_writer.persist(us_records)
                summary.us_issues += written
                logger.info("Persisted %s US issues", written)
    finally:
        offline_hits_snapshot = http_client.offline_hits
        http_client.close()

        price_result = PriceUpdater(
            config.data.db_path,
            cache_dir=config.data.price_cache_dir,
        ).update()
        logger.info("Price rows written: %s", price_result.rows)
        summary.price_updates = price_result.rows
        for note in price_result.notes:
            summary.add_note(note)

        market_result = MarketFactorsUpdater(
            config.data.db_path,
            config.market.jp_index,
            config.market.us_index,
            config.market.vix,
            cache_dir=config.data.market_cache_dir,
        ).update()
        logger.info("Market factor rows written: %s", market_result.rows)
        summary.market_updates = market_result.rows
        for note in market_result.notes:
            summary.add_note(note)

        calendar_result = CalendarAggregator(config.data.db_path).run()
        summary.calendar_updates = calendar_result.rows

        feature_engine = FeatureEngine(
            config.data.db_path,
            config.data.horizons_trading_days,
            delayed_days=config.data.delayed_aggregation_days,
            base_price_type=config.data.base_price,
        )
        feature_result = feature_engine.run()
        summary.feature_snapshots = feature_result.snapshots_written

        scorer = RuleScorer(
            config.data.db_path,
            base_price_type=config.data.base_price,
        )
        signal_result = scorer.run(feature_result.issues)
        summary.signal_updates = signal_result.rows

        if offline_hits_snapshot:
            summary.add_note(
                f"HTTP offline snapshots used: {offline_hits_snapshot}"
            )

    return summary


def main(path: pathlib.Path | None = None) -> UpdateSummary:
    config = load_config(path)
    summary = run_update(config)

    for line in summary.as_lines():
        print(line)
    return summary
