---
name: palmimo-app
description: このリポジトリの Palmimo アプリ（Palmimo Portal から入れて動かすアプリ）を作る・直す・更新するときの手順。palmimo.toml・main.py・依存の追加・手元での実行・端末への反映（push とタグ）を扱う。
---

# Palmimo アプリの開発手順

このリポジトリは、Palmimo DevKit の管理画面 Palmimo Portal から入れて動かすアプリ。
人向けの説明（画面のスクリーンショット付き）は [README.md](../../../README.md)、
`palmimo.toml` の書き方の正本は [マニフェストの仕様](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/reference/app-manifest.md)。
このスキルは、エージェントが手を動かす部分の順序と、黙って壊れやすい点だけを持つ。

マニフェストのファイル名は、既定の `palmimo.toml` か、1 つのディレクトリに複数のアプリを置くときの `palmimo.<variant>.toml`。
以下で `palmimo.toml` と書いた箇所は、そのアプリのマニフェストに読み替える。`palmimo.toml` 以外にしたときは、Portal で入れるとき（「マニフェストファイル」の欄）と apps.palmimo.dev に登録するときに、そのファイル名を指定してもらう。

## 1. Python プロジェクトにする（`pyproject.toml` が無いときだけ）

```bash
uv init --app --python 3.13
uv add palmimo-sdk
```

- `--python 3.13` は DevKit に入っている Python の版。ほかの版にすると、Portal が初回のインストールでその版を取りに行き、時間がかかる。
- 依存は `uv add <package>` で足す。`pip install` は使わない（Portal は `uv.lock` どおりに入れるので、lock に載らない依存は端末に入らない）。

## 2. `palmimo.toml` を書く

項目と規則は仕様を読んでから書く。ここでは間違えやすい点だけ:

- `name` は英小文字・数字・ハイフン（先頭は英字、40 文字まで）。端末上の ID は入れたときに決まり、後で `name` を変えても変わらない。apps.palmimo.dev に登録したあとは、サイトのアプリ名も変わらない。名前を決める前に、ユーザーに確かめる。
- `command` は配列で書く（シェルを通さない）。`{param}` は `[params.*]` の値に置き換わる。ただし `bool` の `{param}` は値にならない: 要素の全体を `{param}` だけにし、true なら `flag` に置き換わり、false なら要素ごと消える（`"--x={verbose}"` のように混ぜると検証で落ちる）。
- サーボ・顔の表示は `motor_display`、カメラは `camera`、マイク・スピーカーは `audio` を `devices` に宣言する。宣言しないデバイスはアプリから開けない。
- API キーなどの秘密は `[params.*]` ではなく `[env.*]` に宣言する。値はユーザーが Portal の「環境変数」画面で入れる。値をリポジトリに書かない。

## 3. `main.py` を書く

- `palmimo_sdk` の使い方は [palmimo-devkit のドキュメント](https://github.com/Jizai-inc/palmimo-devkit/tree/main/doc)を読む。
- `[params.*]` の値は `command` 経由でコマンドライン引数として届く。`[env.*]` の値は環境変数として届く。
- 端末上のアプリ ID は環境変数 `PALMIMO_APP_ID` に入る（Portal の外で動かすと無い）。
- 標準出力・標準エラーは Portal の「ログ」画面にそのまま出る。

## 4. 手元で確かめる

`palmimo.toml` の `command` を、`{param}` に代表的な値を入れて `uv run` で動かす（Portal もアプリのディレクトリで `command` を `uv run` 経由で実行する）。`main.py` を直接動かすだけでは、`command` を変えたときの誤りを見逃す。

```bash
uv run python main.py --message "テスト" --repeat 2   # テンプレートの command の場合
```

- サーボを動かすコードは、手元に実機が無ければ動かさない。実機で動かすのはユーザーが Portal から起動するとき。

## 5. 端末と apps.palmimo.dev に反映する

push・タグはリポジトリの外に出る操作なので、実行する前にユーザーに確かめる。
次の 2 つは別々に決まっているので、分からなければ先にユーザーに聞く:

- 端末への入れ方: Portal の「見つける」から（apps.palmimo.dev の公開一覧）／GitHub URL から（追っているブランチ名、またはタグ）／zip で
- apps.palmimo.dev への登録: していない／タグで公開／ブランチで公開（追っているブランチ名）

### 5.1 コミットする

`pyproject.toml`・`uv.lock`・`.python-version` も含めてコミットする。`.venv/` はコミットしない。

### 5.2 端末に反映する

- **「見つける」から**: 端末はサイトに記録された版を追う。5.3 でサイトの版を進めたあと、ユーザーに Portal で「更新を確認」してもらう。Portal でブランチやタグを書き換えてもらわない（書き換えると公開一覧からの更新の対象から外れる）。
- **GitHub URL から（ブランチ）**: Portal が追っているブランチに、このコミットが入るように push する。作業ブランチに push しただけでは端末に更新は出ない。
- **GitHub URL から（タグ）**: 新しいタグを作って push する（5.3 とタグを共有してよい）。ユーザーには Portal で新しいタグに切り替えてもらう。
- **zip**: push しても端末は変わらない。リポジトリの直下で、コミットしたファイルだけの zip を作る。`palmimo.toml` がリポジトリの直下にない構成（サブディレクトリのアプリ）は zip で扱わず、GitHub URL から入れてもらう。

  ```bash
  git archive -o my-app.zip HEAD
  ```

Portal での操作はユーザーが画面で行う。README の該当する節を案内する:

- 初めて入れる: GitHub URL・zip なら README「2. DevKit へのインストール（アップロード）」。apps.palmimo.dev に公開したアプリを公開一覧から入れるなら、Portal の「アプリ › 見つける」でアプリを探して入れてもらう（GitHub URL から入れると公開一覧の版を追わない）
- 更新する: README「4. アップデート」。zip で入れたアプリは更新できず、削除して入れ直す（パラメータなどの設定は消えるので控えてもらう）

### 5.3 apps.palmimo.dev に反映する（登録しているときだけ）

端末への入れ方とは関係なく、サイトの公開方法で決まる。

- **タグで公開**: このコミットに新しいタグを作って push し、タグ名をユーザーに伝える。ユーザーにサイトの自分のアプリの管理画面で「タグを追加」してもらう。

  ```bash
  git tag v0.2.0
  git push origin v0.2.0
  ```

- **ブランチで公開**: 公開しているブランチにこのコミットが入るように push する。GitHub からの通知でサイトが新しい版を記録する。反映されなければ、管理画面の「GitHub と同期」を押してもらう。

## 黙って壊れる点

- アプリのディレクトリにシンボリックリンクを置かない。Portal は、git から入れるアプリにシンボリックリンクが 1 つでもあると入れない。スキルを入れるツール（`npx skills add` など）が張るリンクも含む。
- `uv.lock` を更新したらコミットする。古い lock のままだと、手元で動いても端末では依存が足りない。
- `palmimo.toml` の場所（サブディレクトリ）とファイル名は動かさない。端末と apps.palmimo.dev は入れた・登録したときの場所を覚えていて、動かすと更新・版の追加で見つけられなくなる。動かす必要があるときは先にユーザーに確かめる（端末は入れ直しになる。サイトでは別のアプリとしての登録になり、同じ `name` はもう使えないので別の名前が要る）。
