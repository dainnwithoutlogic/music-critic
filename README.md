[![乐评懂哥 — 有些乐评，读到一半就想把歌倒回去。](docs/assets/banner.png)](https://dainnwithoutlogic.github.io/music-critic/)

<p align="center">
  <strong><a href="https://dainnwithoutlogic.github.io/music-critic/">▶ 试听四十秒的《夜航》</a></strong>
  &nbsp; · &nbsp;
  <a href="https://dainnwithoutlogic.github.io/music-critic/song.html">歌曲卡片</a>
  &nbsp; · &nbsp;
  <a href="https://dainnwithoutlogic.github.io/music-critic/mv.html">MV 卡片</a>
  &nbsp; · &nbsp;
  <a href="https://github.com/dainnwithoutlogic/music-critic/releases/latest/download/music-critic.zip">下载 Skill ↓</a>
</p>

**乐评懂哥** 是一个中文 Codex Skill。你可以放一首歌，问它一句「第二遍副歌怎么听着更近了？」它可以回到那几秒听伴奏、人声和混音，也可以去找制作人聊过这首歌的访谈。聊到满意，把原评做成一张能回听的 HTML 卡片，喜欢的那几段话都还在。

## A 面　同样五个音，怎么第二遍听着更急？

> 头一遍没有人报时，我只听见它在高处停了多久。第二遍有了那只手，我开始算它离下一拍还剩多久。同一个空隙，一次听成富余，一次听成了限时。

[![歌曲乐评实机预览。正文中的 00:25 正在回放，左侧目录可跳转至九个章节。](docs/assets/song-preview.png)](https://dainnwithoutlogic.github.io/music-critic/song.html)

[打开歌曲卡片](https://dainnwithoutlogic.github.io/music-critic/song.html)，交替点第一段里的 **00:05** 和 **00:25**。第二遍那声拍手，正好落在旋律往下走的两步之间。

新写单曲 Reaction 默认 **1800–3000 字，按九个维度展开**。从风格、旋律、编曲、律动、人声、歌词、混音、结构，一路写到最后的审美判断。想盲听、写短评，或者只聊那一下鼓，直接说就好。

## B 面　天黑以后，我才想到船上有人

> 刚才我在看一条船有多小。现在想的是，里头坐靠窗那位，刚才也看见太阳了吧。

[![MV 乐评实机预览。00:05 和 00:25 两帧并排，一边是夕阳，一边是夜色里的船窗。](docs/assets/mv-preview.png)](https://dainnwithoutlogic.github.io/music-critic/mv.html)

[打开 MV 卡片](https://dainnwithoutlogic.github.io/music-critic/mv.html)，点第一张图，再在「对照」里选 **00:25**。可以切换解说、跳回原文，也可以从这个镜头接着看。

MV 的篇幅和章节跟着作品走。已经写好的文章转成卡片时，保留原来的措辞、例子、表格、分数和出处。正文可以离线读，也能打印成 PDF。

## 安装

把下面这句话发给 Codex，或直接[下载轻量安装包](https://github.com/dainnwithoutlogic/music-critic/releases/latest/download/music-critic.zip)。

```text
请从 https://github.com/dainnwithoutlogic/music-critic 安装乐评懂哥 Skill，并帮我检查本机的 Python 依赖、FFmpeg 和 Node.js。
```

手动安装时，把 ZIP 里的 `music-critic` 文件夹放进 `~/.codex/skills/`。确认能看到 `~/.codex/skills/music-critic/SKILL.md`，再用 Codex 能调用的 Python 安装依赖。已有同名目录时，先检查自己的改动。

```sh
python -m pip install -r "$HOME/.codex/skills/music-critic/requirements.txt"
```

装好后重启 Codex，打开新对话，附上音频、给出歌手和歌名，或发一篇你想排版的原评。

| 想做什么 | 可以直接这样说 |
| --- | --- |
| 听歌写长评 | 用 `$music-critic` 听这首歌。第二遍副歌好像比第一遍更近，帮我找找哪里变了。 |
| 查创作背景 | 找找主创谈这张专辑的访谈，再听听他们想做的东西在这首歌里有没有奏效。 |
| 只凭听感 | 这次盲听，别查资料。先说最让你想倒回去的地方。 |
| 一起看 MV | 我在浏览器放 MV，咱们一起看。帮我留意副歌第二次出现时，镜头有没有换位置。 |
| 保留原评 | 把刚才那篇原样做成 HTML 卡片，别缩写。提到具体声音的地方加上回听点。 |

### 按用法准备环境

| 用法 | 需要什么 |
| --- | --- |
| 已有 Markdown 转卡片 | Python 3.11+ 和 `markdown-it-py`。不附媒体也能排版 |
| 找歌、听本地文件、生成波形 | 安装上方依赖，并让命令行能运行 `ffmpeg`。网易云音乐的可用版本和播放权限因曲目而异 |
| 让模型实际听到音频、看到画面 | 支持持久 Node REPL 和音频、图片输入的 Codex 环境，建议 Node.js 20+。普通终端只能运行脚本和排版 |
| 浏览器陪看 | 支持共享标签页及其声音的桌面浏览器，例如 Chrome |
| Windows 一起听 | Windows PowerShell、NumPy 和 PyAudioWPatch。后者仅在 Windows 下安装 |

### 媒体与隐私

- **一起听** 由你明确邀请后开启。Windows 回录默认输出设备，会包含其他应用的声音。开始前可以关掉通知和无关播放器。
- **一起看** 由你在浏览器里选择标签页并勾选音频。只给 MV 链接不会开启共享。陪看按时段接收连续声音和抽样画面，快切可以回到局部复查。
- 送给模型的音频和画面会进入当前对话。找歌缓存和回录可能保存在工作目录的 `.music-critic/`，分享前请检查本地文件。
- 卡片可内嵌封面和选定的静帧，音视频用路径或原片链接引用。分享前请检查媒体权限与链接。这里的《夜航》音频、插画和短片专为演示制作。

<details>
<summary><strong>原稿、实现与本地测试</strong></summary>

[歌曲原稿](examples/夜航.md) · [MV 原稿](examples/夜航-MV.md) · [《夜航》编曲与合成代码](examples/night.py)

`examples/night.py` 用 NumPy 和 SciPy 合成示例曲，运行后在旁边写出 `night.wav`。使用 Skill 无需安装 SciPy。完整仓库中的 `docs/index.html` 可以直接打开，轻量安装包省去了演示媒体和测试。

| 入口 | 内容 |
| --- | --- |
| [SKILL.md](SKILL.md) | 写作约定、九个维度、原评转卡片 |
| [音源与歌词](references/audio.md) · [一起听](references/live.md) | 本地音频、版本核对、Windows 回录 |
| [一起看](references/mv.md) · [MV 赏析](references/mv-analysis.md) | 标签页共享、回看、视听关系 |
| [交稿脚本](scripts/finish.py) · [卡片生成器](scripts/after_submit/publish.py) | 原稿校验、时间点、媒体与离线排版 |

在仓库根目录运行以下命令。测试使用模拟事件和合成音视频，不需要播放真实歌曲。

```sh
python -B -X utf8 -m unittest discover -s tests -p "test_*.py"
node --test tests/test_watch.mjs
```

</details>

## 许可

[MIT](LICENSE) · © 2026 dainnwithoutlogic
