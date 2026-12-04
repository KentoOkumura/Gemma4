from datetime import datetime
from zoneinfo import ZoneInfo
import run_environment_repair as repair
with repair.execution.execution_lock(repair.execution.ARTIFACTS/'execution.lock'):
    path=repair.EXP/'requirements.md'
    path.write_text(path.read_text()+'''\n\n## 2026-10-22 追加承認: 保存用v2の取得方法修復\n\n保存用v1では送信時のkernel_sourcesがKaggle側で空になり、元data v4の出力がマウントされなかった。ユーザーは「修正版v2を1回実行し、検証後にdata v5へ進める」を明示承認した。保存用v2のみinternetを有効にし、ローカルではv4指定APIのファイル一覧・取得URLだけを取得する。Kaggle内で取得URLから元の課題checkpointと記載ファイルだけをダウンロードし、既定の契約・SHA検証を通す。アカウント認証情報をNotebookへ渡さない。取得URLはprivate Notebookにだけ渡し、通常ログやGitへ残さない。学習・評価条件、失敗課題の扱い、data v5のinternet無効を維持する。保存用v2も失敗した場合の追加pushは未承認。\n''')
    notes=repair.EXP/'SESSION_NOTES.md'
    text=notes.read_text().replace('## コマンドログ\n\n','## コマンドログ\n\n- '+datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()+' ユーザーが「修正版v2を1回実行し、検証後にdata v5へ進める」を承認。v4指定の取得URLを使う保存用v2を1回開始し、検証成功時だけdata v5へ進める。定期監視はPAUSEDを維持する。\n\n',1)
    notes.write_text(text)
