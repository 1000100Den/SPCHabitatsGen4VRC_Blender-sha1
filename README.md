# SPCHabitatsGen4VRC_Blender

Blender側でスペースコロニー（第一対象：スタンフォードトーラス）の内装モデルを手続き生成し、境界仕様v0.1に沿った受け渡しパッケージ（`colony.fbx`＋`colony.colony.json`＋テクスチャ＋`validation-a.json`）を出力する生成器。

あわせて、部屋／小物ジェネレータ（配置計算は純粋モジュール、bpy層は薄く）が同居する。配置場所は課題開始時に決め、コロニー生成の成果物と混ざらないようにする。

## 状態

ChatGPT Plus無料トライアルのCodex課題として実施中。詳細は [docs/brief.md](docs/brief.md)（コロニー生成）と [docs/brief-room-generator.md](docs/brief-room-generator.md)（部屋／小物ジェネレータ）を参照。

## 検証コマンド

```bash
python -m pytest tests/ -q
```

bpy層のヘッドレススモークテスト（Blenderがセットアップで導入できた場合）:

```bash
blender --background --factory-startup --python-exit-code 1 --python scripts/smoke_test.py
```

部屋／小物ジェネレータ側:

```bash
python -m pytest -q && blender --background --factory-startup --python-exit-code 1 --python tests/smoke_headless.py
```

（Blenderが取得できなかった場合は前半のみを判定とし、後半未実施をPRに明記する。未実施を合格として扱わない。）

## ライセンス

MIT License（[LICENSE](LICENSE) 参照）
