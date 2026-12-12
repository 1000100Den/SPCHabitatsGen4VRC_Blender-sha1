# SPCHabitatsGen4VRC_Blender

Blender側でスペースコロニー（第一対象：スタンフォードトーラス）の内装モデルを手続き生成し、境界仕様v0.1に沿った受け渡しパッケージ（`colony.fbx`＋`colony.colony.json`＋テクスチャ＋`validation-a.json`）を出力する生成器。

## コロニーとゴールデンマーカーの生成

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
| seed | 整数。配置、内外の選択、高さに使用 |
| density | 0〜1。円周128区間それぞれに建物を置く確率 |
| minHeight, maxHeight | m 単位の一様分布。0 < 最小 ≤ 最大 ≤ 0.75t。シェルとの干渉を避けるため制限 |

水平な単層甲板を4区画に分割し、各区画に床、内向きシェル、建物群（存在時）を置く。
天頂の幅45度を開口し、窓ガラスは生成しない。中央通路にスポーンを2点配置する。
建物の幅は 0.25t、奥行きは中心線の一区間の弧長の55%、中心線からの距離は 0.45t。
壁際と建物基部の接触陰影を近似して頂点色に格納する。Unity 側で unlit 色に乗算する想定。

### 受け渡しと検証

[ブリーフ01](docs/brief.md)の抜粋を基にした[暫定スキーマ](schema/colony.schema.json)。
境界仕様の正本と Unity 側の実装との突き合わせは未実施。未知フィールドは許容する。
JSON は Unity の XYZ（m）、Blender では XZY に並べ替えて面の巻きも反転する。
各モジュールの position は床上の区画中心。ZONE は中心線上の代表点で、内向き法線の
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
v0.2 で確定する。現時点の FBX 軸は前方 Y、上方 Z で暫定。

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
