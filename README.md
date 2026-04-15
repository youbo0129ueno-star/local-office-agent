# Local Multi-Agent Company MVP

CEO、PM、Engineer、Reviewer、QA のような役割を持つエージェントを固定直列で実行するローカルCLIです。最初は mock LLM だけで動きます。Ollama を使うと、API料金なしでローカルLLMにも切り替えられます。

## 設計概要

このMVPは、最初から大きなエージェント基盤を作らず、次の責務だけを分離します。

- `agent`: エージェント定義、プロンプト読み込み、1エージェントの実行
- `workflow`: 複数エージェントを順番に実行し、前段の出力を次段へ渡す
- `llm`: LLMプロバイダのインターフェース、mock 実装、Ollama 実装
- `storage`: `runs/<timestamp>/` へのJSON/Markdown保存
- `cli`: ユーザー入力、設定ファイル指定、実行結果表示

現時点のワークフローは固定直列です。将来、workflow層を差し替えることで、分岐、再試行、並列化、部下エージェントの追加に広げられる構成にしています。

## ディレクトリ構成

```text
.
├── app/
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── agent.py
│   │   ├── loader.py
│   │   └── models.py
│   ├── config/
│   │   └── agents.yaml
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── factory.py
│   │   ├── mock.py
│   │   └── ollama.py
│   ├── prompts/
│   │   ├── ceo.md
│   │   ├── engineer.md
│   │   ├── pm.md
│   │   ├── qa.md
│   │   └── reviewer.md
│   ├── storage/
│   │   ├── __init__.py
│   │   └── run_storage.py
│   ├── workflow/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   └── runner.py
│   ├── __init__.py
│   └── cli.py
├── runs/
├── tests/
│   └── test_workflow.py
├── README.md
└── requirements.txt
```

## セットアップ

Python 3.11以上を使います。

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

OllamaでローカルLLMを使う場合は、別途Ollamaを入れます。

```bash
brew install ollama
ollama --version
```

`python3.11` がない場合は、macOSでは `python3 --version` を確認し、3.11以上なら次のように作成して構いません。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 実行方法

mock LLMで実行:

```bash
python -m app.cli run "Markdownノートアプリの仕様を考えて"
```

固定直列ではなく、CEOに後続エージェントを選ばせる場合:

```bash
python -m app.cli run "コードをレビューしてリスクを確認して" --mode smart
```

`--mode smart` では、まずCEOだけがルーティング判断を行い、必要な後続エージェントだけを実行します。JSONの解析に失敗した場合は、安全側で全エージェントを実行します。

CEOは単に担当を選ぶだけではなく、後続エージェントへ渡す `Execution Brief` も作ります。

```text
objective          今回の目的
success_criteria   成功条件
deliverables       期待する成果物
constraints        制約
handoff            各担当への具体指示
```

これにより、PM、Engineer、Reviewer、QAが同じ判断軸で出力できます。

CEOと対話しながら要求を固めてから実行する場合:

```bash
python -m app.cli chat "TODOアプリを作りたいが、まず何を決めるべきか相談したい"
```

対話中のコマンド:

```text
/run   CEOとの対話履歴をもとに smart workflow を実行する
/quit  実行せず終了する
```

流れ:

```text
You: TODOアプリを作りたいが、まず何を決めるべきか相談したい
CEO: 確認したいことと実行候補を返す
You: 今回は実装方針だけでいい
CEO: Engineer中心で進める提案を返す
You: /run
```

対話入力にしたい場合:

```bash
python -m app.cli run
```

OllamaでローカルLLMを使う場合:

```bash
ollama pull gpt-oss:20b
ollama serve
python -m app.cli run "Markdownノートアプリの仕様を考えて" --provider ollama --model gpt-oss:20b
```

Ollamaとsmart modeを組み合わせる場合:

```bash
python -m app.cli run "TODOアプリの実装方針を考えて" \
  --provider ollama \
  --model gpt-oss:20b \
  --mode smart
```

OllamaでCEO対話モードを使う場合:

```bash
python -m app.cli chat "Markdownノートアプリを作りたい" \
  --provider ollama \
  --model gpt-oss:20b
```

## ローカルCoding Agent

`code` コマンドは、Engineer Agent がワークスペースを走査し、変更案をJSONとして作るための入口です。

デフォルトは dry-run です。ファイルは書き換えません。

```bash
python -m app.cli code "READMEにセットアップ手順を追加して" --workspace .
```

`--workspace` には、できるだけ対象プロジェクトのルートを指定してください。ホームディレクトリ全体のような広い範囲を指定すると、不要なファイルが多くなり、ローカルLLMの入力も重くなります。

実際にファイルを書き換える場合だけ `--apply` を付けます。

```bash
python -m app.cli code "READMEにセットアップ手順を追加して" \
  --workspace . \
  --provider ollama \
  --model gpt-oss:20b \
  --apply
```

安全制約:

- `--apply` なしでは書き込みません
- 書き込み先は `--workspace` 配下だけです
- 絶対パスや `..` でワークスペース外へ出る変更は拒否します
- `runs/<timestamp>/coding.json` と `coding.md` に結果を保存します
- shellコマンド実行はまだ行いません

この段階では、LLMに自由なターミナル操作は許可していません。まずは「走査」「変更案作成」「承認付きファイル書き込み」までに留めています。

## 開発対話モード

`dev` コマンドは、CodexやClaude CodeのようなCLI上の開発対話に近づけるための入口です。

短く起動する場合:

```bash
./office
```

これは `app/config/project.yaml` の設定を読みます。

```yaml
workspace: "."
provider: "ollama"
model: "gpt-oss:20b"
max_context_files: 5
max_context_chars: 12000
```

Pythonコマンドで起動する場合:

```bash
python -m app.cli office
```

設定ファイルを指定する場合:

```bash
python -m app.cli office --config app/config/project.yaml
```

```bash
python -m app.cli dev --workspace .
```

最初の依頼を渡して開始することもできます。

```bash
python -m app.cli dev "READMEに開発対話モードの説明を追加して" \
  --workspace . \
  --provider ollama \
  --model gpt-oss:20b \
  --max-context-files 8 \
  --max-context-chars 24000
```

context対策として、Coding Agentへ渡すファイル文脈には上限があります。

```text
--max-context-files  読み込む最大ファイル数
--max-context-chars  ファイル文脈の総文字数上限
```

大きいファイルは、要求に含まれる語の周辺スニペットを優先して圧縮します。最初は `--max-context-files 5` から `10`、`--max-context-chars 12000` から `24000` くらいで試すのが無難です。

対話中のコマンド:

```text
plain text       アイデア出し、設計相談、次の一手の相談
/chat <message>  明示的に相談する
/code <request>  ファイルを読んで変更案を作る。まだ書き込まない
/apply           直前の変更案をファイルへ書き込む
/test [command]  許可されたテストコマンドを実行する
/fix [note]      直前のテスト結果とdiffをもとに修正案を作る
/review          現在のgit diffをReviewerに見せる
/qa              直前のテスト結果とdiffをQAに見せる
/autofix [n] [command]  test/fix/applyを最大n回繰り返す
/exec <command>  allowlist外のコマンドを明示承認して実行する
/diff            git diff を表示する
/quit            終了する
```

許可されているテストコマンドの prefix:

```text
python -m pytest
python3 -m pytest
pytest
npm test
npm run test
```

例:

```text
dev> TODOアプリを作るなら最初に何を決めるべき?
dev> /chat UIより先にデータモデルを決めたい
dev> /code READMEにセットアップ手順を追加して
dev> /apply
dev> /test python3 -m pytest tests
dev> /fix テスト失敗を直して
dev> /apply
dev> /review
dev> /qa
dev> /diff
dev> /quit
```

`/code` の編集形式は、既存ファイルでは search/replace を優先します。新規ファイルや全体置換が必要な場合だけファイル全体の書き込みを使います。これにより、大きいファイルの意図しない上書きを減らします。

自動修正ループ:

```text
dev> /autofix 3 python3 -m pytest tests
```

これは最大3回まで、`test -> fix -> apply -> test` を繰り返します。テストが通ったらそこで止まります。

`/test` は `app/config/permissions.yaml` の `commands.safe` だけを実行します。safe以外のコマンドが必要な場合は `/exec` を使います。

```text
dev> /exec python3 scripts/example.py
Type 'yes' to run: yes
```

`/exec` はユーザーの明示承認後に実行します。ただしこのMVPでは shell 展開を使わないため、パイプ、リダイレクト、コマンド置換などの shell metacharacter は拒否されます。必要になったら、次の段階で「プロジェクト単位の許可設定」「一時許可」「コマンド履歴」「危険度表示」を追加します。

コマンド権限はYAMLで管理します。

```yaml
commands:
  safe:
    - "python3 -m pytest"
    - "pytest"
    - "npm test"
    - "git status"
  ask:
    - "python3"
    - "npm"
    - "git"
    - "ls"
  block:
    - "rm"
    - "sudo"
    - "curl"
    - "wget"
```

別の権限ファイルを使う場合:

```bash
python -m app.cli dev --workspace . --permissions path/to/permissions.yaml
```

判定:

```text
safe   /test と /exec で確認なしに実行
ask    /exec で yes 入力後に実行
block  実行しない
```

`ollama serve` を実行中のターミナルはそのまま開いておき、別ターミナルで `python -m app.cli ...` を実行してください。Ollamaアプリ版を起動している場合は、すでにサーバーが動いていることがあります。

Ollamaが別URLで動いている場合:

```bash
python -m app.cli run "TODOアプリを作りたい" \
  --provider ollama \
  --model gpt-oss:20b \
  --ollama-url http://localhost:11434
```

実行後、標準出力に最終Markdownが表示され、次のようなディレクトリにログが保存されます。

```text
runs/20260414-153000/
├── run.json
└── summary.md
```

## サンプル実行例

```bash
$ python -m app.cli run "TODOアプリを作りたい"
# Multi-Agent Workflow Result

## Input
TODOアプリを作りたい

## Agent Outputs

### CEO: Aoi

**Goal:** 全体方針、価値仮説、MVPのゴールを定義する

方針: 「TODOアプリを作りたい」の価値を最短で検証できるMVPを優先します。
...

Saved run logs to: runs/20260414-153000
```

## エージェントの追加・変更

`app/config/agents.yaml` に定義を追加します。

```yaml
agents:
  - name: "Haru"
    role: "Designer"
    goal: "ユーザー体験と画面構成を整理する"
    prompt_template: "designer.md"
```

次に `app/prompts/designer.md` を追加します。

```md
# Role
あなたは {name}、役割は {role} です。

# Goal
{goal}

# User Request
{user_request}

# Previous Context
{previous_context}

# Instruction
Designerとして、主要画面、操作導線、ユーザー体験上の注意点を整理してください。
```

mock provider は未知の role でも汎用文面を返すため、APIなしで追加確認できます。

## LLMプロバイダの差し替え方

`app/llm/base.py` の `LLMProvider` を実装するクラスを追加し、`app/llm/factory.py` に分岐を追加します。

現在使えるプロバイダ:

```text
mock    APIキーなしで固定文面を返す開発用プロバイダ
ollama  ローカルのOllamaサーバーにHTTPで問い合わせるプロバイダ
```

例:

```python
if normalized == "openai":
    return OpenAIProvider()
```

このMVPでは OpenAI / Anthropic の実装はまだ入れていません。APIキーやSDK依存を増やさず、mock と Ollama で構造検証できることを優先しています。

## テスト

```bash
pytest
```

## 今後の改善案

- OpenAI / Anthropic / local model provider の追加
- workflowをDAG定義にして分岐、再試行、並列実行をサポート
- CEOルーティング結果のスキーマ検証を強化
- ルールベースRouterを追加し、CEO推論すら省略できる fast mode を追加
- agentごとのツール実行権限の追加
- runs配下の検索、比較、再実行
- SQLiteなど軽量永続化の追加
- Web UIやTUIによる実行状況の可視化
- 部署、上司、部下エージェントの階層構造
- 各エージェント出力のスキーマ検証
