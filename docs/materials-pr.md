## 変更と互換性

生成 JSON の materials で既存6 ID の RGBA、shader、doubleSided を個別指定できます。Blender の Material Settings ではチェックした色だけを優先し、入力ファイルと他の設定を維持します。地形は MAT_DECK を共有します。

## 検証結果と合否基準

Blender 4.3.2、比較元 main 81b90b5。全体の全件合格基準は未達です。

| コマンド | 結果 |
|---|---|
| `python -m pytest tests/test_colony.py -q -k material` | 10件合格。上書き、未指定と空指定、旧形式2例、不正値、スキーマ検証 |
| `python -m pytest tests/ -q` | 変更前36件合格、変更後46件合格。双方とも test_structures 2件失敗。新規失敗なし |
| `blender --background --factory-startup --python-exit-code 1 --python scripts/smoke_test.py` | 7件合格。地形あり、なし、golden の生成、FBX再読込、個数、寸法、予算、スケール、法線、スポーン、検証レポートを確認 |
| `python scripts/build_extension.py` | ローカル wheel からオフラインビルド成功 |
| `BLENDER_USER_RESOURCES=$(mktemp -d) blender --background --factory-startup --python-exit-code 1 --python scripts/smoke_extension.py` | 合格。UI設定とJSONの併用、プレビュー色、ノード有効化、両面、サイドカー、既存シーン保護を確認 |
| `blender --background --factory-startup --python-exit-code 1 --python tests/smoke_headless.py` | 小物7個で合格 |

両版で examples/params-default.json と examples/params-terrain.json を無変更で読み込み、Blender バージョン・エクスポート設定・モデルハッシュを揃えて純粋モジュールから出力したサイドカーは両例とも cmp で完全一致。

## 前提・未決事項

- docs/brief.md と依頼の v0.2 を優先。schemaVersion 0.2.0 とスキーマファイルは維持。標準欄は RGB、unlit、doubleSided=false に制約されるため、RGB を更新し、明示指定は任意項目 materials[].overrides に保存。標準欄だけで RGBA、lit、両面を伝えるには仕様改訂が必要。Unity 側の追加項目対応と実機の見え方は未検証。
- Blender の lit は Principled BSDF、明示的な unlit は発光で表現。内装シェルを共有する MAT_HULL は片面制約のため両面指定を拒否。UI はヘッドレスでプロパティと生成処理を検証し、手動操作は未確認。
- tests/test_colony.py:196 の既存失敗はスポーク外端の実装 R と期待 R−t の差。第1スポーク X は外半径400 m で期待91.4 m、実測98.7 m、900 m で期待205.65 m、実測222.075 m。形状と既存の期待値は維持。
