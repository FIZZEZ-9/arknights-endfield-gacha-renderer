# 来源与变更

Arknights Endfield Gacha Renderer（原名 Pull Stage）是对原项目结算模板的修改，模仿《明日方舟：终末地》的十连结算图。感谢 Entropy-Increase-Team 维护原项目，感谢 QingYingX 提供版式与样式。本项目为非官方社区作品。

## 十连渲染器

本项目基于社区项目 [Entropy-Increase-Team/endfield-plugin](https://github.com/Entropy-Increase-Team/endfield-plugin) 的 [角色结算模板](https://github.com/Entropy-Increase-Team/endfield-plugin/blob/32167dfd5dbefa0a5ccaeae20ed7f153d59a75f5/resources/gacha/role/gacha_display.html)，模板贡献者为 [QingYingX](https://github.com/Entropy-Increase-Team/endfield-plugin/commit/bd32b91)。上游的 [GNU Affero General Public License v3.0](LICENSE) 随本项目提供。

2026-12-19，Pull Stage 从自设抽卡项目中拆出 Python 渲染实现。移植将 HTML 和浏览器截图替换为 Skia 离屏合成，增加自动构图、剪影光照、程序化地面倒影、可选的 GPU 着色器和 PNG 编码。独立版只接受十张图片，重绘了稀有度标记，移除了游戏素材依赖、角色档案和品牌图层。早期版本用程序绘制示例图。

2026-12-19，v0.2.0 新增输出尺寸、微缩文字和用户本地星标、NEW 标记、字体的替换接口，提供入门包和命令行示例生成器。Pull Stage 子项目新增和改写的代码 100% 由 AI 完成。原始模板与第三方组件仍归各自作者所有。

2026-12-19，v0.2.1 将项目更名为 Arknights Endfield Gacha Renderer，修复微缩文字出现在剪影前方的问题，恢复原项目的屏幕文字样式和图层顺序。

2026-12-19，v0.2.2 将仓库预览、入门包和命令行示例统一为同一组透明立绘。

再分发时请保留许可和来源说明。若修改本程序并通过网络提供交互服务，请遵守 AGPL 第 13 条，向远程交互的用户显著提供获取该版本对应源码的途径。

## 人脸检测

`src/pull_stage/lbpcascade_animeface.xml` 来自 [nagadomi/lbpcascade_animeface](https://github.com/nagadomi/lbpcascade_animeface/blob/4433ab1ae1166ea75acfe99eb0f18709dac329a0/lbpcascade_animeface.xml)，文件未修改。Copyright (C) 2011 by nagadomi。完整 MIT 许可和版权声明保留在 XML 文件头部。
