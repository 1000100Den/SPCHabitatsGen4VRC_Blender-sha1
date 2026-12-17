# SPCHabitatsGen4VRC_Blender

Blender側でスペースコロニー（第一対象：スタンフォードトーラス）の内装モデルを手続き生成し、サイドカー v0.3.0 を含む受け渡しパッケージ（`colony.fbx`＋`colony.colony.json`＋テクスチャ＋`validation-a.json`）を出力する生成器。

## Blender Extensions 版（4.3.2 専用）

### ZIP の作成

リポジトリのルートで Python 3.12 と Blender 4.3.2 を PATH に通して実行する。
ビルド時のみ pip で依存パッケージを取得する。生成した ZIP は Git 管理外。

```bash
python scripts/build_extension.py
blender --command extension validate out/spc_habitats-0.1.0.zip
```

ZIP にはコロニー用のコア、bpy シェル、スキーマ、jsonschema 4.17.3、
attrs 25.3.0、pyrsistent 0.20.0 の純 Python 部分とライセンスを収録する。
pyrsistent は任意の C 拡張を除外して Python 実装を使う。部屋生成器は含まない。
インストール先での pip 操作や実行時のネット接続は不要。

### インストールと操作

1. Blender の「編集 → プリファレンス → アドオン」の右上メニューから
   「ディスクからインストール」で `out/spc_habitats-0.1.0.zip` を選び、SPC Habitats を有効にする。
2. 3D ビューポートで N キーを押し、**SPC Habitats** タブで **Output folder** を指定する。
3. **Generate Colony** では **Parameters JSON** に [既定入力](examples/params-default.json)
   または編集したコピーを指定する。**Generate Golden** は JSON 不要。
   出力名と入力仕様は下記のヘッドレス版と共通。

処理中は GUI が完了を待つ。シーン初期化、FBX 出力と検証は別プロセスで行い、
成功後に現在のシーン直下の `SPC Habitats • Generated` へプレビューを取り込む。
両ボタンで同じプレビューを使い、前回生成したオブジェクトのみを置き換える。
手動で加えたオブジェクトは残る。生成物の編集を残すには別コレクションへ移動する。
同名の既存データがあればプレビュー側に連番が付く。現在のシーンの単位設定は変更しない。
生成に失敗した場合も前回のプレビューは残るが、出力フォルダ内の同名ファイルは
途中まで上書きされる場合がある。保存したい出力とは別のフォルダを指定すること。

### ZIP のヘッドレス検証（Bash）

ビルド後、使い捨ての設定でインストール・有効化、生成、再生成、失敗時の保持、解除を確認する。
書き込み失敗を意図的に起こすため途中に `Generation failed` が出る。
終了コード 0 と末尾付近の `PASS extension` を確認する。

```bash
BLENDER_USER_RESOURCES=$(mktemp -d) XDG_CONFIG_HOME=$(mktemp -d) \
  blender --background --factory-startup --python-exit-code 1 --python scripts/smoke_extension.py
```

## コロニーとゴールデンマーカーの生成（ヘッドレス版）

リポジトリのルートで実行する。検証環境は Python 3.12、Blender 4.3.2。セットアップ時に
`python -m pip install -r requirements-dev.txt` を実行し、Blender 内の Python でも
`import jsonschema` が通ることを確認する（このクラウド環境では導入済み）。
生成と検証はオフラインで実行できる。シーンを初期化するため専用のバックグラウンドプロセスを使う。

```bash
blender --background --factory-startup --python-exit-code 1 \
  --python src/blender_shell/build_in_blender.py -- \
  --params examples/params-default.json --out out
blender --background --factory-startup --python-exit-code 1 \
  --python src/blender_shell/build_in_blender.py -- --golden --out out
```

同名ファイルは上書きされる。通常は `colony.fbx`、`colony.colony.json`、`validation-a.json`、
ゴールデンは `golden.fbx`、`golden.colony.json`、`validation-golden.json` を出力する。
外部 PNG は現在ゼロ件。検証失敗時は非ゼロで終了し、検証レポートの
`checks` に期待値、実測値、合否を記録する。受け渡し前に終了コードと
`passed` を確認する。出力先の `out/` は Git 管理外。

### 入力と生成方式

[既定入力](examples/params-default.json)をコピーして編集する。以下の配置方式と数値は今回の実装案。

| キー | 指定値 |
| --- | --- |
| outerRadius | 外半径 400〜900 m。チューブ半径 t は外半径の 0.073 倍 |
| seed | 整数。配置、軸方向の符号の選択、高さに使用 |
| density | 0〜1。円周128区間の各配置枠に建物を置く確率 |
| structures | 任意の真偽値。省略時は true。従来のリングのみを生成する場合は false |
| minHeight, maxHeight | m 単位の一様分布。0 < 最小 ≤ 最大 ≤ 0.75t。シェルとの干渉を避けるため制限 |

Unity の XY 平面に全周128枚の平面床を4区画に分けて配置する。軸は +Z、床の軸方向幅は 2t。
最下部の床中心が原点で、トーラス中心は (0, outerRadius − t, 0)。建物と幅100度の開口は中心向き。
重力は unity-down のまま、歩行範囲は最下部の水平な床とし、中央通路にスポーンを2点配置する。
トーラスの建物は1列設定で軸方向幅 0.25t、位置 ±0.45t のいずれか。4列では幅 0.2t、位置 ±0.2t と ±0.45t。
接線方向幅は配置枠の弧長の55%（1枠）、70%（2〜3枠）、60%（4〜6枠）。
壁際と建物基部の接触陰影を近似して頂点色に格納する。Unity 側で unlit 色に乗算する想定。

構造ありではハブ、スポーク6本、反射板、太陽電池2枚、太陽炉、支持部を描画専用で追加する。
外半径を O とすると bounds の Z 範囲は [−2t−0.2O, 0.5O]、Y 最小値は −t のまま。
16 スロット以内に収めるため、リングの描画部分は材質別に MOD_DECK_RING、
INT_HULL_RING、MOD_BLOCK_RING（建物がある場合）へまとめる。床プロキシと ZONE は4区画のまま。
窓ありでは主棟の高さ40〜70%を MAT_WINDOW に分け、トーラスは MOD_BLOCK_WINDOW_RING、
Kalpana は MOD_BLOCK_WINDOW_CITY にまとめる。各壁の明暗はシードと建物IDから独立に決定し、
AO 頂点色に書き込む。地形付きトーラスで構造と窓がある場合は、16スロットを守るため
左右の太陽電池を MOD_SOLAR_PANEL_L_R にまとめる。
buildingWindows は入力専用で、サイドカーから再生成するときは明示する。

リングのみの sidecar では従来形式を保つため structures を省略する。
旧形式の generation.parameters を再入力する場合は `"structures": false` を補うこと。

### 歩行セクタ幅

トーラスと Kalpana One の入力 JSON で `sectorWidthDegrees` を指定する。既定は 30°。
Unity の `SectorMath.ValidateWidth` と同じく、360° を割り切り、セクタ数が正の偶数で
32 ビット符号付き整数に収まる幅だけを受け付ける。20° は18区画、45° は8区画。
中心は 0° から指定幅ごと、隔壁は隣接する中心の中間に置く。トーラスのハルは従来の4区画を維持する。

幅を w 度とし、平坦部の半幅 f は min(5, w/6) 度とする。
狭い街区では坂の分割数を減らす。Kalpana の平坦部は池用の10列を保ち、
建物の接線方向の枠数は `buildingSlots` と max(1, floor(7f/5)) の小さい方を使う。
坂の角度幅が10°未満のときは Kalpana の起伏振幅に ((w/2−f)/10)² を掛ける。
幅の検証と生成物の予算検証は別に行う。セクタ数が多い場合は特に描画・衝突三角形数を確認する。

### Kalpana One

CLI の `--params` または拡張機能の入力に [params-kalpana.json](examples/params-kalpana.json) を指定する。
`shape` は `torus`（省略時）または `kalpana`。トーラスの `generation.parameters` は従来形式を維持する。
Kalpana One は半径 `radius=250` m、長さ `length=325` m 固定。
入力に必須の `outerRadius` は従来の高さ検証に使い、円筒の半径は変えない。
地形と中心軸は常に生成する。軸は Unity 座標 (0, 250, z)、中央通路は |z| ≤ 2 m。
街区は |z| ≤ 80 m、境界道路は 80–88 m、緑地は 88–152 m、端部道路は 152–162.5 m。
水面は不透明で床と同じ当たり判定を持つ。重力は引き続き `unity-down`。

### セクタごとの景観

入力 JSON の `"landscape": true` で有効化する。省略または false で従来の配置に戻る。
全 example で有効。この設定は入力専用のため、再生成時には元の入力 JSON を保存して使う。
Kalpana One では平坦部の両側で、16 m 幅の隣接する2列にずらして池を配置し、残りを公園にする。
トーラスでは建物の外側に緑地と水面を設け、水面の中心と幅を変える。色は甲板の AO 頂点カラーに乗算する。
どちらも seed、セクタ、左右から専用の乱数列を作る。水面は歩行可能。

### 樹木（任意）

`"trees": true` で両端の緑地と街区の空き地に広葉樹と針葉樹を混植する。
省略時は false。樹木専用の乱数列を形状、seed、セクタ番号から作る。
1セクタ最大57本、1本48三角形（幹24、樹冠2〜3個で計24）。
候補が不足した場合は本数を減らし、根元の間隔4.5 m以上を維持する。
床面上で放射方向の勾配が35%以下の点を選び、道路、水面、建物、中央通路を避ける。
樹冠を含めて各セクタ境界から1.5°以上離す（既定幅では中心から±13.5°以内）。

描画は `MOD_TREE_TRUNK` と `MOD_TREE_LEAF` に集約し、幹だけに
`COL_TREE_セクタ番号_連番` の box を置く。
8材質・16スロット以内に収めるため、樹木有効時はトーラスのスポークを1つにまとめ、
Kalpana の端部の縁は各端壁に含める。入力例ではトーラスの反射板と太陽炉、
Kalpana の街区と公園と道路がそれぞれ材質を共有し、色の違いは AO 頂点色で保つ。
明示的な上書きがある材質は共有しない。共有できる材質が不足すると入力エラーになる。

### 全周の地形（任意）

CLI の `--params` または拡張機能の入力 JSON に [params-terrain.json](examples/params-terrain.json) を指定する。

| パラメータ | 既定値 | 意味 |
|---|---:|---|
| buildingSlots | 1 | 各床面の接線方向の配置枠数。整数1〜3、地形付きトーラスは最大6、Kalpana は最大7。各枠に density を適用 |
| buildingRows | 1 | 地形付きトーラスは4で中央通路の両側に各2列を配置。それ以外は1 |
| terrainDense | false | true で起伏付きトーラスの軸方向分割を左右各8から9へ、Kalpana の床を23から27区間へ増やす |
| buildingDetail | 0 | 各棟を段差・屋上・ファサードのいずれかにする確率（0〜1）。配置と独立、最大追加60三角形。衝突判定は元の箱 |
| buildingWindows | false | 主棟の4壁に窓帯を追加。buildingDetail が0でも有効。1棟あたり追加16三角形 |
| terrain | false | true で全周の坂と境界の隔壁を生成 |
| terrainMaxHeight | 8 | デッキから中心向きに測った坂の最大高さ（m） |
| terrainSmooth | false | 坂の描画法線を平滑化。中央通路の両縁と面間角度が45°を超える稜線で分離。衝突判定には影響しない |
| terrainAmplitude | 0 | 起伏の最大偏差（m、0以上）。0で従来の形状・分割を使用 |
| terrainRoughness | 0.5 | 0〜1。大きいほど角度・軸方向の波長が短い |
| barrierHeight | 4 | 坂の頂上から測った隔壁の高さ（m） |
| barrierDensity | 1 | 中央4 mを除く幅のうち両端から隔壁で覆う割合（0〜1）。0で隔壁なし |

両方の高さは正で合計は 0.75t 以下。各街区中心から ±f° に全頂点が収まる建物だけを、
同じシードでの位置・寸法を保って残す。街区には従来の接平面を使い、両端に ±f° の接平面を加える。
相対角の絶対値を a 度とし、f〜w/2 度では u = (a−f)/(w/2−f)、床の高さを
terrainMaxHeight × u²(3−2u) として 片側 max(1, min(20, floor(20w/30))) 区間で結ぶ。境界ごとに厚さ1 mの隔壁を左右に置く。

振幅が正の場合、建物とは独立に seed・セクタ番号・坂の左右から位相を決めた4波を重ねる。
±f°と峠に向けて減衰し、峠直前の1区間と中央幅4 mでは基準曲線を維持する。
高さを0〜terrainMaxHeightに収め、周方向と軸方向の合成勾配が60%（約31°）以内になるよう
坂ごとに振幅を縮小する。隔壁の上端は変えず、底を最大0.3 m埋める。
振幅0では起伏の2項目をサイドカーから省略する。

入力例はすべて terrainDense、landscape、buildingWindows、trees を有効にしている。
この4項目と buildingRows はサイドカーに記録しないため、再生成には入力 JSON を保存する。
既定幅のトーラスの坂は中央開口を含めて軸方向19区間で、描画・衝突それぞれ
12街区 × 左右2面 × 20区間 × 19区間 × 2枚 = 18,240枚。
Kalpana は両端の緑地を |z| = 96, 144 m で追加分割し、池の配置は元の16 m区画に従う。

| 入力例（seed 0） | 振幅 m | 粗さ | 棟数 | 樹木数 | 樹木三角形 | 描画三角形（計） | 衝突三角形 | 最大プロキシ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| params-default.json | 3 | 0.5 | 888 | 684 | 32,832 | 126,912 | 19,192 | 1,520 |
| params-terrain.json | 4 | 0.4 | 888 | 684 | 32,832 | 126,912 | 19,192 | 1,520 |
| params-kalpana.json | 2.2 | 0.5 | 746 | 684 | 32,832 | 128,936 | 19,440 | 1,620 |

描画は MOD_TERRAIN_RING にまとめ、COL_TERRAIN_SLOPE_* が各街区の左右の坂を、
COL_TERRAIN_WALL_* が隔壁の box を表す。中央開口には歩行面が続く。
ZONE は従来の4区画。地形有効時は structures が false でも生成パラメータに記録する。
地形無効時は地形関連の項目を出力しない。

### 受け渡しと検証

[ブリーフ01](docs/brief.md)の抜粋を基にした[暫定スキーマ](schema/colony.schema.json)。
境界仕様の正本と Unity 側の実装との突き合わせは未実施。未知フィールドは許容する。
JSON は Unity の XYZ（m）、Blender では XZY に並べ替えて面の巻きも反転する。

サイドカー `schemaVersion: "0.3.0"` では `colony.fbx` に `habitat` が必須。検査用の `golden.fbx` では省略する。
- `shape` は `torus` または `kalpana`。`radius` は床原点から回転軸までの距離（m）で、トーラスは `outerRadius − t`、Kalpana は円筒半径。`length`（m）は Kalpana のみ必須で、トーラスでは省略する。
- `sectorWidthDegrees` は歩行セクタの指定角度をそのまま記録する。トーラスの `generation.parameters` では既定値のときだけこの項目を省略する。
- `gravity.center` は `[0, radius, 0]`、`gravity.axis` は回転軸 `[0, 0, 1]`。`gravity.mode` と既存の `gravityMode` はともに `unity-down`。重力は Unity の −Y 方向のまま。

リングの position は統合時はトーラス中心、区画別では区画中央付近の床中心。ZONE は中心線上の代表点で、内向き法線の
検査では各面に最も近い円形中心線上の点を使う。COL_FLOOR は非描画の歩行用メッシュ、
壁と建物は JSON のみの box（中心、全寸法、xyzw 回転）。expected.objects はルートを含み、
triangles は描画分、colliderTriangles は床プロキシ分を数える。

同じ環境、入力、出力パスでの再現用に Blender 4.3.2 の FBX アドオン内部の
日時と ID 生成を出力中のみ固定する。他バージョンでは互換性を再検証すること。
generation.exporter は出力先の絶対パスを含む実際の引数。スモークテストでは
生成直後と Blender への FBX 再読み込み後の両方を検証する。

Unity 2022.3.22f1 では golden.fbx をインポートして COLONY_ROOT の回転ゼロ、
スケール1、bounds と markers の各成分が JSON から ±0.02 m 以内かを照合する。
マーカー配置案は一辺1 m の立方体、+Z のフィン、+X 2 m（赤）、+Y 3 m（緑）、
+Z 4 m（青）。一致した exporter と ModelImporter の設定ペア、実測値を記録して
実機検証後に確定する。現時点の FBX 軸は前方 Y、上方 Z で暫定。

## 検証コマンド

```bash
python -m pytest tests/ -q
```

bpy層のヘッドレススモークテスト（Blenderがセットアップで導入できた場合）:

```bash
blender --background --factory-startup --python-exit-code 1 --python scripts/smoke_test.py
```

## [部屋／小物ジェネレータ](docs/brief-room-generator.md)

対象は Blender 4.3.2。リポジトリ直下から専用プロセスで実行する。
出力先には新しいファイル名を指定する。シーンには小物だけを生成する。

```bash
blender --background --factory-startup --python-exit-code 1 \
  --python src/build_in_blender.py -- tests/fixtures/params/room-standard.json /tmp/room.blend
```

`src/layout_core.py` の `layout(params)` は標準ライブラリのみで配置を計算する。
床中央を原点、X を幅、Y を奥行、Z を高さとする（単位 m）。位置は各直方体の中心、
回転は全軸 0 rad。部屋は内寸による制約として扱う。
`src/build_in_blender.py` の `build(items)` は配置結果をメッシュにする。

- Y = 0 を中心に幅 `walkwayWidth` の通路を X 方向に端から端まで空ける。
  開口部の指定はない。シードで先に使う壁（±Y）を選ぶ。
- `wall` は壁沿いに左から詰め、各壁で最大奥行分を確保する。
  `grid` は残った領域に壁側から通路へ向けて行を作り、列を等間隔に並べる。
  面の接触は許す。この規則で全数を置けない場合は ValueError とし、別の詰め方の探索は行わない。
- ゴールデンに代表座標はないため、壁への接触や格子間隔、通路、収容、非重複を検査する。
  絶対許容差は純 Python で 1e-9 m、Blender で 1e-6 m（回転は 1e-6 rad）。

オフライン検証（依存導入後）：

```bash
python -m pytest -q && blender --background --factory-startup --python-exit-code 1 --python tests/smoke_headless.py
```

## ライセンス

MIT License（[LICENSE](LICENSE) 参照）

## コロニーのマテリアル設定

生成 JSON のトップレベルに任意の `materials` を追加できます。次は太陽電池の例です。

```json
{
  "materials": {
    "MAT_SOLAR": {"color": [0.1, 0.3, 0.8, 0.75], "shader": "lit", "doubleSided": true}
  }
}
```

対象は MAT_DECK（地形を含む）、MAT_HULL、MAT_BLOCK、MAT_WINDOW、MAT_MIRROR、MAT_SOLAR、MAT_FURNACE、MAT_TRUNK、MAT_LEAF。
Kalpana では MAT_PARK、MAT_WATER、MAT_ROAD、MAT_LIGHT、MAT_GLASS も指定できます。
各項目は省略可能です。color は RGBA 各0〜1、shader は unlit または lit、doubleSided は真偽値です。
内装シェルと共用の MAT_HULL は片面固定です。両面指定は薄い面に限定してください。
未指定時は組み込み色、unlit、片面を使います。MAT_GLASS 以外は不透明です。

Kalpana の両端の壁（`INT_CAP_WALL_A/B`）には薄い青灰色の MAT_GLASS を使います。
既定の RGBA は `[0.68, 0.80, 0.88, 0.25]` です。生成 JSON での指定例を示します。

```json
{
  "materials": {
    "MAT_GLASS": {"color": [0.6, 0.75, 0.9, 1], "alpha": 0.4, "shader": "lit"}
  }
}
```

MAT_GLASS では `alpha`（0〜1 の数値）が RGBA の第4成分に優先します。
`lit`（真偽値）も使えます。両方指定した場合は `shader` が優先されます。
既定値を含む適用後の透明度はサイドカーの `materials[].overrides.alpha` と
`overrides.color[3]` に同じ値で保存します。`generation.parameters.materials` は入力指定を保持します。

アドオンの Material Settings (RGBA) で対象にチェックを入れ、色を選んで Generate Colony を実行します。
カラーピッカーの初期値は組み込み色です。有効な欄のみ JSON の色より優先し、元ファイルは変更しません。

マテリアルの標準欄は RGB、unlit、片面固定です。RGB は変更後の色を出力し、
明示指定は使用中の各 `materials[].overrides` と `generation.parameters.materials` に保存します。
追加項目を無視する読み込み側ではアルファ、lit、両面指定は反映されません。
