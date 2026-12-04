from __future__ import annotations
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REPORT='../surveys/gemma4-public-updates_20261017.md'

def insert_after_intro(path, section):
    text=path.read_text()
    if '## 最新動向 — 2026-10-17取得' in text:
        raise SystemExit(f'Already updated: {path}')
    pos=text.find('\n## ')
    if pos<0: pos=len(text)
    path.write_text(text[:pos]+'\n'+section+'\n'+text[pos:])

manifest=json.loads((HERE/'notebook_manifest.json').read_text())
lines=['## 最新動向 — 2026-10-17取得','',f'[最新動向の分析]({REPORT})で18件を取得し、関連する説明・コードを確認。31課題の4構成比較とQLoRA学習は公開outputも照合。全体一覧217件の全コード監査ではない。既存の公式starterは以前の保存を残し、`snapshots/20261017/`へ取得した。','']
for record in manifest:
    if record.get('path'):
        relative=Path(record['path']).relative_to('docs/notebooks')
        lines.append(f'- [{record["ref"]}]({relative.as_posix()})')
insert_after_intro(ROOT/'docs/notebooks/README.md','\n'.join(lines))

selection=json.loads((HERE/'selection.json').read_text())
lines=['## 最新動向 — 2026-10-17取得','',f'[最新動向の分析]({REPORT})で22件の本文と全ページのコメントを取得・更新。モデル対応、LoRAへの主催者回答、Python環境、編集の失敗分析、評価条件を確認。削除済みコメントは未取得として保持した。','']
for topic in selection['topics']:
    paths=list((ROOT/'docs/discussions/gemma-4-developer-agent').glob(f'*{topic}*.md'))
    if len(paths)!=1: raise ValueError((topic,paths))
    path=paths[0]
    title=path.read_text().splitlines()[0].removeprefix('# ').strip()
    lines.append(f'- [{title}]({path.relative_to(ROOT/"docs/discussions").as_posix()})')
insert_after_intro(ROOT/'docs/discussions/README.md','\n'.join(lines))

for name in ['gemma4-public-reinforcement-learning_20261014.md','gemma4-external-edit-sft-training-design_20261014.md']:
    path=ROOT/'docs/surveys'/name
    text=path.read_text()
    marker='2026-10-17追記:'
    if marker not in text:
        start=text.index('\n# ')
        pos=text.index('\n',start+1)+1
        note='\n2026-10-17追記: [最新公開情報の追調査](gemma4-public-updates_20261017.md)で、同作者の別NotebookにT4×2・1,024 tokenのQLoRA学習完走と損失低下を確認した。以下の10月14日時点の取得結果は履歴として維持する。公式推論への適用・課題解決率の改善、および8,192 tokenのBF16学習成立はこの新しい証拠でも未確認。\n'
        # Identify the author explicitly rather than relying on nearby historical context.
        note=note.replace('同作者の別Notebook','Den Pugovkinの別Notebook')
        path.write_text(text[:pos]+note+text[pos:])
print('Updated notebook/discussion indexes and dated follow-up pointers in two earlier surveys.')
