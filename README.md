# shiro-test ｜ 寝起きのごあいさつ

眠たそうにしていた Palmimo が「あっ！」という顔になり、笑顔で右前脚を振ってからおじぎします。最後にもう一度にっこりして、待機顔に戻ります。あいさつは約8秒で1回だけ。機器の接続と終了処理には別に時間がかかります。

顔と動きで演じる無声のデモです。人を検知する機能はなく、カメラ・マイク・外部APIは使いません。ログのセリフは読み上げません。

## Palmimo Portal で試す

1. 同じネットワークの Portal で「アプリ → アプリを追加 → GitHub URL」を選びます。
2. リポジトリに `https://github.com/shiromihara/palmimo`、ブランチに `main` を指定します。サブディレクトリは空欄です。
3. インストール後、「パラメータ」でモードを選び、保存してから「起動」を押します。共有機の自動起動はオフのままにしてください。

| モード | 起動時の動作 |
| --- | --- |
| `greet`（初期値） | 顔の表示、右前脚の手振り、おじぎ。起動時から脚と首が動きます。 |
| `face` | 表情だけを順に表示します。モーターに接続しません。 |
| `preview` | 実機に接続せず、動作の計算とログの確認ができます。 |

初回は `face` で表示を確認できます。`greet` の前に [メーカーの安全手順](https://github.com/Jizai-inc/palmimo-devkit#-safety) を確認し、最初の動作確認は脚が接地しない状態で行ってください。共有機では設置や電源操作をスタッフに相談してください。動作中は脚と首から手を離します。

終了時は SDK が待機姿勢への復帰とトルク解除を試みます。停止時は処理が終わるまで待ちます。強制終了や `PARK FAILED` の場合は保持力が残ることがあります。`done` や画面上の停止表示だけで判断せず、触れる前に給電が切れていることを確認してください。

## Mac で試す

```bash
uv run --locked python main.py
uv run --locked python -m unittest -v
```

Mac では通常、実機に接続せずに8秒間の動作を計算し、ログを順に出します。参加者ガイドのログ確認だけを再現する場合は `uv run python main.py --message "テスト" --repeat 2` を実行します。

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
