from __future__ import annotations

import json
import textwrap

from app.llm.base import LLMProvider


class MockLLMProvider(LLMProvider):
    """Deterministic provider used for local development without API keys."""

    def generate(self, role: str, system_prompt: str, user_input: str) -> str:
        role_key = role.lower()

        if "selected_roles" in system_prompt and "Available Agents" in system_prompt:
            return self._ceo_routing_output(user_input)

        if "CEO Dialogue" in system_prompt:
            return self._ceo_dialogue_output(user_input)

        if "Engineer Agent" in system_prompt and "file_changes" in system_prompt:
            return self._coding_output(user_input)

        if role_key == "devassistant":
            return self._dev_chat_output(user_input)

        if role_key == "ceo":
            return self._ceo_output(user_input)
        if role_key == "pm":
            return self._pm_output(user_input)
        if role_key == "engineer":
            return self._engineer_output(user_input)
        if role_key == "reviewer":
            return self._reviewer_output(user_input)
        if role_key == "qa":
            return self._qa_output(user_input)

        return textwrap.dedent(
            f"""
            {role} として、要求「{user_input}」を確認しました。
            前段の文脈を踏まえ、次に進められる粒度で要点を整理します。
            """
        ).strip()

    def _ceo_routing_output(self, user_input: str) -> str:
        selected_roles = self._select_roles(user_input)
        all_roles = ["PM", "Engineer", "Reviewer", "QA"]
        skipped_roles = [role for role in all_roles if role not in selected_roles]

        return json.dumps(
            {
                "selected_roles": selected_roles,
                "skipped_roles": skipped_roles,
                "reason": "要求内容に必要な担当だけを選び、推論回数を抑えます。",
                "objective": "ユーザー要求を最小スコープで前進させます。",
                "success_criteria": [
                    "次の具体アクションが明確になる",
                    "不要な担当を呼ばずに推論回数を抑える",
                ],
                "deliverables": [
                    "選択された担当ごとの実行結果",
                    "次に取るべき行動",
                ],
                "constraints": [
                    "過剰な設計にしない",
                    "ローカル実行を前提にする",
                ],
                "handoff": {
                    role: f"{role}の責務に集中して、短く実務的に出力してください。"
                    for role in selected_roles
                },
            },
            ensure_ascii=False,
            indent=2,
        )

    def _select_roles(self, user_input: str) -> list[str]:
        text = user_input.lower()
        selected: list[str] = []

        if any(keyword in text for keyword in ["仕様", "要件", "計画", "分解", "マイルストーン"]):
            selected.append("PM")
        if any(keyword in text for keyword in ["実装", "コード", "作", "修正", "追加", "設計", "開発"]):
            selected.append("Engineer")
        if any(keyword in text for keyword in ["レビュー", "問題", "リスク", "改善", "確認"]):
            selected.append("Reviewer")
        if any(keyword in text for keyword in ["テスト", "qa", "品質", "受け入れ", "検証"]):
            selected.append("QA")

        if not selected:
            selected = ["PM", "Engineer"]

        return selected

    def _coding_output(self, user_input: str) -> str:
        request = self._compact_input(user_input)
        return json.dumps(
            {
                "summary": f"mock providerのため実ファイル変更は提案しません。要求: {request}",
                "edits": [],
                "file_changes": [],
            },
            ensure_ascii=False,
            indent=2,
        )

    def _dev_chat_output(self, user_input: str) -> str:
        request = self._compact_input(user_input)
        return textwrap.dedent(
            f"""
            相談として受け取りました: {request}

            まずは目的、制約、最小の成果物を分けると進めやすいです。
            実際にファイル変更まで進める場合は `/code {request}` を使ってください。
            """
        ).strip()

    def _ceo_dialogue_output(self, user_input: str) -> str:
        selected_roles = self._select_roles(user_input)
        candidates = "、".join(selected_roles)
        return textwrap.dedent(
            f"""
            理解:
            「{user_input}」について、最小の手数で次に進める形に整理します。

            確認したいこと:
            - 最優先は仕様整理、実装、レビュー、テストのどれですか?
            - 成果物は方針メモ、コード案、チェックリストのどれが近いですか?

            実行候補:
            - {candidates}

            この方向でよければ `/run` と入力してください。追加条件があればそのまま書いてください。
            """
        ).strip()

    def _ceo_output(self, user_input: str) -> str:
        request = self._compact_input(user_input)
        return textwrap.dedent(
            f"""
            方針: 「{request}」の価値を最短で検証できるMVPを優先します。

            ゴール:
            - 誰のどの課題を解くのかを明確にする
            - 最初のリリース範囲を小さく保つ
            - 後から機能追加できる構造を維持する

            判断基準:
            - 1日から数日で動作確認できること
            - 利用者が主要な流れを最後まで試せること
            - 運用や保守の負担が初期段階で過大にならないこと
            """
        ).strip()

    def _pm_output(self, user_input: str) -> str:
        request = self._compact_input(user_input)
        return textwrap.dedent(
            f"""
            タスク分解:
            - 要求「{request}」のユーザーストーリーを3個以内に整理する
            - MVPで必要な画面、データ、操作を決める
            - 実装順序をバックログ化する

            マイルストーン:
            - M1: 仕様メモと受け入れ条件を作る
            - M2: 最小機能を実装してローカルで動かす
            - M3: レビューとテスト観点を反映して仕上げる

            優先度:
            - Must: 基本フローが動く
            - Should: エラー時の表示を整える
            - Could: 見た目や便利機能を追加する
            """
        ).strip()

    def _engineer_output(self, user_input: str) -> str:
        request = self._compact_input(user_input)
        return textwrap.dedent(
            f"""
            実装方針:
            - 要求「{request}」を小さなモジュールに分ける
            - 最初は永続化や外部サービスを最小限にする
            - 入出力の境界を明確にして、後から差し替えられるようにする

            初期構成案:
            - core: 主要なデータ構造と業務ロジック
            - interface: CLIまたは画面からの入力処理
            - storage: 必要であればファイル保存
            - tests: 主要フローのテスト

            次の実装ステップ:
            - データモデルを定義する
            - 最小の操作を1つ実装する
            - サンプル入力で動作確認する
            """
        ).strip()

    def _reviewer_output(self, user_input: str) -> str:
        request = self._compact_input(user_input)
        return textwrap.dedent(
            f"""
            指摘:
            - 要求「{request}」の対象ユーザーと成功条件が曖昧な場合、実装範囲が膨らみやすい
            - MVPに含めない機能を明示しないと、初期開発が重くなる
            - 外部APIや永続化を早く入れすぎると検証速度が落ちる

            改善提案:
            - Must / Should / Could をREADMEや仕様に残す
            - テストしやすい純粋な関数やクラスを中心に置く
            - 例外時の挙動を最初から簡単に決めておく

            リスク:
            - 要求変更によりデータ構造が変わる可能性
            - UIを先に作り込みすぎてコア体験の検証が遅れる可能性
            """
        ).strip()

    def _qa_output(self, user_input: str) -> str:
        request = self._compact_input(user_input)
        return textwrap.dedent(
            f"""
            受け入れ条件:
            - ユーザーが要求「{request}」の主要操作を迷わず完了できる
            - 正常系の入力で期待した結果が得られる
            - 不正な入力や空入力に対して破綻しない

            テスト観点:
            - 正常系: 代表的な入力で最後まで動く
            - 異常系: 空、長すぎる入力、不正形式を扱える
            - 回帰: 主要な出力形式が変わっていない
            - 利用性: 実行手順がREADMEだけで再現できる

            完了判定:
            - ローカルでセットアップから実行まで再現できる
            - ログまたは成果物から処理結果を確認できる
            """
        ).strip()

    def _compact_input(self, user_input: str) -> str:
        compacted = " ".join(line.strip() for line in user_input.splitlines() if line.strip())
        if len(compacted) > 120:
            return f"{compacted[:117]}..."
        return compacted
