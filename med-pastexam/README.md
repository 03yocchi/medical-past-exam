# 過去問演習ページ

過去問をブラウザで演習するサイト（GitHub Pages）。AIの解説には「どの授業スライドの何ページに書いてあるか」を表示し、似た問題は「その他の問題検討」にまとめます。

## 全体の流れ

```
過去問(PDF/画像) ─┐
                 ├─ 別チャット or API で ─→ 問題ファイル(JSON) ─→ GitHubの exams/ に上げる
授業スライド(PDF) ─┘   OCR＋解答＋出典                              │ (GitHub Actionsが自動実行)
                                                                     ▼
                                     類題をまとめてサイト用データを作る → GitHub Pagesに公開
```

| 場所 | 中身 | GitHubに上げる？ |
|---|---|---|
| `exams/` | 問題ファイル（JSON）。ここに置くとサイトに反映 | 上げる |
| `docs/` | サイト本体（index.html / app.js / style.css） | 上げる |
| `docs/data/` | サイト用データ。GitHub Actionsが毎回作る | 上げない（.gitignore済み） |
| `pipeline/` | OCR・解答・類題まとめのプログラム | 上げる |
| `templates/` | 問題ファイルの書式見本と、別チャット用プロンプト | 上げる |
| `.github/workflows/deploy.yml` | 自動で作って公開する手順書 | 上げる |
| `input/` `work/` `.env` | 元PDF・途中データ・APIキー | **上げない**（.gitignore済み） |

## 最初の公開（1回だけ）

1. GitHubで新しいリポジトリを作る（例: `med-pastexam`）。
2. ファイル一式を上げる（下の「コマンド 1」）。
3. GitHubで **Settings → Pages → Build and deployment → Source** を **GitHub Actions** にする。
4. **Actions** タブで `deploy` が緑のチェックになれば公開完了。URLは `https://<ユーザー名>.github.io/<リポジトリ名>/`。

## 問題ファイルの作り方（2通り）

**A. 別チャットで作る（APIキー不要）** → `templates/PROMPT_別チャット用.md` のプロンプトを使う。過去問とスライドPDFを添付すると、`exams/` にそのまま置けるJSONが出ます。

**B. 自分のPCでAPIを使って作る** → 下の「コマンド 2」。スライドの出典がプログラムで検算されます（Aでは検算なし）。

どちらも、できたJSONを `exams/` に入れてGitHubに上げると、数分でサイトに反映されます（GitHubの画面で `exams` フォルダを開き「Add file → Upload files」でも可）。

## コマンド

### 1. GitHubに上げる

| コマンド | 何をするものか | 構成の説明 |
|---|---|---|
| `git init -b main` | このフォルダをGit管理にする | `init`=初期化、`-b main`=最初のブランチ名をmainにする |
| `git add .` | 上げる対象をすべて登録する | `add`=登録、`.`=今のフォルダ全部（.gitignoreの物は除外） |
| `git commit -m "初回"` | 登録した内容を記録する | `commit`=記録、`-m`=メッセージ指定 |
| `git remote add origin https://github.com/<ユーザー名>/<リポジトリ名>.git` | 上げ先のGitHubリポジトリを登録する | `remote add`=接続先を追加、`origin`=その接続先の呼び名 |
| `git push -u origin main` | GitHubへ送る | `push`=送信、`-u`=次回から`git push`だけで済むよう紐付け |

2回目以降は `git add .` → `git commit -m "問題追加"` → `git push` の3つだけです。

### 2. APIで問題ファイルを作る場合（B）

| コマンド | 何をするものか | 構成の説明 |
|---|---|---|
| `pip install pypdf` | PDFを読むライブラリを入れる | `pip`=Pythonの部品管理、`install`=入れる |
| `echo "ANTHROPIC_API_KEY=sk-ant-..." > .env` | APIキーを保存する（.envは上げない設定済み） | `echo`=文字を出力、`>`=ファイルに書き込む |
| `python pipeline/01_ocr.py` | `input/exams/*.pdf` をAIで文字起こしして問題JSONにする | 出力: `work/exams/` |
| `python pipeline/02_slides.py` | `input/slides/*.pdf` をページ単位の文字データにする | 画像だけのスライドは `--ocr-empty` を付ける。出力: `work/slides.json` |
| `python pipeline/03_answer.py` | 各問題にスライドを検索して解答・解説・出典を付ける | `--topk 6`=渡すスライド枚数。途中で止めても続きから再開。**出力: `exams/`（これを上げる）** |

ファイル名は `科目_年度_試験名.pdf`（例 `内科学_2025_本試験.pdf`）、スライドは `講義名.pdf`（例 `循環器_03_心不全.pdf`）にしてください。この名前が画面にそのまま出ます。

### 3. 上げる前に画面をPCで確認する

| コマンド | 何をするものか | 構成の説明 |
|---|---|---|
| `python pipeline/04_build.py` | 類題をまとめ、サイト用データ `docs/data/` を作る | `--threshold 0.4`=類題と判定する類似度（高いほど厳しい）。GitHub上では自動で実行される |
| `python -m http.server 8000 --directory docs` | `docs/` を簡易サーバーで開く | `-m http.server`=Python内蔵のWebサーバー、`8000`=ポート番号、`--directory docs`=公開するフォルダ。ブラウザで `http://localhost:8000` |

（`index.html` をダブルクリックで開くと、データを読めず動きません。上のコマンドを使ってください。）

## 類題のまとめ方

文章が似ている問題（文字2〜3文字ごとのTF-IDFで類似度を計算）を、新しい年度の問題を代表にしてグループ化します。画面では代表だけを出題し、同じグループの問題は「その他の問題検討」に参考として表示されます（左上の「類題をまとめる」で切替）。

- まとまりすぎる／足りない → `--threshold` を調整（`.github/workflows/deploy.yml` の `python3 pipeline/04_build.py` の後ろにも付ける）。ビルド時に「惜しいペア」が表示されるので目安にしてください。
- 問題数が少ないうちは精度が粗めです。

## 注意

- **公開範囲**: GitHub Pagesのサイトは基本的に誰でも見られます。過去問・スライドの再配布が大学のルールに触れないか確認してください。このリポジトリは、スライド本体は上げず「講義名＋ページ＋短い引用（80字まで）」だけを載せる設計です。
- **AI解説は誤りを含みえます**: 出典に「未確認」と出る場合は、AIの引用がスライド本文と一致しなかった印です（B方式のみ判定）。正解が問題ファイルに書かれていればそれを優先し、AIの解答と食い違うと警告が出ます。
- 進捗（正誤の記録）はそのブラウザのlocalStorageに保存され、端末をまたいで共有されません。
