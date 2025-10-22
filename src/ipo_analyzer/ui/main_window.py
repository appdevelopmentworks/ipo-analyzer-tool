"""Main window mockup for IPO Analyzer PySide6 application."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QMessageBox,
)

from . import style
from ..config import load_config
from ..database import get_connection
from ..etl.update import run_update


@dataclass
class DashboardCard:
    title: str
    subtitle: str
    value: str


def _card_widget(card: DashboardCard) -> QFrame:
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
    return frame


def _section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Heading")
    return label


class MainWindow(QMainWindow):
    """Top-level window containing the primary tabs required by the MVP."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("IPOセカンダリー分析ツール (モックアップ)")
        self.resize(1280, 800)

        self._config = load_config()
        self._screener_table: QTableView | None = None

        tab_widget = QTabWidget()
        tab_widget.addTab(self._build_dashboard_tab(), "ダッシュボード")
        tab_widget.addTab(self._build_screener_tab(), "スクリーナー")
        tab_widget.addTab(self._build_detail_tab(), "詳細")
        tab_widget.addTab(self._build_backtest_tab(), "バックテスト")

        self.setCentralWidget(tab_widget)

    # Dashboard
    def _build_dashboard_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)

        header_layout = QHBoxLayout()
        header_title = _section_title("本日の状況")
        header_layout.addWidget(header_title)
        header_layout.addStretch(1)
        update_button = QPushButton("データ更新")
        update_button.setFixedWidth(140)
        update_button.clicked.connect(self.handle_update)
        header_layout.addWidget(update_button)
        layout.addLayout(header_layout)

        cards = [
            DashboardCard("本日上場", "BB締切: 2件 / 注意: 同日複数", "3件"),
            DashboardCard("注目ロックアップ", "180日以上: 4件", "堅牢"),
            DashboardCard("市場環境", "TOPIX週次 +0.8% / VIX 16.2", "良好"),
        ]

        card_grid = QGridLayout()
        card_grid.setSpacing(18)
        for idx, card in enumerate(cards):
            card_grid.addWidget(_card_widget(card), 0, idx)
        layout.addLayout(card_grid)

        warning_section = QFrame()
        warning_section.setObjectName("Card")
        warning_layout = QVBoxLayout(warning_section)
        warning_layout.setSpacing(12)
        warning_title = QLabel("警告・リマインダー")
        warning_title.setObjectName("Subheading")
        warning_layout.addWidget(warning_title)
        warning_items = [
            "大型調達 (US) : ACME TECH - ロックアップ緩和あり",
            "複数同日上場 (JP) : 3件 — 初値ボラティリティ注意",
            "価格データ遅延: HNY SOLUTIONS (初値未取得)",
        ]
        for item in warning_items:
            warning_label = QLabel(f"• {item}")
            warning_label.setObjectName("Subheading")
            warning_layout.addWidget(warning_label)
        layout.addWidget(warning_section)

        market_section = QFrame()
        market_section.setObjectName("Card")
        market_layout = QVBoxLayout(market_section)
        market_layout.setSpacing(12)
        market_layout.addWidget(_section_title("市場サマリー"))
        market_layout.addWidget(QLabel("TOPIX週次: +0.8% / 先週比 +0.3%"))
        market_layout.addWidget(QLabel("NASDAQ週次: +1.4% / VIX: 16.2"))
        market_layout.addWidget(QLabel("日経225 20日実現ボラ: 18.5"))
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
        header_layout.addWidget(_section_title("候補一覧"))
        header_layout.addStretch(1)
        export_button = QPushButton("CSVエクスポート")
        export_button.setFixedWidth(160)
        header_layout.addWidget(export_button)
        layout.addLayout(header_layout)

        filter_bar = QFrame()
        filter_bar.setObjectName("Card")
        filter_layout = QHBoxLayout(filter_bar)
        filter_layout.setSpacing(24)
        filter_layout.addWidget(QLabel("市場: JP + US"))
        filter_layout.addWidget(QLabel("ロックアップ: 180日以上"))
        filter_layout.addWidget(QLabel("OR: 0.3 以下"))
        filter_layout.addStretch(1)
        filter_layout.addWidget(QPushButton("フィルター編集"))
        layout.addWidget(filter_bar)

        table = QTableView()
        self._screener_table = table
        model = self._build_screener_model()
        table.setModel(model)
        table.horizontalHeader().setStretchLastSection(True)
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
        records = self._fetch_ipo_rows(limit=200)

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
                model.setItem(row_idx, col_idx, item)
        return model

    def _fetch_ipo_rows(self, *, limit: int) -> List[dict]:
        db_path = self._config.data.db_path
        query = (
            "SELECT name, ticker, country, market, ipo_date, gross_proceeds, or_ratio, "
            "lockup_term_days, gap, shares_offered "
            "FROM ipo_issue ORDER BY ipo_date DESC LIMIT ?"
        )
        with get_connection(db_path, readonly=True) as connection:
            connection.row_factory = None
            cursor = connection.execute(query, (limit,))
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    @staticmethod
    def _format_name(name: str, ticker: str | None) -> str:
        return f"{name} ({ticker})" if ticker else name

    @staticmethod
    def _format_number(value: float | None, *, suffix: str = "", decimals: int = 0) -> str:
        if value is None:
            return "-"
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
        left_layout.addWidget(_section_title("銘柄サマリー"))
        left_layout.addWidget(QLabel("銘柄名: ACME TECH"))
        left_layout.addWidget(QLabel("ティッカー: ACME"))
        left_layout.addWidget(QLabel("リードマネージャー: Nomura / Morgan Stanley"))
        left_layout.addWidget(QLabel("ロックアップ: 180日 (VC比率 35%)"))
        left_layout.addWidget(QLabel("OR: 0.25 / 調達額: 620億円"))
        left_layout.addWidget(QLabel("上場日: 2025-10-21"))
        left_layout.addStretch(1)

        right_panel = QFrame()
        right_panel.setObjectName("Card")
        right_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_layout = QVBoxLayout(right_panel)
        right_layout.setSpacing(12)
        right_layout.addWidget(_section_title("価格チャート"))
        chart_placeholder = QLabel("チャート領域 (準備中)")
        chart_placeholder.setAlignment(Qt.AlignCenter)
        chart_placeholder.setStyleSheet(
            "border: 1px dashed #3c3c44; padding: 48px; color: #787d8c;"
        )
        right_layout.addWidget(chart_placeholder, 1)
        right_layout.addWidget(QLabel("同業比較: 平均20日リターン +4.8%"))
        layout.addWidget(left_panel)
        layout.addWidget(right_panel, 1)

        return widget

    # Backtest
    def _build_backtest_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        layout.addWidget(_section_title("シミュレーション設定"))

        control_panel = QFrame()
        control_panel.setObjectName("Card")
        control_layout = QVBoxLayout(control_panel)
        control_layout.setSpacing(12)
        control_layout.addWidget(QLabel("戦略: 初値買い → 20営業日保有"))
        control_layout.addWidget(QLabel("フィルター: JP / OR 0.3未満 / 2018-2025"))
        control_layout.addWidget(QLabel("指標: 平均リターン, 勝率, 最大ドローダウン"))
        control_layout.addWidget(QPushButton("シミュレーション実行"))
        layout.addWidget(control_panel)

        result_panel = QFrame()
        result_panel.setObjectName("Card")
        result_layout = QVBoxLayout(result_panel)
        result_layout.setSpacing(12)
        result_layout.addWidget(_section_title("結果サマリー"))
        result_layout.addWidget(QLabel("平均リターン: +6.2%"))
        result_layout.addWidget(QLabel("勝率: 62% / 最大ドローダウン: -12.4%"))
        result_layout.addWidget(QLabel("セクター別: テック +8.4%, ヘルスケア +3.1%"))
        result_layout.addWidget(QLabel("SHAP解析 (オプション): ロックアップ, OR が主要因"))
        layout.addWidget(result_panel, 1)

        layout.addStretch(1)
        return widget

    def handle_update(self) -> None:
        """Trigger the ETL update flow and show the result to the user."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            summary = run_update(self._config)
        except Exception as exc:  # pragma: no cover - depends on IO
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "更新失敗", str(exc))
            return

        QApplication.restoreOverrideCursor()
        lines = "\n".join(summary.as_lines())
        QMessageBox.information(self, "更新完了", lines)
        self._refresh_screener_model()


def launch() -> None:
    """Entry point to run the mock UI."""
    import sys

    app = QApplication.instance() or QApplication(sys.argv)
    style.apply_global_palette(app)
    app.setStyleSheet(style.GLOBAL_QSS)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
