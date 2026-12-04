"""Record explicit private catalog authorization without transferring data."""
from datetime import datetime
from zoneinfo import ZoneInfo
import run_environment_repair as repair

now = datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()
path = repair.EXP/'requirements.md'
path.write_text(path.read_text()+'''\n\n### 保存用v2の入力分離に対する追加承認\n\nKaggle APIはNotebook本体を1MB未満に制限しており、取得URL一覧を埋め込んだ送信はversion作成前に400で拒否された。ユーザーは、元data v4の取得URL一覧約3.7MBを自身の非公開Dataset `kentookumura/exp005-corpus-v4-catalog-20261022` へ登録し、保存用v2を1回実行、全ファイル検証後にdata v5へ進めることを明示承認した。アカウント認証情報は含めないが非公開出力へのアクセス情報を含むため、公開・ログ出力・Gitへの保存をしない。Dataset v1のprivate・ready・全入力ファイルSHAを確認し、保存Notebook内でも一覧SHAを固定する。元の課題データのダウンロード・処理はKaggle上でのみ行う。v2の追加実行回数は変更しない。\n''')
notes = repair.EXP/'SESSION_NOTES.md'
text = notes.read_text().replace('## コマンドログ\n\n','## コマンドログ\n\n- '+now+' 保存用v2の入力分離をユーザーが明示承認。1MB上限による400送信拒否後もlatest v1であることを照会し、v2未作成を確認。小さなURL一覧を指定private Datasetへ分離し、Notebookを約127KBへ縮小。check-exp・test-exp292件・validate-exp通過。送信予定は同じ保存用Notebook v2のprivate CPU・internet有効・固定Docker・検証済みDataset v1のみ。GPU quota消費なし。\n\n',1)
notes.write_text(text)
