# wellsteria-site CLAUDE.md

Wellsteria LLC のサイト（wellsteria.com）。GitHub Pages で、main ブランチのルートをそのまま配信する。

## 必ず守る

- **main に push した瞬間に公開される。** push する前にユーザーに確認する（外部への公開）。
- 公開してはいけないもの（道具・作業用の文書）は `_config.yml` の `exclude` に入れる。新しいフォルダを足したら、公開してよいものか確かめる。
- ページを足したり消したりしたら `sitemap.xml` も直す。
- ゲームの説明（遊び方・料金・機種・配信地域）は、公開中の版に合わせる。
  - 事実と禁止語の正本は allYear-santa の `docs/marketing/site_facts.toml`。サンタ募集中の版を出したら、先にそちらを直す。

## 機械判定（コミット時に自動）

有効化には `git config core.hooksPath .githooks` が要る。クローンし直したら設定し直す。

- **pre-commit**：`python3 tools/check_site.py` を走らせる。判定するのは次の5つ。
  - 内部リンク切れ
  - sitemap とページの食い違い
  - lang・title・description の欠け
  - 構造化データの JSON の誤り
  - ゲームの説明と site_facts.toml の食い違い（allYear-santa の `tools/site_check` を手元の HTML に対して走らせる）
- **commit-msg**：1行目を `<type>: <description>` の形式にする。

公開後の点検は、allYear-santa 側の週次のワークフロー（サイト点検）が続けて行う。
