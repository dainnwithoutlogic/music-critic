# 一起听歌

只在用户明确邀请一起听的本次任务内听一首。未指定来源时，先按 [SKILL.md 的平台选择](../SKILL.md#一起听先选平台)弹窗并等待提交。没有答复、取消或仅询问用法时，不启动任何收音。获取歌名、找歌失败、要求乐评都不代表允许回录。不要改变系统音量、使用麦克风或绕过播放限制。

## 收到选择后

| 本次选择 | 下一步 |
| --- | --- |
| 网易云音乐 | 使用网易云音乐客户端。Mac 默认传 `['--app','网易云音乐']`，自动识别曲目和停录，Windows 媒体会话传 `['--player','cloudmusic.exe']`。 |
| QQ 音乐 | 使用 QQ 音乐客户端。Mac 传 `['--sound','--app','QQ 音乐']`，Windows 媒体会话传 `['--player','QQMusic.exe']`。 |
| 网页看视频，或自填 B 站、YouTube、音乐网页版等 | 直接进入下方的[单标签页共享](#网页一起听)，只收这一页的声音。用户另有明确的画面陪看要求时按 [MV 陪看](mv.md) 操作。 |
| 自填其他平台 | 按本次输入识别客户端或网页。Mac 客户端传 `['--sound','--app',appName]`，Windows 使用已核实的播放器会话标识。无法判断是网页还是客户端时只补问这个区别。仅答「其他」时再请用户填写名称。 |

“网易云网页版”“QQ 音乐网页版”等明确的网页描述优先于品牌名。上表的桌面参数只在用户已选定对应来源后使用。自填名称作为单个数据参数传入，不拼接命令。找不到客户端、未运行、无权限或无声时说明原因，允许用户改选，不自动转录整个系统或改为其他平台。

## macOS 13 及以上

- 使用 ScreenCaptureKit 的音频输出。按用户指定的应用或整个系统回录。范围已明确时无需重复询问。整个系统会包含其他应用和通知声，限定应用也可能包含同一应用的多个标签页。`--app` 从本机应用的 Info.plist 核实 bundle ID。用户的应用不在标准安装目录时，可核实其实际路径后使用 `--bundle-id`。找不到应用即停止。

### 网易云音乐客户端

- 用 `['--app','网易云音乐']` 启动。已核实应用标识时也可用 `['--bundle-id','com.netease.163music']`。不要加 `--sound`。不需要先问歌名、搜歌或手填时长。用户明确指定歌名、歌手时，可选用 `--title`、`--artist` 校验。
- 如需只检查播放状态，执行 `python -B -X utf8 "<skill>/scripts/listen.py" --probe --app "网易云音乐"`。不录音、不控播。它只返回所选应用的状态、歌名、歌手、时长和进度。未匹配到时返回 `Missing`，不读取其他播放器的曲目。只传 `--probe` 则只检查组件和权限预检值。首次正式收音时按 [macOS 系统录音权限提示](https://support.apple.com/zh-cn/guide/mac-help/mchld6aa7d23/mac) 操作，拒绝授权则停止。
- `scripts/media_macos.js` 通过系统自带的 osascript 每约 0.2 秒读取一次「正在播放」，不读取网易云历史、账户或缓存。依赖 macOS 的非公开 MediaRemote 接口，系统升级可能影响兼容性。实现参考 [网易云在 macOS 上的播放信息验证](https://github.com/Chengyunlai/cloud-platter/blob/main/docs/research/now-playing-data-source-2026-08.md)。
- `READY` 显示启动时的播放状态。若已在播，等待第一段有效声音，勿要求用户重复按播放键。若暂停或未选曲，提示从头播放。`STARTED` 才是本次实际录制的曲目，立即告诉用户歌名、歌手和时长。若 `partial_start` 为真，说明从哪一秒开始以及剩余时间，不能把片段当成整曲。若曲长稍后才到，以 `DURATION` 为准。尚无曲长时避免声称已知结束时间。
- 后台按剩余曲长停录，暂停时挂起计时，恢复时续录。切歌、拖动进度、状态失效或到达上限时结束。只结束监听，不暂停网易云。用户叫停立即执行 stop。跨曲、跳播、时长不符、缺段或失去播放状态时检查首尾和 `coverage`，不完整就补听。读不到状态时提示让网易云成为系统当前播放器，不自动扩大录音范围。

### 仅按声音触发

明确不读曲目信息、盲听或所选应用不提供媒体状态时，可用 `['--sound','--app',appName]` 限定收音。先说明不能自动识别歌名，只在知道确切曲长时追加 `['--duration',String(seconds)]`。无曲长时连续静音约六秒结束。只有用户明确要求整个系统时才可单独传 `['--sound']`。不要为应用降级到整机回录。若本机缺少 PyObjC，仅整机模式或无应用参数的预检可以使用 Apple 命令行工具编译的原生助手。整机模式仍需明确指定 `--sound`。

## Windows

Windows 需 Python 3.11+、numpy、PyAudioWPatch 和系统自带 Windows PowerShell。`--player` 只选择读取哪个播放器的媒体状态，录音来自默认输出设备，**包括其他应用的声音**。启动前说明范围，只有用户同意系统回录时才继续。若只允许某个页面的声音，可由用户改选网页。不用麦克风，不改音量，不接管播放器，不要求热键。用户只需在提示后从头播放。

## 两个平台的听取步骤

1. 没有歌名也可以直接准备。Mac 网易云直接进入第 2 步。已有明确链接或歌名时，可给 [get_music.py 的获取命令](audio.md)加 `--resolve-only`，用 `resolved` 的歌名、歌手和秒数核对版本，不下载。重名或查不到时优先等播放器提供信息。盲听时不检索。
2. 在持久 Node REPL 启动一次。把 `<skill>` 换成实际绝对目录，Windows 使用 `E:/...`。下例为 Mac 网易云。其他来源将 `selectedArgs` 替换为上表中对应的参数数组，不能留空。Windows 明确版本可追加 `['--title','已确认的歌名','--artist','已确认的歌手']`。只使用有把握的字段，不能用猜测时长截断歌曲。

```js
var musicModule = await import((await import('node:url')).pathToFileURL('<skill>/scripts/together.mjs').href)
var selectedArgs = ['--app','网易云音乐']
var listening = musicModule.listen(selectedArgs, nodeRepl.cwd, {lyrics: true})
await listening.next(nodeRepl)
```

   写乐评且允许联网查词时，可如上开启歌词。盲听、只凭听感、禁止联网或只录音时省略第三个参数。开启后用 STARTED 的歌名、歌手向网易云后台查询一次，有时长则核对，随 CHUNK_READY 返回截至该段末尾的新歌词，无需新增轮次。缺少歌手、纯声音模式或匹配失败时，若已有确切链接可单独查询一次。

3. 只有收到 `READY` 后才提示尚未在播的用户从头播放。收录整个系统时提醒用户关掉其他音源，限定应用时说明仅收录该应用及其所有标签页。用能即时送达的进度消息，保持任务运行，不结束回合，不要求回复。记录 `folder`。不抢播或悄悄切换监听方式。
4. 在同一 REPL 反复执行 `await listening.next(nodeRepl, 34000)`，工具超时设为 45000 ms 以上。每次取一个事件，`WAITING` 继续等待，`STARTED` 核对曲目，`PAUSED` / `RESUMED` 无须打扰用户。每个 `CHUNK_READY` 自动附上该段 WAV，按时间顺序接收。通过 functions.exec 调用 Node 工具时，文本块传给 `text(item.text)`，音频块传给 `audio(item)`，不要打印原始对象或 Base64。实际收到音频才算听到。
5. `FINISHED` 后核对总时长、首尾、是否混入别的声音和漏段。片段编号从 1 开始，`await listening.replay(nodeRepl, 2)` 复听第 2 段。`full.wav` 是这次收到的全部声音，未必覆盖整首。若 `coverage=partial`、时长未知或有缺口，注明限制。回听跨段乐句可直接用 `await musicModule.hear(nodeRepl, 本次完整路径, 起始秒, 结束秒)`，一次最长 45 秒。
6. 用户叫停、曲目不对或中途出错时立即 `await listening.stop()`，接收到结束状态，不再发送录音。若 REPL 丢失，往本次 `folder` 放名为 `stop` 的空文件。遇到 `STOPPED`、`ERROR` 或异常 `CLOSED` 就结束监听，告知原因，不将其当作完整歌曲。

默认 30 秒一段、等播放 120 秒、暂停最多 60 秒、开始后最多 15 分钟。系统进度可能为零，切歌或停止时结束。Windows 设备检查可执行 `python -X utf8 "<skill>/scripts/listen.py" --probe`，不录音。Windows 播放器不支持媒体状态时，说明会由任何系统声音触发，用户同意后才传 `['--sound']`，可加已知 `--duration`。此模式不能辨认歌曲或暂停，连续静音约 6 秒即结束。会话文件保存在工作目录 `.music-critic/listen-*`。


## 核对歌词

`reference_only: true` 表示同名同长的不同发行版无法区分，先听音对照，歌词仅供核字，不据此认定专辑。

开启查词后检查 `FINISHED.lyrics`。正常播完或切歌，脚本会用可靠的实测时长处理歧义或补查一次。对照 `artists`、`delivered`、`total`，读完末次补发的 `lines`，不把署名计作唱词。若 `version_mismatch`，弃用之前返回的版本。提前切歌不可凭实录长度认版本。

后台两次未取得歌词时看 `reason`，特别留意 Python 依赖、超时或返回异常。对歌词理解有影响且已知准确曲名、艺人或单曲链接时，按[音源与歌词](audio.md)在终端独立补查一次，避免复用失效的后台环境。仍缺失时只引用听清的短句。分段出现 `nearMono: true` 表示该段左右声道几乎相同，不能据此推断原混音左右布局。

## 网页一起听

仅在本次明确一起听且用户选择网页时启动。常规乐评请按[直接找歌](audio.md)处理。只有一起看 MV 才使用带画面的模式。先告知用户，Chrome 会要求选择标签页并勾选共享音频。只传所选页的声音，无麦克风和系统回录。浏览器选择器要求视频轨，客户端会禁用该轨，送入编码器的流只含音频。

```js
var sharedMusic = await import((await import('node:url')).pathToFileURL('<skill>/scripts/watch.mjs').href)
var liveSong = await sharedMusic.watch({open:false, audioOnly:true})
await liveSong.next(nodeRepl)
```

收到 READY 后立即提供本机链接。请用户用 Chrome 打开，点「一起听」，选暂停在开头的歌曲标签页并勾选音频，从头播完后停止共享。每次只取一段 `await liveSong.next(nodeRepl, 15000)`。接收完整音频并检查首尾，有缺段或广告时先核对时间线。在需要时 `await liveSong.replay(nodeRepl, a, b)` 复听，本机缓存会过期。用户叫停、出错或任务结束立即 `await liveSong.stop()`。不允许共享时不要切换到系统回录。
