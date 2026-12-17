  <section class="frames" aria-labelledby="frames-title" $hide_strip>
    <div class="topics">
      <h2 id="frames-title">关键镜头<small>FRAME INDEX</small></h2>
      <span class="hint">$strip_hint</span>
    </div>
    <div class="reel">$strip</div>
  </section>
  <dialog id="frame-viewer" aria-labelledby="frame-name">
    <div class="viewer-bar">
      <span id="frame-number"></span>
      <label>对照<select id="compare" aria-label="选择对照镜头"></select></label>
      <button class="dismiss" aria-label="关闭看图" autofocus>×</button>
    </div>
    <div class="pair">
      <figure><img id="frame-photo" alt=""><figcaption id="frame-name" aria-live="polite"></figcaption></figure>
      <figure hidden><img id="other-photo" alt=""><figcaption><span id="other-name"></span>
        <button id="swap-shot" title="切换到对照镜头的解说">切换解说 ⇄</button></figcaption></figure>
    </div>
    <p id="frame-comment"></p>
    <div class="viewer-actions">
      <button id="prev-shot" aria-label="上一镜头">←</button>
      <button id="next-shot" aria-label="下一镜头">→</button>
      <button id="read-shot">读这一段</button>
      <span id="watch-shot"></span>
    </div>
  </dialog>
  <dialog id="mv-player" aria-label="本地 MV 回看">
    <div class="viewer-bar">
      <span id="mv-at"></span>
      <button id="pick-movie">选择同版 MV</button>
      <input id="mv-file" type="file" accept="video/*" hidden>
      <button class="dismiss" aria-label="关闭播放器" autofocus>×</button>
    </div>
    <video controls playsinline preload="none" $local></video>
    <p id="mv-error" role="status" hidden></p>
  </dialog>
