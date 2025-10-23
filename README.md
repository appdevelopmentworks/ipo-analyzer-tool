# IPOセカンダリー分析ツール

PySide6製のデスクトップアプリケーションと、IPOデータを取得するETLパイプラインを備えた解析ツールです。日本市場・米国市場のIPO情報を収集し、価格推移・ロックアップ条件・ORなどを可視化できます。

## 動作環境
- Python 3.11 以上を推奨
- 仮想環境（venv など）での利用を推奨
- Windows / macOS / Linux いずれも対応

## セットアップ手順
1. 依存パッケージのインストール
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows の場合は .venv\Scripts\activate
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```
2. データベース初期化（必要に応じて）
   ```bash
   python init_db.py
   ```

## アプリの起動
以下のいずれかのコマンドで UI を起動できます。
```bash
python run_ui.py
```
または
```bash
python -m ipo_analyzer.app
```
起動後はメニューバーから言語の切り替えが可能です。

## データ更新（ETL 実行）
- アプリ内「データ更新」ボタンから非同期で実行可能です。
- CLI で実行する場合は以下。
  ```bash
  python run_etl_update.py
  ```

## テスト
pytest を利用して回帰テストを実行できます。
```bash
python -m pytest
```

## フォルダ構成概要
- `src/ipo_analyzer/` : アプリケーション本体および ETL モジュール
- `db/` : SQLite スキーマ定義とデータベース
- `docs/` : 仕様・設計ドキュメント
- `tests/` : pytest ベースのテストコード

## ライセンス
社内利用を前提とした私的プロジェクトです。外部公開する場合はライセンスを別途設定してください。
