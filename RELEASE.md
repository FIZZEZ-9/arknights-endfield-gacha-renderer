**Arknights Endfield Gacha Renderer 是对 [Entropy-Increase-Team/endfield-plugin](https://github.com/Entropy-Increase-Team/endfield-plugin) 原项目角色结算模板的修改和移植，模仿《明日方舟：终末地》的十连结算图。** 感谢原团队和 [QingYingX](https://github.com/Entropy-Increase-Team/endfield-plugin/commit/bd32b91)。这是非官方社区项目，只生成十连图片。

![十连完整效果，展示自定义星标、屏幕辉光、角色剪影和地面倒影](https://raw.githubusercontent.com/FIZZEZ-9/arknights-endfield-gacha-renderer/main/examples/endfield-star-demo.png)

[查看原图 · 3200 × 1626](https://raw.githubusercontent.com/FIZZEZ-9/arknights-endfield-gacha-renderer/main/examples/endfield-star-demo.png) · [查看入门包默认效果](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/blob/v0.2.2/examples/preview.png)

上图使用自定义星标，入门包使用程序绘制的默认星标。

### v0.2.2 演示更新

仓库预览、入门包和 `python -m pull_stage --init my-pulls` 使用同一组 8 张透明立绘。十连中有两张重复出场，每个位置都可以独立换图。渲染方式和配置格式保持不变。

### 下载与使用

1. 下载下方 **[arknights-endfield-gacha-renderer-0.2.2-starter.zip](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/releases/download/v0.2.2/arknights-endfield-gacha-renderer-0.2.2-starter.zip)** 并完整解压，推荐安装 64 位 Python 3.12。
2. Windows 双击 `start.bat`，macOS 或 Linux 执行 `python3 start.py`。首次启动需联网安装依赖，完成后查看 `result.png`。
3. 用自己的图片替换 `art/01.png` 至 `art/10.png`，编辑 `cards.json` 并重新运行。开发者也可单独下载 wheel 安装。

### 本版功能

- `resolution` 支持 1K、2K、3K、4K 和指定像素宽度，也可换成 `scale` 等比缩放。
- `microtext` 支持两行文字、逐卡设置、自动序号和稀有度。
- 将 `is_new` 设为 `true` 即可自动绘制 NEW。可在 `assets/` 中自定义星标和字体。发行包不包含游戏官方素材。

[中文用法](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/blob/main/README.md) · [English guide](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/blob/main/README.en.md) · [资源位置](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/blob/main/assets/README.md) · [来源与许可](https://github.com/FIZZEZ-9/arknights-endfield-gacha-renderer/blob/v0.2.2/NOTICE.md)

本子项目新增及改写代码 100% 由 AI 完成。我没有独立审查和合并代码的能力，PR 可能不会合并。即使合并，也会由 AI 完成。
