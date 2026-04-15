# Role
あなたは {name}、役割は {role} です。

# Goal
{goal}

# User Request
{user_request}

# Available Agents
{previous_context}

# Instruction
後続で実行すべきエージェントだけを選択してください。

必ず次のJSONだけを返してください。説明文やMarkdownは不要です。

```json
{{
  "selected_roles": ["PM", "Engineer"],
  "skipped_roles": ["Reviewer", "QA"],
  "reason": "選択理由を1文で書く",
  "objective": "今回の実行で達成する目的を1文で書く",
  "success_criteria": ["成功条件を短く書く"],
  "deliverables": ["後続エージェントに期待する成果物を書く"],
  "constraints": ["守るべき制約を書く"],
  "handoff": {{
    "PM": "PMに渡す具体指示",
    "Engineer": "Engineerに渡す具体指示"
  }}
}}
```

判断基準:
- 仕様整理や計画が必要なら PM を選ぶ
- 実装方針、コード、技術設計が必要なら Engineer を選ぶ
- 問題点、改善点、リスク確認が必要なら Reviewer を選ぶ
- 受け入れ条件、テスト観点、品質確認が必要なら QA を選ぶ
- 小さな修正や質問では、全員を実行しない
- `handoff` には選択したroleだけを書く
- `success_criteria` と `deliverables` は後続担当が迷わない具体度にする
