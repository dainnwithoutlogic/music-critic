[![乐评懂哥 — 有些乐评，读到一半就想把歌倒回去。](docs/assets/banner.png)](https://dainnwithoutlogic.github.io/music-critic/)

<p align="center">
  <strong><a href="https://dainnwithoutlogic.github.io/music-critic/">▶ 打开《Runaway》示例</a></strong>
  &nbsp; · &nbsp;
  <a href="https://dainnwithoutlogic.github.io/music-critic/song.html">歌曲卡片</a>
  &nbsp; · &nbsp;
  <a href="https://dainnwithoutlogic.github.io/music-critic/mv.html">MV 卡片</a>
  &nbsp; · &nbsp;
  <a href="https://github.com/dainnwithoutlogic/music-critic/releases/latest/download/music-critic.zip">下载 Skill ↓</a>
</p>

**乐评懂哥** 是一个中文 Codex Skill。你可以放一首歌，问它一句「第二遍副歌怎么听着更近了？」它可以回到那几秒听伴奏、人声和混音，也可以去找制作人聊过这首歌的访谈。聊到满意，把原评做成一张能回听的 HTML 卡片，喜欢的那几段话都还在。

## A 面　Kanye West feat. Pusha T《Runaway》

> Pusha 唱完那句刻薄话，痛痛快快地走了。Kanye 光是留在原地支支吾吾，就有三分钟的弦乐陪着。轮到那个姑娘呢？她在这首歌里做过最具体的一件事，是查了封邮件。

[![歌曲乐评《她要真走了呢？》点正文里的时间，可以从 04:35 听起。](docs/assets/song-preview.png)](https://dainnwithoutlogic.github.io/music-critic/song.html)

[打开歌曲卡片](https://dainnwithoutlogic.github.io/music-critic/song.html)，在「混音与空间」里先点 **08:28**，再听 **01:07**。尾声听起来像电吉他，里面还能听出前面唱过的哪几个字？公开版跳到 B 站音源，有同版文件也可以直接选进卡片里听。

新写单曲 Reaction 默认 **1800–3000 字，按九个维度展开**。从风格、旋律、编曲、律动、人声、歌词、混音、结构，一路写到最后的审美判断。想盲听、写短评，或者只聊那一下鼓，直接说就好。

## B 面　那一桌人，怎么好意思鼓掌的？

> 她那副长指甲实在碍事，两只手翘着往一块儿碰，笑得越来越开心。我还挺高兴她喜欢这首歌的。前面有一阵，我差点也跟桌边那帮人一样，自作主张地替她想好了该有什么反应。

[![《Runaway》短片的群舞和独舞，20:42 与 20:44 并排对照。](docs/assets/mv-preview.png)](https://dainnwithoutlogic.github.io/music-critic/mv.html)

[打开 MV 卡片](https://dainnwithoutlogic.github.io/music-critic/mv.html)，点 **20:42**，在「对照」里选 **20:44**。同一扇绿门前，两秒钟，舞者们去哪儿了？时间对应环球音乐中国发布的[短片版](https://www.bilibili.com/video/BV1rh411X7Vs/)，文章细看晚宴和芭蕾这一段。

MV 的篇幅和章节跟着作品走。已经写好的文章转成卡片时，保留原来的措辞、例子、表格、分数和出处。正文可以离线读，也能打印成 PDF。

## 安装

把下面这句话发给 Codex，或直接[下载轻量安装包](https://github.com/dainnwithoutlogic/music-critic/releases/latest/download/music-critic.zip)。

```text
请从 https://github.com/dainnwithoutlogic/music-critic 安装乐评懂哥 Skill，并帮我检查本机的 Python 依赖、FFmpeg 和 Node.js。
```

手动安装时，把 ZIP 里的 `music-critic` 文件夹放进 `~/.codex/skills/`。确认能看到 `~/.codex/skills/music-critic/SKILL.md`，再用 Codex 能调用的 Python 安装依赖。已有同名目录时，先检查自己的改动。

**Windows** 在 PowerShell 里运行

```powershell
python -m pip install -r "$HOME/.codex/skills/music-critic/requirements.txt"
```

**macOS** 在终端中使用 Python 3.11 或更高版本，建议单独创建虚拟环境

```sh
skill="$HOME/.codex/skills/music-critic"
python3 -m venv "$skill/.venv"
"$skill/.venv/bin/python3" -m pip install -r "$skill/requirements.txt"
```

Node 会自动找到上面的虚拟环境，也可以用 `MUSIC_CRITIC_PYTHON` 指定其他解释器。本地文件和 HTML 排版不需要系统录音权限。要在 Mac 上一起听歌，请先安装 Apple 命令行工具（`xcode-select --install`）。用 `"$skill/.venv/bin/python3" "$skill/scripts/listen.py" --probe` 可以检查本机助手的编译与授权状态，不采集声音。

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
| Mac 一起听 | macOS 13+、NumPy、Apple 命令行工具。由 ScreenCaptureKit 接收系统声音，仅注册音频输出 |

Mac 用声音判断起止，无法自动识别播放器的曲目名、暂停或切歌。先关闭连播，从头播一首，结束后留六秒安静。遇到长静音或多应用出声，请核对首尾。首次回录可能需要在[系统设置的隐私与安全性中授权](https://support.apple.com/guide/mac-help/control-access-screen-system-audio-recording-mchld6aa7d23/mac)。GitHub 的 macOS 测试会编译原生助手并检查合成立体声，实际授权和桌面出声仍需在用户设备上验证。

### 媒体与隐私

- **一起听** 由你明确邀请后开启。Windows 和 Mac 都可能录到其他应用的声音。开始前可以关掉通知和无关播放器。两者都不使用麦克风。
- **一起看** 由你在浏览器里选择标签页并勾选音频。只给 MV 链接不会开启共享。陪看按时段接收连续声音和抽样画面，快切可以回到局部复查。
- 送给模型的音频和画面会进入当前对话。找歌缓存和回录可能保存在工作目录的 `.music-critic/`，分享前请检查本地文件。
- 卡片可内嵌封面和选定的静帧。音视频可按本地路径或公开链接引用。发布歌曲卡时，同时提供同版 `--audio` 和 `--listen-url`，本地音频只用于生成波形和校验时长，卡片不会写入音频路径。分享前请检查图片、链接和媒体权限。

<details>
<summary><strong>原稿、实现与本地测试</strong></summary>

[歌曲原稿](examples/Runaway.md) · [MV 原稿](examples/Runaway-MV.md) · [Pusha T 谈这段客串](https://www.complex.com/music/a/insanulahmed/pusha-t-essentials-songs)

完整仓库中的 `docs/index.html` 可以直接打开。两篇示例均由随仓库发布的脚本从原稿生成。轻量包省去了示例和测试。

| 入口 | 内容 |
| --- | --- |
| [SKILL.md](SKILL.md) | 写作约定、九个维度、原评转卡片 |
| [音源与歌词](references/audio.md) · [一起听](references/live.md) | 本地音频、版本核对、Windows 和 macOS 系统回录 |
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

《Runaway》歌曲与短片的权利归各自权利人。文中小幅静帧用于对应镜头的评论与比较，不属于本项目的 MIT 授权范围。红色琴键封面为本次乐评另行设计。仓库不分发整首录音或影片。
