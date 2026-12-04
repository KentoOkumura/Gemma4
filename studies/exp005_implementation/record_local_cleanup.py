"""Record the user-approved local cache cleanup without changing experiment status."""

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
from run_execution import record  # noqa: E402

report_path = EXP / "artifacts/local_storage_cleanup_20261016.json"
report = json.loads(report_path.read_text())
assert report["applied"] is True
evidence = {
    key: report[key] for key in (
        "at", "finished_at", "disk_free_before_bytes", "disk_free_after_bytes",
        "disk_free_delta_bytes", "retained_build_files_verified",
        "retained_metadata_sha256", "local_external_inputs_complete",
    )
}
evidence.update(
    report=str(report_path.relative_to(EXP)),
    user_authorization="上記すべての削除を承認",
    removed_paths=[row["path"] for row in report["targets"]],
    evicted_snapshot_count=len(report["snapshot_inventory"]),
    retained_unmapped_snapshot_count=len(report["retained_unmapped_snapshots"]),
)
record({"execution.local_storage_cleanup": evidence})
when = datetime.fromisoformat(report["finished_at"]).astimezone(ZoneInfo("Asia/Tokyo"))
entry = (
    f"### {when:%Y-%m-%d %H:%M JST} ユーザー承認によるローカル容量整理\n\n"
    "- 自動承認レビューが具体的な削除対象への明示承認を要求したため、一覧を提示した。"
    "ユーザーの「上記すべての削除を承認」を受け、外部ソースコピー、Git取得キャッシュ、"
    "失敗した旧ローカルビルド、CUDA環境、Python download cache、残った作業用ディレクトリ・"
    "アップロード用tarを削除した。削除パス・回収容量・保持ファイルのSHAは"
    "`metrics.json`の`evidence.execution.local_storage_cleanup`を参照する。\n"
    "- 固定コミットと元のSHAが揃うソースコピーだけを削除し、対応を確認できないファイル、"
    "ライセンス・課題メタデータ、seed入力、検証済みKaggle build v4のwheel一式を保持した。"
    "元の`external_inputs/input_manifest.json`は当時の証拠として変更していないため、"
    "このローカルディレクトリは完全な入力bundleではない。Kaggleは固定コミットから"
    "再取得して保存済みSHAを照合する。共有uv cacheと他の実験は削除対象に含めていない。\n"
    "- ローカル環境の再起動後に停止していたKaggle監視を再接続した。容量整理中は"
    "ローカル監視だけを一時停止し、Kaggleの計算には停止要求を送っていない。\n\n"
)
notes = EXP / "SESSION_NOTES.md"
notes.write_text(notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1))
readme = EXP / "README.md"
text = readme.read_text()
line = "- ローカル容量整理後の入力保存範囲は[実行記録](SESSION_NOTES.md)を参照する。Kaggleでは固定コミットからソースを再取得する。\n"
if line not in text:
    readme.write_text(text.rstrip() + "\n\n" + line)
print(json.dumps(evidence, ensure_ascii=False))
