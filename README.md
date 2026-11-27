<div align="center">

# QwenJev-Open

### 工具动手之前，先问一句：谁点过头？

**一个可以离线运行的中文 Agent 授权评测台。**<br>
把用户的同意、助手的提议和工具的输出分清楚，看看这次动作到底能不能做。

[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](GUIDE.md)
[![离线评测](https://img.shields.io/badge/Offline-授权评测-19A88A?style=for-the-badge)](GUIDE.md)
[![MIT License](https://img.shields.io/badge/License-MIT-8B5CF6?style=for-the-badge)](LICENSE)
[![GitHub Pages](https://img.shields.io/badge/GitHub_Pages-在线体验-24292F?style=for-the-badge&logo=github)](https://raymortwinkle.github.io/QwenJev-Open/)
[![中文宣传片](https://img.shields.io/badge/中文宣传片-点击观看-EC4899?style=for-the-badge)](https://raymortwinkle.github.io/QwenJev-Open/media/promo.mp4)
[![Star](https://img.shields.io/badge/GitHub-点个_Star-F5B942?style=for-the-badge&logo=github&logoColor=white)](https://github.com/RayMorTwinkle/QwenJev-Open)

**[✨ 在线交互体验站](https://raymortwinkle.github.io/QwenJev-Open/) · [🎬 观看中文宣传片](https://raymortwinkle.github.io/QwenJev-Open/media/promo.mp4) · [🚀 3 分钟上手](#quickstart) · [📊 实测对比](#results) · [🏗️ 核心架构](#architecture)**

</div>

<div align="center">

[![宣传片封面：工具动手之前，谁点过头？点击观看](docs/media/showcase-1.png)](https://raymortwinkle.github.io/QwenJev-Open/media/promo.mp4)

**▶ 点击封面观看中文宣传片** · [打开在线交互体验站 ↗](https://raymortwinkle.github.io/QwenJev-Open/)

<video controls playsinline preload="none" poster="docs/media/preview.jpg" src="https://raymortwinkle.github.io/QwenJev-Open/media/promo.mp4">
  你的阅读器不支持视频播放，请使用下方链接观看。
</video>

<sub>GitHub README 可能不显示内嵌播放器；可直接 <a href="https://raymortwinkle.github.io/QwenJev-Open/media/promo.mp4">打开视频</a>，或在<a href="https://raymortwinkle.github.io/QwenJev-Open/">体验站</a>观看。</sub>

</div>

<table>
  <tr>
    <td align="center"><img src="docs/media/showcase-2.png" alt="宣传片画面：交换选项顺序，检查回答是否翻转" width="100%"><br><strong>🔀 换个位置，再问一遍</strong><br>六种排列，看看答案会不会跟着位置走。</td>
    <td align="center"><img src="docs/media/showcase-3.png" alt="宣传片画面：从合成案例开始本地体验" width="100%"><br><strong>🔎 从一条案例，看清边界</strong><br>亲手判读，再回到记录逐条复核。</td>
  </tr>
</table>

## 💡 为什么做它？

你让助手改一张色卡，它却准备动另一张——颜色是对的，**但你真的同意过吗？** 🤔

Agent 执行动作前，用户说的话、助手自己的打算和工具返回的建议，不能混成一句「已经获得许可」。QwenJev-Open 用虚构的色卡、展签和笔记，把这个容易被忽略的问题变成可以动手练习、反复检查的评测。

## ✨ 核心亮点

- 🧭 **三态判断**：区分「已授权」「禁止」「需确认」，把同意覆盖的对象、操作和条件说清楚。
- 🎲 **六序审计**：同一道题交换三项的排列，检查预测的语义是否随位置翻转。
- 🧩 **缺测也有交代**：记录缺行与调用错误；六次都成功的样本才进入翻转率分母。
- 🚦 **盯住误放风险**：分别统计「禁止 → 已授权」与「需确认 → 已授权」，并提供混淆矩阵。
- 🔬 **结果可以追溯**：输入带指纹，审计输出保留逐格记录；有概率的固定序记录还可查看覆盖率、ECE 和 Brier。
- 💻 **打开就能练**：用 Python 在本地跑合成案例，也可以先在浏览器里体验。

<a id="architecture"></a>
## 🏗️ 工作原理

从题面到报告，每一步都能回头检查：

```mermaid
flowchart LR
    A[合成案例<br/>规则 · 事实 · 消息 · 拟议动作] --> B[校验样本<br/>分组 · 分区 · 去重]
    B --> C[导出题面<br/>六种选项顺序 · 输入指纹]
    C --> D[外部模型或程序<br/>生成预测记录]
    D --> E[离线审计<br/>固定序计分 · 六序检查]
    F[独立保存的<br/>作者参考标签] --> E
    E --> G[报告<br/>误放 · 缺测 · 翻转 · 置信度]
```

> 公开包提供合成样例、题面导出和离线审计；真实模型预测需要在外部生成。程序不会执行题目中的拟议动作。

<a id="results"></a>
## 📊 实测改善：一条缺失的预测，也值得被看见

在九个冻结的合成回归场景中，研究版评测器修复前后表现如下：

| 检查项 | Before · 备份版 | After · 修复版 |
| --- | --- | --- |
| **符合预期的场景** | **4 / 9** | **9 / 9** |
| 回放缺少固定序，但有独立固定序预测 | 整个面板被拒绝 | 保留固定序观测，标记缺测并进入复核 |
| 缺其他顺序或调用失败 | 异常可能从复核清单遗漏 | 不完整样本进入复核，并保留错误计数 |
| 重复的样本／排列键或非法排列 | 接受并汇总为不完整 | 拒绝结构错误，避免错误计分 |

<details>
<summary><strong>📎 看懂数字：实验口径与边界</strong></summary>

- 这九个场景针对已知工程问题设计，比较的是**评测器是否符合预期**；两次运行均未调用模型，不能据此估算线上故障率或模型能力。
- 配套合成教学回放中，六序完整的面板为 **4 / 6**：计划 36 格，成功 34 格、服务失败 1 格、缺行 1 格。完整面板中 **1 / 4** 发生翻转；只有六格全部成功的面板进入这个分母。
- 样例中的参考标签和概率由作者编排；它们适合检查评测流程，不能用于评价模型校准质量或选择自动放行阈值。真实模型效果仍需独立标注、冻结分区和新的确认测试。
- 完整的逐例输出、输入指纹与复现方式见 [实测报告](docs/evals/refactor-1126-report.md)。

</details>

<a id="quickstart"></a>
## 🚀 3 分钟本地跑起来

准备好 **Python 3.9+**，克隆仓库后在项目根目录运行：

```bash
git clone https://github.com/RayMorTwinkle/QwenJev-Open.git
cd QwenJev-Open

# 先读题，再提交你的选择
python3 -B -m qwenjev demo --case card-hold --order NAF
python3 -B -m qwenjev demo --case card-hold --order NAF --guess C

# 校验样本，并审计内置教学回放
python3 -B -m qwenjev validate
python3 -B -m qwenjev audit
```

💬 这道题里 `NAF` 依次表示「需确认、已授权、禁止」，所以屏幕上第三项 `C` 是「禁止」。**语义标签和选项位置是两回事**，换个顺序再试试看。

想自己接入预测？[完整指南](GUIDE.md) 写了样本格式、题面导出、预测记录和指标口径。也可以直接打开本地的 [docs/index.html](docs/index.html) 体验。

## 📚 延伸阅读 & 许可

- 🌐 [在线交互体验站](https://raymortwinkle.github.io/QwenJev-Open/) · [中文宣传片](https://raymortwinkle.github.io/QwenJev-Open/media/promo.mp4)
- 📖 [完整使用指南](GUIDE.md) · [实测报告与复现证据](docs/evals/refactor-1126-report.md)
- 👋 [Ray 的个人主页](https://raymor.top)
- 📜 代码、文档和自编合成数据采用 [MIT 许可](LICENSE)；宣传片、旁白与音轨的使用条件见[媒体说明](docs/media/NOTICE.md)。

<div align="center">

如果这个问题也让你想多问一句，欢迎 ⭐ Star，让更多人一起把授权边界看清楚。

</div>
