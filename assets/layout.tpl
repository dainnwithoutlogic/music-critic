<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="source-sha256" content="$digest">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; media-src 'self' file: blob:; base-uri 'none'; form-action 'none'">
<title>$title · 乐评懂哥</title>
<style>
:root {
  --paper:#f9f7f1; --ink:#142e35; --text:#34484a; --muted:#566763;
  --line:#d9dad0; --red:#b13f1e; --orange:#e75224;
  --serif:"Noto Serif SC","Songti SC","STSong","SimSun",serif;
  --sans:Inter,"Segoe UI","PingFang SC","Noto Sans SC","Microsoft YaHei",sans-serif;
  --mono:"SFMono-Regular",Consolas,monospace;
}
* {box-sizing:border-box}
[hidden] {display:none!important}
html {scroll-padding-top:86px}
body {margin:0; color:var(--ink); background:var(--paper); font:16px/1.65 var(--sans); overflow-wrap:anywhere}
button,input {font:inherit; color:inherit}
button {background:none; border:0; padding:0; cursor:pointer}
button,summary,input {touch-action:manipulation}
:focus-visible {outline:3px solid #e77847;outline-offset:4px}
button svg,.icon {width:18px;height:18px;flex:none;vertical-align:middle}
h1,h2,p {margin:0}
::selection {background:#f5c9ad;color:#182f35}
main {width:min(1040px,90%);margin:auto}
header,footer,.brand,.print,.player,.toggle,.topics {display:flex;align-items:center}
header,footer,.topics {justify-content:space-between}
header {padding:23px 0 19px; border-bottom:1px solid #a9b1a8}
.brand {gap:11px;font-weight:850;font-size:20px;letter-spacing:.045em}
.brand svg {height:32px;width:32px}
.brand small {font:600 11px/1.3 var(--mono);letter-spacing:.19em;color:var(--muted);border-left:1px solid #c5c9bf;padding-left:16px;margin-left:4px}
.print,.toggle {font-size:14px;gap:8px;color:var(--muted);font-weight:500;min-height:36px}
.print:hover,.toggle:hover {color:var(--red)}
.hero {display:grid;grid-template-columns:39% minmax(0,1fr);column-gap:5.3%; align-items:center;padding:42px 0}
.art {position:relative;width:100%;aspect-ratio:1.377;isolation:isolate}
.jacket {height:100%;aspect-ratio:1;position:relative;overflow:hidden;background:#e4d8b8;
  box-shadow:0 14px 24px -12px #24282457,0 2px 4px #28291928;border-radius:2px}
.jacket:after {content:"";position:absolute;inset:0;box-shadow:inset 0 0 0 1px #2e260f18,inset 4px 0 8px #0001;
  background:linear-gradient(90deg,#0001,transparent 1%,#fff3 1.5%,transparent 2.5%)}
.jacket>* {width:100%;height:100%;object-fit:cover;display:block}
.record {position:absolute;top:2%;right:0;height:96%;aspect-ratio:1;border-radius:50%;
  background:radial-gradient(circle,#eee1bd 0 1.4%,#d85a2b 1.6% 33%,transparent 33.4%),
    repeating-radial-gradient(circle,#0002 0 .6px,#ffffff13 .95px,transparent 1.5px 2.5px),
    conic-gradient(from 9deg,#090d12,#363b40 32deg,#101212 56deg,#55595b 72deg,#161717 94deg,#0c0e10 111deg,#2f3435 135deg,#0d0e0f 166deg,#161717 290deg,#090d12);
  box-shadow:0 10px 14px -9px #0a0f0f77,inset 0 0 0 3px #111518,inset 0 0 0 5px #ffffff26,inset 0 0 0 7px #121519}
.record:before {content:"";position:absolute;inset:10%;border-radius:50%;border:2px solid #0006;
  box-shadow:0 0 0 1px #ffffff13,inset 0 0 0 19px #0002,inset 0 0 0 21px #0005,inset 0 0 0 22px #ffffff1a}
.eyebrow {color:var(--red);font:600 12px/1.5 var(--mono);letter-spacing:.17em;display:flex;gap:10px;align-items:center}
.eyebrow:before {content:"";width:23px;height:2px;background:var(--orange)}
h1 {font:900 clamp(52px,5.4vw,76px)/1.19 var(--serif);letter-spacing:.02em;margin:10px 0 12px;text-wrap:balance}
h1.long {font-size:clamp(31px,4.1vw,49px)}
.meta {color:var(--muted);font-weight:550;font-size:16px;letter-spacing:.01em}
.identity {display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:12px}
.overall {width:106px;aspect-ratio:1;position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center}
.overall svg {inset:0;position:absolute;width:100%;height:100%;stroke-width:5;fill:none;stroke-linecap:round}
.overall b {font:750 36px/1.12 var(--sans);letter-spacing:-.05em}
.overall span {font-size:12px;font-weight:600;letter-spacing:.06em;color:var(--muted);margin-top:2px}
.ratings {break-inside:avoid}
.hint,.scale {font-size:13px;color:var(--muted)}
.grades {display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:21px 36px;padding:19px 0 16px}
.grade {display:grid;grid-template-columns:1fr auto;align-items:baseline;gap:7px 6px;text-align:left;
  font-size:15px;font-weight:550;color:var(--text)}
.grade b {font:700 21px/1.4 var(--mono);letter-spacing:-.03em;color:var(--ink)}
.grade i {grid-column:1/-1;height:4px;background:#e2e2d9;border-radius:3px;overflow:hidden}
.grade i:after {display:block;content:"";height:100%;width:var(--pct);background:#406367;border-radius:3px}
.grade.high b,.grade:hover,.grade:hover b,.grade.selected b {color:var(--red)}
.grade.high i:after,.grade:hover i:after,.grade.selected i:after {background:var(--orange)}
.grades:has(.grade:nth-child(6)):not(:has(.grade:nth-child(9))) {grid-template-columns:repeat(4,minmax(0,1fr))}
.scale {font-size:12px}
.return {display:inline-block;margin:14px 0 0;color:var(--red);font-size:13px;text-decoration:none}
.headline {font:850 clamp(20px,2vw,26px)/1.55 var(--serif);margin:24px 0 10px;text-wrap:balance}
.intro {color:var(--text);font-size:16px;line-height:1.95;text-wrap:pretty}
.player {z-index:3;position:sticky;top:0;background:#132f36;border-radius:12px;padding:17px 24px;
  color:#fbf9ef;gap:20px;min-height:86px;box-shadow:0 6px 14px -9px #051d2360}
.play {width:50px;height:50px;border-radius:100%;display:grid;place-items:center;flex:none;color:white;
  background:var(--orange);transition:background .16s}
.play svg {width:23px;height:23px}
.play:hover {background:#fb6a33}
.play .pause,.playing .play .start {display:none}
.playing .play .pause {display:block}
.time {font:14px var(--mono);font-variant-numeric:tabular-nums}
.length {color:#bfcfce}
.seek {position:relative;flex:1;min-width:0;height:48px}
.seek>svg {position:absolute;height:100%;width:100%;left:0;top:0;overflow:visible}
#wave {stroke:#90aead;stroke-width:2.25;stroke-linecap:round;fill:none}
#progress {stroke:#fc7748}
#scrub {position:absolute;inset:0;height:100%;width:100%;padding:0;margin:0;cursor:pointer;opacity:0}
.seek:focus-within {outline:1px solid #fff9;outline-offset:4px}
#replace {display:inline-flex;align-items:center;color:#ffe2c4;text-decoration:underline;text-underline-offset:3px}
#notice {font-size:13px; flex:1}
.source-options {display:flex;gap:10px;align-items:center;font-size:13px;padding:9px 2px 0;color:var(--muted);flex-wrap:wrap}
.source-options button,.source-options a {text-decoration:underline;text-underline-offset:3px;color:var(--red)}
@media print {.source-options {display:none}}
.topics {margin-top:32px;padding-bottom:14px;border-bottom:1.4px solid #667873}
h2 {font:850 25px/1.45 var(--serif);letter-spacing:.02em;display:flex;align-items:baseline;gap:14px}
h2 small {color:var(--muted);font:12px var(--mono);letter-spacing:.14em}
.toggle svg {transition:transform .22s}
.toggle[aria-expanded="true"] svg {transform:rotate(180deg)}
article {position:relative;border-bottom:1px solid var(--line);--lead:114px;--topic:172px;
  padding-left:var(--lead);scroll-margin-top:12px}
article:last-child {border-bottom:0}
summary {cursor:pointer;display:grid;grid-template-columns:var(--topic) minmax(0,1fr) 30px;
  align-items:center;min-height:78px;list-style:none;padding:18px 0}
summary::-webkit-details-marker {display:none}
.heading {font:750 19px/1.6 var(--serif);padding-right:18px}
summary:hover .heading,details[open] .heading {color:var(--red)}
.plus {margin-left:auto;width:18px;height:18px;position:relative;color:#405757}
.plus:before,.plus:after {content:"";position:absolute;background:currentColor;top:8px;left:1px;width:16px;height:1.5px}
.plus:after {transform:rotate(90deg)}
details[open] .plus:after {display:none}
.body {margin: -3px 36px 26px var(--topic);color:var(--text);font-size:16px;line-height:2;text-wrap:pretty}
.body p+p,.intro p+p {margin-top:.85em}
.headline:empty {display:none}
.headline:empty+.intro {margin-top:22px;font-size:17px}
.heading small {display:inline-block;vertical-align:middle;font:400 14px/1.5 var(--sans);color:var(--muted);margin-left:1.4em}
.heading small:before {content:"";display:inline-block;border-left:1px solid #c9cec5;margin-right:1.4em;height:.93em;vertical-align:-.04em}
.limits button:hover {color:var(--red)}
.body table .listen-word {white-space:nowrap}
.body :is(th,td):has(.listen-word:only-child) {width:1%}
.body blockquote p {margin:0}
.body pre,.intro pre {white-space:pre-wrap;overflow-wrap:anywhere}
.body hr,.intro hr {border:none;border-top:1px solid var(--line);margin:1.5em 0}
.intro table {width:100%;font-size:.94em}
.grade:not(button) {cursor:default}
.grades:has(.grade:nth-child(9)):not(:has(.grade:nth-child(10))) {grid-template-columns:repeat(3,minmax(0,1fr));column-gap:5%}
button.overall:hover b {color:var(--red)}
.dimension {padding-left:0;scroll-margin-top:0}
.dimension summary {grid-template-columns:54px minmax(0,1fr) auto 30px;min-height:68px}
.dimension .plus {grid-column:4}
.section-score {display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:baseline;gap:5px 14px;
  margin-right:15px;font:700 20px/1.3 var(--mono);font-variant-numeric:tabular-nums}
.section-score>span {display:inline-flex;align-items:baseline;gap:6px}
.section-score small {font:500 13px var(--sans);color:var(--muted)}
.section-score b.high {color:var(--red)}
.ordinal {color:var(--red);font:600 14px var(--mono)}
.dimension .body {max-width:49em;margin:0 32px 26px 54px}
.dimension .body p+p {margin-top:.7em}
.body h3 {margin:1.1em 0 .25em;font-size:1.04em;line-height:1.65;color:var(--ink);break-after:avoid}
.body h3+p {margin-top:0}
.body strong,.intro strong,.limits strong {color:var(--ink);font-weight:750}
.body :is(ul,ol) {margin:.8em 0;padding-left:1.4em}
.body li+li {margin-top:.4em}
.body li::marker {color:var(--red)}
.body blockquote,.limits blockquote {margin:1em 0;padding:.3em 1em;border-left:3px solid var(--orange);
  color:var(--ink);font:600 1.06em/1.85 var(--serif)}
.body table,.limits table {width:100%;border-collapse:collapse;margin:1.1em 0;
  text-align:left;font-size:.93em;line-height:1.65;text-wrap:wrap}
.body :is(th,td),.limits :is(th,td) {text-align:left;padding:.6em .8em;border-bottom:1px solid var(--line);
  vertical-align:top}
.body th,.limits th {background:#ebece4;color:var(--ink)}
.body tr,.limits tr {break-inside:avoid}
.dimension summary:has(.section-score>span+span) .section-score {grid-column:2 / 4;grid-row:2;
  justify-content:flex-start;margin:8px 0 0;font-size:17px}
.dimension summary:has(.section-score>span+span) .heading {grid-column:2 / 4}
.dimension summary:has(.section-score>span+span) .plus {grid-row:1}
.listen-word {display:inline;font:inherit;font-weight:750;color:var(--red);line-height:inherit;
  text-align:inherit;text-decoration:underline;text-decoration-color:#d38c6d;text-underline-offset:.23em;
  text-decoration-thickness:1px;border-radius:3px}
.listen-word:before {content:"";display:inline-block;border-left:.4em solid currentColor;
  border-block:.28em solid transparent;margin:0 .22em .04em .1em}
.listen-word:not(:disabled):hover,.listen-word.active {background:#f9e1cf;color:#943417}
.listen-word:disabled {cursor:default;color:inherit;text-decoration:none}
.listen-word:disabled:before {display:none}
.read-hint {font-size:13px;color:var(--muted);margin-right:auto;margin-left:18px}
.limits ol {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));
  gap:26px 32px;padding:24px 0 8px;margin:0;list-style:none;counter-reset:issue}
.limits li {counter-increment:issue;break-inside:avoid}
.limits h3 {font:800 18px/1.6 var(--serif);margin:0 0 10px}
.limits h3:before {content:counter(issue,decimal-leading-zero);color:var(--red);font:600 14px var(--mono);margin-right:12px}
.limits p {font-size:15px;line-height:1.95;color:var(--text)}
.limits p+p {margin-top:.6em}
.limits li:only-child {max-width:48em}
.limits li:only-child h3:before {content:none}
.closing {display:grid;grid-template-columns:22% minmax(0,1fr);align-items:baseline;
  margin-top:34px;padding:28px 0 7px;border-top:1.4px solid #667873;break-inside:avoid}
.closing h2 {font-size:22px}
.closing h2:before {content:"";display:inline-block;width:24px;height:2px;background:var(--orange);
  align-self:center}
.closing-text {max-width:37em;font:550 clamp(18px,1.6vw,21px)/1.92 var(--serif);text-wrap:balance}
.closing-text p+p {margin-top:.55em}
.closing-text strong {display:inline-block;max-width:100%;font-weight:850}
.closing-text p:last-child {margin-bottom:0}
.closing-text pre,.limits pre {white-space:pre-wrap;overflow-wrap:anywhere}
footer {border-top:1px solid #a9b1a8;margin:26px 0 0;padding:21px 0 36px;
  color:var(--muted);font-size:13px;letter-spacing:.04em}
footer a {display:inline-flex;align-items:center;gap:8px;text-decoration:none;color:inherit}
footer a:hover {color:var(--red)}
@media(max-width:900px){
  .closing {grid-template-columns:26% minmax(0,1fr)}
  .dimension summary {grid-template-columns:38px minmax(0,1fr) auto 22px}
  .dimension .body {margin-left:38px}
  .grades {column-gap:20px}
  .grade {font-size:14px}
  .grade b {font-size:19px}
  .overall {width:86px} .overall b {font-size:29px} .overall span {font-size:11px}
  .identity:has(.overall) h1 {font-size:clamp(35px,5vw,46px)}
  .hero {grid-template-columns:37% minmax(0,1fr);column-gap:5%;padding:32px 0}
  article {--lead:100px;--topic:135px}
  .body {margin-left:0} .headline {margin-top:17px}
  .meta {font-size:14px}
}
@media(max-width:720px){
  html {scroll-padding-top:66px}
  main {width:min(89%,540px)}
  header {padding:13px 0}
  .brand {font-size:17px;gap:8px} .brand svg {width:27px;height:27px}
  .brand small,.eyebrow,h2 small {display:none}
  .print,.toggle {font-size:13px;gap:5px}
  .hero {grid-template-columns:1fr;gap:23px;padding:27px 0 24px}
  .art {width:min(78%,280px);margin:auto;transform:translateX(2%)}
  .meta,h1 {text-align:center}
  .identity {display:block}
  .identity:has(.overall) {display:flex;justify-content:space-between;gap:8px}
  .identity:has(.overall) :is(.meta,h1) {text-align:left}
  .identity:has(.overall) h1 {font-size:clamp(31px,9.5vw,42px);margin-bottom:5px}
  .overall {width:78px;flex:none} .overall b {font-size:26px} .overall span {font-size:10px}
  .ratings .grades {grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:13px 23px;padding:15px 0}
  .grade {gap:3px 5px} .hint {font-size:12px}
  h1 {font-size:44px;margin:0 0 8px}
  h1.long {font-size:30px}
  .headline {font-size:21px;margin:20px 0 8px}
  .headline,.heading {text-wrap:balance}
  .intro,.body {font-size:15px;line-height:1.88}
  .player {padding:12px 14px;gap:11px;min-height:66px;border-radius:9px}
  .play {width:40px;height:40px} .play svg {width:19px;height:19px}
  .time {font-size:12px}
  .seek {height:34px}
  .seek #wave {stroke-width:3}
  .topics {margin-top:21px;padding-bottom:9px}
  h2 {font-size:22px}
  article {padding:0}
  summary {grid-template-columns:minmax(0,1fr) 24px;gap:8px;padding:16px 0}
  .heading {grid-row:2;grid-column:1 / -1;padding:0;font-size:18px}
  .plus {grid-row:1;grid-column:2}
  .body {margin:0 0 20px}
  .headline:empty+.intro {font-size:15px}
  .dimension summary {grid-template-columns:30px minmax(0,1fr) auto 22px;gap:8px 0}
  .dimension .heading {grid-column:2;grid-row:1}
  .dimension .plus {grid-column:4;grid-row:1}
  .section-score {font-size:17px;margin-right:9px}
  .section-score small {font-size:11px}
  .section-score>span {gap:4px}
  .dimension .heading {padding-right:6px}
  .heading small {display:block;font-size:13px;margin:.22em 0 0;text-wrap:pretty}
  .heading small:before {display:none}
  .body table {font-size:13px}
  .body table .listen-word {white-space:normal}
  .body :is(th,td):has(.listen-word:only-child) {width:auto;min-width:5em}
  .dimension summary:has(.section-score>span+span) .section-score {margin-top:0;font-size:16px}
  .body :is(th,td),.limits :is(th,td) {padding:.55em .35em}
  .topics:has(.read-hint:not([hidden])) {flex-wrap:wrap}
  .read-hint {order:3;width:100%;margin:4px 0 0;font-size:12px}
  .limits ol {gap:21px;padding:18px 0 8px}
  .limits h3 {margin-bottom:5px}
  .closing {display:block;margin-top:22px;padding:18px 0 8px}
  .closing h2 {margin-bottom:10px;font-size:20px;gap:10px}
  .closing-text {font-size:17px;line-height:1.85}
  .dimension .body {margin:0 0 22px}
  footer {margin-top:15px;font-size:12px}
}
@media(max-width:380px){.print span {display:none} .player {gap:8px;padding:10px}}
@media print {
  @page {margin:16mm}
  body {background:white;print-color-adjust:exact;-webkit-print-color-adjust:exact}
  main {width:100%}
  .player,.print,.toggle,.plus,footer {display:none}
  .hint,.return,.read-hint,.listen-word:before {display:none}
  .listen-word {text-decoration:none;color:inherit}

  .limits[data-excerpts] {display:none}
  .limits .topics {break-after:avoid}
  .limits ol {padding-top:12px;gap:18px}
  .limits p {font-size:11pt;line-height:1.65}
  .closing {margin-top:18px;padding:16px 0 0}
  .closing-text {font-size:12pt;line-height:1.7}
  .ratings .grades {grid-template-columns:repeat(4,minmax(0,1fr))!important;gap:10px 16px;padding:12px 0}
  .grade {font-size:12px} .grade b {font-size:16px}
  .ratings {margin-bottom:20px}
  .overall {width:80px} .overall b {font-size:26px} .overall span {font-size:10px}
  .hero {display:grid;grid-template-columns:32% 63%;gap:5%;padding:24px 0}
  .art {width:100%;transform:none} h1,.meta {text-align:left}
  h1 {font-size:36px} .headline {font-size:18px}
  .body,.intro {font-size:11pt;line-height:1.7}
  .topics {margin-top:0}
  article {break-inside:avoid;--lead:65px;--topic:132px;padding-left:65px}
  summary {display:flex;align-items:baseline;min-height:0;padding:14px 0;gap:12px;break-after:avoid}
  .heading {font-size:16px}
  .body {margin:0 0 14px}
  .dimension .body {margin:0 0 14px}
  .dimension summary {display:flex;gap:12px}
  .dimension .heading {padding:0;flex:1 1 auto}
  .section-score {margin-left:auto;margin-right:0;font-size:15px}
  .moment,.moment time {font-size:11px;padding:0}
  .headline:empty+.intro {font-size:11pt}
  details::details-content {display:block;content-visibility:visible}
}
$mv_css
$reading_css
</style>
</head>
<body id="top">
<svg aria-hidden="true" width="0" height="0" style="position:absolute">
  <symbol id="play" viewBox="0 0 24 24"><path fill="currentColor" d="M6 4.4Q6 2 8.2 3.3L21 11q1.5 1 0 2L8.2 20.7Q6 22 6 19.6Z"/></symbol>
</svg>
<main>
  <header>
    <div class="brand"><svg aria-hidden="true" viewBox="0 0 34 34">
      <circle cx="17" cy="17" r="16.5" fill="#e75224"/><circle cx="17" cy="17" r="3.3" fill="#f9f7f1"/>
      <g fill="none" stroke="#f9f7f1" stroke-width="1.7" stroke-linecap="round">
        <path d="M4.7 17A12.3 12.3 0 0 1 17 4.7M9 17a8 8 0 0 1 8-8M29.3 17A12.3 12.3 0 0 1 17 29.3M25 17a8 8 0 0 1-8 8"/>
      </g></svg>乐评懂哥<small>LINER NOTES</small></div>
    <button class="print" aria-label="打印或存为 PDF"><svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.6" fill="none" aria-hidden="true"><path d="M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6zM16 11h2"/></svg><span>打印 / 存为 PDF</span></button>
  </header>
  <section class="hero" aria-labelledby="song">
    $artwork
    <div>
      <div class="identity">
        <div>
          <div class="eyebrow">$kind</div>
          <h1 id="song">$title</h1>
          <p class="meta">$meta</p>
        </div>
        $overall
      </div>
      <p class="headline">$headline</p>
      <div class="intro">$intro</div>
    </div>
  </section>
  <div class="player" $hidden>
    <audio id="track" preload="metadata" $src></audio>
    <button class="play" aria-label="播放"><svg class="start"><use href="#play"/></svg>
      <svg class="pause" viewBox="0 0 24 24" fill="currentColor"><path d="M5 4h5v16H5zm9 0h5v16h-5z"/></svg>
    </button>
    <span class="time" id="elapsed">00:00</span>
    <div class="seek">
      <svg aria-hidden="true" viewBox="0 0 900 44" preserveAspectRatio="none">
        <defs><clipPath id="cut"><rect id="fill" width="0" height="44"/></clipPath>
        <path id="signal" d="$wave"/></defs>
        <g id="wave"><use href="#signal"/><use href="#signal" id="progress" clip-path="url(#cut)"/></g>
      </svg>
      <input id="scrub" type="range" aria-label="播放位置" min="0" max="$duration" step="0.1" value="0">
    </div>
    <span class="time length">$length</span>
    <div id="notice" role="status" hidden>原音频不可用，<button id="replace">选择本机同版音频</button>
      <input type="file" id="file" accept="audio/*" hidden></div>
  </div>
  <div class="source-options" hidden>
    <span id="origin-label">点播放键或时间到 $platform 回听</span>
    <a id="origin" href="$online" target="_blank" rel="noopener noreferrer">打开音源 ↗</a>
    <button type="button" id="local-track">选择本机同版音频</button>
    <button type="button" id="remote-track" hidden>切回在线</button>
  </div>
  $movie
  $scores
  $reading_start
  <section aria-labelledby="listen">
    <div class="topics">
      <h2 id="listen">$reading_title<small>$notes</small></h2>
      <span class="read-hint" hidden>$hint</span>
      <button class="toggle" aria-expanded="false"><span>展开全部</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="m5 5 7 6 7-6M5 12l7 6 7-6"/></svg></button>
    </div>
    $sections
  </section>
  $reading_end
  $limits
  $closing
  <footer><span>乐评懂哥　/　$title</span><a href="#top">回到顶部 ↑</a></footer>
</main>
<script>
const one = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));
const sections = all('details'), toggle = one('.toggle');
for (const grade of all('button.grade,button.overall,.limits button[aria-controls]')) {
  const part = document.getElementById(grade.getAttribute('aria-controls'));
  const body = part.querySelector('.body');
  if (!grade.closest('.limits') && !body.querySelector('.return')) {
    const back = document.createElement('button');
    back.className = 'return';
    back.textContent = grade.matches('.overall') ? '回到综合评分 ↑' : '回到分项评分 ↑';
    back.onclick = () => {
      const from = all('.selected').find(x=>x.getAttribute('aria-controls')===part.id) || grade;
      from.closest('.ratings,.hero,.limits').scrollIntoView({block:'start'});
      from.focus({preventScroll:true});
    };
    body.append(back);
  }
  if (grade.matches('.grade')) grade.classList.toggle('high', Number(grade.querySelector('b').textContent)>=9);
  grade.onclick = () => {
    one('.selected')?.classList.remove('selected');
    grade.classList.add('selected');
    const back = body.querySelector('.return');
    if (back) back.textContent = grade.closest('.limits') ? '回到'+one('#limits-title').firstChild.textContent+' ↓' :
      grade.matches('.overall') ? '回到综合评分 ↑' : '回到分项评分 ↑';
    part.querySelector('details').open = true;
    part.querySelector('summary').focus({preventScroll:true});
    part.scrollIntoView({block:'start'});
  };
}
if (one('h1').textContent.length > 9) one('h1').classList.add('long');
function syncToggle() {
  const expanded = sections.every(part => part.open);
  toggle.setAttribute('aria-expanded', String(expanded));
  toggle.querySelector('span').textContent = expanded ? '收起全部' : '展开全部';
}
sections.forEach(part => part.addEventListener('toggle', syncToggle));
toggle.onclick = () => {
  const open = !sections.every(part => part.open);
  sections.forEach(part => part.open = open);
  syncToggle();
};
let saved;
one('.print').onclick = () => window.print();
window.addEventListener('beforeprint', () => {
  saved ??= sections.map(part => part.open);
  sections.forEach(part => part.open = true);
});
window.addEventListener('afterprint', () => {
  if (saved) sections.forEach((part,i) => part.open = saved[i]);
  saved = null;
});

function initPlayer() {
  const audio = one('#track'), play = one('.play'), slider = one('#scrub');
  const cues = all('[data-start]'), picker = one('#file'), notice = one('#notice');
  const length = Number(slider.max);
  const origin = one('#origin'), remote = origin.getAttribute('href');
  let online = Boolean(remote);
  function chooseSource(useOnline, message = '') {
    if (!remote) return;
    online = useOnline;
    one('.source-options').hidden = false;
    one('#remote-track').hidden = online;
    one('#origin-label').textContent = message || (online ? '点播放键或时间到 $platform 回听' : '正在使用本机音频');
    play.setAttribute('aria-label', online ? '到 $platform 回听选定位置' : '播放');
    for (const el of cues) {
      const title = (online ? '到 $platform 回听 ' : '从本机回听 ') + el.dataset.clock;
      el.title = title;
      el.setAttribute('aria-label', el.textContent + '，' + title);
    }
  }
  function useOnline(message) {
    const old = audio.getAttribute('src');
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    if (old?.startsWith('blob:')) URL.revokeObjectURL(old);
    chooseSource(true, message);
    setMissing(false);
    update(0);
  }
  const time = n => [Math.floor(n/60),Math.floor(n%60)].map(t => String(t).padStart(2,'0')).join(':');
  function setMissing(missing) {
    notice.hidden = !missing;
    one('.read-hint').hidden = missing || !one('.listen-word');
    for (const el of all('.player>.time,.seek,.play')) el.hidden = missing;
    for (const cue of cues) cue.disabled = missing;
  }
  function update(position) {
    const t = online ? (typeof position === 'number' ? position : Number(slider.value)) : (audio.currentTime || 0);
    one('#elapsed').textContent = time(t);
    slider.value = t;
    slider.setAttribute('aria-valuetext',time(t));
    one('#fill').setAttribute('width', 900*t/length);
    const point = Math.max(-1,...cues.map(el => +el.dataset.start).filter(s => s <= t && t-s < 6));
    for (const el of cues) el.classList.toggle('active', +el.dataset.start === point && !audio.paused);
    document.body.classList.toggle('playing',!audio.paused);
    if (!online) play.setAttribute('aria-label',audio.paused ? '播放' : '暂停');
  }
  async function listen(start) {
    if (online) {
      const seconds = Math.floor(start ?? Number(slider.value));
      const target = new URL(remote);
      target.searchParams.set('t', seconds + (target.hostname.endsWith('youtube.com') ? 's' : ''));
      window.open(target.href, '_blank', 'noopener,noreferrer');
      return;
    }
    if (!notice.hidden) { picker.click(); return; }
    if (start != null) audio.currentTime = start;
    try { await audio.play(); }
    catch (err) { if (err.name !== 'AbortError') setMissing(true); }
  }
  for (const event of ['play','pause','timeupdate','seeked','ended']) audio.addEventListener(event,update);
  audio.addEventListener('error', () => {
    if (!remote) setMissing(true);
    else if (!online) useOnline('文件无法播放，已切回在线音源');
  });
  audio.addEventListener('loadedmetadata', () => {
    const mismatch = !Number.isFinite(audio.duration) || Math.abs(audio.duration-length)>3;
    if (mismatch && remote) return useOnline('时长不符，已切回在线音源');
    setMissing(mismatch);
    if (mismatch) audio.pause();
    if (mismatch) notice.firstChild.textContent = '时长不匹配，请';
  });
  chooseSource(online);
  setMissing(!online && (!audio.hasAttribute('src') || Boolean(audio.error)));
  one('#local-track').onclick = () => picker.click();
  one('#remote-track').onclick = () => useOnline();
  play.onclick = () => audio.paused ? listen() : audio.pause();
  slider.oninput = () => { if (!online) audio.currentTime = Number(slider.value); update(); };
  for (const el of cues) el.onclick = event => {
    if (online) { update(+el.dataset.start); return; }
    event.preventDefault();
    listen(+el.dataset.start);
  };
  one('#replace').onclick = () => picker.click();
  picker.onchange = () => {
    if (!picker.files.length) return;
    chooseSource(false);
    if (audio.src.startsWith('blob:')) URL.revokeObjectURL(audio.src);
    audio.src = URL.createObjectURL(picker.files[0]);
    picker.value = '';
  };
  update();
}
if (!one('.player').hidden) initPlayer();
$mv_js
$reading_js
</script>
</body>
</html>
