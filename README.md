# パルミモ写真館 ｜ にらめっこ

**[紹介ページで、声と表情つきのにらめっこを試す](https://shiromihara.github.io/palmimo/)**　実機不要・撮影なし

パルミモが「ぜったい、わらわないぞ！」と宣言したら、親子で一緒に「あっぷっぷ」。約21秒のやりとりから、真剣な顔、変顔、そのあとの笑顔をねらって3枚を選びます。いつも撮る人も、一緒に写れます。

[![親子のにらめっこを描いた3コマのイメージ](docs/family.png)](https://shiromihara.github.io/palmimo/)

上の絵は紹介用のAIイラストです。実機ではカメラの写真を使います。Palmimo DevKit 向けの個人制作アプリです。

## 使い始める

1. Palmimo Portal で「アプリ」を開きます。すでに `shiromihara.shiro-test` がある場合は「ソースと更新」から「更新を確認」「更新」を選びます。あいさつ版と同じIDです。
2. 初めての方は「アプリを追加」で GitHub URL に `https://github.com/shiromihara/palmimo`、ブランチに `main` を指定してください。サブディレクトリは空欄です。
3. アプリを起動し、最新の「ログ」にある6桁の入室コードを確認します。スマホを同じ信頼できるWi-Fiにつなぎ、PortalのアプリURLを開きます。直接開く場合は `http://<本体のホスト名またはIP>:8765/` です。ポートを変更した場合は変更後の番号を使います。
4. 保護者の方が6桁を入力して入室。写る人の了解を得て「撮影してあそぶ」を押します。「撮らずにあそぶ」や声のオン・オフも選べます。撮影中はスマホで構図を確認できます。
5. 「3コマを保存」で日付入りのJPEGを保存できます。★はおすすめの1枚です。各写真をタップすれば1枚ずつ保存できます。必要な写真を保存してから、Portalで停止してください。

## 写真の選び方

3つの時間帯ごとに、顔の写り方、明るさ、ブレを比べます。最後は笑顔らしい候補を優先します。判定には誤りがあり、顔が見つからないときは画面中央の明るさや鮮明さを使います。人物の特定や勝敗の判定はしません。居眠り、くしゃみ、チーズの3種類の演出が順に登場し、最後はパルミモが降参します。

## 写真と機器の扱い

- 起動直後は入室待ちです。「撮影してあそぶ」を押した回だけ本体のカメラを使います。録音とモーター操作は行いません。Portal のデバイス表示では、顔の画面とモーター、スピーカーとマイクはそれぞれ同じグループです。
- 日本語の音声は同梱しています。APIキー不要です。本体の顔やスピーカーが使えないときはスマホ側の表示や音声で続行します。カメラでエラーが出たら、撮影を使っているほかのアプリを停止してからやり直してください。
- 写真は本体メモリに直近6回分まで、各回最長30分。削除・期限切れ・停止で本体から消えます。「退室」はこのタブからのログアウトです。ブラウザに表示中の画像や端末に保存した写真は本体の削除とは別です。
- 公開ページ、GitHub、外部AIに撮影データを送る処理はありません。入室した端末同士でアルバムを共有します。コードは起動ごとに変わります。ログやコードは公開しないでください。通信はローカルのHTTPで暗号化されないため、自宅など信頼できるネットワーク内だけで使い、外部には公開しないでください。

## 開発と確認

Python 3.13 と uv を使用します。デモではブラウザ上のパンダの見本を使います。Macのカメラは使いません。

```bash
uv sync --locked
uv run --locked python -m unittest -v
uv run --locked python main.py --demo
```

デモのURLは `http://127.0.0.1:8765/` です。ターミナルに表示される入室コードを使います。

- `main.py` が入室、写真の保管、端末との通信を扱います。
- `photo_game.py` が表情や音声のタイミング、カメラと写真選択を扱います。
- `studio.html`、`studio.css`、`studio.js` が操作画面とJPEGの合成を担当します。
- 公開用の `docs/` は音声とイラストだけで遊べる静的サイトです。実機との通信は行いません。

## 音声

[HTS Voice “Mei”](https://github.com/tsukumijima/pyopenjtalk-plus/blob/master/pyopenjtalk/htsvoice/LICENSE_mei_normal.htsvoice) released by MMDAgent Project Team. Copyright © 2009–2013 Nagoya Institute of Technology, Department of Computer Science. [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).

オリジナルの台本を pyopenjtalk-plus 0.4.1.post8 で合成し、話速・音程・音量を調整してチャイムを加えました。音声の再作成手順は `make_voice.py` にあります。実行時は生成済みの音声を使います。

<details>
<summary>元のテンプレートの説明と Portal の操作画面（初期化は完了済み）</summary>

以下はテンプレート作成時の手順です。このリポジトリでは初期化や SDK の追加は不要です。起動時の動作とパラメータは上記の説明を参照してください。

### palmimo-app-template

Palmimo DevKit で動かすアプリのテンプレートです。Palmimo Portal（DevKit の管理画面）から
インストール・起動・更新できる形になっています。

入っているもの:

| ファイル | 役割 |
|---|---|
| `palmimo.toml` | Portal がアプリを一覧に出し、設定フォームを作り、起動するための定義（マニフェスト） |
| `main.py` | サンプル。Portal で設定した値をログに出すだけで、ハードウェアには触りません |
| `.gitignore` | `.venv/` などをコミットしないための設定 |
| `.claude/skills/palmimo-app/` | Claude Code などのエージェント向けの開発手順（スキル）。`AGENTS.md` からも指しています |
| `AGENTS.md` | Codex など、スキルを読まないエージェント向けの入口 |

`pyproject.toml` と `uv.lock` はあえて入れていません。手順 2 で `uv init` と `uv add` を実行して作ると、
その時点の最新の palmimo-sdk が入ります。

## 1. 開発手順

### 必要なもの

- [uv](https://docs.astral.sh/uv/)
- git
- 同じネットワークにある Palmimo DevKit と、その Portal にログインできるブラウザ

### テンプレートから自分のリポジトリを作る

GitHub のこのリポジトリで **Use this template** → **Create a new repository** を選び、
自分のアカウント（または組織）にリポジトリを作って clone します。

```bash
git clone https://github.com/<owner>/<repo>.git
cd <repo>
```

### Python プロジェクトにする

```bash
uv init --app --python 3.13
uv add palmimo-sdk
```

- `uv init` は `pyproject.toml` と `.python-version` を作ります。テンプレートの `main.py`・`README.md`・`.gitignore` は上書きされません。
- `uv add palmimo-sdk` で最新の palmimo-sdk が入り、`uv.lock` ができます。
- `--python 3.13` は DevKit に入っている Python の版です。別の版を指定すると、Portal がインストール時にその版の Python を取得するので、初回のインストールに時間がかかります。

手元で動かしてみます。

```bash
uv run python main.py --message "テスト" --repeat 2
```

### アプリを作る

1. `palmimo.toml` の `name` と `description` を自分のアプリに合わせて書き換えます。
   - `name` は英小文字・数字・ハイフンで 40 文字まで（先頭は英字）です。
   - 端末上のアプリ ID は `<入れた場所>.<name>` になります。GitHub から入れたときの「入れた場所」は owner 名、zip なら `zip` です。
   - アプリ ID は端末に入れたときに決まり、後で `name` を変えて更新しても変わりません。[apps.palmimo.dev](https://apps.palmimo.dev) に登録したアプリのアプリ名も、登録時の `name` のまま変わりません。
2. `main.py` を書き換えます。`palmimo_sdk` の使い方は [palmimo-devkit のドキュメント](https://github.com/Jizai-inc/palmimo-devkit/tree/main/doc)を参照してください。
3. 必要なら `palmimo.toml` を書き換えます。
   - `command`: 起動するコマンド。アプリのディレクトリで `uv run` を通して実行されます。
   - `[params.*]`: Portal の画面から変えられる設定。`command` の中の `{名前}` が設定値に置き換わります。
   - `devices`: サーボ（`motor_display`）、カメラ（`camera`）、マイク・スピーカー（`audio`）を使うときに宣言します。宣言しないデバイスはアプリから開けません。
   - `[env.*]`: API キーなどの秘密の値。値は Portal の「環境変数」画面で入れます。

   書き方の全体は [マニフェストの仕様](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/reference/app-manifest.md)にあります。

4. `pyproject.toml`・`uv.lock`・`.python-version` も含めてコミットし、push します。

```bash
git add .
git commit -m "My first Palmimo app"
git push
```

`uv.lock` は必ずコミットしてください。Portal は `uv.lock` どおりに依存を入れるので、手元と DevKit で同じ版がそろいます。

## 2. DevKit へのインストール（アップロード）

入れ方は 3 つあります。**GitHub から入れるのがおすすめです**。push するだけで、あとから Portal で更新できます。

### GitHub から入れる（公開リポジトリ）

1. Portal の **アプリ** を開き、**アプリを追加** を押します。

   ![アプリ一覧](docs/images/01-apps.jpg)

2. **GitHub URL** タブで、リポジトリの URL とブランチ（またはタグ）を入れて **インストール** を押します。
   `palmimo.toml` がリポジトリの直下にないときは、**サブディレクトリ** にそのディレクトリを入れます。

   ![GitHub URL から追加](docs/images/02-add-github.jpg)

3. 確認画面で **ID**（端末上の名前）を確かめて **インストール** を押します。同じ名前のアプリがすでにあると `-2` などが付きます。ここで名前を変えることもできます。

   ![インストールの確認](docs/images/03-install-dialog.jpg)

4. インストールが終わると、アプリの画面が開きます。

   ![アプリの画面](docs/images/04-app-detail.jpg)

### GitHub から入れる（非公開リポジトリ）

非公開リポジトリは、先に Portal にアクセストークンを登録します。

1. GitHub で **fine-grained personal access token** を作ります。対象のリポジトリを選び、権限は **Contents: Read-only** だけにします。
2. Portal の **Git 認証情報** → **認証情報を追加** で、**ホスト / オーナー**（例: `github.com/<owner>`）とトークンを入れて保存します。
   登録はオーナーごとに 1 つで、同じオーナーでもう一度保存すると置き換わります。

   ![Git 認証情報の追加](docs/images/09-git-credentials.jpg)

3. あとは公開リポジトリと同じ手順で入れます。

### zip で入れる

GitHub を使わないときは zip でも入れられます。ただし **zip で入れたアプリには更新機能がありません**（後述）。

1. zip を作ります。`git archive` を使うと、コミットしたファイルだけが入ります。`.venv/` は入れないでください（シンボリックリンクを含む zip はインストールできません）。

   ```bash
   git archive -o my-app.zip HEAD
   ```

2. **アプリを追加** の **Zip** タブで zip を選び、**インストール** を押します。

   ![zip から追加](docs/images/10-add-zip.jpg)

zip は 200 MB まで、展開後の合計は 1 GB までです。

## 3. 起動と設定

1. アプリの画面の **パラメータ** で値を入れて **パラメータを保存** を押します。

   ![パラメータの設定](docs/images/05-params.jpg)

2. 右上の **起動** を押すと、**ログ** にアプリの出力が出ます。止めるときは **停止** を押します。

   ![ログ](docs/images/06-logs.jpg)

- **自動起動** にチェックを入れると、DevKit の電源を入れたときにこのアプリが自動で起動します。
- アプリの起動中は、ほかのアプリのインストール・更新・削除はできません。

## 4. アップデート

### GitHub から入れたアプリ

1. 手元で変更してコミットし、GitHub に push します。依存を増やしたときは `uv.lock` もコミットします。

   ```bash
   git commit -am "Update my app"
   git push
   ```

2. Portal のアプリの画面の **ソースと更新** で **更新を確認** を押します。新しいコミットがあると **更新あり** と出るので、**更新** を押します。

   ![更新あり](docs/images/07-update-available.jpg)

3. 更新が終わると、**コミット** が push したものに変わります。パラメータ・自動起動・環境変数の設定はそのまま残ります。

   ![更新後](docs/images/08-updated.jpg)

- 起動中のアプリは更新できません。先に **停止** してください。
- 入れるブランチやタグを変えるときは、**ソースと更新** の **編集** から変えます。
- タグで入れた場合は、新しいタグを作って **編集** でそのタグに切り替えます。

### zip で入れたアプリ

zip で入れたアプリは更新できません。アプリの画面の **このアプリを削除** で削除してから、新しい zip を入れ直してください。
パラメータなどの設定は入れ直すと消えるので、控えておいてください。

## 困ったとき

- **インストールで失敗する**: エラーの内容はダイアログに出ます。多いのは次のものです。
  - `palmimo.toml` の書き方の誤り
  - `pyproject.toml` や `uv.lock` のコミット忘れ
  - 非公開リポジトリで Git 認証情報を登録していない
- **起動してすぐ止まる**: **ログ** にエラーが出ます。手元で `uv run python main.py` が動くかを先に確かめてください。
- **マニフェストの細かい仕様**: [app-manifest.md](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/reference/app-manifest.md)

</details>
