# Arknights Endfield Gacha Renderer

**简体中文** · [English](README.en.md)

## 终末地风格十连结算图

**这是对 [Entropy-Increase-Team/endfield-plugin](https://github.com/Entropy-Increase-Team/endfield-plugin) 原项目角色结算模板的修改和 Python 移植。** 目标是模仿《明日方舟：终末地》的十连抽卡结算图。感谢原项目团队，特别感谢 [QingYingX](https://github.com/QingYingX) 提交的[原始模板](https://github.com/Entropy-Increase-Team/endfield-plugin/commit/bd32b91)。

这是非官方社区项目，与游戏官方及上游团队没有隶属关系。输入十张本地图片，按顺序生成一张 PNG。只做十连出图，不模拟抽卡或管理卡池。

**[下载最新 Release](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/releases/latest)** · [使用自己的图片](#换成自己的立绘) · [渲染流程](#渲染流程) · [自定义星标和字体](assets/README.md) · [AI 开发与维护说明](#ai-开发与维护)

![十连完整效果，展示自定义星标、屏幕辉光、角色剪影和地面倒影](https://raw.githubusercontent.com/FIZZEZ-9/arknights-endfield-gacha-renderer/main/examples/endfield-star-demo.png)

[查看原图 · 3200 × 1626](https://raw.githubusercontent.com/FIZZEZ-9/arknights-endfield-gacha-renderer/main/examples/endfield-star-demo.png) · [查看入门包默认效果](examples/preview.png)

上图使用自定义星标，入门包使用程序绘制的默认星标。

## 第一次使用

1. 安装 [Python 3.12](https://www.python.org/downloads/)，Windows 推荐 64 位版本。
2. 在 [Releases](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/releases/latest) 的 Assets 中下载文件名以 **`-starter.zip`** 结尾的入门包，完整解压到新的可写目录。
3. Windows 双击 **`start.bat`**。macOS 和 Linux 在解压目录运行 `python3 start.py`。首次运行会创建独立的 `.venv` 并联网安装依赖。
4. 打开同目录的 **`result.png`**。每次运行会覆盖这张图，想保留的结果请先另存。

入门包和命令行示例使用同一组 8 张透明立绘。十连中有两张重复出场，十个位置都可以分别换图。GitHub 自动生成的 Source code 压缩包供开发者使用。已安装这个项目的用户可直接运行 `python -m pull_stage --init my-pulls`，在新目录中生成示例和结果。

## 渲染流程

1. **构图** · `art.py` 和 `framing.py` 根据人脸和透明轮廓裁出肖像，为全身立绘生成剪影与轮廓光。
2. **屏幕** · `render.py` 用 Skia 绘制十块面板，把肖像、星标和微缩文字合成后再加辉光。
3. **倒影** · OpenCV 根据屏幕和脚部的位置生成地面倒影，可选用 `gpu_floor.py` 和 `floor.glsl` 加速。
4. **前景与输出** · 最后叠加剪影和程序绘制的 NEW，等比缩放并编码为 PNG。剪影会遮住身后的星标和小字。

## 换成自己的立绘

把 `art/01.png` 到 `art/10.png` 换成自己的立绘。也可以在 `cards.json` 里修改每条记录的 `art` 路径。十条记录从左到右排列，允许重复。

下面是 `cards` 数组中的一条记录。请保留完整的十条记录。

```json
{
  "art": "art/01.png",
  "rarity": "SSR",
  "layout": "auto",
  "is_new": true,
  "microtext": "观测组 {index}\nDEMO  /  {rarity}"
}
```

| 字段 | 用法 |
| --- | --- |
| `art` | 必填。静态 PNG、JPEG 或 WebP，最多 1600 万像素。相对路径从清单所在目录解析。 |
| `rarity` | 必填。`R`、`SR`、`SSR`、`SP`、`UR` 分别绘制 3、4、5、6、7 枚标志。 |
| `layout` | 默认 `auto`。透明底全身图可用 `full` 显示剪影和倒影。头像或半身图用 `portrait`。无透明背景时只显示肖像。 |
| `is_new` | 设为 `true` 时自动绘制发光的 NEW，无需提供图片。默认 `false`。 |
| `height_cm` | 正数，调整全身剪影的相对高度。省略时由程序自动估算。 |
| `microtext` | 仅覆盖这张卡的微缩文字。省略则使用全局设置，空字符串隐藏。 |

### 分辨率与缩放

修改 `cards.json` 顶层的 `"resolution": "2k"`。支持下表的预设，也能直接填整数宽度，例如 `"resolution": 2048`。高度按原版式的 1600∶813 等比计算，不裁图。

| 预设 | 输出尺寸 |
| --- | --- |
| `1k`（默认） | 1920 × 976 |
| `2k` | 2560 × 1301 |
| `3k` | 3072 × 1561 |
| `4k` | 3840 × 1951 |

也可以把 `resolution` 换成 `"scale": 1.5`，以 1920 像素为基准输出 2880 像素宽。两个字段只选一个。允许宽度为 320 至 4096 像素。内部画布为 3200 × 1626，超过此宽度时使用 Lanczos 插值放大。

### 微缩文字与自备资源

在清单的全局设置中修改 `"microtext": "招募记录 {index}\nARCHIVE  /  {rarity}"`，两行小字会绘制在星标下方的屏幕上，随屏幕一起反射到地面。前景剪影会自然遮挡文字。用 `\n` 换行，`{index}` 替换为 01 至 10，`{rarity}` 替换为稀有度。每行最多 80 个字符，过长会压缩，建议用短句。

程序会读取清单旁的 `assets/`。可将有权使用的单枚星级标志放在 `assets/star.png`，按等级覆盖用 `assets/star-SSR.png` 等。中文缺字时可将支持中文的字体放入 `assets/font.ttf`。详见[资源位置说明](assets/README.md)。

本仓库和入门包不附带官方游戏立绘、截图、Logo 或字体，不会下载这些资源。请自行确认素材的使用和发布权限。

## 命令行与 Python

项目原名 Pull Stage。为兼容已有脚本，Python 包名和命令仍为 `pull-stage`，导入名仍为 `pull_stage`。以下命令在源码目录的虚拟环境中运行。使用 Release 里的 wheel 也可以通过 `python -m pip install 文件名.whl` 安装。

```sh
python -m pip install .
python -m pull_stage --init my-pulls --seed 42
python -m pull_stage my-pulls/cards.json --resolution 2k --microtext "RECORD {index}\n{rarity}" -o result.png
python -m pull_stage my-pulls/cards.json --width 2048 --assets my-pulls/assets -o custom.png
python -m pull_stage my-pulls/cards.json --scale 0.5 -o small.png
```

命令行尺寸和全局文字参数优先于清单顶层设置。旧版的十条记录 JSON 数组依然可用。请仅打开可信清单和素材。

```python
from pathlib import Path
from pull_stage import Card, Renderer

root = Path("my-pulls")
ranks = ["R", "SR", "R", "SSR", "SP", "UR", "R", "SR", "R", "SSR"]
cards = [
    Card(root / "art" / f"{i:02}.png", rank, layout="full", is_new=i in (5, 6))
    for i, rank in enumerate(ranks, 1)
]
with Renderer(resolution="2k", assets_dir=root / "assets",
              microtext="RECORD {index}\n{rarity}") as renderer:
    Path("result.png").write_bytes(renderer.png(cards, floor_seed=42))
```

- 固定 `--seed` 或 `floor_seed` 可复现地面纹理。批量出图时可复用 `Renderer`，替换图标或字体后请重新创建。
- `--cache-dir` 或 `cache_dir` 会把构图数据和剪影遮罩写到本地，建议选择非公开目录。
- 默认用 OpenCV 编码。使用 `python -m pip install ".[fast]"` 可启用 ISA-L。最终 PNG 各通道舍入到最接近的 3 的倍数，最大变化为 1 级。
- 可选 GPU 路径需要 EGL 和 OpenGL 4.3。使用 `python -m pip install ".[gpu]"` 后加 `--gpu` 或 `Renderer(gpu=True)`，失败时回退到 CPU。
- 运行 `python -m unittest discover -s tests -v` 执行测试。

## AI 开发与维护

**本子项目新增和改写的代码 100% 由 AI 完成。** 这项说明只针对 Arknights Endfield Gacha Renderer 的开发工作。原项目、第三方库和人脸检测模型的贡献归各自作者所有。

作为维护者，我目前没有独立审查、解决冲突和合并代码的能力。欢迎通过 Issue 提交可复现的问题、运行环境和示例。Pull Request 可能不会合并，即使决定合并，也会由 AI 完成审查、修改和合并操作。

## 上游、致谢与许可

再次感谢 **[Entropy-Increase-Team](https://github.com/Entropy-Increase-Team/endfield-plugin)** 及 **[QingYingX](https://github.com/QingYingX)**。本项目沿用[原项目的角色结算版式与部分样式](https://github.com/Entropy-Increase-Team/endfield-plugin/blob/32167dfd5dbefa0a5ccaeae20ed7f153d59a75f5/resources/gacha/role/gacha_display.html)，将 HTML 与浏览器截图流程改为 Skia 离屏绘制和 OpenCV 图像处理。

代码沿用 [AGPL-3.0](LICENSE)。感谢 [nagadomi](https://github.com/nagadomi/lbpcascade_animeface) 提供插画人脸检测模型，MIT 许可和版权声明保留在 XML 内。修改记录和来源详见 [NOTICE.md](NOTICE.md)。
