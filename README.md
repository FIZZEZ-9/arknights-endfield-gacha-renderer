# Pull Stage · 十连结算图

把 **恰好 10 张**本地立绘按给定顺序排成一张 **1920 × 976** 的 PNG。Skia 绘制面板和辉光，OpenCV 处理人脸对齐、剪影轮廓光和地面倒影。渲染器只接收已有结果，不生成抽卡概率，也不需要浏览器、机器人或数据库。

![十台不同配色的机器人与湿地倒影，全部由示例代码绘制](examples/preview.png)

## 先跑示例

使用 Python 3.11 或更高版本，推荐 3.12。在虚拟环境里运行以下命令。

```sh
git clone https://github.com/FIZZEZ-9/pull-stage.git
cd pull-stage
python -m pip install .
python examples/demo.py --keep .cache/demo -o preview.png
```

[示例脚本](examples/demo.py) 用几何图形绘制机器人。`--keep` 会把十张输入图和一份可编辑的 `cards.json` 放到指定目录。可以替换图片，再从命令行重新出图。

```sh
python -m pull_stage .cache/demo/cards.json --seed 42 -o result.png
```

## 接入自己的项目

```python
from pathlib import Path
from pull_stage import Card, Renderer

ranks = ["R", "SR", "R", "SSR", "SP", "UR", "R", "SR", "R", "SSR"]
cards = [
    Card(Path(".cache/demo") / f"rover-{i}.png", rank,
         layout="full", is_new=i in (4, 9), height_cm=104 + (i * 11) % 31)
    for i, rank in enumerate(ranks)
]
with Renderer(cache_dir=".cache/render") as renderer:
    png = renderer.png(cards, floor_seed=42)
    Path("result.png").write_bytes(png)
```

命令行清单是含 10 个对象的 JSON 数组，每个对象与 `Card` 使用相同字段。允许重复卡牌，`is_new` 按位置单独绘制。

| 字段 | 取值 |
| --- | --- |
| `art` | 必填。静态 PNG、JPEG 或 WebP，最多 1600 万像素。清单中的相对路径从 JSON 所在目录解析。 |
| `rarity` | 必填。按星数从 3 到 7 依次为 `R`、`SR`、`SSR`、`SP`、`UR`。 |
| `layout` | 默认 `auto`。透明底全身图可选 `full` 来生成剪影和倒影。头像、半身或无透明通道的图片使用 `portrait` 效果。 |
| `is_new` | 布尔值，默认关闭。开启后在前景叠加 NEW。 |
| `height_cm` | 可选正数。调整全身剪影的相对高度，默认根据构图估算。 |

### 运行细节

- 批量出图时可复用同一个 `Renderer`。默认只缓存到内存，设置 `cache_dir` 或 `--cache-dir` 后会额外保存构图参数及剪影遮罩。请将缓存放在非公开目录。
- `floor_seed` 或 `--seed` 固定地面纹理的随机种子。最终编码会把 RGB 各通道舍入到最近的 3 的倍数，每个通道最多变化 1 级。
- `python -m pip install ".[fast]"` 启用可选的 ISA-L 编码。默认编码使用 OpenCV。
- 可选 GPU 路径需安装 `python -m pip install ".[gpu]"`，并提供 EGL 和 OpenGL 4.3。用 `Renderer(gpu=True)` 或 `--gpu` 请求加速，初始化或渲染失败时自动回退到 CPU。
- 命令行按清单读取本地文件，仅使用可信清单。运行 `python -m unittest discover -s tests -v` 执行测试。

## 来源与许可

本项目是独立的社区移植，版式和部分样式改编自 [endfield-plugin](https://github.com/Entropy-Increase-Team/endfield-plugin/tree/32167dfd5dbefa0a5ccaeae20ed7f153d59a75f5) 中 [QingYingX 提交的模板](https://github.com/Entropy-Increase-Team/endfield-plugin/commit/bd32b91)。代码沿用 [AGPL-3.0](LICENSE)，人脸检测模型保留 MIT 声明。详见 [NOTICE.md](NOTICE.md)。

仓库不提供游戏立绘、截图、商标图案或字体文件。请使用有权使用和发布的素材。
