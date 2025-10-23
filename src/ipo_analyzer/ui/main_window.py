"""Main window mockup for IPO Analyzer PySide6 application."""

from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
from dataclasses import dataclass
from typing import Iterable, List, Optional

import pyqtgraph as pg
from pyqtgraph.graphicsItems.DateAxisItem import DateAxisItem
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QAction, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import style
from .i18n import get_translator
from ..analytics import BacktestService
from ..config import load_config
from ..database import get_connection
from ..etl.update import run_update


@dataclass
class DashboardCard:
    title: str
    subtitle: str
    value: str


class UpdateWorker(QObject):
    """Run ETL update in a background thread."""

    progress = Signal(str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, config) -> None:
        super().__init__()
        self._config = config

    def run(self) -> None:  # pragma: no cover - involves threading/IO
        try:
            self.progress.emit("start")
            summary = run_update(self._config)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
        else:
            self.finished.emit(summary)


class MainWindow(QMainWindow):
    """Top-level window containing the primary tabs required by the MVP."""

    def __init__(self) -> None:
        super().__init__()
        self._available_locales = ["ja", "en"]
        self._current_locale = "ja"
        self._ = get_translator(self._current_locale)
        self.setWindowTitle(self._("app.title"))
        self.resize(1280, 800)

        self._config = load_config()
        self._backtest_service = BacktestService(
            self._config.data.db_path,
            base_price_type=self._config.data.base_price,
        )
        self._language_actions: dict[str, QAction] = {}
        self._update_thread: Optional[QThread] = None
        self._update_worker: Optional[UpdateWorker] = None

        self._reset_ui_state()
        self._build_tabs()
        self._create_menus()
        self._refresh_dashboard()
        self._refresh_backtest_summary()
        self._refresh_filters()
        self._set_update_state(False, "")

    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("Heading")
        return label

    def _reset_ui_state(self) -> None:
        self._screener_table = None
        self._screener_records = []
        self._dashboard_card_refs = []
        self._warning_layout = None
        self._market_summary_labels = {}
        self._detail_labels = {}
        self._detail_price_labels = {}
        self._comparison_labels = {}
        self._current_detail_record = None
        self._screener_selection_model = None
        self._backtest_labels = {}
        self._filter_market = None
        self._filter_lockup = None
        self._filter_or = None
        self._filter_name = None
        self._price_chart = None
        self._price_plot = None
        self._price_empty_label = None
        self._update_button: Optional[QPushButton] = None
        self._update_status_label: Optional[QLabel] = None

    def _build_tabs(self, *, preserve_index: bool = False) -> None:
        previous_index = 0
        if preserve_index and hasattr(self, "_tab_widget") and self._tab_widget:
            previous_index = self._tab_widget.currentIndex()
            self._tab_widget.deleteLater()

        self._tab_widget = QTabWidget()
        self._tab_widget.addTab(self._build_dashboard_tab(), self._("tabs.dashboard"))
        self._tab_widget.addTab(self._build_screener_tab(), self._("tabs.screener"))
        self._tab_widget.addTab(self._build_detail_tab(), self._("tabs.detail"))
        self._tab_widget.addTab(self._build_backtest_tab(), self._("tabs.backtest"))

        self.setCentralWidget(self._tab_widget)
        if preserve_index:
            index = min(previous_index, self._tab_widget.count() - 1)
            self._tab_widget.setCurrentIndex(max(index, 0))

    def _create_menus(self) -> None:
        menubar = self.menuBar()
        language_menu = menubar.addMenu(self._("menu.language"))
        for locale in self._available_locales:
            action = QAction(locale.upper(), self)
            action.setCheckable(True)
            action.triggered.connect(lambda checked, loc=locale: self._change_locale(loc))
            language_menu.addAction(action)
            self._language_actions[locale] = action
        if self._current_locale in self._language_actions:
            self._language_actions[self._current_locale].setChecked(True)

        help_menu = menubar.addMenu(self._("menu.help"))
        run_update_action = QAction(self._("menu.run_update"), self)
        run_update_action.triggered.connect(self.handle_update)
        help_menu.addAction(run_update_action)

    def _change_locale(self, locale: str) -> None:
        if locale == self._current_locale or locale not in self._available_locales:
            return
        self._current_locale = locale
        self._ = get_translator(locale)
        for loc, action in self._language_actions.items():
            action.blockSignals(True)
            action.setChecked(loc == locale)
            action.blockSignals(False)

        self.setWindowTitle(self._("app.title"))
        self.menuBar().clear()
        self._language_actions = {}
        self._create_menus()

        self._reset_ui_state()
        self._build_tabs(preserve_index=True)
        self._refresh_dashboard()
        self._refresh_backtest_summary()
        self._refresh_filters()
        self._set_update_state(False, "")

    def _set_update_state(self, busy: bool, message: str) -> None:
        if self._update_button:
            self._update_button.setEnabled(not busy)
        if self._update_status_label is not None:
            self._update_status_label.setText(message)
        if busy:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()

    def _create_card_widget(self, card: DashboardCard) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout(frame)
        layout.setSpacing(6)

        title_label = QLabel(card.title)
        title_label.setObjectName("Subheading")
        layout.addWidget(title_label)

        value_label = QLabel(card.value)
        value_label.setObjectName("Heading")
        layout.addWidget(value_label)

        subtitle_label = QLabel(card.subtitle)
        subtitle_label.setObjectName("Subheading")
        layout.addWidget(subtitle_label)

        layout.addStretch(1)
        self._dashboard_card_refs.append(
            {"title": title_label, "value": value_label, "subtitle": subtitle_label}
        )
        return frame

    # Dashboard
    def _build_dashboard_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)

        header_layout = QHBoxLayout()
        header_title = self._section_title(self._("dashboard.section.today"))
        header_layout.addWidget(header_title)
        header_layout.addStretch(1)
        self._update_status_label = QLabel("")
        self._update_status_label.setObjectName("Subheading")
        header_layout.addWidget(self._update_status_label)
        self._update_button = QPushButton(self._("buttons.update"))
        self._update_button.setFixedWidth(140)
        self._update_button.clicked.connect(self.handle_update)
        header_layout.addWidget(self._update_button)
        layout.addLayout(header_layout)

        card_grid = QGridLayout()
        card_grid.setSpacing(18)
        self._dashboard_card_refs.clear()
        for idx, card in enumerate(self._load_dashboard_cards()):
            card_grid.addWidget(self._create_card_widget(card), 0, idx)
        layout.addLayout(card_grid)

        warning_section = QFrame()
        warning_section.setObjectName("Card")
        warning_layout = QVBoxLayout(warning_section)
        warning_layout.setSpacing(12)
        warning_title = QLabel(self._("dashboard.warnings.title"))
        warning_title.setObjectName("Subheading")
        warning_layout.addWidget(warning_title)
        self._warning_layout = QVBoxLayout()
        warning_layout.addLayout(self._warning_layout)
        layout.addWidget(warning_section)

        market_section = QFrame()
        market_section.setObjectName("Card")
        market_layout = QVBoxLayout(market_section)
        market_layout.setSpacing(12)
        market_layout.addWidget(self._section_title(self._("dashboard.market.title")))
        self._market_summary_labels = {
            "jp": QLabel("-"),
            "us": QLabel("-"),
            "vol": QLabel("-"),
        }
        for label in self._market_summary_labels.values():
            label.setObjectName("Subheading")
            market_layout.addWidget(label)
        layout.addWidget(market_section)

        layout.addStretch(1)
        return widget

    # Screener
    def _build_screener_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        header_layout = QHBoxLayout()
        header_layout.addWidget(self._section_title(self._("screener.section.header")))
        header_layout.addStretch(1)
        export_button = QPushButton(self._("buttons.export_csv"))
        export_button.setFixedWidth(160)
        export_button.clicked.connect(self.handle_export)
        header_layout.addWidget(export_button)
        layout.addLayout(header_layout)

        filter_bar = QFrame()
        filter_bar.setObjectName("Card")
        filter_layout = QHBoxLayout(filter_bar)
        filter_layout.setSpacing(24)
        self._filter_market = QComboBox()
        self._filter_market.addItem(self._("screener.filters.market_all"), None)
        self._filter_market.addItem("JP", "JP")
        self._filter_market.addItem("US", "US")
        self._filter_market.currentIndexChanged.connect(self._refresh_filters)

        self._filter_lockup = QComboBox()
        self._filter_lockup.addItem(self._("screener.filters.lockup_any"), None)
        self._filter_lockup.addItem(self._("screener.filters.lockup_180"), (180, None))
        self._filter_lockup.addItem(self._("screener.filters.lockup_90"), (90, None))
        self._filter_lockup.addItem(self._("screener.filters.lockup_zero"), (0, 0))
        self._filter_lockup.currentIndexChanged.connect(self._refresh_filters)

        self._filter_or = QComboBox()
        self._filter_or.addItem(self._("screener.filters.or_any"), None)
        self._filter_or.addItem(self._("screener.filters.or_30"), 0.3)
        self._filter_or.addItem(self._("screener.filters.or_40"), 0.4)
        self._filter_or.currentIndexChanged.connect(self._refresh_filters)

        self._filter_name = QLineEdit()
        self._filter_name.setPlaceholderText(self._("screener.filters.search"))
        self._filter_name.textChanged.connect(self._refresh_filters)

        filter_layout.addWidget(self._filter_market)
        filter_layout.addWidget(self._filter_lockup)
        filter_layout.addWidget(self._filter_or)
        filter_layout.addWidget(self._filter_name)
        filter_layout.addStretch(1)
        layout.addWidget(filter_bar)

        table = QTableView()
        self._screener_table = table
        model = self._build_screener_model()
        table.setModel(model)
        table.setSelectionBehavior(QTableView.SelectRows)
        table.setSelectionMode(QTableView.SingleSelection)
        table.setSortingEnabled(True)
        header = table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSortIndicatorShown(True)
        header.setSectionsClickable(True)
        header.setSortIndicator(0, Qt.AscendingOrder)
        self._connect_screener_selection()
        if model.rowCount() > 0:
            table.selectRow(0)
        layout.addWidget(table, 1)

        return widget

    def _build_screener_model(self) -> QStandardItemModel:
        headers = [
            "銘柄",
            "市場",
            "上場日",
            "吸収額 (億円)",
            "OR",
            "ロックアップ (日)",
            "初値上昇率",
            "当たり本数",
        ]
        records = self._filter_records(self._fetch_ipo_rows(limit=500))
        self._screener_records = records

        model = QStandardItemModel(len(records), len(headers))
        model.setHorizontalHeaderLabels(headers)

        for row_idx, row in enumerate(records):
            values = [
                self._format_name(row["name"], row["ticker"]),
                row["market"] or row["country"],
                row["ipo_date"],
                self._format_number(row["gross_proceeds"], suffix="", decimals=1),
                self._format_percent(row["or_ratio"], signed=False),
                self._format_lockup(row["lockup_term_days"]),
                self._format_percent(row["gap"], signed=True),
                self._format_shares(row["shares_offered"]),
            ]
            for col_idx, value in enumerate(values):
                item = QStandardItem(value)
                alignment = Qt.AlignCenter if col_idx >= 3 else Qt.AlignVCenter | Qt.AlignLeft
                item.setTextAlignment(alignment)
                item.setData(row, Qt.UserRole)
                model.setItem(row_idx, col_idx, item)
        return model

    def _fetch_ipo_rows(self, *, limit: int) -> List[dict]:
        db_path = self._config.data.db_path
        query = (
            "SELECT id, name, ticker, country, market, ipo_date, gross_proceeds, or_ratio, "
            "lockup_term_days, lockup_condition, gap, shares_offered, offer_price, first_price, "
            "price_range_low, price_range_high, lead_mgr, source_url "
            "FROM ipo_issue ORDER BY ipo_date DESC LIMIT ?"
        )
        with get_connection(db_path, readonly=True) as connection:
            connection.row_factory = None
            cursor = connection.execute(query, (limit,))
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def _connect_screener_selection(self) -> None:
        if not self._screener_table:
            return
        selection_model = self._screener_table.selectionModel()
        if selection_model is None:
            return
        previous = getattr(self, "_screener_selection_model", None)
        if previous is selection_model:
            return
        if previous is not None:
            try:
                previous.currentRowChanged.disconnect(self._on_screener_selection)
            except TypeError:
                pass
        selection_model.currentRowChanged.connect(self._on_screener_selection)
        self._screener_selection_model = selection_model

    def _on_screener_selection(self, current, _previous) -> None:
        if not current or not current.isValid():
            self._update_detail_panel(None)
            return
        index = current.siblingAtColumn(0)
        record = index.data(Qt.UserRole)
        if isinstance(record, dict):
            self._current_detail_record = record
            self._update_detail_panel(record)
        else:
            self._update_detail_panel(None)

    @staticmethod
    def _format_name(name: str, ticker: str | None) -> str:
        return f"{name} ({ticker})" if ticker else name

    @staticmethod
    def _format_number(value: float | None, *, suffix: str = "", decimals: int = 0) -> str:
        if value is None:
            return "-"
        if isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                return value
        if isinstance(value, str):
            cleaned = value.replace(",", "").replace("円", "").strip()
            try:
                value = float(cleaned)
            except ValueError:
                return value
        return f"{value:.{decimals}f}{suffix}"

    @staticmethod
    def _format_percent(value: float | None, *, signed: bool) -> str:
        if value is None:
            return "-"
        percent = value * 100
        fmt = "{:+.1f}%" if signed else "{:.1f}%"
        return fmt.format(percent)

    @staticmethod
    def _format_lockup(value: int | None) -> str:
        if value is None or value <= 0:
            return "-"
        return f"{value}日"

    @staticmethod
    def _format_shares(value: int | None) -> str:
        if not value:
            return "-"
        return f"{value:,}"

    def _refresh_screener_model(self) -> None:
        if not self._screener_table:
            return
        model = self._build_screener_model()
        self._screener_table.setModel(model)
        self._screener_table.horizontalHeader().setStretchLastSection(True)
        self._screener_table.setSortingEnabled(True)
        self._connect_screener_selection()
        if model.rowCount() > 0:
            self._screener_table.selectRow(0)
            first_index = model.index(0, 0)
            self._on_screener_selection(first_index, None)
        else:
            self._update_detail_panel(None)

    def _filter_records(self, records: List[dict]) -> List[dict]:
        market_value = self._filter_market.currentData() if self._filter_market else None
        lockup_value = self._filter_lockup.currentData() if self._filter_lockup else None
        or_threshold = self._filter_or.currentData() if self._filter_or else None
        query = (
            self._filter_name.text().strip().lower()
            if self._filter_name and self._filter_name.text()
            else ""
        )

        filtered: List[dict] = []
        for row in records:
            if market_value and row.get("country") != market_value:
                continue
            if lockup_value:
                min_days, max_days = lockup_value
                value = row.get("lockup_term_days")
                if value is None:
                    continue
                if max_days is None and value < min_days:
                    continue
                if max_days is not None and value != max_days:
                    continue
            if or_threshold is not None:
                value = row.get("or_ratio")
                if value is None or value > or_threshold:
                    continue
            if query:
                name = (row.get("name") or "").lower()
                ticker = (row.get("ticker") or "").lower()
                if query not in name and query not in ticker:
                    continue
            filtered.append(row)
        return filtered

    def _refresh_filters(self) -> None:
        if self._screener_table is None:
            return
        self._refresh_screener_model()

    def _load_dashboard_cards(self) -> List[DashboardCard]:
        db_path = self._config.data.db_path
        today_iso = dt.date.today().isoformat()
        today_counts = {"JP": 0, "US": 0}
        lockup_count = 0
        risky_count = 0
        with get_connection(db_path, readonly=True) as connection:
            for row in connection.execute(
                "SELECT country, COUNT(*) AS cnt FROM ipo_issue WHERE ipo_date = ? GROUP BY country",
                (today_iso,),
            ):
                today_counts[row["country"]] = row["cnt"]

            lockup_row = connection.execute(
                "SELECT COUNT(*) AS cnt FROM ipo_issue WHERE lockup_term_days >= 180 AND ipo_date >= ?",
                (today_iso,),
            ).fetchone()
            if lockup_row:
                lockup_count = lockup_row["cnt"]

            risky_row = connection.execute(
                "SELECT COUNT(*) AS cnt FROM ipo_issue WHERE or_ratio IS NOT NULL AND or_ratio >= 0.4 AND ipo_date >= ?",
                (today_iso,),
            ).fetchone()
            if risky_row:
                risky_count = risky_row["cnt"]

        total_today = sum(today_counts.values())
        snapshot = self._load_market_snapshot()
        if snapshot:
            jp_ret = self._format_percent(snapshot.get("jp_index_ret_w"), signed=True)
            us_ret = self._format_percent(snapshot.get("us_index_ret_w"), signed=True)
            vix = snapshot.get("vix")
            status = self._("dashboard.card.market.value", jp=jp_ret)
            subtitle = self._(
                "dashboard.card.market.subtitle",
                us=us_ret,
                vix=f"{vix:.1f}" if isinstance(vix, (int, float)) else "-",
            )
        else:
            status = self._("dashboard.card.market.value_missing")
            subtitle = self._("dashboard.card.market.subtitle_missing")

        return [
            DashboardCard(
                title=self._("dashboard.card.today.title"),
                value=self._("dashboard.card.today.value", total=total_today),
                subtitle=self._(
                    "dashboard.card.today.subtitle",
                    jp=today_counts.get("JP", 0),
                    us=today_counts.get("US", 0),
                ),
            ),
            DashboardCard(
                title=self._("dashboard.card.lockup.title"),
                value=self._("dashboard.card.lockup.value", count=lockup_count),
                subtitle=self._("dashboard.card.lockup.subtitle", risky=risky_count),
            ),
            DashboardCard(
                title=self._("dashboard.card.market.title"),
                value=status,
                subtitle=subtitle,
            ),
        ]

    def _refresh_dashboard(self) -> None:
        cards = self._load_dashboard_cards()
        self._update_dashboard_cards(cards)
        warnings = self._load_warning_items()
        self._update_warning_section(warnings)
        snapshot = self._load_market_snapshot()
        self._update_market_summary(snapshot)

    def _update_dashboard_cards(self, cards: List[DashboardCard]) -> None:
        if not self._dashboard_card_refs:
            return
        for card, refs in zip(cards, self._dashboard_card_refs):
            refs["title"].setText(card.title)
            refs["value"].setText(card.value)
            refs["subtitle"].setText(card.subtitle)

    def _load_warning_items(self) -> List[str]:
        db_path = self._config.data.db_path
        today_iso = dt.date.today().isoformat()
        warnings: List[str] = []
        with get_connection(db_path, readonly=True) as connection:
            missing_rows = connection.execute(
                "SELECT name, ipo_date FROM ipo_issue WHERE first_price IS NULL AND ipo_date <= ? ORDER BY ipo_date DESC LIMIT 3",
                (today_iso,),
            ).fetchall()
            for row in missing_rows:
                warnings.append(
                    self._(
                        "dashboard.warning.missing_first_price",
                        name=row["name"],
                        date=row["ipo_date"],
                    )
                )

            crowded_rows = connection.execute(
                "SELECT ipo_date, COUNT(*) AS cnt FROM ipo_issue WHERE ipo_date >= ? GROUP BY ipo_date HAVING cnt >= 3 ORDER BY ipo_date ASC LIMIT 2",
                (today_iso,),
            ).fetchall()
            for row in crowded_rows:
                warnings.append(
                    self._(
                        "dashboard.warning.busy_day",
                        date=row["ipo_date"],
                        count=row["cnt"],
                    )
                )

        if not warnings:
            warnings.append(self._("dashboard.warning.none"))
        return warnings

    def _update_warning_section(self, warnings: List[str]) -> None:
        if not self._warning_layout:
            return
        while self._warning_layout.count():
            item = self._warning_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for message in warnings:
            label = QLabel(f"• {message}")
            label.setObjectName("Subheading")
            self._warning_layout.addWidget(label)

    def _load_market_snapshot(self) -> dict | None:
        db_path = self._config.data.db_path
        with get_connection(db_path, readonly=True) as connection:
            row = connection.execute(
                "SELECT date, jp_index_ret_w, us_index_ret_w, vix, jp_realized_vol_20d FROM market_factors ORDER BY date DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return {
            "date": row["date"],
            "jp_index_ret_w": row["jp_index_ret_w"],
            "us_index_ret_w": row["us_index_ret_w"],
            "vix": row["vix"],
            "jp_realized_vol_20d": row["jp_realized_vol_20d"],
        }

    def _update_market_summary(self, snapshot: dict | None) -> None:
        if not self._market_summary_labels:
            return
        if not snapshot:
            text = self._("dashboard.market.no_data")
            for label in self._market_summary_labels.values():
                label.setText(text)
            return

        jp_line = self._(
            "dashboard.market.jp_line",
            value=self._format_percent(snapshot.get("jp_index_ret_w"), signed=True),
        )
        us_line = self._(
            "dashboard.market.us_line",
            value=self._format_percent(snapshot.get("us_index_ret_w"), signed=True),
        )
        vol_value = snapshot.get("jp_realized_vol_20d")
        vol_text = f"{vol_value:.1f}" if isinstance(vol_value, (int, float)) else "-"
        vix_value = snapshot.get("vix")
        vix_text = f"{vix_value:.1f}" if isinstance(vix_value, (int, float)) else "-"
        vol_line = self._("dashboard.market.vol_line", vol=vol_text, vix=vix_text)

        self._market_summary_labels["jp"].setText(jp_line)
        self._market_summary_labels["us"].setText(us_line)
        self._market_summary_labels["vol"].setText(vol_line)

    # Detail
    def _build_detail_tab(self) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)

        left_panel = QFrame()
        left_panel.setObjectName("Card")
        left_panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setSpacing(12)
        left_layout.addWidget(self._section_title(self._("detail.section.summary")))

        detail_fields = [
            ("name", "detail.field.name"),
            ("ticker", "detail.field.ticker"),
            ("market", "detail.field.market"),
            ("ipo_date", "detail.field.ipo_date"),
            ("lead_mgr", "detail.field.lead_mgr"),
            ("offer_price", "detail.field.offer_price"),
            ("first_price", "detail.field.first_price"),
            ("price_range", "detail.field.price_range"),
            ("gross_proceeds", "detail.field.gross_proceeds"),
            ("or_ratio", "detail.field.or_ratio"),
            ("lockup", "detail.field.lockup"),
            ("source_url", "detail.field.source_url"),
        ]

        form_layout = QFormLayout()
        form_layout.setSpacing(8)
        self._detail_labels.clear()
        for key, label_key in detail_fields:
            label_widget = QLabel(self._(label_key))
            label_widget.setObjectName("Subheading")
            value_label = QLabel("-")
            value_label.setObjectName("Body")
            form_layout.addRow(label_widget, value_label)
            self._detail_labels[key] = value_label
        left_layout.addLayout(form_layout)
        left_layout.addStretch(1)

        right_panel = QFrame()
        right_panel.setObjectName("Card")
        right_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_layout = QVBoxLayout(right_panel)
        right_layout.setSpacing(12)
        right_layout.addWidget(self._section_title(self._("detail.section.price")))

        chart_container = QFrame()
        chart_container.setObjectName("ChartContainer")
        chart_layout = QVBoxLayout(chart_container)
        chart_layout.setContentsMargins(0, 0, 0, 0)
        chart_layout.setSpacing(6)
        date_axis = DateAxisItem()
        self._price_chart = pg.PlotWidget(axisItems={"bottom": date_axis})
        self._price_chart.setBackground("#1e1f29")
        self._price_chart.showGrid(x=True, y=True, alpha=0.08)
        self._price_chart.setLabel("left", self._("detail.chart.price_label"))
        self._price_chart.setLabel("bottom", self._("detail.chart.date_label"))
        self._price_chart.getAxis("bottom").setTickFont(self.font())
        self._price_chart.getAxis("left").setTickFont(self.font())
        self._price_plot = self._price_chart.plot(pen=pg.mkPen("#6fa8dc", width=2))
        self._price_empty_label = QLabel(self._("detail.chart.no_data"))
        self._price_empty_label.setAlignment(Qt.AlignCenter)
        chart_layout.addWidget(self._price_empty_label)
        chart_layout.addWidget(self._price_chart, 1)
        self._price_chart.hide()
        right_layout.addWidget(chart_container, 1)

        comparison_section = QFrame()
        comparison_section.setObjectName("Card")
        comparison_layout = QFormLayout(comparison_section)
        comparison_layout.setSpacing(6)
        self._comparison_labels.clear()
        comparison_fields = [
            ("avg_return", "detail.comparison.avg_return"),
            ("median_return", "detail.comparison.median_return"),
            ("sample_count", "detail.comparison.sample_count"),
        ]
        for key, label_key in comparison_fields:
            label_widget = QLabel(self._(label_key))
            label_widget.setObjectName("Subheading")
            value_label = QLabel("-")
            value_label.setObjectName("Body")
            comparison_layout.addRow(label_widget, value_label)
            self._comparison_labels[key] = value_label
        right_layout.addWidget(comparison_section)

        price_form = QFormLayout()
        price_form.setSpacing(8)
        self._detail_price_labels.clear()
        price_fields = [
            ("latest_close", "detail.price.latest_close"),
            ("latest_volume", "detail.price.latest_volume"),
            ("coverage", "detail.price.coverage"),
        ]
        for key, label_key in price_fields:
            label_widget = QLabel(self._(label_key))
            label_widget.setObjectName("Subheading")
            value_label = QLabel("-")
            value_label.setObjectName("Body")
            price_form.addRow(label_widget, value_label)
            self._detail_price_labels[key] = value_label
        right_layout.addLayout(price_form)
        layout.addWidget(left_panel)
        layout.addWidget(right_panel, 1)

        return widget

    def _update_detail_panel(self, record: dict | None) -> None:
        if not self._detail_labels:
            return
        def set_text(key: str, value: str) -> None:
            label = self._detail_labels.get(key)
            if label:
                label.setText(value)

        if not record:
            for label in self._detail_labels.values():
                label.setText("-")
            for label in self._detail_price_labels.values():
                label.setText("-")
            for label in self._comparison_labels.values():
                label.setText("-")
            self._update_price_chart([])
            return

        set_text("name", record.get("name", "-"))
        set_text("ticker", record.get("ticker") or "-")
        set_text("market", record.get("market") or record.get("country", "-"))
        set_text("ipo_date", record.get("ipo_date") or "-")
        set_text("lead_mgr", record.get("lead_mgr") or "-")
        set_text("offer_price", self._format_number(record.get("offer_price"), decimals=1))
        set_text("first_price", self._format_number(record.get("first_price"), decimals=1))

        low = record.get("price_range_low")
        high = record.get("price_range_high")
        if low is not None and high is not None:
            price_range = f"{self._format_number(low, decimals=0)} ~ {self._format_number(high, decimals=0)}"
        elif low is not None:
            price_range = self._format_number(low, decimals=0)
        elif high is not None:
            price_range = self._format_number(high, decimals=0)
        else:
            price_range = "-"
        set_text("price_range", price_range)

        set_text("gross_proceeds", self._format_number(record.get("gross_proceeds"), decimals=1))
        set_text("or_ratio", self._format_percent(record.get("or_ratio"), signed=False))

        lockup_days = record.get("lockup_term_days")
        lockup_text = self._format_lockup(lockup_days)
        lockup_condition = record.get("lockup_condition")
        if lockup_condition:
            lockup_text = (
                f"{lockup_text} ({lockup_condition})" if lockup_text != "-" else lockup_condition
            )
        set_text("lockup", lockup_text)

        source_url = record.get("source_url") or "-"
        set_text("source_url", source_url)

        price_snapshot = self._load_price_snapshot(record.get("country"), record.get("ticker"))
        if price_snapshot and self._detail_price_labels:
            latest_close = self._format_number(price_snapshot.get("close"), decimals=1)
            latest_volume = (
                f"{int(price_snapshot.get('volume')):,}"
                if price_snapshot.get("volume") is not None
                else "-"
            )
            coverage = price_snapshot.get("coverage") or "-"
            self._detail_price_labels["latest_close"].setText(latest_close)
            self._detail_price_labels["latest_volume"].setText(latest_volume)
            self._detail_price_labels["coverage"].setText(coverage)
        else:
            for label in self._detail_price_labels.values():
                label.setText("-")

        series = self._load_price_series(record.get("country"), record.get("ticker"))
        self._update_price_chart(series)

        comparison = self._load_comparison_stats(record)
        if comparison and self._comparison_labels:
            self._comparison_labels["avg_return"].setText(
                self._format_percent(comparison.get("avg_return"), signed=True)
            )
            self._comparison_labels["median_return"].setText(
                self._format_percent(comparison.get("median_return"), signed=True)
            )
            self._comparison_labels["sample_count"].setText(str(comparison.get("sample_count", 0)))
        else:
            for label in self._comparison_labels.values():
                label.setText("-")

    def _load_price_snapshot(self, country: str | None, ticker: str | None) -> dict | None:
        if not country or not ticker:
            return None
        db_path = self._config.data.db_path
        with get_connection(db_path, readonly=True) as connection:
            latest = connection.execute(
                "SELECT date, close, volume FROM prices WHERE country = ? AND ticker = ? ORDER BY date DESC LIMIT 1",
                (country, ticker),
            ).fetchone()
            if not latest:
                return None
            coverage = connection.execute(
                "SELECT MIN(date) AS start_date, MAX(date) AS end_date, COUNT(*) AS rows FROM prices WHERE country = ? AND ticker = ?",
                (country, ticker),
            ).fetchone()
        start_date = coverage["start_date"] if coverage else None
        end_date = coverage["end_date"] if coverage else None
        rows = coverage["rows"] if coverage else None
        coverage_text = "-"
        if start_date and end_date and rows is not None:
            coverage_text = self._(
                "detail.price.coverage_value",
                start=start_date,
                end=end_date,
                rows=rows,
            )
        return {
            "date": latest["date"],
            "close": latest["close"],
            "volume": latest["volume"],
            "coverage": coverage_text,
        }

    def _load_price_series(
        self, country: Optional[str], ticker: Optional[str]
    ) -> List[tuple[dt.date, float]]:
        if not country or not ticker:
            return []
        db_path = self._config.data.db_path
        with get_connection(db_path, readonly=True) as connection:
            rows = connection.execute(
                "SELECT date, close FROM prices WHERE country = ? AND ticker = ? ORDER BY date ASC",
                (country, ticker),
            ).fetchall()
        series: List[tuple[dt.date, float]] = []
        for row in rows:
            try:
                price = float(row["close"])
                date_value = dt.date.fromisoformat(row["date"])
            except (TypeError, ValueError):
                continue
            series.append((date_value, price))
        return series

    def _update_price_chart(self, series: List[tuple[dt.date, float]]) -> None:
        if not self._price_chart or self._price_plot is None:
            return
        if not series:
            self._price_plot.setData([], [])
            if self._price_chart:
                self._price_chart.hide()
            if self._price_empty_label:
                self._price_empty_label.show()
            return
        x_values = [dt.datetime.combine(item[0], dt.time()).timestamp() for item in series]
        y_values = [item[1] for item in series]
        self._price_plot.setData(x=x_values, y=y_values)
        if self._price_chart:
            self._price_chart.enableAutoRange(axis='xy', enable=True)
        if self._price_empty_label:
            self._price_empty_label.hide()
        if self._price_chart:
            self._price_chart.show()

    def _load_comparison_stats(self, record: dict | None) -> Optional[dict]:
        if not record:
            return None
        country = record.get("country")
        if not country:
            return None
        db_path = self._config.data.db_path
        issue_id = record.get("id")
        query = (
            "SELECT gap FROM ipo_issue WHERE country = ? AND gap IS NOT NULL"
        )
        params = [country]
        if issue_id:
            query += " ORDER BY ABS(julianday(ipo_date) - (SELECT julianday(ipo_date) FROM ipo_issue WHERE id = ?)) ASC LIMIT 50"
            params.append(issue_id)
        else:
            query += " ORDER BY ipo_date DESC LIMIT 100"

        with get_connection(db_path, readonly=True) as connection:
            rows = connection.execute(query, params).fetchall()

        gaps = [row["gap"] for row in rows if row["gap"] is not None]
        if not gaps:
            return None
        avg_return = sum(gaps) / len(gaps)
        sorted_gaps = sorted(gaps)
        mid = len(sorted_gaps) // 2
        if len(sorted_gaps) % 2:
            median = sorted_gaps[mid]
        else:
            median = (sorted_gaps[mid - 1] + sorted_gaps[mid]) / 2
        return {
            "avg_return": avg_return,
            "median_return": median,
            "sample_count": len(gaps),
        }

    # Backtest
    def _build_backtest_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        layout.addWidget(self._section_title(self._("backtest.section.settings")))

        control_panel = QFrame()
        control_panel.setObjectName("Card")
        control_layout = QVBoxLayout(control_panel)
        control_layout.setSpacing(12)
        control_layout.addWidget(QLabel(self._("backtest.strategy")))
        control_layout.addWidget(QLabel(self._("backtest.filters")))
        control_layout.addWidget(QLabel(self._("backtest.metrics")))
        run_button = QPushButton(self._("buttons.run_simulation"))
        run_button.clicked.connect(self.handle_backtest_run)
        control_layout.addWidget(run_button)
        layout.addWidget(control_panel)

        result_panel = QFrame()
        result_panel.setObjectName("Card")
        result_layout = QVBoxLayout(result_panel)
        result_layout.setSpacing(12)
        result_layout.addWidget(self._section_title(self._("backtest.section.results")))
        self._backtest_labels.clear()
        result_fields = [
            ("avg_return", "backtest.results.avg_return"),
            ("win_rate", "backtest.results.win_rate"),
            ("max_drawdown", "backtest.results.max_drawdown"),
            ("sample_size", "backtest.results.sample_size"),
        ]
        for key, label_key in result_fields:
            label = QLabel(self._(label_key, value="-"))
            label.setObjectName("Subheading")
            result_layout.addWidget(label)
            self._backtest_labels[key] = label
        layout.addWidget(result_panel, 1)

        layout.addStretch(1)
        return widget

    def _refresh_backtest_summary(self) -> None:
        if not self._backtest_labels:
            return
        metrics = self._load_latest_backtest_metrics()
        if not metrics:
            result = self._backtest_service.run(
                horizon_days=self._config.data.default_horizon,
                filters={},
            )
            metrics = {
                **result.metrics,
                "sample_size": result.sample_size,
            }
        self._update_backtest_labels(metrics)

    def handle_backtest_run(self) -> None:
        filters: dict[str, str] = {}
        if self._current_detail_record:
            issue_id = self._current_detail_record.get("id")
            if issue_id:
                filters["issue_id"] = str(issue_id)
            country = self._current_detail_record.get("country")
            if country:
                filters.setdefault("country", country)
        result = self._backtest_service.run(
            horizon_days=self._config.data.default_horizon,
            filters=filters,
        )
        metrics = {
            **result.metrics,
            "sample_size": result.sample_size,
        }
        if result.sample_size == 0:
            QMessageBox.information(
                self,
                self._("messages.backtest.title"),
                self._("messages.backtest.empty"),
            )
            return
        self._update_backtest_labels(metrics)
        message_lines = [
            self._(
                "backtest.results.avg_return",
                value=self._format_percent(metrics.get("avg_return"), signed=True),
            ),
            self._(
                "backtest.results.win_rate",
                value=self._format_percent(metrics.get("win_rate"), signed=False),
            ),
            self._(
                "backtest.results.max_drawdown",
                value=self._format_percent(metrics.get("max_drawdown"), signed=True),
            ),
            self._(
                "backtest.results.sample_size",
                value=metrics.get("sample_size", 0),
            ),
        ]
        QMessageBox.information(
            self,
            self._("messages.backtest.title"),
            "\n".join(message_lines),
        )

    def _update_backtest_labels(self, metrics: dict) -> None:
        avg_return = self._format_percent(metrics.get("avg_return"), signed=True)
        win_rate = self._format_percent(metrics.get("win_rate"), signed=False)
        max_drawdown = self._format_percent(metrics.get("max_drawdown"), signed=True)
        count = metrics.get("sample_size", 0)

        self._backtest_labels["avg_return"].setText(
            self._("backtest.results.avg_return", value=avg_return)
        )
        self._backtest_labels["win_rate"].setText(
            self._("backtest.results.win_rate", value=win_rate)
        )
        self._backtest_labels["max_drawdown"].setText(
            self._("backtest.results.max_drawdown", value=max_drawdown)
        )
        self._backtest_labels["sample_size"].setText(
            self._("backtest.results.sample_size", value=count)
        )

    def _load_latest_backtest_metrics(self) -> Optional[dict]:
        db_path = self._config.data.db_path
        with get_connection(db_path, readonly=True) as connection:
            row = connection.execute(
                "SELECT metrics_json FROM backtests ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        try:
            data = json.loads(row["metrics_json"])
        except (TypeError, json.JSONDecodeError):
            return None
        metrics = data.get("metrics", {})
        metrics["sample_size"] = data.get("sample_size", 0)
        return metrics

    def handle_update(self) -> None:
        if self._update_thread and self._update_thread.isRunning():
            QMessageBox.information(
                self,
                self._("messages.update_failed.title"),
                self._("messages.update.already_running"),
            )
            return

        self._set_update_state(True, self._("messages.update.running"))

        self._update_thread = QThread(self)
        self._update_worker = UpdateWorker(self._config)
        self._update_worker.moveToThread(self._update_thread)

        self._update_thread.started.connect(self._update_worker.run)
        self._update_worker.progress.connect(self._handle_update_progress)
        self._update_worker.finished.connect(self._handle_update_finished)
        self._update_worker.finished.connect(self._update_thread.quit)
        self._update_worker.finished.connect(self._update_worker.deleteLater)
        self._update_worker.failed.connect(self._handle_update_failed)
        self._update_worker.failed.connect(self._update_thread.quit)
        self._update_worker.failed.connect(self._update_worker.deleteLater)
        self._update_thread.finished.connect(self._on_update_thread_finished)
        self._update_thread.start()

    def handle_export(self) -> None:
        if not self._screener_records:
            QMessageBox.information(
                self,
                self._("messages.export.title"),
                self._("messages.export.empty"),
            )
            return
        out_dir = self._config.export.out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = out_dir / f"ipo_screener_{timestamp}.csv"

        fieldnames = list(self._screener_records[0].keys())
        with file_path.open("w", newline="", encoding=self._config.export.csv_encoding) as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for row in self._screener_records:
                writer.writerow(row)

        QMessageBox.information(
            self,
            self._("messages.export.title"),
            self._("messages.export.success", path=str(file_path)),
        )

    def _handle_update_progress(self, code: str) -> None:
        message = self._("messages.update.running") if code == "start" else code
        self._set_update_state(True, message)

    def _handle_update_finished(self, summary) -> None:  # pragma: no cover - Qt slot
        lines = "\n".join(summary.as_lines()) if hasattr(summary, "as_lines") else str(summary)
        self._set_update_state(False, self._("messages.update.success_brief"))
        QMessageBox.information(self, self._("messages.update_success.title"), lines)
        self._refresh_screener_model()
        self._refresh_dashboard()
        self._refresh_backtest_summary()

    def _handle_update_failed(self, error: str) -> None:  # pragma: no cover - Qt slot
        self._set_update_state(False, self._("messages.update.failed_brief"))
        QMessageBox.critical(self, self._("messages.update_failed.title"), error)

    def _on_update_thread_finished(self) -> None:
        QApplication.restoreOverrideCursor()
        self._update_thread = None
        self._update_worker = None


def launch() -> None:
    """Entry point to run the mock UI."""
    import sys

    app = QApplication.instance() or QApplication(sys.argv)
    style.apply_global_palette(app)
    app.setStyleSheet(style.GLOBAL_QSS)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
