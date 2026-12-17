# 一起听歌

只在本次对话的当前任务内听一首。两套系统的回录都会**包含其他应用的声音**，可以先提醒用户关闭无关音源。不用麦克风，不改音量，不接管播放器。共享声音会分段送到对话，录音保存在工作目录的 `.music-critic/`。

- Windows 需 Python 3.11+、NumPy、PyAudioWPatch 和系统自带 Windows PowerShell。默认读取网易云桌面端的媒体状态，录制默认输出设备的声音。
- macOS 13+ 使用 ScreenCaptureKit，仅接收系统音频。需要 Python 3.11+、NumPy 和 Apple 命令行工具。首次使用会在用户缓存中编译本地助手。可先用 `python3 -B "<skill>/scripts/listen.py" --probe` 检查编译和已有权限，不开始采集。首次实际回录时系统可能请求授权。若被拒绝，说明「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」中的选项，停止本次尝试，不改用其他设备。
- Mac 默认按声音开始，使用 `listen([])`，不要传 `--player`、`--title` 或 `--artist`。不会自动读取曲目或辨别切歌。请用户从静音状态开始播一首，关掉连播，结尾留六秒安静。已确认曲长时可以传 `['--duration','实际秒数']`。长静音可能提前结束，首尾和版本仍需核对。歌名、歌手明确且允许联网时，可单独查歌词。

1. 没有歌名也可以直接准备。已有明确链接或歌名时，可给 [get_music.py 的获取命令](audio.md)加 `--resolve-only`，用 `resolved` 的歌名、歌手和秒数核对版本，不下载。重名或查不到时优先等播放器提供信息。盲听时不检索。
2. 在持久 Node REPL 启动一次。把 `<skill>` 换成实际绝对目录，Windows 使用 `E:/...`。通用监听用空数组，明确版本可传 `['--title','已确认的歌名','--artist','已确认的歌手']`。只使用有把握的字段，不能用猜测时长截断歌曲。

```js
var musicModule = await import((await import('node:url')).pathToFileURL('<skill>/scripts/together.mjs').href)
var listening = musicModule.listen([], nodeRepl.cwd, {lyrics: true})
await listening.next(nodeRepl)
```

   写乐评默认如上开启歌词。盲听、只凭听感、禁止联网或只录音时省略第三个参数。开启后用 STARTED 的歌名、歌手向网易云后台查询一次，有时长则核对，随 CHUNK_READY 返回截至该段末尾的新歌词，无需新增轮次。缺少歌手、纯声音模式或匹配失败时，若已有确切链接可单独查询一次。

3. 只有收到 `READY` 才即时通知用户「🎧 我准备好了。会收录电脑上其他应用的声音，请先关掉其他音源，现在可以从头播放了。」用能即时送达的进度消息，保持任务运行，不结束回合，不要求回复。记录 `folder`。如果播放器已在播放、未选曲或没有媒体会话，说明原因，不抢播或悄悄切换监听方式。
4. 在同一 REPL 反复执行 `await listening.next(nodeRepl, 34000)`，工具超时设为 45000 ms 以上。每次取一个事件，`WAITING` 继续等待，`STARTED` 核对曲目，`PAUSED` / `RESUMED` 无须打扰用户。每个 `CHUNK_READY` 自动附上该段 WAV，按时间顺序接收。通过 functions.exec 调用 Node 工具时，文本块传给 `text(item.text)`，音频块传给 `audio(item)`，不要打印原始对象或 Base64。实际收到音频才算听到。
5. `FINISHED` 后核对总时长、首尾、是否混入别的声音和漏段。片段编号从 1 开始，`await listening.replay(nodeRepl, 2)` 复听第 2 段。`full.wav` 是这次收到的全部声音，未必覆盖整首。若 `coverage=partial`、时长未知或有缺口，注明限制。回听跨段乐句可直接用 `await musicModule.hear(nodeRepl, 本次完整路径, 起始秒, 结束秒)`，一次最长 45 秒。
6. 用户叫停、曲目不对或中途出错时立即 `await listening.stop()`，接收到结束状态，不再发送录音。若 REPL 丢失，往本次 `folder` 放名为 `stop` 的空文件。遇到 `STOPPED`、`ERROR` 或异常 `CLOSED` 就结束监听，告知原因，不将其当作完整歌曲。

默认 30 秒一段、等播放 120 秒、暂停最多 60 秒、开始后最多 15 分钟。系统进度可能为零，切歌或停止时结束。设备检查可执行 `python -X utf8 "<skill>/scripts/listen.py" --probe`，不录音。播放器不支持媒体状态时，说明会由任何系统声音触发，用户同意后才传 `['--sound']`，可加已知 `--duration`。此模式不能辨认歌曲或暂停，连续静音约 6 秒即结束。会话文件保存在工作目录 `.music-critic/listen-*`。


## 核对歌词

`reference_only: true` 表示同名同长的不同发行版无法区分，先听音对照，歌词仅供核字，不据此认定专辑。

开启查词后检查 `FINISHED.lyrics`。正常播完或切歌，脚本会用可靠的实测时长处理歧义或补查一次。对照 `artists`、`delivered`、`total`，读完末次补发的 `lines`，不把署名计作唱词。若 `version_mismatch`，弃用之前返回的版本。提前切歌不可凭实录长度认版本。

后台两次未取得歌词时看 `reason`，特别留意 Python 依赖、超时或返回异常。对歌词理解有影响且已知准确曲名、艺人或单曲链接时，按[音源与歌词](audio.md)在终端独立补查一次，避免复用失效的后台环境。仍缺失时只引用听清的短句。分段出现 `nearMono: true` 表示该段左右声道几乎相同，不能据此推断原混音左右布局。
