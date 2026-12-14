# Blender のコロニー全周に12セクタ共通の坂と歩行開口付き隔壁を追加

## 変更と既定値

[入力例](../examples/params-terrain.json) を CLI または拡張機能から指定できる。
既定は `terrain=false`、`terrainMaxHeight=8` m、`barrierHeight=4` m、`barrierDensity=1`。
両高さは正、合計は既存の建物と同じ 0.75t を上限とした。
密度は中央4 mを除いた幅の被覆率（0〜1）と解釈し、全境界で等しく適用する。
密度0では隔壁なし。厚さは1 m。高さ・幅は Unity 側の歩行確認に応じて調整可能な設計値。

## 合否基準と確認結果

| 基準 | 結果 |
|---|---|
| 全周12セクタに同じ地形 | 合格。30°刻みの各中心から左右5〜15°を0.5°刻みで生成。各頂点を三次曲線 u²(3−2u) と照合 |
| 境界で連続 | 合格。11→0を含む隣接セクタの頂上で両端の頂点を共有し、±5°でも平地に接続 |
| 抑制帯に建物なし | 合格。元の配置から全頂点が±5°以内の建物と box だけを採用。乱数消費順は維持 |
| 歩行開口 | 合格。密度0、0.5、1で全 box が中央幅4 mの外。坂の walkable メッシュは開口下にも続く |
| 地形オフの互換性 | 合格。構造あり・なしで既定と明示オフを比較。さらに変更前 1e68892 と変更後で params-default.json を同じ出力先に生成し、FBX・サイドカー・validation-a.json の SHA-256 がそれぞれ一致 |
| 境界仕様 | 合格。既存スキーマ 0.2.0 で検証し、外半径400/900 mで bounds.min.y = −t を確認。入力例は16スロット、描画16,380三角形、衝突1,096三角形、最大プロキシ80三角形 |

従来の4つの ZONE を維持し、描画は MOD_TERRAIN_RING にまとめた。
COL_TERRAIN_SLOPE_00〜11 は各セクタの左右の坂、COL_TERRAIN_WALL_* は隔壁の box。
地形オンでは坂の下の旧床を重複させず、街区の両端に±5°の接平面を追加する。
地形オフは従来の生成経路を使い、新しいパラメータをサイドカーから除外する。

## 検証

Python 3.12.14、Blender 4.3.2。リポジトリ直下で実行。

| コマンド | 結果 |
|---|---|
| `python -m pytest tests/test_terrain.py -q` | 12件合格 |
| `python -m pytest -q` | 変更前24件合格・2件失敗、変更後36件合格・同じ2件失敗 |
| `blender -b --factory-startup --python-exit-code 1 --python scripts/smoke_test.py` | 地形あり2件、従来4件、golden の全7件合格。FBX再読込と負スケール拒否も確認 |
| `blender -b --factory-startup --python-exit-code 1 --python tests/smoke_headless.py` | 小物7個で合格 |
| `python scripts/build_extension.py` | オフラインビルド成功 |
| `BLENDER_USER_RESOURCES=$(mktemp -d) blender -b --factory-startup --python-exit-code 1 --python scripts/smoke_extension.py` | PASS extension。意図的な書込失敗からの復旧を含む |

## 前提・未決事項

- 全体テストの既存失敗は tests/test_colony.py:196 の test_structures。スポーク外端が実装では R、テストでは R−t。最初のスポークの X は外半径400 mで期待91.4 m・実測98.7 m、900 mで期待205.65 m・実測222.075 m。地形オフの互換性を保つため実装・既存テストとも変更していない。
- 中央開口で除外するのは進路を塞ぐコライダー。歩行用の床は残す。Unity 側でセクタに合わせて建物群を回転させる前提。重力、回転処理、Unity インポーターは変更していない。実機での坂の通行、切替時の見え方、遮蔽効果は未検証。
